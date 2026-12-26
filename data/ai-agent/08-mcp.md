# 8. Model Context Protocol (MCP)

> **Tuần 5 · 16 giờ.** Đầu ra: MCP server cho CRM giả lập, client gọi được, và gateway có allowlist.

> **Khác với roadmap:** roadmap ghi `initialize` và session. Spec **2026-07-28** đã [bỏ cả hai](https://modelcontextprotocol.io/specification/2026-07-28/changelog) và chuyển MCP sang stateless. Bạn vẫn cần biết cách cũ vì nhiều server chưa nâng cấp. Chương này ghi rõ phần nào thuộc phiên bản nào.

## 8.1 MCP giải quyết gì

Không có chuẩn chung thì M ứng dụng AI nối N hệ thống cần M×N bộ tích hợp. MCP định nghĩa giao thức chung để mỗi bên chỉ làm một lần.

```mermaid
flowchart LR
    subgraph Host["Host: ứng dụng AI"]
        L["Model"]
        C1["MCP client 1"]
        C2["MCP client 2"]
    end
    C1 <-->|"stdio"| S1["Server: file cục bộ"]
    C2 <-->|"Streamable HTTP"| S2["Server: CRM"]
    S2 --> API["CRM API"]
```

- **Host:** ứng dụng người dùng tương tác; giữ model, quyền và sự đồng ý.
- **Client:** thành phần trong host, mỗi client nói chuyện với một server.
- **Server:** cung cấp tool, resource, prompt.

Model **không** nói chuyện trực tiếp với server. Host đưa danh sách tool vào context, model sinh tool call, client chuyển thành request MCP.

| Thành phần | Ai chủ động dùng | Ví dụ |
|---|---|---|
| **Tools** | Model | `create_ticket` |
| **Resources** | Ứng dụng | `crm://policy/refund` |
| **Prompts** | Người dùng | Mẫu "Tóm tắt khách hàng" |

| | MCP | REST | A2A |
|---|---|---|---|
| Nối | Ứng dụng AI ↔ tool, dữ liệu | Hệ thống ↔ hệ thống | Agent ↔ agent |
| Điểm chính | Tự khám phá tool và schema | Tài nguyên HTTP | Giao task cho agent độc lập, theo dõi tiến độ |

MCP thường **bọc** REST API có sẵn chứ không thay nó.

## 8.2 JSON-RPC 2.0

| Loại | Đặc điểm |
|---|---|
| Request | Có `id`, `method`, `params` |
| Response | Cùng `id`, có `result` **hoặc** `error` |
| Notification | Không có `id`, không có phản hồi |

Request gọi tool theo spec 2026-07-28 mang thông tin phiên bản ngay trong `_meta`:

```json
{
  "jsonrpc": "2.0",
  "id": 7,
  "method": "tools/call",
  "params": {
    "name": "get_customer",
    "arguments": {"customer_id": "C-1"},
    "_meta": {
      "io.modelcontextprotocol/protocolVersion": "2026-07-28",
      "io.modelcontextprotocol/clientCapabilities": {},
      "io.modelcontextprotocol/clientInfo": {"name": "my-app", "version": "0.1.0"}
    }
  }
}
```

**Hai loại lỗi:**

- *Protocol error* (`error` trong JSON-RPC): method không tồn tại, params sai. Dành cho lập trình viên.
- *Tool execution error* (`result` có `isError: true`): "không tìm thấy khách hàng". Dành cho model đọc và xử lý.

## 8.3 Vòng đời: trước và sau 2026-07-28

| | Đến 2025-11-25 | Từ 2026-07-28 |
|---|---|---|
| Bắt đầu | `initialize` → `notifications/initialized` | Không có handshake; mỗi request tự mang phiên bản và capabilities |
| Khám phá | Trong kết quả `initialize` | `server/discover` (server bắt buộc có, client tùy chọn gọi) |
| Session | Header `Mcp-Session-Id` | Không có. Cần state thì server cấp *handle*, truyền như tham số thường |
| Server hỏi lại client | Server gửi request ngược | Trả `resultType: "input_required"`; client gọi lại kèm câu trả lời |
| Nhận thông báo thay đổi | GET stream, `resources/subscribe` | `subscriptions/listen` |
| Đứt stream | Nối lại bằng `Last-Event-ID` | Gửi lại thành request mới, **ID mới** |
| Roots, Sampling, Logging | Có | Deprecated |

Lợi ích: server HTTP mở rộng ngang dễ, không cần sticky session. Hệ quả cho bạn: đứt kết nối giữa một tool ghi thì client gửi lại request, nên **tool ghi phải idempotent**.

## 8.4 Transport

| | stdio | Streamable HTTP |
|---|---|---|
| Chạy | Host khởi động server thành process con | Server độc lập, từ xa |
| Xác thực | Lấy từ môi trường | OAuth 2.1 |
| Dùng cho | Công cụ cá nhân | Dịch vụ nhiều người dùng |
| Lưu ý | **Không `print` ra stdout**, sẽ hỏng giao thức; log ra stderr | Kiểm tra header `Origin`; server local chỉ bind `127.0.0.1` |

HTTP+SSE kiểu cũ đã deprecated.

## 8.5 Server và client bằng Python

Code dùng `mcp` 2.x. Bản 1.x dùng tên `FastMCP`, nên ví dụ cũ trên mạng sẽ khác.

```python title="crm_server.py"
from typing import Annotated

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import BaseModel, Field

mcp = MCPServer("crm-demo", version="0.1.0")


class Customer(BaseModel):
    id: str
    name: str


CUSTOMERS = {"C-1": Customer(id="C-1", name="Công ty Minh Anh")}
NOTES: dict[str, str] = {}


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
def get_customer(customer_id: Annotated[str, Field(description="Mã khách, ví dụ C-1")]) -> Customer:
    """Lấy thông tin một khách hàng theo mã."""
    if customer_id not in CUSTOMERS:
        # ToolError: thông điệp tới được model. Exception khác bị SDK che đi.
        raise ToolError(f"Không có khách hàng {customer_id}")
    return CUSTOMERS[customer_id]


@mcp.tool(annotations=ToolAnnotations(read_only_hint=False, idempotent_hint=True))
def add_note(customer_id: str, note: str, idempotency_key: str) -> str:
    """Thêm ghi chú cho khách. Cùng idempotency_key thì chỉ ghi một lần."""
    if customer_id not in CUSTOMERS:
        raise ToolError(f"Không có khách hàng {customer_id}")
    NOTES.setdefault(idempotency_key, note)
    return f"Khách {customer_id} có {len(NOTES)} ghi chú"


@mcp.resource("crm://policy/refund")
def refund_policy() -> str:
    """Chính sách hoàn tiền."""
    return "Hoàn tiền trong 7 ngày kể từ khi nhận hàng."


if __name__ == "__main__":
    mcp.run()        # stdio. HTTP: mcp.run("streamable-http")
```

```python title="crm_client.py"
import asyncio
import sys

from mcp import Client, StdioServerParameters


async def main() -> None:
    server = StdioServerParameters(command=sys.executable, args=["crm_server.py"])
    async with Client(server) as client:
        print("Phiên bản:", client.protocol_version)
        for tool in (await client.list_tools()).tools:
            print("Tool:", tool.name, "-", tool.description)

        found = await client.call_tool("get_customer", {"customer_id": "C-1"})
        print("Kết quả:", found.structured_content)

        missing = await client.call_tool("get_customer", {"customer_id": "C-9"})
        print("Lỗi?", missing.is_error, missing.content[0].text)

        policy = await client.read_resource("crm://policy/refund")
        print("Resource:", policy.contents[0].text)


if __name__ == "__main__":
    asyncio.run(main())
```

Khi viết unit test, truyền thẳng object: `Client(mcp)` chạy trong bộ nhớ, không cần process con.

**MCP Inspector** để thử bằng giao diện:

```bash
npx @modelcontextprotocol/inspector python crm_server.py
```

## 8.6 Authorization cho HTTP

MCP server là **OAuth 2.1 resource server**: nó kiểm tra token, không tự phát hành token.

```mermaid
sequenceDiagram
    participant C as MCP client
    participant S as MCP server
    participant A as Authorization server
    C->>S: request không có token
    S-->>C: 401 + WWW-Authenticate (resource_metadata)
    C->>S: lấy Protected Resource Metadata
    S-->>C: authorization server ở đâu, scope nào
    C->>A: OAuth + PKCE + resource=URI của server
    A-->>C: access token có audience là server này
    C->>S: request + Bearer token
    S->>S: kiểm tra chữ ký, iss, aud, exp, scope
```

- **Audience:** server phải từ chối token không phát hành cho mình. Client phải gửi tham số `resource`.
- **Không token passthrough:** không chuyển token client gửi tới cho API phía sau. Dùng credential riêng hoặc token exchange. Nếu chuyển tiếp, API phía sau không biết ai thực sự gọi và ranh giới bảo mật bị phá (*confused deputy*).
- **Scope tối thiểu**, xin thêm khi cần.

## 8.7 Ranh giới tin cậy

Kết nối một MCP server là cho văn bản của người khác vào context của bạn. Các rủi ro:

| Rủi ro | Mô tả | Giảm thiểu |
|---|---|---|
| Tool poisoning | Mô tả tool chứa chỉ dẫn ẩn | Duyệt mô tả, pin version, hash và cảnh báo khi đổi |
| Injection qua kết quả | Ticket của khách chứa lệnh | Coi là dữ liệu; chặn ở tool ghi |
| Trùng tên tool | Server lạ giả tên tool | Thêm tiền tố server |
| Annotation giả | `readOnlyHint` chỉ là lời tự khai | Policy do gateway định nghĩa |
| Server cục bộ độc hại | Chạy với quyền của bạn | Sandbox, chỉ cài nguồn tin cậy |

**Gateway** đặt giữa agent và các server: allowlist theo agent và tenant, kiểm tra tham số, phê duyệt, rate limit, audit, giữ credential.

```python title="gateway_policy.py"
from dataclasses import dataclass


@dataclass(frozen=True)
class Rule:
    permission: str
    needs_approval: bool = False


# Mặc định TỪ CHỐI: tool không có trong bảng thì không gọi được.
POLICY = {
    "crm.get_customer": Rule("crm:read"),
    "crm.add_note": Rule("crm:write", needs_approval=True),
}


def decide(tool: str, permissions: frozenset[str], approved: bool) -> str:
    rule = POLICY.get(tool)
    if rule is None or rule.permission not in permissions:
        return "deny"
    if rule.needs_approval and not approved:
        return "ask"
    return "allow"


if __name__ == "__main__":
    reader = frozenset({"crm:read"})
    writer = frozenset({"crm:read", "crm:write"})
    assert decide("crm.get_customer", reader, False) == "allow"
    assert decide("crm.add_note", reader, True) == "deny"     # duyệt không thay được quyền
    assert decide("crm.add_note", writer, False) == "ask"
    assert decide("crm.drop_all", writer, True) == "deny"
```

## Tự kiểm tra

<details markdown>
<summary>Khi nào không cần MCP?</summary>

Khi tool và agent nằm trong cùng codebase và chỉ một ứng dụng dùng. Gọi hàm trực tiếp đơn giản và nhanh hơn. MCP có giá trị khi nhiều ứng dụng AI dùng chung tool, hoặc bên thứ ba cung cấp tool.

</details>

<details markdown>
<summary>Vì sao không dùng <code>readOnlyHint</code> để bỏ qua phê duyệt?</summary>

Vì đó là metadata do server tự khai, và server có thể sai hoặc độc hại. Nó chỉ dùng được làm gợi ý giao diện.

</details>

**Tài liệu:** [Spec 2026-07-28](https://modelcontextprotocol.io/specification/2026-07-28/) · [Python SDK](https://github.com/modelcontextprotocol/python-sdk) · [Security best practices](https://modelcontextprotocol.io/docs/2026-07-28/tutorials/security/security_best_practices) · [Inspector](https://modelcontextprotocol.io/docs/2026-07-28/tools/inspector)
