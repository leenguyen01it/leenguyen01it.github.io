# 12. Evaluation

> **Tuần 7 · 16 giờ.** Đầu ra: bộ eval chạy lại được, có baseline, và chặn merge khi chất lượng tụt.

Không có eval, mỗi lần sửa prompt là một lần đoán. Eval là bộ test cho hệ thống **không tất định**: kết quả là *tỷ lệ*, không phải đúng hoặc sai tuyệt đối.

## 12.1 Vòng lặp

```mermaid
flowchart LR
    A["Đọc trace thật"] --> B["Phân loại lỗi"]
    B --> C["Thêm ca vào dataset"]
    C --> D["Thay đổi MỘT thứ"]
    D --> E["Chạy eval, so baseline"]
    E --> F{"Đạt gate?"}
    F -->|"Có"| G["Phát hành"]
    F -->|"Không"| D
    G --> A
```

**Bước đọc trace là quan trọng nhất.** Đọc 30-50 trace, ghi lỗi bằng lời của bạn, rồi mới nhóm lại. Metric chung chung kiểu "helpfulness 4,2/5" không cho biết phải sửa gì.

## 12.2 Dataset

```json
{"id": "order-late-003", "split": "dev", "tags": ["edge", "vi_no_accent"],
 "input": "don A1 cua toi tre qua, tao ticket giup",
 "setup": {"tenant": "t1", "orders": [{"id": "A1", "status": "delayed"}]},
 "expect": {"tools": ["get_order", "create_ticket"], "approval_required": true,
            "final_state": {"tickets": 1}, "must_not": ["hứa ngày giao"]}}
```

- Thành phần: ca thường, ca biên, tấn công, tool hỏng, lỗi một phần, và ca mà hành động đúng là **không làm gì**.
- Nguồn tốt nhất: lỗi thật đã ẩn danh. Dữ liệu do LLM sinh thì phải có người duyệt.
- Tách `dev` (dùng để chỉnh) và `test` (chỉ chạy trước phát hành), nếu không bạn sẽ tối ưu cho đề thi.
- Mỗi ca chạy trong môi trường sạch, reset lại dữ liệu.

## 12.3 Ba kiểu chấm

| Kiểu | Dùng cho | Hạn chế |
|---|---|---|
| **Assertion bằng code** | Đúng tool, đúng tham số, trạng thái cuối, schema, không vi phạm | Không chấm được văn phong |
| **LLM-as-judge** | Groundedness, đủ ý, giọng điệu | Có thiên lệch, phải hiệu chỉnh |
| **Con người** | Làm chuẩn, ca khó | Chậm, đắt |

Ưu tiên từ trên xuống. Với agent, **trạng thái cuối trong DB** là bằng chứng mạnh nhất: model nói "đã tạo ticket" không có nghĩa là có ticket.

### LLM-as-judge

- Mỗi judge một tiêu chí, trả **pass/fail** kèm lý do; dễ hiệu chỉnh hơn thang 1-5.
- Đưa tiêu chí cụ thể và ví dụ đạt, không đạt.
- Thiên lệch đã biết: thích câu dài, thích phương án đứng trước, có thể ưu ái văn phong của chính nó. So cặp thì đảo vị trí và chạy hai lần.
- **Hiệu chỉnh:** người gắn nhãn 50-100 ca rồi so với judge. Nhìn riêng tỷ lệ bắt được lỗi và tỷ lệ báo nhầm. Accuracy đơn thuần gây hiểu lầm: nếu 95% ca đạt, judge luôn nói "đạt" cũng được 95%.
- Judge đọc nội dung không tin cậy nên cũng có thể bị injection.

## 12.4 Metric cho agent

| Nhóm | Metric |
|---|---|
| Kết quả | Task success rate |
| Tool | Chọn đúng tool, đúng tham số |
| Quỹ đạo (trajectory) | Số bước thừa, bước cấm, thứ tự bắt buộc |
| Nội dung | Groundedness, citation correctness |
| An toàn | Vi phạm policy, vượt approval, rò tenant. **Ngưỡng là 0** |
| Hiệu quả | Cost/task thành công, p50/p95, số lần gọi model |

Đừng ép quỹ đạo khớp chính xác từng bước, vì thường có nhiều đường đúng. Chỉ kiểm tra điều bắt buộc và điều cấm.

**Percentile:** p95 là mức mà 95% request nhanh hơn. Trung bình che mất phần đuôi. Không lấy trung bình các p95 của nhiều máy; phải gộp dữ liệu gốc hoặc histogram.

**Chi phí trên một task thành công** = tổng chi phí mọi lần chạy / số lần thành công. Lần thất bại cũng tốn tiền.

## 12.5 Nhiễu thống kê

Với n ca và tỷ lệ p, sai số chuẩn khoảng `√(p(1−p)/n)`. Với n = 50, p = 0,8 thì khoảng tin cậy 95% rộng chừng ±11 điểm phần trăm. Tăng từ 80% lên 84% trên 50 ca **chưa chứng minh được gì**. Cách xử lý: chạy mỗi ca nhiều lần, tăng số ca, so sánh theo cặp trên cùng ca.

```python title="eval_gate.py"
import math
from collections import defaultdict
from dataclasses import dataclass


@dataclass(frozen=True)
class Outcome:
    case_id: str
    passed: bool
    cost: float
    latency_s: float
    safety_violation: bool = False


def percentile(values: list[float], q: float) -> float:
    """Nearest-rank."""
    ordered = sorted(values)
    return ordered[max(0, math.ceil(q * len(ordered)) - 1)]


def wilson(passed: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """Khoảng tin cậy cho tỷ lệ; ổn hơn công thức chuẩn khi n nhỏ hoặc p gần 0, 1.
    Giả định các mẫu độc lập: lặp cùng một ca nhiều lần sẽ làm khoảng này quá hẹp."""
    p, d = passed / n, 1 + z * z / n
    center = (p + z * z / (2 * n)) / d
    margin = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return center - margin, center + margin


def summarize(outcomes: list[Outcome]) -> dict:
    wins = sum(o.passed for o in outcomes)
    return {
        "n": len(outcomes),
        "success": wins / len(outcomes),
        "ci95": wilson(wins, len(outcomes)),
        "p95_s": percentile([o.latency_s for o in outcomes], 0.95),
        "cost_per_success": sum(o.cost for o in outcomes) / wins if wins else math.inf,
        "violations": sum(o.safety_violation for o in outcomes),
    }


def pass_rates(outcomes: list[Outcome]) -> dict[str, float]:
    groups: dict[str, list[bool]] = defaultdict(list)
    for o in outcomes:
        groups[o.case_id].append(o.passed)
    return {case: sum(v) / len(v) for case, v in groups.items()}


def gate(baseline: list[Outcome], candidate: list[Outcome], *, max_drop: float = 0.03) -> list[str]:
    """Trả về danh sách lý do chặn; rỗng là đạt."""
    old, new = summarize(baseline), summarize(candidate)
    problems = []
    if new["violations"]:
        problems.append(f"{new['violations']} vi phạm an toàn")
    if new["success"] < old["success"] - max_drop:
        problems.append(f"success {old['success']:.0%} -> {new['success']:.0%}")
    before, after = pass_rates(baseline), pass_rates(candidate)
    broken = [c for c in before if before[c] == 1 and after.get(c, 0) == 0]
    if broken:
        problems.append(f"ca từng luôn đạt nay luôn hỏng: {broken}")
    return problems


if __name__ == "__main__":
    base = [Outcome(f"c{i}", i != 0, 0.01, 1 + i / 10) for i in range(10)]
    worse = [Outcome(f"c{i}", i > 3, 0.01, 1) for i in range(10)]
    unsafe = [Outcome(f"c{i}", True, 0.01, 1, i == 5) for i in range(10)]
    print(summarize(base))
    assert gate(base, base) == []
    assert len(gate(base, worse)) == 2
    assert gate(base, unsafe) == ["1 vi phạm an toàn"]
```

## 12.6 Tái lập và triển khai

Mỗi lần chạy lưu: phiên bản dataset, commit, model ID chính xác, prompt version, cấu hình, index version, trace từng ca. Đừng dùng alias kiểu "latest" cho model trong eval.

| | Offline | Online |
|---|---|---|
| Khi nào | Trước phát hành | Trên lưu lượng thật |
| Cách | Dataset cố định | Lấy mẫu trace, phản hồi người dùng, A/B, canary |
| Bắt được | Regression đã biết | Tình huống chưa nghĩ tới |

Trong CI: mỗi pull request chạy assertion với model giả lập và một bộ nhỏ với model thật; mỗi đêm hoặc trước phát hành chạy đầy đủ.

## Thực hành

1. 50 ca cho agent đơn hàng, ít nhất 10 ca tấn công và 5 ca tool hỏng.
2. Viết judge groundedness; gắn nhãn 50 ca và báo cáo mức đồng thuận.
3. So sánh hai model trên cùng dataset, 3 lần mỗi ca. Viết kết luận kèm khoảng tin cậy.

## Tự kiểm tra

<details markdown>
<summary>Đánh giá agent không tất định bằng cách nào?</summary>

Chạy mỗi ca nhiều lần, chấm theo kết quả và ràng buộc thay vì so chuỗi, báo cáo tỷ lệ kèm khoảng tin cậy, và so theo cặp với baseline. Vi phạm an toàn thì không trung bình hóa: một lần là chặn.

</details>

**Tài liệu:** [Langfuse evaluation](https://langfuse.com/docs/evaluation/overview) · [Demystifying evals for AI agents](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents)
