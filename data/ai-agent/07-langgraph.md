# 7. LangChain và LangGraph

> **Tuần 4 · 48 giờ.** Đầu ra: agent có state, sống sót qua restart, dừng chờ phê duyệt rồi chạy tiếp. Code trong chương chạy với LangChain 1.7 và LangGraph 1.3.

**LangChain** cung cấp abstraction cho model, message, tool và agent dựng sẵn. **LangGraph** là lớp điều phối bên dưới: bạn mô tả luồng thành đồ thị, nó lo state, checkpoint, interrupt và streaming. `create_agent` của LangChain chạy trên LangGraph.

## 7.1 LangChain

```python
from langchain.agents import create_agent
from langchain.agents.middleware import HumanInTheLoopMiddleware, ModelCallLimitMiddleware
from langgraph.checkpoint.memory import InMemorySaver


def get_order(order_id: str) -> str:
    """Tra cứu trạng thái đơn hàng theo mã."""      # docstring thành mô tả tool
    return "shipping"


def create_ticket(title: str) -> str:
    """Tạo ticket hỗ trợ."""
    return "T1"


def build(model):   # chuỗi "provider:model" hoặc một BaseChatModel
    return create_agent(
        model,
        tools=[get_order, create_ticket],
        system_prompt="Bạn hỗ trợ CSKH.",
        middleware=[
            ModelCallLimitMiddleware(run_limit=8),
            HumanInTheLoopMiddleware(interrupt_on={"create_ticket": True}),
        ],
        checkpointer=InMemorySaver(),
    )
```

**Middleware** chen vào các điểm của vòng lặp:

| Hook | Lúc nào | Dùng cho |
|---|---|---|
| `before_agent` / `after_agent` | Đầu và cuối cả lượt chạy | Nạp memory, ghi audit |
| `before_model` / `after_model` | Quanh mỗi lần gọi model | Nén lịch sử, guardrail |
| `wrap_model_call` | Bọc lời gọi | Retry, đổi model, cache |
| `wrap_tool_call` | Bọc tool | Kiểm tra quyền, đo thời gian |

**Runtime context** (`context_schema`) mang dữ liệu của lượt chạy như `tenant_id`, kết nối DB. Nó không nằm trong state và model không thấy. Danh tính người dùng đặt ở đây.

**Abstraction và provider API:** LangChain giúp đổi model dễ, nhưng tính năng riêng của từng nhà cung cấp vẫn khác nhau. Khi gặp hành vi lạ, hãy xem request HTTP thật.

**Đọc source** theo thứ tự: `create_agent` → node gọi model → cạnh điều kiện kiểm tra `tool_calls` → `ToolNode`. Bạn sẽ thấy đúng vòng lặp của [chương 5](05-agent-loop.md).

## 7.2 Khái niệm LangGraph

| Khái niệm | Ý nghĩa |
|---|---|
| **State** | Schema chung (`TypedDict` hoặc Pydantic) |
| **Node** | Hàm nhận state, trả **phần cập nhật** (không phải cả state) |
| **Edge** | Bước tiếp theo cố định |
| **Conditional edge** | Hàm chọn bước tiếp theo |
| **Reducer** | Cách gộp cập nhật vào giá trị cũ |
| **Superstep** | Một nhịp: các node song song chạy, rồi gộp state, rồi checkpoint |

### Reducer

Không có reducer thì giá trị mới **ghi đè**. Nếu hai node song song cùng ghi một key không có reducer, LangGraph báo `InvalidUpdateError` vì không biết giữ cái nào.

```python title="fanout.py"
import operator
from typing import Annotated, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import Send


class State(TypedDict):
    queries: list[str]
    hits: Annotated[list[str], operator.add]   # gộp thay vì ghi đè


class Job(TypedDict):
    query: str


def fan_out(state: State) -> list[Send]:
    return [Send("search", {"query": q}) for q in state["queries"]]


def search(job: Job) -> dict:
    return {"hits": [f"kết quả cho {job['query']}"]}


def merge(state: State) -> dict:
    print(sorted(state["hits"]))
    return {}


graph = (
    StateGraph(State)
    .add_node("search", search)
    .add_node("merge", merge)
    .add_conditional_edges(START, fan_out, ["search"])
    .add_edge("search", "merge")          # chờ mọi nhánh search xong
    .add_edge("merge", END)
    .compile()
)

if __name__ == "__main__":
    graph.invoke({"queries": ["hoàn tiền", "bảo hành"]})
```

`add_messages` là reducer cho lịch sử chat: nối tin mới, và thay thế nếu trùng ID.

## 7.3 Persistence

**Checkpointer** lưu state sau mỗi superstep, theo `thread_id`. Nhờ vậy có thể: tiếp tục hội thoại, chạy tiếp sau crash, chờ người duyệt nhiều ngày, xem lại hoặc rẽ nhánh từ quá khứ.

| | Checkpointer | Store |
|---|---|---|
| Phạm vi | Một thread | Xuyên nhiều thread |
| Nội dung | State của graph | Memory dài hạn |
| Khóa | `thread_id` | `namespace`, `key` |

- `InMemorySaver` chỉ để test. Production dùng Postgres checkpointer.
- Tham số `durability` (`"sync"`, `"async"`, `"exit"`) đánh đổi giữa an toàn và tốc độ ghi checkpoint.
- `thread_id` **không phải** cơ chế phân quyền. Kiểm tra thread thuộc đúng tenant và user trước khi `invoke`.
- State chỉ nên chứa dữ liệu serialize được và nhỏ; file lớn thì lưu ID.
- Checkpoint cũ phải đọc được bằng code mới. Đổi tên node hoặc field khi còn run đang chờ duyệt sẽ làm hỏng run đó.

## 7.4 Interrupt, resume và bẫy lớn nhất

`interrupt(payload)` lưu state và dừng. `Command(resume=value)` chạy tiếp, `value` trở thành giá trị trả về của `interrupt`.

> **Node chạy lại từ đầu khi resume**, không phải từ dòng `interrupt`. Mọi side effect đặt *trước* `interrupt` trong cùng node sẽ xảy ra hai lần.

```mermaid
sequenceDiagram
    participant C as Client
    participant G as Graph
    participant D as Checkpoint DB
    C->>G: invoke(input, thread_id)
    G->>G: plan
    G->>D: checkpoint
    G->>G: approve: gọi interrupt
    G->>D: lưu trạng thái chờ
    G-->>C: trả về thông tin cần duyệt
    Note over G: process có thể tắt ở đây
    C->>G: invoke(Command(resume=...), cùng thread_id)
    D-->>G: nạp state
    G->>G: approve chạy LẠI từ dòng đầu
    G->>G: execute
    G-->>C: kết quả
```

```python title="approval_graph.py"
"""Approval bền vững: dừng, tắt process, mở lại, chạy tiếp."""
import sqlite3
import sys
from typing import Literal, TypedDict

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, RetryPolicy, interrupt

DB = "demo.sqlite"


class State(TypedDict, total=False):
    request: str
    title: str
    ticket_id: str
    status: str


def plan(state: State) -> State:
    return {"title": f"Hỗ trợ: {state['request']}"}      # thực tế: gọi model


def approve(state: State) -> Command[Literal["execute", "rejected"]]:
    # Không đặt side effect trước interrupt: node này sẽ chạy lại.
    decision = interrupt({"action": "create_ticket", "args": {"title": state["title"]}})
    return Command(goto="execute" if decision == "approve" else "rejected")


def execute(state: State, config) -> State:
    key = config["configurable"]["thread_id"]            # ổn định qua mọi lần chạy lại
    with sqlite3.connect(DB) as db:
        db.execute("CREATE TABLE IF NOT EXISTS tickets (key TEXT PRIMARY KEY, title TEXT)")
        db.execute("INSERT OR IGNORE INTO tickets VALUES (?, ?)", (key, state["title"]))
    return {"ticket_id": f"ticket-{key}", "status": "succeeded"}


def rejected(state: State) -> State:
    return {"status": "rejected"}


def build(saver):
    return (
        StateGraph(State)
        .add_node("plan", plan)
        .add_node("approve", approve)
        .add_node("execute", execute, retry_policy=RetryPolicy(max_attempts=3))
        .add_node("rejected", rejected)
        .add_edge(START, "plan")
        .add_edge("plan", "approve")
        .add_edge("execute", END)
        .add_edge("rejected", END)
        .compile(checkpointer=saver)
    )


if __name__ == "__main__":
    # python approval_graph.py start      rồi      python approval_graph.py approve
    config = {"configurable": {"thread_id": "run-1"}}
    with SqliteSaver.from_conn_string("checkpoints.sqlite") as saver:
        graph = build(saver)
        if sys.argv[1] == "start":
            result = graph.invoke({"request": "đơn A1 trễ"}, config)
            print("Cần duyệt:", result["__interrupt__"][0].value)
        else:
            print(graph.invoke(Command(resume=sys.argv[1]), config))
```

Chạy hai lệnh ở hai lần khởi động khác nhau: đó chính là bài "restart process giữa chừng".

### Vì sao checkpoint không phải exactly-once?

Nếu process chết **sau** khi API tạo ticket nhưng **trước** khi ghi checkpoint, node sẽ chạy lại. Checkpoint chỉ cho *at-least-once*. Kết quả "đúng một lần" cần bên nhận xử lý trùng, tức idempotency key hoặc ràng buộc UNIQUE.

## 7.5 Subgraph, streaming, lỗi

**Subgraph** là graph dùng làm node. Hai cách nối: dùng chung key state (thêm thẳng compiled graph làm node), hoặc bọc trong hàm để chuyển đổi state cha ↔ con. Cách hai tạo ranh giới rõ, nên ưu tiên khi context phải cách ly.

**Streaming** qua `graph.stream(..., stream_mode=...)`:

| Mode | Trả về |
|---|---|
| `values` | Toàn bộ state sau mỗi bước |
| `updates` | Chỉ phần thay đổi; hợp hiển thị tiến độ |
| `messages` | Từng token của model |
| `custom` | Dữ liệu bạn tự phát |

**Lỗi:** `RetryPolicy` cho node, `timeout` cho node async, `recursion_limit` chặn vòng lặp vô hạn. Chỉ retry node idempotent.

**Time travel:** `get_state_history(config)` liệt kê checkpoint; gọi lại với `checkpoint_id` để rẽ nhánh. Các node sau điểm đó **chạy thật**, gồm cả side effect.

## 7.6 Khi nào không cần LangGraph

Luồng ngắn, không chờ người, không cần chạy tiếp sau crash: Python thuần dễ đọc và debug hơn. Nếu quy trình kéo dài nhiều ngày, qua nhiều hệ thống và ít yếu tố LLM, xem thêm workflow engine bền vững như Temporal.

## Thực hành

1. Chuyển agent chương 5 sang graph: `router → retrieve | tools → approve → execute → answer`.
2. Thêm `os._exit(1)` ngay sau `INSERT` trong `execute`, chạy lại với `graph.invoke(None, config)`, xác nhận chỉ có một ticket.
3. Bỏ reducer trong `fanout.py` và đọc thông báo lỗi.
4. Đặt `print` trước `interrupt` để tự thấy node chạy lại.

## Tự kiểm tra

<details markdown>
<summary>State reducer giải quyết vấn đề gì?</summary>

Định nghĩa cách gộp khi nhiều cập nhật cùng tới một key, đặc biệt khi chạy song song. Reducer nên cho kết quả không phụ thuộc thứ tự hoàn thành của các nhánh, hoặc bạn phải tự sắp xếp lại.

</details>

<details markdown>
<summary>Người dùng bấm "Duyệt" hai lần thì sao?</summary>

API phải chuyển trạng thái approval bằng câu lệnh có điều kiện: `UPDATE ... SET status='approved' WHERE id=$1 AND status='pending'`. Chỉ lần làm thay đổi đúng một dòng mới được gọi resume.

</details>

**Tài liệu:** [LangGraph](https://docs.langchain.com/oss/python/langgraph/overview) · [LangChain agents](https://docs.langchain.com/oss/python/langchain/agents) · [LangChain Academy](https://academy.langchain.com/)
