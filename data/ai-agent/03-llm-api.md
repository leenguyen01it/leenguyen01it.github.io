# 3. LLM API và Model Gateway

> **Tuần 1 · 16 giờ.** Đầu ra: `ModelGateway` có adapter, timeout, retry, fallback, budget và test không cần API key.

## 3.1 Message và instruction hierarchy

| Vai trò | Ai viết | Dùng cho |
|---|---|---|
| system / developer | Bạn | Vai trò, quy tắc, định dạng |
| user | Người dùng | Yêu cầu |
| assistant | Model | Câu trả lời, yêu cầu gọi tool |
| tool result | Code của bạn | Kết quả thực thi |

Model được huấn luyện để ưu tiên system hơn user, và user hơn nội dung trong tool result. Đó là **xu hướng, không phải bảo đảm**. Quyền truy cập phải do code kiểm soát.

API thường không giữ trạng thái: mỗi lần gọi gửi lại cả lịch sử. Hội thoại càng dài, mỗi lượt càng đắt. Một số API cho lưu hội thoại phía server, nhưng token vẫn được tính.

## 3.2 Vòng đời một response

```mermaid
stateDiagram-v2
    [*] --> Sending
    Sending --> Streaming: nhận token đầu
    Sending --> Failed: 4xx, 5xx, timeout
    Streaming --> Completed: kết thúc tự nhiên
    Streaming --> Truncated: chạm max tokens
    Streaming --> ToolRequested: model muốn gọi tool
    Streaming --> Refused: từ chối
    Streaming --> Failed: đứt kết nối
    Completed --> [*]
```

**Luôn kiểm tra lý do dừng trước khi dùng nội dung.** HTTP 200 không có nghĩa là câu trả lời đầy đủ. JSON bị cắt vì hết token là lỗi rất hay gặp.

## 3.3 Phân loại lỗi

| Loại | Ví dụ | Retry? | Hành động |
|---|---|---|---|
| Mạng | Timeout, reset | Có, nếu còn deadline | Backoff |
| Provider tạm thời | 429, 500, 503, 529 | Có | Tôn trọng `Retry-After` |
| Request sai | 400, 422 | **Không** | Sửa code |
| Xác thực | 401, 403 | **Không** | Báo động cấu hình |
| Hết quota thanh toán | Đôi khi cũng là 429 | **Không** | Đọc mã lỗi cụ thể |
| Validation đầu ra | Sai schema hoặc nghiệp vụ | Tối đa 1-2 lần, kèm mô tả lỗi | Rồi chuyển người xử lý |
| Refusal | Model từ chối | **Không** lặp y nguyên | Hiển thị phù hợp |

## 3.4 Retry đúng cách

Exponential backoff với *full jitter*:

```text
delay = random(0, min(cap, base × 2^attempt))
```

Jitter quan trọng vì nếu 1.000 client cùng chờ đúng 2 giây, chúng sẽ cùng đánh sập server lần nữa.

- **Retry chồng retry:** SDK chính thức thường tự retry. Nếu gateway retry 3 lần, SDK 3 lần, job queue 3 lần thì thành 27 lần gọi. Chọn **một** tầng, tắt các tầng khác (`max_retries=0`).
- **Deadline tổng:** retry phải nằm trong một deadline chung.
- **Chi phí:** request timeout phía client có thể vẫn được xử lý và tính tiền.
- **Stream:** khi đã gửi token cho người dùng thì không retry âm thầm được, vì sẽ lặp chữ.

## 3.5 Structured output

Structured output buộc đầu ra theo JSON Schema bằng cách giới hạn token hợp lệ lúc sinh. Tốt hơn nhiều so với "hãy trả về JSON" trong prompt.

```python
# Ví dụ với Anthropic SDK (cần ANTHROPIC_API_KEY)
from anthropic import Anthropic
from pydantic import BaseModel


class Ticket(BaseModel):
    category: str
    priority: str
    summary: str


def classify(text: str) -> Ticket:
    response = Anthropic().messages.parse(
        model="claude-opus-5-6",
        max_tokens=1024,
        messages=[{"role": "user", "content": f"Phân loại yêu cầu sau:\n{text}"}],
        output_format=Ticket,
    )
    if response.parsed_output is None:
        raise RuntimeError(f"Không có kết quả: {response.stop_reason}")
    return response.parsed_output
```

Mẹo thiết kế schema:

- Dùng `enum` hoặc `Literal` thay cho chuỗi tự do.
- Cho phép `null` khi tài liệu có thể thiếu thông tin. Field bắt buộc mà không có dữ liệu thì model sẽ **bịa**.
- Thêm trường bằng chứng (trích nguyên văn) để kiểm tra được.
- Không phải từ khóa JSON Schema nào cũng được hỗ trợ (độ dài chuỗi, chẳng hạn). Validate lại bằng Pydantic.

| | Structured output | Tool calling |
|---|---|---|
| Mục đích | Định dạng **câu trả lời** | Yêu cầu **hành động hoặc dữ liệu** |
| Sau đó | Code đọc kết quả, xong | Code thực thi rồi gửi kết quả lại model |
| Ví dụ | Trích hóa đơn | Tra cứu đơn hàng |

## 3.6 Model Gateway

Gateway là một cửa duy nhất cho mọi lời gọi model. Nhờ đó timeout, retry, budget, usage và log nằm ở một chỗ.

```mermaid
flowchart LR
    App["Agent / Service"] --> GW["ModelGateway"]
    GW --> R["Routing và budget"]
    R --> T["Timeout và retry"]
    T --> A1["Adapter A"]
    T --> A2["Adapter B"]
    T --> M["Mock"]
    GW --> U["Usage, cost, trace"]
```

```python title="gateway.py"
"""Model gateway tối giản: adapter, retry, fallback, budget. Không cần API key để test."""
import asyncio
import random
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field
from typing import Literal, Protocol

FinishReason = Literal["stop", "length", "tool", "refusal"]


@dataclass(frozen=True)
class ModelRequest:
    system: str
    user: str
    max_output_tokens: int = 1024


@dataclass(frozen=True)
class ModelResponse:
    text: str
    finish_reason: FinishReason
    input_tokens: int
    output_tokens: int
    provider: str


class ModelError(Exception):
    """Lỗi không nên retry: request sai, xác thực."""


class TransientError(ModelError):
    """Lỗi tạm thời: mạng, 429, 5xx."""

    def __init__(self, message: str, retry_after: float | None = None) -> None:
        super().__init__(message)
        self.retry_after = retry_after


class BudgetExceeded(ModelError):
    pass


class Provider(Protocol):
    name: str

    async def generate(self, request: ModelRequest) -> ModelResponse: ...


@dataclass
class Budget:
    max_tokens: int
    used: int = 0

    def check(self, request: ModelRequest) -> None:
        # Chặn trước theo output tối đa; input chính xác chỉ biết sau khi gọi.
        if self.used + request.max_output_tokens > self.max_tokens:
            raise BudgetExceeded(f"đã dùng {self.used}/{self.max_tokens} token")

    def record(self, response: ModelResponse) -> None:
        self.used += response.input_tokens + response.output_tokens


@dataclass
class ModelGateway:
    providers: Sequence[Provider]           # theo thứ tự ưu tiên
    attempts: int = 3
    deadline_s: float = 60
    base_delay_s: float = 0.5
    max_delay_s: float = 8
    sleep: Callable[[float], Awaitable[None]] = field(default=asyncio.sleep)

    async def generate(self, request: ModelRequest, budget: Budget) -> ModelResponse:
        budget.check(request)
        last: TransientError | None = None
        try:
            async with asyncio.timeout(self.deadline_s):
                for provider in self.providers:
                    for attempt in range(self.attempts):
                        try:
                            response = await provider.generate(request)
                        except TransientError as exc:
                            last = exc
                            if attempt + 1 < self.attempts:
                                await self.sleep(self._delay(attempt, exc.retry_after))
                        else:
                            budget.record(response)
                            return response
                    # Chỉ fallback khi lỗi TẠM THỜI. ModelError bay thẳng ra ngoài.
        except TimeoutError as exc:
            raise TransientError("hết deadline tổng") from exc
        raise last or ModelError("chưa cấu hình provider")

    def _delay(self, attempt: int, retry_after: float | None) -> float:
        if retry_after is not None:
            return retry_after
        return random.uniform(0, min(self.max_delay_s, self.base_delay_s * 2**attempt))


@dataclass
class MockProvider:
    """Trả lần lượt các kết quả đã định sẵn; phần tử là Exception thì ném ra."""

    script: list[ModelResponse | Exception]
    name: str = "mock"
    calls: int = 0

    async def generate(self, request: ModelRequest) -> ModelResponse:
        self.calls += 1
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return item
```

```python title="test_gateway.py"
import pytest
from gateway import (
    Budget, BudgetExceeded, MockProvider, ModelError, ModelGateway,
    ModelRequest, ModelResponse, TransientError,
)

OK = ModelResponse("xin chào", "stop", 10, 5, "mock")
REQ = ModelRequest(system="", user="hi", max_output_tokens=100)


async def no_sleep(_: float) -> None:
    pass


async def test_retry_then_success():
    provider = MockProvider([TransientError("429"), OK])
    budget = Budget(1000)
    result = await ModelGateway([provider], sleep=no_sleep).generate(REQ, budget)
    assert result.text == "xin chào"
    assert (provider.calls, budget.used) == (2, 15)


async def test_bad_request_is_not_retried_or_failed_over():
    first, second = MockProvider([ModelError("400")]), MockProvider([OK])
    with pytest.raises(ModelError, match="400"):
        await ModelGateway([first, second], sleep=no_sleep).generate(REQ, Budget(1000))
    assert (first.calls, second.calls) == (1, 0)


async def test_fallback_after_transient_errors():
    first, second = MockProvider([TransientError("503")] * 3), MockProvider([OK])
    await ModelGateway([first, second], sleep=no_sleep).generate(REQ, Budget(1000))
    assert (first.calls, second.calls) == (3, 1)


async def test_budget_blocks_before_calling():
    provider = MockProvider([OK])
    with pytest.raises(BudgetExceeded):
        await ModelGateway([provider]).generate(REQ, Budget(50))
    assert provider.calls == 0
```

### Hai adapter thật

```python title="adapters.py"
import anthropic
import openai
from gateway import ModelError, ModelRequest, ModelResponse, TransientError

RETRYABLE = {408, 409, 429, 500, 502, 503, 504, 529}


def translate(exc: Exception) -> ModelError:
    """Đổi lỗi của SDK thành lỗi của mình, để phần còn lại không phụ thuộc SDK."""
    if isinstance(exc, (anthropic.APIConnectionError, openai.APIConnectionError)):
        return TransientError("lỗi mạng hoặc timeout")      # APITimeoutError là lớp con
    if isinstance(exc, (anthropic.APIStatusError, openai.APIStatusError)):
        if exc.status_code in RETRYABLE:
            header = exc.response.headers.get("retry-after", "")
            return TransientError(
                f"HTTP {exc.status_code}", float(header) if header.isdigit() else None
            )
        return ModelError(f"HTTP {exc.status_code}")
    return ModelError(type(exc).__name__)


class AnthropicProvider:
    name = "anthropic"

    def __init__(self, model: str, **client_options) -> None:
        self.model = model
        # Tắt retry của SDK vì gateway đã retry.
        self.client = anthropic.AsyncAnthropic(max_retries=0, **client_options)

    async def generate(self, request: ModelRequest) -> ModelResponse:
        try:
            r = await self.client.messages.create(
                model=self.model,
                max_tokens=request.max_output_tokens,
                system=request.system,
                messages=[{"role": "user", "content": request.user}],
            )
        except anthropic.APIError as exc:
            raise translate(exc) from exc
        reasons = {"max_tokens": "length", "tool_use": "tool", "refusal": "refusal"}
        return ModelResponse(
            text="".join(b.text for b in r.content if b.type == "text"),
            finish_reason=reasons.get(r.stop_reason or "", "stop"),
            input_tokens=r.usage.input_tokens,
            output_tokens=r.usage.output_tokens,
            provider=self.name,
        )


class OpenAIProvider:
    name = "openai"

    def __init__(self, model: str, **client_options) -> None:
        self.model = model
        self.client = openai.AsyncOpenAI(max_retries=0, **client_options)

    async def generate(self, request: ModelRequest) -> ModelResponse:
        try:
            r = await self.client.responses.create(
                model=self.model,
                instructions=request.system,
                input=request.user,
                max_output_tokens=request.max_output_tokens,
            )
        except openai.APIError as exc:
            raise translate(exc) from exc
        return ModelResponse(
            text=r.output_text,
            finish_reason="length" if r.status == "incomplete" else "stop",
            input_tokens=r.usage.input_tokens if r.usage else 0,
            output_tokens=r.usage.output_tokens if r.usage else 0,
            provider=self.name,
        )
```

Bản tối giản này còn thiếu những thứ production cần: streaming, tool calling, tách riêng token cache trong usage, giữ chỗ budget khi nhiều request chạy đồng thời.

## 3.7 Routing, fallback, caching

**Routing:** việc dễ (phân loại, trích xuất) dùng model nhỏ, việc khó dùng model mạnh. Bắt đầu bằng luật cố định theo loại tác vụ; chỉ dùng router bằng LLM khi có số liệu.

**Fallback có điều kiện:** model dự phòng phải qua cùng bộ eval, hỗ trợ cùng tính năng (tool, schema), và được phép xử lý dữ liệu đó. Đừng fallback khi lỗi 400: lỗi sẽ lặp lại và che mất bug.

**Ba loại cache khác nhau:**

| Loại | Cách hoạt động | Rủi ro |
|---|---|---|
| Prompt cache (provider) | Tái dùng prefill của phần đầu giống nhau | Thấp |
| Exact cache | Cùng request, trả kết quả cũ | Dữ liệu cũ; key phải gồm tenant, model, phiên bản prompt |
| Semantic cache | Câu hỏi *gần giống*, trả kết quả cũ | Cao: "đơn A1" và "đơn A2" rất gần nhau |

## Thực hành

1. Chạy các test trên bằng `pytest` (đặt `asyncio_mode = "auto"`).
2. Thêm `stream()` trả async iterator; test việc hủy giữa chừng.
3. Ghi usage vào log JSON kèm `run_id`; tính chi phí từ bảng giá để trong cấu hình.
4. Gọi thật hai provider với cùng 10 câu, so sánh độ trễ và token.

**API key** để trong biến môi trường hoặc secrets manager. `.env` phải nằm trong `.gitignore`. Key đã lỡ commit thì phải **thu hồi**, xóa commit là không đủ.

## Tự kiểm tra

<details markdown>
<summary>Khi nào retry làm tăng chi phí?</summary>

Khi request đầu thực ra đã được xử lý (timeout phía client), khi nhiều tầng cùng retry, khi retry lỗi không thể tự khỏi (400, sai schema do prompt), và khi mỗi lần retry gửi lại toàn bộ context dài.

</details>

<details markdown>
<summary>Phân biệt refusal với lỗi validation?</summary>

Refusal là model chủ động từ chối, có tín hiệu riêng trong lý do dừng hoặc nội dung. Lỗi validation là model đã trả lời nhưng sai định dạng hoặc nghiệp vụ. Loại thứ hai có thể thử lại kèm mô tả lỗi; loại đầu thì không nên lặp nguyên văn.

</details>

**Tài liệu:** [OpenAI API](https://platform.openai.com/docs/) · [Claude API](https://platform.claude.com/docs/) · [Structured outputs của Claude](https://platform.claude.com/docs/en/build-with-claude/structured-outputs)
