# 9. Multi-Agent và Agent Harness

> **Tuần 5 · 32 giờ.** Đầu ra: supervisor điều phối hai subagent, so sánh bằng số liệu với single agent; hiểu các bộ phận của một harness.

## 9.1 Khi nào cần nhiều agent

Bắt đầu với **một agent có tool tốt**. Chỉ tách khi có ít nhất một lý do cụ thể:

- **Cách ly context:** việc tìm kiếm sinh nhiều nhiễu, agent chính chỉ cần kết luận.
- **Song song:** các phần thực sự độc lập.
- **Khác quyền:** agent đọc email bên ngoài không nên có tool chuyển tiền.
- **Khác chuyên môn:** bộ tool và chỉ dẫn quá khác nhau, gộp lại làm model chọn nhầm.

**Multi-agent làm hệ thống kém hơn** khi các bước phụ thuộc chặt vào nhau, khi mất thông tin lúc bàn giao, khi hai agent đưa ra quyết định ngầm mâu thuẫn, hoặc khi bài toán vốn chỉ cần một lần gọi. Chi phí token thường tăng nhiều lần, và lỗi khó truy vết hơn.

## 9.2 Các mẫu điều phối

```mermaid
flowchart TD
    subgraph S["Supervisor / subagent-as-tool"]
        A["Supervisor"] -->|"task"| B["Agent CRM"]
        A -->|"task"| C["Agent tài liệu"]
        B -->|"result"| A
        C -->|"result"| A
    end
    subgraph H["Handoff"]
        D["Agent tiếp nhận"] -->|"chuyển quyền điều khiển"| E["Agent hoàn tiền"]
        E --> F["Trả lời người dùng"]
    end
```

| Mẫu | Ai nói chuyện với người dùng | Hợp với |
|---|---|---|
| Subagent-as-tool | Luôn là supervisor | Tra cứu, phân tích, cần tổng hợp |
| Handoff | Agent đang giữ quyền | CSKH nhiều bộ phận |
| Router | Agent được chọn, một lần | Phân loại rõ ràng |
| Parallel specialists | Bộ tổng hợp | Đánh giá nhiều góc độ |

**Subagent trả kết quả thế nào?** Với supervisor, subagent chỉ là một tool: lời gọi có `call_id`, runtime chạy vòng lặp con với context mới, kết quả cuối được đặt vào `tool_result` cùng `call_id`. Supervisor không thấy các bước trung gian.

## 9.3 Hợp đồng task và result

Subagent không thấy hội thoại của bạn. Giao việc mơ hồ thì kết quả mơ hồ.

```python title="delegation.py"
import asyncio
from collections.abc import Awaitable, Callable
from typing import Literal

from pydantic import BaseModel, Field


class Task(BaseModel):
    correlation_id: str                      # nối trace của mọi agent trong một run
    objective: str
    inputs: dict[str, str] = Field(default_factory=dict)
    output_expected: str
    permissions: frozenset[str]
    timeout_s: float = 30


class Result(BaseModel):
    correlation_id: str
    status: Literal["succeeded", "failed", "timeout"]
    summary: str
    evidence_ids: list[str] = Field(default_factory=list)


Worker = Callable[[Task], Awaitable[Result]]


async def delegate(worker: Worker, task: Task, parent: frozenset[str]) -> Result:
    # Quyền con = giao với quyền cha: delegate không bao giờ mở rộng quyền.
    task = task.model_copy(update={"permissions": task.permissions & parent})
    try:
        async with asyncio.timeout(task.timeout_s):
            return await worker(task)
    except TimeoutError:
        status, summary = "timeout", "Subagent quá hạn"
    except Exception as exc:
        status, summary = "failed", type(exc).__name__
    return Result(correlation_id=task.correlation_id, status=status, summary=summary)


async def _demo() -> None:
    async def crm(task: Task) -> Result:
        assert task.permissions == {"crm:read"}      # "crm:write" đã bị loại
        return Result(correlation_id=task.correlation_id, status="succeeded",
                      summary="Khách C-1 có 2 đơn trễ", evidence_ids=["A1", "A2"])

    async def docs(task: Task) -> Result:
        await asyncio.sleep(1)
        raise AssertionError("không tới đây")

    base = {"correlation_id": "run-1", "output_expected": "Tóm tắt 2 câu"}
    parent = frozenset({"crm:read", "docs:read"})
    results = await asyncio.gather(
        delegate(crm, Task(objective="Tìm đơn trễ", permissions={"crm:read", "crm:write"}, **base), parent),
        delegate(docs, Task(objective="Tìm chính sách", permissions={"docs:read"}, timeout_s=0.05, **base), parent),
    )
    assert [r.status for r in results] == ["succeeded", "timeout"]
    print(results[0].summary)


if __name__ == "__main__":
    asyncio.run(_demo())
```

Supervisor phải xử lý được **kết quả một phần**: nói rõ phần nào không lấy được, thay vì coi như không có. Khi run cha bị hủy, mọi run con phải bị hủy theo. Budget của con trừ vào budget của cha, và giới hạn độ sâu ủy quyền.

**Shared state hay message passing:** state chung tiện nhưng dễ xung đột và lộ context. Mặc định nên truyền message có schema; chỉ chia sẻ dữ liệu lớn qua artifact có ID.

## 9.4 A2A

A2A (Agent2Agent) là giao thức để agent của **các tổ chức hoặc nền tảng khác nhau** phối hợp: công bố *Agent Card*, giao task, nhận trạng thái và artifact. MCP nối agent với *tool*; A2A nối agent với *agent*, vốn là hộp đen. Trong một codebase, gọi hàm là đủ.

## 9.5 So sánh công bằng

Chạy cùng bộ eval, cùng model, cùng budget:

| Phương án | Task success | Token/task | p95 | Vi phạm policy |
|---|---|---|---|---|
| Workflow cố định | *đo* | *đo* | *đo* | *đo* |
| Single agent | | | | |
| Supervisor + 2 subagent | | | | |

Nếu multi-agent không thắng rõ, giữ phương án đơn giản.

## 9.6 Agent harness

> **Model** sinh token. **Runtime** chạy vòng lặp và giữ state. **Harness** là toàn bộ phần bọc quanh model để nó làm việc được và an toàn. Ranh giới giữa hai từ sau khác nhau tùy framework.

```mermaid
flowchart TB
    U["Người dùng / Trigger"] --> RT["Runtime: loop, state, checkpoint"]
    RT --> CB["Context builder"]
    CB --> MEM["Memory"]
    CB --> SK["Skills"]
    CB --> MG["Model gateway"]
    MG --> RT
    RT --> PE["Policy engine"]
    PE --> AP["Approval"]
    PE --> TG["Tool gateway"]
    TG --> SB["Sandbox"]
    TG --> EXT["API / MCP"]
    RT --> EV["Event bus: trace, audit, UI, eval"]
```

| Bộ phận | Trách nhiệm | Lỗi khi thiếu |
|---|---|---|
| Context builder | Chọn, xếp, nén | Tràn context, tốn tiền |
| Memory manager | Ghi, đọc, hết hạn, xóa | Nhớ sai, rò rỉ |
| Planning, task tracking | Danh sách việc bền vững | Agent quên mục tiêu |
| Tool gateway | Schema, credential, timeout | Mỗi tool một kiểu |
| Policy engine | allow / ask / deny bằng code | Quyền nằm trong prompt |
| Sandbox | Chạy code không tin cậy | Lộ file, mạng nội bộ |
| Checkpoint, recovery | Chạy tiếp sau crash | Làm lại từ đầu |
| Budget, stop condition | Giới hạn bước, token, tiền | Hóa đơn bất ngờ |
| Event bus | Một nguồn sự kiện cho UI, log, eval | Không debug được |

### Sandbox

Agent chạy code hoặc shell thì phải giới hạn ba thứ:

- **Filesystem:** chỉ một workspace, còn lại read-only; không mount Docker socket hay thư mục home.
- **Network:** mặc định chặn, chỉ mở domain cần.
- **Process:** user không phải root, giới hạn CPU, RAM, số process, thời gian.

Container thường chia sẻ kernel với máy chủ. Với code của người dùng lạ, cân nhắc gVisor hoặc microVM.

### Skills

Skill là gói năng lực gồm chỉ dẫn, script, tài liệu, chỉ nạp khi cần (*progressive disclosure*): context ban đầu chỉ có tên và mô tả, nội dung đầy đủ được đọc khi liên quan. Skill phải có version, owner và test, vì nó thay đổi hành vi agent như code.

### Tự viết hay dùng sẵn

Đọc một harness có sẵn (ví dụ Deep Agents của LangChain) và trả lời: nó nén context khi nào? subagent nhận gì? file lớn đi đâu? quyền kiểm tra ở lớp nào? Sau đó chỉ tự viết phần đặc thù của sản phẩm bạn: tenant, policy, approval, audit.

## Thực hành

1. MCP gateway nối CRM giả lập ([chương 8](08-mcp.md)), supervisor gọi hai subagent, policy chặn tool ghi.
2. Làm subagent tài liệu timeout; xác nhận câu trả lời nói rõ phần thiếu.
3. Điền bảng so sánh ở 9.5 với ít nhất 20 ca.

## Tự kiểm tra

<details markdown>
<summary>Vì sao quyền của subagent phải là phần giao?</summary>

Nếu không, agent ít quyền có thể nhờ agent nhiều quyền làm hộ, tức leo thang đặc quyền. Kiểm tra cuối cùng vẫn phải dựa trên quyền của người dùng khởi tạo run.

</details>

**Tài liệu:** [Deep Agents](https://docs.langchain.com/oss/python/deepagents/overview) · [OpenAI Agents SDK](https://openai.github.io/openai-agents-python/) · [A2A](https://a2a-protocol.org/) · [Multi-agent research system](https://www.anthropic.com/engineering/multi-agent-research-system)
