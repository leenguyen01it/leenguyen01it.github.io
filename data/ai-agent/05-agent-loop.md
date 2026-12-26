# 5. Tool Calling và Agent Loop

> **Tuần 2 · 32 giờ.** Đầu ra: agent viết bằng Python thuần, có tool đọc, tool ghi cần phê duyệt, giới hạn bước, và test. Đây là chương quan trọng nhất: mọi framework đều bọc quanh vòng lặp này.

## 5.1 Tool calling hoạt động thế nào

**Model không thực thi gì cả.** Nó sinh ra một yêu cầu có cấu trúc; code của bạn quyết định có chạy không.

```mermaid
sequenceDiagram
    participant U as Người dùng
    participant R as Runtime (code của bạn)
    participant M as Model
    participant T as Tool / API
    U->>R: Đơn A1 đâu rồi?
    R->>M: messages + tool schemas
    M-->>R: tool_call id=c1 get_order(order_id="A1")
    R->>R: validate, kiểm tra quyền
    R->>T: thực thi
    T-->>R: {"status": "shipping"}
    R->>M: tool_result cho id=c1
    M-->>R: Đơn A1 đang giao.
    R-->>U: trả lời
```

**Call ID** nối kết quả với đúng yêu cầu. Cần thiết vì model có thể gọi cùng một tool hai lần trong một lượt, và các kết quả hoàn thành không theo thứ tự.

## 5.2 Thiết kế tool tốt

```json
{
  "name": "get_order",
  "description": "Lấy trạng thái một đơn hàng theo mã. Dùng khi người dùng hỏi về đơn cụ thể. Không dùng để tìm theo tên khách; khi đó dùng search_orders.",
  "input_schema": {
    "type": "object",
    "properties": {
      "order_id": {"type": "string", "description": "Mã đơn, ví dụ A1024"}
    },
    "required": ["order_id"],
    "additionalProperties": false
  }
}
```

- Mô tả nói rõ **khi nào dùng** và **khi nào không**. Đây là phần ảnh hưởng nhiều nhất tới việc chọn đúng tool.
- Tool theo **ý định người dùng**, không ánh xạ 1:1 với endpoint. Một `create_refund_request` tốt hơn bắt model tự nối bốn API.
- Ít tool, không chồng chéo. Khi có quá nhiều, nạp theo nhu cầu (*tool search*).
- Trả về ngắn gọn, có tên dễ hiểu thay vì chỉ UUID. Có phân trang và giới hạn.
- Không đưa `tenant_id`, `user_id` vào schema. Runtime tự gắn vào.

**Hợp đồng lỗi.** Lỗi là thông tin để model sửa, nên phải rõ và an toàn:

```json
{"ok": false, "error": {"code": "ORDER_NOT_FOUND", "message": "Không có đơn A9. Hỏi lại mã đơn.", "retryable": false}}
```

Không trả stack trace: vừa tốn token, vừa lộ thông tin nội bộ.

## 5.3 Đọc, ghi và quyền

| Loại tool | Ví dụ | Chính sách |
|---|---|---|
| Đọc | `get_order` | Tự chạy sau khi kiểm tra quyền; chạy song song được |
| Ghi, hoàn tác được | `create_draft` | Tự chạy hoặc hỏi, tùy rủi ro |
| Ghi, có hậu quả | `create_ticket`, `refund` | Cần phê duyệt và idempotency key |
| Nguy hiểm | Xóa hàng loạt, chuyển tiền | Không giao cho agent |

Trước **mọi** lần thực thi: (1) tool có trong allowlist không, (2) tham số có đúng schema không, (3) *người dùng này* có quyền trên *tài nguyên này* không, (4) có cần phê duyệt không. Prompt nói "chỉ quản lý mới được hoàn tiền" không phải là kiểm tra quyền.

**Idempotency key** làm cho gọi lại an toàn: cùng key thì trả lại kết quả cũ, không tạo thêm. Sinh key từ thứ **ổn định qua retry**, như `run_id + call_id`, và lưu trước khi gọi. Sinh UUID mới ở mỗi lần retry thì vô dụng.

**Song song:** chạy đồng thời các tool đọc độc lập. Tool ghi, hoặc tool cần kết quả của tool khác, chạy tuần tự.

## 5.4 Agent loop hoàn chỉnh

```mermaid
stateDiagram-v2
    [*] --> CallModel
    CallModel --> Succeeded: không có tool call
    CallModel --> CheckPolicy: có tool call
    CheckPolicy --> Execute: cho phép
    CheckPolicy --> WaitingApproval: cần duyệt
    CheckPolicy --> CallModel: từ chối, gửi lỗi cho model
    WaitingApproval --> Execute: approve
    WaitingApproval --> CallModel: reject
    Execute --> CallModel: gửi kết quả
    CallModel --> Failed: quá số bước hoặc deadline
    Succeeded --> [*]
    Failed --> [*]
```

```python title="agent.py"
"""Agent loop thuần Python: policy, approval, idempotency, giới hạn bước, resume."""
import asyncio
import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

from pydantic import BaseModel, ConfigDict, ValidationError

MAX_RESULT_CHARS = 4000


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    args: dict[str, Any]


@dataclass(frozen=True)
class ModelTurn:
    text: str = ""
    calls: tuple[ToolCall, ...] = ()


class Model(Protocol):
    async def next(self, messages: list[dict], tools: list[dict]) -> ModelTurn: ...


@dataclass(frozen=True)
class Context:
    """Danh tính lấy từ token đã xác thực, KHÔNG từ model."""

    tenant_id: str
    user_id: str
    permissions: frozenset[str]


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    args_model: type[BaseModel]
    permission: str
    run: Callable[[Any, Context, str], Awaitable[dict]]   # (args, context, idempotency_key)
    needs_approval: bool = False
    timeout_s: float = 10

    def schema(self) -> dict:
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": self.args_model.model_json_schema(),
        }


Status = Literal["running", "waiting_approval", "succeeded", "failed"]


@dataclass
class Run:
    """Toàn bộ trạng thái. Serialize được thì resume được."""

    id: str
    messages: list[dict]
    status: Status = "running"
    steps: int = 0
    pending: list[ToolCall] = field(default_factory=list)
    decisions: dict[str, bool] = field(default_factory=dict)
    events: list[tuple[str, str]] = field(default_factory=list)
    error: str | None = None

    def emit(self, kind: str, detail: str = "") -> None:
        self.events.append((kind, detail))


def failure(code: str, message: str, retryable: bool = False) -> dict:
    return {"ok": False, "error": {"code": code, "message": message, "retryable": retryable}}


@dataclass
class Agent:
    model: Model
    tools: dict[str, Tool]
    max_steps: int = 8
    deadline_s: float = 120

    async def resume(self, run: Run, ctx: Context) -> Run:
        """Chạy tới khi xong, lỗi, hoặc cần người duyệt. Gọi lại được sau khi có quyết định."""
        run.status = "running"
        try:
            async with asyncio.timeout(self.deadline_s):
                await self._loop(run, ctx)
        except TimeoutError:
            run.status, run.error = "failed", "DEADLINE"
        return run

    async def _loop(self, run: Run, ctx: Context) -> None:
        while True:
            while run.pending:                       # xử lý nốt call đang dở trước
                call = run.pending[0]
                if self._must_wait(run, call, ctx):
                    run.status = "waiting_approval"
                    run.emit("approval_required", call.id)
                    return
                result = await self._execute(run, call, ctx)
                run.messages.append(
                    {"role": "tool", "call_id": call.id, "content": self._encode(result)}
                )
                run.pending.pop(0)                   # chỉ bỏ khi đã có kết quả
                # Production: lưu Run vào DB tại đây.

            if run.steps >= self.max_steps:
                run.status, run.error = "failed", "MAX_STEPS"
                return
            run.steps += 1
            turn = await self.model.next(run.messages, [t.schema() for t in self.tools.values()])
            run.messages.append(
                {"role": "assistant", "text": turn.text, "calls": [vars(c) for c in turn.calls]}
            )
            if not turn.calls:
                run.status = "succeeded"
                run.emit("completed")
                return
            run.pending = list(turn.calls)

    def _must_wait(self, run: Run, call: ToolCall, ctx: Context) -> bool:
        tool = self.tools.get(call.name)
        return (
            tool is not None
            and tool.needs_approval
            and tool.permission in ctx.permissions   # không có quyền thì khỏi hỏi duyệt
            and call.id not in run.decisions
        )

    async def _execute(self, run: Run, call: ToolCall, ctx: Context) -> dict:
        tool = self.tools.get(call.name)
        if tool is None:
            return failure("UNKNOWN_TOOL", f"Không có tool {call.name}")
        if tool.permission not in ctx.permissions:
            run.emit("denied", call.name)
            return failure("FORBIDDEN", "Người dùng không có quyền")
        if tool.needs_approval and not run.decisions.get(call.id, False):
            return failure("REJECTED", "Người duyệt đã từ chối. Không thử lại.")
        try:
            args = tool.args_model.model_validate(call.args)
        except ValidationError as exc:
            return failure("INVALID_ARGS", exc.errors()[0]["msg"], retryable=True)
        run.emit("tool_started", call.name)
        try:
            async with asyncio.timeout(tool.timeout_s):
                data = await tool.run(args, ctx, f"{run.id}:{call.id}")
        except TimeoutError:
            return failure("TIMEOUT", "Tool quá hạn; chưa rõ đã thực hiện hay chưa")
        except Exception as exc:                     # ranh giới tool: không để agent sập
            run.emit("tool_error", type(exc).__name__)
            return failure("TOOL_ERROR", "Tool gặp lỗi nội bộ")
        return {"ok": True, "data": data}

    @staticmethod
    def _encode(result: dict) -> str:
        text = json.dumps(result, ensure_ascii=False)
        if len(text) > MAX_RESULT_CHARS:
            return text[:MAX_RESULT_CHARS] + "... [đã cắt, hãy thu hẹp truy vấn]"
        return text


# ---------- Tool giả lập ----------
class OrderArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    order_id: str


class TicketArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str


ORDERS = {("t1", "A1"): "shipping", ("t2", "B1"): "delivered"}
TICKETS: dict[tuple[str, str], str] = {}


async def get_order(args: OrderArgs, ctx: Context, _key: str) -> dict:
    status = ORDERS.get((ctx.tenant_id, args.order_id))    # luôn lọc theo tenant
    return {"order_id": args.order_id, "status": status or "NOT_FOUND"}


async def create_ticket(args: TicketArgs, ctx: Context, key: str) -> dict:
    # DB thật: UNIQUE (tenant_id, idempotency_key).
    ticket_id = TICKETS.setdefault((ctx.tenant_id, key), f"T{len(TICKETS) + 1}")
    return {"ticket_id": ticket_id, "title": args.title}


TOOLS = {
    t.name: t
    for t in [
        Tool("get_order", "Tra cứu trạng thái đơn theo mã.", OrderArgs, "order:read", get_order),
        Tool("create_ticket", "Tạo ticket hỗ trợ.", TicketArgs, "ticket:write", create_ticket,
             needs_approval=True),
    ]
}
```

```python title="test_agent.py"
import json

import pytest
from agent import TICKETS, TOOLS, Agent, Context, ModelTurn, Run, ToolCall

CTX = Context("t1", "u1", frozenset({"order:read", "ticket:write"}))


class ScriptedModel:
    def __init__(self, *turns):
        self.turns = list(turns)

    async def next(self, messages, tools):
        return self.turns.pop(0) if len(self.turns) > 1 else self.turns[0]


def call(name, **args):
    return ModelTurn(calls=(ToolCall("c1", name, args),))


def start():
    return Run("r1", [{"role": "user", "content": "..."}])


def tool_result(run):
    return json.loads(next(m["content"] for m in run.messages if m["role"] == "tool"))


@pytest.fixture(autouse=True)
def clean():
    TICKETS.clear()


async def test_reads_order():
    run = await Agent(ScriptedModel(call("get_order", order_id="A1"), ModelTurn("Đang giao")), TOOLS).resume(start(), CTX)
    assert run.status == "succeeded"
    assert tool_result(run)["data"]["status"] == "shipping"


async def test_cannot_read_other_tenant():
    run = await Agent(ScriptedModel(call("get_order", order_id="B1"), ModelTurn("x")), TOOLS).resume(start(), CTX)
    assert tool_result(run)["data"]["status"] == "NOT_FOUND"


async def test_write_waits_then_runs_after_approval():
    agent = Agent(ScriptedModel(call("create_ticket", title="Trễ"), ModelTurn("Xong")), TOOLS)
    run = await agent.resume(start(), CTX)
    assert run.status == "waiting_approval" and not TICKETS
    run.decisions["c1"] = True
    run = await agent.resume(run, CTX)
    assert run.status == "succeeded" and len(TICKETS) == 1


async def test_rejection_has_no_side_effect():
    agent = Agent(ScriptedModel(call("create_ticket", title="Trễ"), ModelTurn("Đã hủy")), TOOLS)
    run = await agent.resume(start(), CTX)
    run.decisions["c1"] = False
    run = await agent.resume(run, CTX)
    assert not TICKETS and tool_result(run)["error"]["code"] == "REJECTED"


async def test_crash_after_side_effect_does_not_duplicate():
    agent = Agent(ScriptedModel(ModelTurn("Xong")), TOOLS)
    for _ in range(2):          # lần 2: process chết trước khi lưu, chạy lại cùng call
        run = start()
        run.pending = [ToolCall("c1", "create_ticket", {"title": "Trễ"})]
        run.decisions["c1"] = True
        await agent.resume(run, CTX)
    assert len(TICKETS) == 1


async def test_missing_permission():
    ctx = Context("t1", "u1", frozenset())
    run = await Agent(ScriptedModel(call("create_ticket", title="x"), ModelTurn("x")), TOOLS).resume(start(), ctx)
    assert tool_result(run)["error"]["code"] == "FORBIDDEN"


async def test_infinite_loop_is_stopped():
    run = await Agent(ScriptedModel(call("get_order", order_id="A1")), TOOLS, max_steps=3).resume(start(), CTX)
    assert (run.status, run.error, run.steps) == ("failed", "MAX_STEPS", 3)
```

Đọc code này cần rút ra được:

- **`Run` là dữ liệu thuần**, nên lưu xuống DB và chạy tiếp ở process khác được.
- **`pending` chỉ bị bỏ sau khi có kết quả**, nên crash không làm mất call. Đổi lại call có thể chạy lại, và idempotency key xử lý việc đó.
- **Lỗi tool quay về model** thay vì làm sập run; model có thể sửa tham số hoặc giải thích.
- **Deadline bao trùm** `TimeoutError`: nếu quá hạn giữa một tool ghi, kết quả ở trạng thái *không rõ*. Cần đối soát trước khi chạy lại.

Phần còn thiếu so với production: lưu bền vững, budget theo token và chi phí, chạy song song tool đọc, ràng buộc phê duyệt với đúng tham số (xem [chương 11](11-security.md)).

## 5.5 Điều kiện dừng

Agent cần **nhiều** giới hạn cùng lúc: hoàn thành, số bước, thời gian, token hoặc chi phí, người dùng hủy, và **không có tiến triển** (cùng tool cùng tham số lặp lại). Khi chạm giới hạn, trả về phần đã làm được và lý do, đừng im lặng.

## 5.6 Workflow hay agent?

| | Workflow | Agent |
|---|---|---|
| Ai quyết định bước tiếp | Code | Model |
| Dự đoán, test, audit | Dễ | Khó hơn |
| Chi phí | Ổn định | Dao động |
| Hợp với | Quy trình đã biết: xử lý hóa đơn | Không biết trước số bước: điều tra sự cố |

**Ưu tiên giải pháp đơn giản nhất đạt yêu cầu:** code thường → một lần gọi LLM → workflow có vài bước LLM → một agent → multi-agent.

Các mẫu cần biết:

| Mẫu | Cách làm | Ví dụ |
|---|---|---|
| Prompt chaining | Đầu ra bước này là đầu vào bước sau, có kiểm tra ở giữa | Trích xuất → kiểm tra → viết email |
| Routing | Phân loại rồi chuyển nhánh | Hoàn tiền / kỹ thuật / khác |
| Parallelization | Chia việc độc lập, hoặc chạy nhiều lần rồi bỏ phiếu | Kiểm tra 5 tiêu chí hợp đồng |
| ReAct | Suy luận → hành động → quan sát, lặp lại | Agent loop ở trên |
| Plan-and-execute | Lập kế hoạch trước, thực hiện, lập lại khi lệch | Nghiên cứu nhiều bước |
| Evaluator-optimizer | Một bên tạo, một bên chấm và góp ý | Dịch thuật có tiêu chí rõ |

## 5.7 Human-in-the-loop

Bốn quyết định: **approve**, **reject** (kèm lý do cho model), **edit** (người sửa tham số; phải validate lại), **respond** (người trả lời thay tool).

Màn hình duyệt phải hiển thị **tham số thật sẽ chạy**, không phải lời tóm tắt của model. Phê duyệt cần hết hạn. Đừng bắt duyệt mọi thứ: người ta sẽ bấm "đồng ý" theo phản xạ.

## Tự kiểm tra

<details markdown>
<summary>Ai thực thi tool?</summary>

Runtime, tức là code của bạn (hoặc hạ tầng nhà cung cấp với server-side tool). Model chỉ sinh tên và tham số. Vì thế mọi kiểm tra quyền đặt được và phải đặt ở runtime.

</details>

<details markdown>
<summary>Tool result được gắn với call nào?</summary>

Với call có cùng ID. Mỗi call phải có đúng một result, kể cả khi bị từ chối hoặc lỗi.

</details>

<details markdown>
<summary>Làm sao tránh tạo hai ticket khi retry?</summary>

Dùng idempotency key ổn định (`run_id:call_id`), ràng buộc UNIQUE trong DB, và trả lại kết quả cũ khi trùng. Nếu API bên ngoài không hỗ trợ key: ghi trạng thái "đang thực hiện" trước khi gọi, gắn mã tham chiếu vào ticket, và tra cứu mã đó trước khi thử lại.

Nếu model *tự* sinh một call mới giống hệt thì `call_id` khác, key này không chặn được. Khi đó cần khóa theo nghiệp vụ, ví dụ một ticket mở cho mỗi đơn hàng.

</details>

**Tài liệu:** [Building effective agents](https://www.anthropic.com/research/building-effective-agents) · [Writing tools for agents](https://www.anthropic.com/engineering/writing-tools-for-agents) · [ReAct](https://arxiv.org/abs/2210.03629)
