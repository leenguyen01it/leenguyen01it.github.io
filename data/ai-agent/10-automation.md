# 10. AI Automation và Enterprise Integration

> **Tuần 6 · 48 giờ.** Đầu ra: hóa đơn từ email đi tới ERP giả lập, có kiểm tra, phê duyệt, chống trùng và audit.

Nguyên tắc: **LLM đọc và hiểu dữ liệu lộn xộn; code quyết định và ghi vào hệ thống.**

## 10.1 n8n

### Khái niệm

| Khái niệm | Ghi nhớ |
|---|---|
| Trigger | Khởi động: webhook, lịch, email mới |
| Action | Thực hiện: HTTP, DB, gửi tin |
| Item | Dữ liệu chạy giữa node là **mảng item** `[{ "json": {...} }]`; phần lớn node chạy một lần **cho mỗi item** |
| Expression | `{{ $json.total }}`, `{{ $('Tên node').item.json.id }}` |
| Merge | Gộp nhánh theo vị trí, khóa, hoặc nối |
| Sub-workflow | Tái dùng như một hàm |
| Wait | Tạm dừng tới giờ hẹn hoặc webhook gọi lại; dùng cho phê duyệt |

Webhook có URL **test** và URL **production** riêng; quên kích hoạt workflow là lỗi hay gặp nhất.

### Vận hành

- **Queue mode:** instance chính nhận trigger và đẩy job vào Redis, các worker thực thi. Dùng PostgreSQL thay SQLite.
- `N8N_ENCRYPTION_KEY` phải giống nhau giữa main và worker, và phải được backup. Mất key là mất toàn bộ credential đã lưu.
- **Error workflow:** bắt đầu bằng Error Trigger, báo kèm link execution.
- Bật retry cho node HTTP *đọc*. Node ghi chỉ retry khi API có idempotency.
- Execution history chứa dữ liệu thật: đặt thời hạn xóa và giới hạn người xem.
- Export JSON vào Git; credential không nằm trong đó nhưng vẫn cần rà soát trước khi commit.
- **License:** n8n dùng Sustainable Use License, không phải giấy phép mã nguồn mở theo nghĩa OSI. Trước khi nhúng vào sản phẩm hoặc bán lại, hãy đọc điều khoản hiện hành và hỏi n8n.

### n8n, code hay durable workflow?

| Tình huống | Chọn |
|---|---|
| Nối vài SaaS, logic đơn giản, người vận hành muốn tự sửa | n8n |
| Logic phức tạp, cần unit test, xử lý lượng lớn | Code + queue |
| Chạy nhiều ngày, nhiều bước ghi, cần bù trừ khi lỗi | Durable workflow (Temporal và tương tự) |
| Cần suy luận nhiều bước | Agent service riêng, n8n gọi qua HTTP |

Gọi AI service riêng khi cần version prompt, eval, budget hoặc trace. AI node trong n8n hợp với việc nhỏ và prototype.

## 10.2 Integration engineering

### Webhook an toàn

```python title="webhook.py"
import hashlib
import hmac
import time


def verify(secret: bytes, body: bytes, timestamp: str, signature: str, *, now: float | None = None) -> bool:
    """Chữ ký HMAC-SHA256 trên 'timestamp.body'. Định dạng thật tùy từng nhà cung cấp."""
    if not timestamp.isdigit():
        return False
    if abs((now if now is not None else time.time()) - int(timestamp)) > 300:
        return False                                     # chống replay
    expected = hmac.new(secret, timestamp.encode() + b"." + body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected.encode(), signature.encode())


if __name__ == "__main__":
    key, raw = b"secret", b'{"id":"evt_1"}'
    good = hmac.new(key, b"1000." + raw, hashlib.sha256).hexdigest()
    assert verify(key, raw, "1000", good, now=1010)
    assert not verify(key, raw + b" ", "1000", good, now=1010)   # sửa 1 byte
    assert not verify(key, raw, "1000", good, now=2000)          # quá cũ
```

Quy trình nhận: đọc **raw body** (không phải JSON đã parse lại) → kiểm chữ ký → lưu `event_id` với UNIQUE → trả 2xx ngay → xử lý bất đồng bộ. Xử lý lâu trước khi trả lời khiến bên gửi timeout và gửi lại.

### Các vấn đề luôn gặp

| Vấn đề | Cách làm |
|---|---|
| OAuth refresh | Khóa để chỉ một tiến trình refresh; lưu refresh token mới nếu bị xoay vòng |
| Rate limit | Token bucket theo từng credential, tôn trọng `Retry-After` |
| Pagination | Ưu tiên cursor; offset bị lệch khi dữ liệu thay đổi |
| Đồng bộ tăng dần | Lưu mốc `updated_at`, lùi lại vài phút, loại trùng |
| Schema khác nhau | Một *canonical model* nội bộ, mỗi connector tự chuyển đổi |

### Giao nhận sự kiện

**At-least-once** là thực tế phổ biến: message có thể đến hai lần, có thể sai thứ tự. Consumer phải idempotent. "Exactly-once" xuyên hệ thống thực chất là *at-least-once + loại trùng*.

**Outbox** giải quyết bài toán "ghi DB xong thì crash trước khi gửi message":

```mermaid
flowchart LR
    A["Service"] -->|"MỘT transaction"| B[("invoices + outbox")]
    B --> C["Relay đọc outbox"]
    C --> D["Queue"]
    D --> E["Consumer idempotent"]
    E -->|"lỗi nhiều lần"| F["Dead-letter queue"]
    F --> G["Người xem xét, chạy lại"]
```

```sql
CREATE TABLE outbox (
    id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    tenant_id    uuid        NOT NULL,
    topic        text        NOT NULL,
    payload      jsonb       NOT NULL,
    created_at   timestamptz NOT NULL DEFAULT now(),
    published_at timestamptz
);

-- Nhiều relay chạy cùng lúc mà không giành nhau cùng dòng:
BEGIN;
SELECT id, topic, payload FROM outbox
WHERE published_at IS NULL ORDER BY id LIMIT 100
FOR UPDATE SKIP LOCKED;
-- gửi lên queue, rồi:
-- UPDATE outbox SET published_at = now() WHERE id = ANY(...);
COMMIT;
```

**Reconciliation:** job định kỳ so sánh hai hệ thống và báo lệch. Dù thiết kế tốt tới đâu vẫn cần, vì đây là cách duy nhất phát hiện lỗi im lặng.

### Connector interface

```python
from collections.abc import AsyncIterator
from typing import Protocol


class ErpConnector(Protocol):
    async def find_vendor(self, tax_code: str) -> str | None: ...
    async def create_invoice(self, invoice: "Invoice", *, idempotency_key: str) -> str: ...
    def changed_invoices(self, since: str | None) -> AsyncIterator["Invoice"]: ...
```

Credential lưu ở secrets manager, connector chỉ giữ *tham chiếu*. Xoay vòng: thêm khóa mới → chuyển sang dùng → xác nhận → thu hồi khóa cũ.

## 10.3 Kiến thức nghiệp vụ tối thiểu

| Hệ thống | Đối tượng | Quy tắc hay gặp |
|---|---|---|
| CRM | Lead, contact, deal, ticket | Trùng khách hàng, phân chủ sở hữu |
| ERP | Purchase order, goods receipt, invoice, inventory | **3-way matching:** PO, phiếu nhập và hóa đơn phải khớp |
| HRM | Employee, leave, policy | Dữ liệu nhạy cảm, phân quyền theo tuyến quản lý |
| MES | Work order, downtime, quality, OEE | Thời gian thực, nhiều máy |

**OEE = Availability × Performance × Quality.** Ví dụ: 0,90 × 0,95 × 0,98 ≈ 0,838.

**Zalo OA, email, spreadsheet:** mỗi nền tảng có quy định về loại tin, thời điểm được nhắn, token và quota. Đọc tài liệu hiện hành trước khi hứa tính năng. Google Sheet không có transaction, không nên làm hàng đợi hay nguồn dữ liệu chuẩn.

## 10.4 Phân tích quy trình

1. **AS-IS:** ngồi cạnh người đang làm. Quy trình thật khác tài liệu, và phần đáng giá nằm ở ngoại lệ.
2. **Đo baseline:** số lượng, phút mỗi ca, tỷ lệ sai. Không có baseline thì không chứng minh được ROI.
3. **TO-BE:** bỏ bước thừa trước, tự động hóa sau.
4. **Tiêu chí nghiệm thu** viết ra trước khi code.

BPMN cơ bản: **event** (tròn: bắt đầu, kết thúc), **task** (chữ nhật), **gateway** (thoi: rẽ nhánh hoặc song song), **swimlane** (ai chịu trách nhiệm).

**Approval matrix** là dữ liệu cấu hình, không viết trong prompt:

| Giá trị hóa đơn | Người duyệt | SLA |
|---|---|---|
| < 5 triệu và khớp PO | Tự động | |
| 5-50 triệu | Trưởng bộ phận | 1 ngày |
| > 50 triệu | Giám đốc tài chính | 2 ngày |

(Số minh họa.)

**ROI = (lợi ích đo được − chi phí) / chi phí.** Ví dụ giả định: 1.000 hóa đơn/tháng, giảm từ 6 xuống 2 phút, nhân công 100.000 đ/giờ.

```text
Lợi ích  = 1.000 × 4 phút / 60 × 100.000       ≈ 6.670.000 đ/tháng
Chi phí  = model 500.000 + hạ tầng 1.000.000 + bảo trì 2.000.000 = 3.500.000 đ/tháng
ROI      = (6.670.000 − 3.500.000) / 3.500.000 ≈ 91%, chưa tính chi phí xây dựng
```

2 phút còn lại chính là thời gian người kiểm tra; đừng quên tính. Thời gian tiết kiệm chỉ thành tiền khi nó thực sự được dùng vào việc khác.

## 10.5 Dự án: xử lý hóa đơn

```mermaid
flowchart TD
    A["Email mới"] --> B{"File đã xử lý? So checksum"}
    B -->|"Rồi"| Z["Bỏ qua, ghi log"]
    B -->|"Chưa"| C["OCR / đọc XML"]
    C --> D["LLM trích xuất theo schema"]
    D --> E["Code kiểm tra"]
    E -->|"Lỗi"| F["Người sửa"]
    F --> E
    E -->|"Đạt"| G{"Approval matrix"}
    G -->|"Cần duyệt"| H["Chờ duyệt"]
    G -->|"Tự động"| I["Ghi ERP, idempotent"]
    H -->|"Duyệt"| I
    H -->|"Từ chối"| J["Lưu lý do"]
    I --> K["Audit, đối soát"]
```

Hóa đơn điện tử Việt Nam thường có file **XML**: đọc trực tiếp bằng parser, chính xác hơn OCR và LLM. Chỉ dùng LLM cho thứ không có cấu trúc. Khi parse XML từ bên ngoài, tắt external entity (dùng `defusedxml`).

```python title="invoice_rules.py"
from dataclasses import dataclass, field
from decimal import Decimal


@dataclass(frozen=True)
class Extracted:
    vendor_tax_code: str
    number: str
    subtotal: Decimal
    vat: Decimal
    total: Decimal


@dataclass
class Check:
    errors: list[str] = field(default_factory=list)
    route: str = "auto"


def business_key(tenant: str, inv: Extracted) -> str:
    """Khóa chống trùng theo NGHIỆP VỤ: cùng hóa đơn gửi lại bằng file khác vẫn bị bắt.
    Thực tế thêm ký hiệu hóa đơn và năm, tùy quy tắc đánh số."""
    return "|".join([tenant, inv.vendor_tax_code.strip(), inv.number.strip().upper()])


def check(inv: Extracted, *, known_vendors: set[str], seen: set[str], tenant: str,
          tolerance: Decimal = Decimal(1)) -> Check:
    result = Check()
    if inv.vendor_tax_code not in known_vendors:
        result.errors.append("UNKNOWN_VENDOR")
    if abs(inv.subtotal + inv.vat - inv.total) > tolerance:
        result.errors.append("TOTAL_MISMATCH")
    if inv.total <= 0:
        result.errors.append("NON_POSITIVE_TOTAL")
    if business_key(tenant, inv) in seen:
        result.errors.append("DUPLICATE")
    if result.errors:
        result.route = "human_review"
    elif inv.total >= Decimal(50_000_000):
        result.route = "cfo_approval"
    elif inv.total >= Decimal(5_000_000):
        result.route = "manager_approval"
    return result


if __name__ == "__main__":
    ok = Extracted("0101", "inv-1", Decimal(1_000_000), Decimal(100_000), Decimal(1_100_000))
    args = {"known_vendors": {"0101"}, "tenant": "t1"}
    assert check(ok, seen=set(), **args).route == "auto"
    assert check(ok, seen={"t1|0101|INV-1"}, **args).errors == ["DUPLICATE"]
    bad = Extracted("0101", "2", Decimal(100), Decimal(10), Decimal(999))
    assert check(bad, seen=set(), **args).errors == ["TOTAL_MISMATCH"]
```

`seen` chỉ để minh họa. Trong DB, chống trùng phải là ràng buộc `UNIQUE (tenant_id, business_key)`, vì hai worker có thể cùng kiểm tra và cùng thấy "chưa có".

**Đo:** thời gian từ email tới ERP, tỷ lệ tự động hoàn toàn (*straight-through*), độ chính xác từng trường so với nhãn người, tỷ lệ phải sửa tay, chi phí mỗi hóa đơn.

## Tự kiểm tra

<details markdown>
<summary>Checksum file khác nhau nhưng cùng một hóa đơn. Xử lý thế nào?</summary>

Checksum chỉ bắt file giống hệt. Cần khóa nghiệp vụ: mã số thuế người bán, ký hiệu và số hóa đơn. Dùng cả hai lớp.

</details>

<details markdown>
<summary>Worker chết sau khi ERP đã tạo hóa đơn nhưng trước khi lưu kết quả?</summary>

Job chạy lại với cùng idempotency key. Nếu ERP không hỗ trợ, tra cứu theo mã tham chiếu trước khi tạo. Reconciliation bắt các trường hợp còn sót.

</details>

**Tài liệu:** [n8n](https://docs.n8n.io/) · [BPMN](https://www.bpmn.org/) · [Transactional outbox](https://microservices.io/patterns/data/transactional-outbox.html)
