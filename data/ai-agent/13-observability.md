# 13. Observability và Reliability

> **Tuần 7 · 16 giờ.** Đầu ra: từ một phản hồi xấu, tìm được đúng bước gây lỗi trong vài phút; hệ thống chịu được khi provider hỏng.

## 13.1 Ba loại tín hiệu

| | Trả lời | Ví dụ |
|---|---|---|
| Trace | Request này đi qua đâu, chậm ở đâu? | Cây span của một run |
| Metric | Hệ thống nói chung có ổn không? | Tỷ lệ lỗi, p95, queue depth |
| Log | Chi tiết sự kiện? | "tool create_ticket trả 409" |

```text
run (trace_id=abc)                                 8.2s
├── retrieve                                       0.3s   hits=6
├── model.call  model=... prompt_version=12        2.1s   in=3200 out=80
├── tool.get_order                                 0.2s   ok
├── model.call                                     1.9s   in=3400 out=60
├── approval.wait                                  ...    nên là span/trace riêng nếu kéo dài
└── tool.create_ticket                             0.4s   idempotency_key=...
```

**Correlation ID** phải đi xuyên HTTP, queue, worker và MCP. OpenTelemetry dùng header `traceparent`; với queue, đặt nó vào metadata của job.

```python
from opentelemetry import trace

tracer = trace.get_tracer("agent.runtime")


async def traced_model_call(gateway, request, budget, run_id: str):
    with tracer.start_as_current_span("model.call") as span:
        span.set_attribute("app.run_id", run_id)
        response = await gateway.generate(request, budget)     # exception tự ghi vào span
        span.set_attribute("gen_ai.usage.input_tokens", response.input_tokens)
        span.set_attribute("gen_ai.usage.output_tokens", response.output_tokens)
        return response
```

OpenTelemetry có quy ước tên thuộc tính `gen_ai.*`; kiểm tra trạng thái ổn định trước khi phụ thuộc. **Langfuse** (mã nguồn mở, tự host được) và **LangSmith** thêm giao diện chuyên cho LLM: xem prompt, chấm điểm, dataset.

**Không ghi vào trace:** secret, token, dữ liệu cá nhân chưa che. Prompt đầy đủ rất hữu ích để debug nhưng là dữ liệu nhạy cảm: cấu hình theo môi trường, giới hạn người xem, đặt thời hạn.

**Cardinality:** không đặt `run_id` hay `user_id` làm label của metric, vì mỗi giá trị tạo một chuỗi dữ liệu mới. Chúng thuộc về trace và log.

## 13.2 Dashboard và cảnh báo

| Nhóm | Metric |
|---|---|
| Người dùng | Tỷ lệ run thành công, TTFT, p50/p95 |
| Model | Token, chi phí theo tenant và agent, 429, tỷ lệ bị cắt |
| Tool | Tỷ lệ lỗi và độ trễ từng tool |
| Hàng đợi | Độ sâu, **tuổi job cũ nhất** |
| Chất lượng | Điểm eval online, phản hồi xấu, tỷ lệ chuyển cho người |

**SLI** là số đo, **SLO** là mục tiêu, **error budget** là phần được phép hỏng. SLO 99,5% trong 30 ngày cho phép khoảng 3,6 giờ hỏng. Cảnh báo theo tốc độ tiêu error budget và triệu chứng người dùng thấy, không phải CPU 80%. Mỗi cảnh báo phải có hành động đi kèm.

## 13.3 Các mẫu chịu lỗi

| Mẫu | Ngăn |
|---|---|
| Timeout | Treo vô hạn. Đặt ở mọi lời gọi mạng |
| Deadline lan truyền | Làm việc cho request đã bị bỏ |
| Backoff + jitter | Retry đồng loạt |
| Circuit breaker | Dồn thêm tải vào dịch vụ đang hỏng |
| Bulkhead / concurrency limit | Một tool chậm chiếm hết tài nguyên |
| Backpressure | Hàng đợi dài vô hạn; từ chối sớm bằng 429/503 |
| Giảm cấp (degradation) | Hỏng toàn bộ vì một phần phụ |

```mermaid
stateDiagram-v2
    [*] --> Closed
    Closed --> Open: lỗi liên tiếp đạt ngưỡng
    Open --> HalfOpen: hết thời gian nghỉ
    HalfOpen --> Closed: request thử thành công
    HalfOpen --> Open: request thử lỗi
```

```python title="breaker.py"
import asyncio
import time
from collections.abc import Awaitable, Callable


class CircuitOpen(Exception):
    pass


class CircuitBreaker:
    def __init__(self, threshold: int = 5, cooldown_s: float = 30,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self.threshold, self.cooldown_s, self.clock = threshold, cooldown_s, clock
        self.failures = 0
        self.opened_at: float | None = None
        self.probing = False

    async def call[T](self, func: Callable[[], Awaitable[T]],
                      counts: Callable[[Exception], bool] = lambda _: True) -> T:
        """`counts` cho biết lỗi nào tính vào ngưỡng; lỗi 400 không nên tính."""
        if self.opened_at is not None:
            if self.probing or self.clock() - self.opened_at < self.cooldown_s:
                raise CircuitOpen
            self.probing = True                    # half-open: chỉ một request thử
        try:
            result = await func()
        except Exception as exc:
            if counts(exc):
                self.failures += 1
                if self.opened_at is not None or self.failures >= self.threshold:
                    self.opened_at = self.clock()
            raise
        else:
            self.failures, self.opened_at = 0, None
            return result
        finally:
            self.probing = False


async def _demo() -> None:
    now = [0.0]
    breaker = CircuitBreaker(threshold=2, cooldown_s=10, clock=lambda: now[0])

    async def bad() -> None:
        raise ConnectionError

    async def good() -> str:
        return "ok"

    for expected in (ConnectionError, ConnectionError, CircuitOpen):
        try:
            await breaker.call(bad)
        except Exception as exc:
            assert type(exc) is expected
    now[0] = 11
    assert await breaker.call(good) == "ok"
    assert breaker.opened_at is None


if __name__ == "__main__":
    asyncio.run(_demo())
```

Breaker này ở trong bộ nhớ, mỗi process một trạng thái, thường là đủ.

**Little's Law:** `số request đồng thời = tốc độ đến × thời gian xử lý`. 5 request/giây × 8 giây = 40 request cùng lúc. Dùng để định concurrency và connection pool. Đừng giữ kết nối DB trong lúc chờ model.

## 13.4 Graceful shutdown

Nhận `SIGTERM` → readiness trả lỗi để ngừng nhận việc mới → chờ việc đang chạy trong hạn → việc chưa xong thì lưu checkpoint, trả job về queue → đóng kết nối → thoát. Thời gian chờ của orchestrator phải dài hơn thời gian này.

## 13.5 Runbook

```text
# Runbook: Model provider lỗi hoặc chậm
Triệu chứng : cảnh báo model_error_rate > 10% trong 5 phút
Ảnh hưởng   : run mới lỗi; run chờ duyệt không ảnh hưởng
Kiểm tra    : 1) trang trạng thái provider  2) mã lỗi: 429 hay 5xx  3) vừa deploy gì không
Giảm thiểu  : 429 → giảm concurrency; 5xx → bật fallback; vừa deploy → rollback
Xác nhận    : tỷ lệ lỗi < 1% trong 10 phút, queue giảm dần
Sau sự cố   : chạy lại job trong DLQ, viết postmortem không đổ lỗi
```

**Rollback** của hệ thống AI gồm cả code, prompt, model, index và cấu hình tool. Phải quay lại được từng thứ. Migration DB làm theo *expand → migrate → contract* để phiên bản cũ vẫn chạy.

## Thực hành

1. Gắn trace cho agent, tìm nguyên nhân của 5 ca eval hỏng **chỉ bằng trace**.
2. Giả lập provider trả 503 trong 2 phút. Quan sát breaker, queue, thời gian hồi phục.
3. Kill worker giữa run; xác nhận run tiếp tục, không có side effect trùng.

## Tự kiểm tra

<details markdown>
<summary>Vì sao cảnh báo theo "tuổi job cũ nhất" tốt hơn độ sâu hàng đợi?</summary>

Độ sâu 1.000 có thể bình thường nếu xử lý nhanh. Tuổi job nói thẳng người dùng đang chờ bao lâu, và phát hiện được cả trường hợp worker chết khi hàng đợi còn ngắn.

</details>

**Tài liệu:** [OpenTelemetry](https://opentelemetry.io/docs/) · [Langfuse](https://langfuse.com/docs) · [Google SRE Book](https://sre.google/sre-book/table-of-contents/)
