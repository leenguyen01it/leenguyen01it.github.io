# 1. Python cho AI Engineering

> **Tuần 1 · 16 giờ.** Sau chương này bạn viết được service Python có kiểu rõ ràng, gọi nhiều API đồng thời mà không vỡ, và stream kết quả ra client.

Ứng dụng AI phần lớn là **chờ I/O**: chờ model, chờ database, chờ tool. Phần còn lại là **kiểm tra dữ liệu không đáng tin**, vì đầu ra của LLM là dữ liệu bên ngoài. Vì vậy hai kỹ năng Python quan trọng nhất ở đây là `asyncio` và Pydantic.

## 1.1 Type hints

Python không kiểm tra kiểu lúc chạy. Type hint phục vụ IDE, type checker (mypy, pyright) và các thư viện đọc annotation như Pydantic, FastAPI, LangGraph.

| Công cụ | Dùng khi | Ghi nhớ |
|---|---|---|
| `Protocol` | Định nghĩa "có các method này là được", không cần kế thừa | Giống interface của TypeScript (structural typing) |
| `TypedDict` | Mô tả dict có key cố định | Không validate lúc chạy; LangGraph hay dùng cho state |
| Generic `[T]` | Container hoặc hàm giữ nguyên kiểu | Python 3.12+: `class Repo[T]:` |
| `X \| Y` | Một trong nhiều kiểu | Thay cho `Union[X, Y]` |
| `Literal` | Tập giá trị cố định | Dùng làm *discriminator* cho union |

```python
from dataclasses import dataclass
from typing import Literal, Protocol, assert_never


class ChatModel(Protocol):
    async def generate(self, prompt: str) -> str: ...


class FakeModel:                      # không cần kế thừa ChatModel
    async def generate(self, prompt: str) -> str:
        return "ok"


model: ChatModel = FakeModel()        # type checker chấp nhận


@dataclass
class TextBlock:
    text: str
    type: Literal["text"] = "text"


@dataclass
class ToolBlock:
    name: str
    type: Literal["tool"] = "tool"


def render(block: TextBlock | ToolBlock) -> str:
    match block:
        case TextBlock(text=text):     # type narrowing: ở đây chắc chắn là TextBlock
            return text
        case ToolBlock(name=name):
            return f"[gọi {name}]"
        case _:
            assert_never(block)        # thêm loại block mới mà quên xử lý → type checker báo lỗi
```

**Vì sao quan trọng với AI:** `Protocol` là cách tách code nghiệp vụ khỏi nhà cung cấp model. Test dùng `FakeModel`, production dùng adapter thật, phần còn lại không đổi.

## 1.2 Pydantic

Pydantic biến type hint thành **kiểm tra lúc chạy**. Đây là hàng rào giữa dữ liệu ngoài (LLM, HTTP, file) và code của bạn.

```python
from datetime import date
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator


class Line(BaseModel):
    description: str
    quantity: Decimal = Field(gt=0)
    unit_price: Decimal = Field(ge=0)


class Invoice(BaseModel):
    model_config = ConfigDict(extra="forbid")   # từ chối field lạ

    number: str = Field(min_length=1)
    issued_on: date
    lines: list[Line] = Field(min_length=1)
    total: Decimal

    @model_validator(mode="after")
    def total_matches(self) -> "Invoice":
        expected = sum(line.quantity * line.unit_price for line in self.lines)
        if expected != self.total:
            raise ValueError(f"total={self.total} nhưng tổng các dòng là {expected}")
        return self


raw = """{"number": "INV-1", "issued_on": "2026-01-15",
          "lines": [{"description": "Giấy A4", "quantity": 10, "unit_price": 65000}],
          "total": 600000}"""
try:
    Invoice.model_validate_json(raw)
except ValidationError as exc:
    print(exc.errors()[0]["msg"])   # JSON hợp lệ, schema đúng, nhưng SAI NGHIỆP VỤ
```

Các thao tác cần thuộc:

- `model_validate(obj)` / `model_validate_json(text)`: dữ liệu ngoài → object.
- `model_dump(mode="json")` / `model_dump_json()`: object → JSON.
- `model_json_schema()`: sinh JSON Schema cho structured output và tool schema.
- Luôn dùng `Decimal` cho tiền, không dùng `float` (`0.1 + 0.2 != 0.3`).

**Cấu hình** nên đi qua `pydantic-settings`, để thiếu biến môi trường thì hỏng ngay lúc khởi động chứ không phải giữa request:

```python
from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="APP_", env_file=".env")

    model_name: str = "mock"
    request_timeout_s: float = 30
    api_key: SecretStr | None = None   # in ra log sẽ hiện '**********'
```

## 1.3 Asyncio

### Mô hình tư duy

Event loop là **một thread** chạy luân phiên nhiều coroutine. Coroutine chỉ nhường chỗ tại `await`. Vậy:

- Nhiều tác vụ chờ I/O xen kẽ nhau rất hiệu quả.
- Một đoạn code nặng CPU hoặc `time.sleep()` không có `await` sẽ **đứng toàn bộ server**.

```mermaid
sequenceDiagram
    participant L as Event loop (1 thread)
    participant A as Task A
    participant B as Task B
    L->>A: chạy
    A-->>L: await gọi model
    L->>B: chạy
    B-->>L: await query DB
    Note over L: cả hai đang chờ, loop rảnh
    L->>A: model trả về, chạy tiếp
    L->>B: DB trả về, chạy tiếp
```

| Khái niệm | Ý nghĩa |
|---|---|
| Coroutine | Kết quả của việc gọi hàm `async def`; chưa chạy cho tới khi được `await` hoặc bọc thành task |
| Task | Coroutine đã được lên lịch, chạy đồng thời với các task khác |
| `gather` | Chạy nhiều awaitable, trả kết quả đúng thứ tự. Mặc định: một cái lỗi thì ném lỗi ra, **các cái còn lại vẫn chạy tiếp** |
| `TaskGroup` | Structured concurrency: một task lỗi thì hủy các task còn lại, chờ tất cả dọn dẹp xong rồi ném `ExceptionGroup` |
| `Semaphore` | Giới hạn số việc chạy cùng lúc |
| `asyncio.timeout` | Hủy khối code khi quá hạn, ném `TimeoutError` |

### Mẫu dùng nhiều nhất: gọi song song có giới hạn

```python title="bounded.py"
import asyncio
from collections.abc import Awaitable, Callable, Iterable


async def bounded_map[T, R](
    func: Callable[[T], Awaitable[R]],
    items: Iterable[T],
    *,
    limit: int,
    timeout_s: float,
) -> list[R]:
    """Chạy func cho từng item, tối đa `limit` cái cùng lúc, giữ đúng thứ tự."""
    gate = asyncio.Semaphore(limit)

    async def run(item: T) -> R:
        async with gate:
            async with asyncio.timeout(timeout_s):   # tính giờ SAU khi vào được cổng
                return await func(item)

    async with asyncio.TaskGroup() as group:
        tasks = [group.create_task(run(item)) for item in items]
    return [task.result() for task in tasks]


async def _demo() -> None:
    async def embed(text: str) -> int:
        await asyncio.sleep(0.01)
        return len(text)

    print(await bounded_map(embed, ["a", "bb", "ccc"], limit=2, timeout_s=1))


if __name__ == "__main__":
    asyncio.run(_demo())
```

### Cancellation

Khi bị hủy, coroutine nhận `CancelledError` tại điểm `await` kế tiếp. Quy tắc:

1. Dọn tài nguyên bằng `try/finally` hoặc `async with`.
2. Nếu bắt `CancelledError`, phải `raise` lại. Nuốt nó làm hỏng timeout và shutdown.
3. `except Exception` không bắt `CancelledError` (nó kế thừa `BaseException`), nên vẫn an toàn. `except:` trống thì không.
4. Giữ tham chiếu tới task tạo bằng `create_task`; nếu không, task có thể bị garbage collect giữa chừng.
5. Hủy ở phía client **không** đảm bảo server bên kia dừng. Một request tạo đơn đã gửi đi có thể vẫn thành công.

### I/O-bound và CPU-bound

| Loại việc | Ví dụ | Dùng |
|---|---|---|
| I/O có thư viện async | HTTP, DB async | `await` trực tiếp |
| I/O chỉ có thư viện sync | SDK cũ, đọc file | `await asyncio.to_thread(fn, ...)` |
| CPU thuần Python | Parse PDF lớn, tính toán | `ProcessPoolExecutor` hoặc worker riêng |

GIL khiến các thread không chạy bytecode Python song song trong bản CPython thông thường. Thư viện C như NumPy có thể nhả GIL khi tính. Bản *free-threaded* bỏ GIL nhưng là bản build riêng, cần kiểm tra thư viện có hỗ trợ không.

## 1.4 Các cấu trúc ngôn ngữ hay gặp

```python title="constructs.py"
import asyncio
import functools
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager


@asynccontextmanager                      # context manager: đảm bảo dọn dẹp
async def span(name: str) -> AsyncIterator[None]:
    start = time.perf_counter()
    try:
        yield
    finally:                              # chạy cả khi lỗi hoặc bị hủy
        print(f"{name}: {time.perf_counter() - start:.3f}s")


def traced(func):                         # decorator: bọc thêm hành vi
    @functools.wraps(func)                # giữ __name__, docstring, chữ ký
    async def wrapper(*args, **kwargs):
        async with span(func.__name__):
            return await func(*args, **kwargs)
    return wrapper


async def tokens() -> AsyncIterator[str]: # async generator: nền tảng của streaming
    for token in ["Xin", " chào"]:
        await asyncio.sleep(0)
        yield token


@traced
async def main() -> None:
    async for token in tokens():
        print(token, end="", flush=True)
    print()


if __name__ == "__main__":
    asyncio.run(main())
```

**Dependency injection** trong Python thường chỉ là truyền dependency qua constructor (`Service(model, repo, clock)`). Không cần framework. Lợi ích là test thay được model giả và đồng hồ giả.

## 1.5 Công cụ dự án

```bash
uv init knowledge-service && cd knowledge-service
uv add fastapi pydantic-settings httpx
uv add --dev pytest pytest-asyncio ruff mypy
uv run pytest
uv run ruff check . && uv run ruff format .
```

- `pyproject.toml` khai báo dependency *mong muốn*; `uv.lock` ghi phiên bản *chính xác*. Commit cả hai.
- CI dùng `uv sync --locked` để thất bại nếu lockfile lệch.
- Logging: dùng module `logging`, log dạng JSON có `run_id`, `tenant_id`. Không `print`, không log API key hoặc toàn bộ prompt có dữ liệu khách hàng.

Test hàm async:

```python
import pytest


@pytest.mark.asyncio
async def test_fake_model() -> None:
    assert await FakeModel().generate("hi") == "ok"
```

## 1.6 FastAPI

```python title="api_sse.py"
import asyncio
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

import httpx
from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # Tạo MỘT client dùng chung để tái sử dụng kết nối, đóng khi tắt app.
    async with httpx.AsyncClient(timeout=httpx.Timeout(30, connect=5)) as client:
        app.state.http = client
        yield


app = FastAPI(lifespan=lifespan)


class RunNotFound(Exception):
    pass


@app.exception_handler(RunNotFound)
async def handle_not_found(_: Request, __: RunNotFound) -> JSONResponse:
    return JSONResponse({"code": "RUN_NOT_FOUND"}, status_code=404)


def get_http(request: Request) -> httpx.AsyncClient:
    return request.app.state.http


Http = Annotated[httpx.AsyncClient, Depends(get_http)]


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)


def sse(event: str, data: dict) -> str:
    # Mỗi event kết thúc bằng MỘT DÒNG TRỐNG.
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@app.post("/chat")
async def chat(body: ChatRequest, http: Http) -> StreamingResponse:
    async def events() -> AsyncIterator[str]:
        for word in f"Bạn nói: {body.message}".split():
            yield sse("token", {"text": word + " "})
            await asyncio.sleep(0)
        yield sse("done", {"finish_reason": "stop"})

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
```

Điểm hay sai:

- Gọi thư viện **sync** bên trong `async def` làm đứng server. Khai báo endpoint bằng `def` thường thì FastAPI tự đưa vào thread pool.
- Khi stream đã gửi header 200, không đổi được status code. Lỗi giữa chừng phải gửi thành event `error`.
- SSE chỉ một chiều server → client, đủ cho chat. `EventSource` của trình duyệt chỉ hỗ trợ GET; với POST hãy dùng `fetch` và đọc stream.
- Nginx mặc định buffer response: client thấy cả câu trả lời hiện một lần. Tắt bằng `proxy_buffering off` hoặc header `X-Accel-Buffering: no`.

## Thực hành

1. Viết `bounded_map` rồi test: đúng thứ tự, không vượt `limit`, một item lỗi thì các item khác bị hủy.
2. Đặt `time.sleep(2)` trong một endpoint `async def`, gọi đồng thời endpoint khác và quan sát độ trễ. Đổi sang `asyncio.to_thread` và so sánh.
3. Ngắt client giữa lúc stream và xác nhận generator chạy tới `finally`.

## Tự kiểm tra

<details markdown>
<summary>Vì sao async không đồng nghĩa với chạy song song CPU?</summary>

Async là *đồng thời* (concurrency) trên một thread: các task thay phiên nhau tại điểm `await`. Trong lúc một task tính toán, không task nào khác chạy. Muốn *song song* (parallelism) phải dùng nhiều process, hoặc thư viện nhả GIL.

</details>

<details markdown>
<summary>Vì sao JSON hợp lệ chưa chắc đúng nghiệp vụ?</summary>

Có ba tầng: **cú pháp** (parse được), **schema** (đúng field, đúng kiểu), **nghiệp vụ** (tổng tiền khớp, mã khách tồn tại, người dùng có quyền). Structured output chỉ lo hai tầng đầu.

</details>

<details markdown>
<summary><code>gather</code> và <code>TaskGroup</code> khác nhau thế nào khi có lỗi?</summary>

`gather` ném lỗi đầu tiên nhưng các task khác vẫn chạy ngầm. `TaskGroup` hủy các task còn lại, chờ chúng kết thúc rồi mới ném `ExceptionGroup`. Khi muốn thu cả kết quả lẫn lỗi, dùng `gather(..., return_exceptions=True)`.

</details>

**Tài liệu:** [asyncio](https://docs.python.org/3/library/asyncio.html) · [Pydantic](https://docs.pydantic.dev/) · [uv](https://docs.astral.sh/uv/) · [FastAPI](https://fastapi.tiangolo.com/)
