# 6. RAG và Knowledge Engineering

> **Tuần 3 · 48 giờ.** Đầu ra: Knowledge API có trích dẫn, phân quyền theo tenant, và 30-50 câu hỏi đánh giá.

**RAG** (Retrieval-Augmented Generation): tìm tài liệu liên quan, đưa vào context, yêu cầu model trả lời dựa trên đó.

```mermaid
flowchart LR
    subgraph Ingestion
        A["File"] --> B["Parse / OCR"] --> C["Làm sạch"] --> D["Chunk"] --> E["Embed"] --> F[("PostgreSQL + pgvector")]
    end
    subgraph Query
        Q["Câu hỏi"] --> R["Viết lại nếu cần"] --> S["Tìm kiếm + lọc quyền"]
        F --> S
        S --> T["Rerank"] --> U["Model"] --> V["Trả lời + trích dẫn"]
    end
```

> Phần lớn lỗi RAG là lỗi **retrieval** hoặc **parse**, không phải lỗi model. Khi trả lời sai, xem chunk truy xuất được trước, đừng vội sửa prompt.

## 6.1 Khi nào dùng RAG?

| Câu hỏi | Dùng |
|---|---|
| "Chính sách đổi trả thế nào?" | RAG |
| "Đơn A1 đang ở đâu?" | Tool gọi API |
| "Tổng doanh thu tháng 5?" | SQL, vì RAG không biết cộng và chỉ thấy top-k |
| "Viết theo giọng thương hiệu" | Prompt, sau đó mới tính fine-tuning |
| Vài trang tài liệu ít đổi | Đưa thẳng vào context, không cần RAG |

## 6.2 Ingestion

### Parse

| Định dạng | Vấn đề hay gặp |
|---|---|
| PDF có text | Sai thứ tự đọc khi nhiều cột, header/footer lặp, bảng vỡ |
| PDF scan | Cần OCR; lưu confidence; dấu tiếng Việt dễ sai |
| DOCX | Giữ heading để chunk theo cấu trúc |
| HTML | Bỏ menu, quảng cáo |
| CSV | Thường nên nạp vào bảng SQL thay vì embed |

**Bảng biểu:** mất tiêu đề cột là mất nghĩa. Chuyển sang Markdown, hoặc viết mỗi dòng thành câu có kèm tên cột.

**Tiếng Việt:** chuẩn hóa NFC; phát hiện font cũ (TCVN3, VNI) cho ra chữ lỗi; thử tìm cả có dấu lẫn không dấu.

### Định danh và cập nhật

- `document_id` ổn định, `checksum` (SHA-256 của nội dung), `version`.
- Checksum không đổi thì bỏ qua. Có đổi thì tạo version mới, index xong mới chuyển sang trong một transaction, rồi xóa bản cũ. Người dùng không bao giờ thấy trạng thái nửa vời.
- **Xóa** phải xóa cả chunk, vector, cache và file gốc.

### Chunking

| Cách | Mô tả | Nhận xét |
|---|---|---|
| Fixed-size | Cắt mỗi N token | Baseline |
| Recursive | Cắt theo đoạn → câu → từ cho tới khi đủ nhỏ | Mặc định tốt |
| Theo cấu trúc | Theo heading, điều khoản | Rất hợp văn bản pháp lý, SOP |
| Semantic | Cắt nơi embedding đổi chủ đề | Tốn hơn, phải đo mới biết có lợi |
| Parent-child | Tìm bằng chunk nhỏ, trả về đoạn cha lớn | Vừa chính xác vừa đủ ngữ cảnh |

Chunk quá nhỏ thì mất ngữ cảnh; quá lớn thì embedding bị loãng. Một điểm khởi đầu hợp lý là 300-800 token, overlap 10-15%, rồi **đo**. Nên thêm đường dẫn heading vào đầu chunk: "Sổ tay nhân sự > Nghỉ phép > Thâm niên".

Metadata tối thiểu: `tenant_id, document_id, version, page, heading_path, acl, language`.

### Pipeline bất đồng bộ

Upload trả về `202` kèm job ID, worker xử lý sau.

```mermaid
stateDiagram-v2
    [*] --> uploaded
    uploaded --> parsing
    parsing --> chunking
    chunking --> embedding
    embedding --> ready
    parsing --> failed
    embedding --> failed: hết lượt retry, vào dead-letter
    failed --> parsing: chạy lại thủ công
    ready --> deleting
    deleting --> [*]
```

Mỗi bước phải chạy lại được mà không tạo trùng.

## 6.3 Lưu trữ với PostgreSQL + pgvector

```sql
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS unaccent;

CREATE TABLE chunks (
    id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    tenant_id    uuid    NOT NULL,
    document_id  uuid    NOT NULL,
    version      int     NOT NULL,
    ordinal      int     NOT NULL,
    page         int,
    content      text    NOT NULL,
    acl_groups   text[]  NOT NULL,
    embedding    vector(1024) NOT NULL,   -- khớp số chiều của model bạn chọn
    tsv          tsvector NOT NULL,       -- ứng dụng ghi: to_tsvector('simple', unaccent(content))
    UNIQUE (tenant_id, document_id, version, ordinal)
);

CREATE INDEX ON chunks USING hnsw (embedding vector_cosine_ops);
CREATE INDEX ON chunks USING gin (tsv);
CREATE INDEX ON chunks (tenant_id, document_id);

-- Lớp phòng thủ thứ hai: quên WHERE tenant_id thì DB vẫn chặn.
ALTER TABLE chunks ENABLE ROW LEVEL SECURITY;
ALTER TABLE chunks FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON chunks
    USING (tenant_id = current_setting('app.tenant_id')::uuid);
```

Đầu mỗi transaction: `SELECT set_config('app.tenant_id', $1, true);` (giá trị `true` nghĩa là chỉ có hiệu lực trong transaction, an toàn với connection pool). RLS không áp dụng cho superuser hoặc role có `BYPASSRLS`, nên ứng dụng phải dùng role thường.

**Toán tử khoảng cách:** `<->` L2, `<#>` âm inner product, `<=>` cosine distance, `<+>` L1. Cosine similarity = `1 - (a <=> b)`. Operator class của index phải khớp với toán tử trong truy vấn, không thì index không được dùng.

| | Exact (không index) | HNSW | IVFFlat |
|---|---|---|---|
| Recall | 100% | Cao, chỉnh bằng `ef_search` | Phụ thuộc `probes` |
| Tạo index | Không cần | Chậm, tốn RAM | Nhanh hơn |
| Tạo khi bảng trống | | Được | Không nên: cần dữ liệu để phân cụm |

Với vài chục nghìn chunk mỗi tenant, exact search có thể đã đủ nhanh. Đo trước khi thêm index.

**Bẫy khi lọc với index gần đúng:** filter áp dụng *sau* khi quét index. HNSW mặc định xét `ef_search = 40` ứng viên; nếu tenant chỉ chiếm 10% dữ liệu thì trung bình còn khoảng 4 kết quả. Cách xử lý: iterative scan (pgvector ≥ 0.8) với `SET hnsw.iterative_scan = strict_order;`, partition theo tenant, hoặc partial index.

**Giới hạn chiều khi index:** `vector` tối đa 2.000 chiều, `halfvec` tối đa 4.000.

## 6.4 Retrieval

**Keyword (BM25)** mạnh với mã sản phẩm, tên riêng, thuật ngữ chính xác. **Semantic** mạnh với cách diễn đạt khác nhau. **Hybrid** dùng cả hai.

> Full-text search sẵn có của PostgreSQL (`ts_rank`) **không phải BM25**: nó không dùng IDF. Cần BM25 thật thì dùng extension hoặc search engine riêng. PostgreSQL cũng không có cấu hình tách từ tiếng Việt; `simple` tách theo khoảng trắng, nên "hợp đồng" thành hai từ rời.

**Reciprocal Rank Fusion** gộp hai bảng xếp hạng mà không cần so điểm vốn khác thang đo:

```text
RRF(d) = Σ 1 / (k + rank(d)),   k thường là 60
```

```sql
-- $1 = embedding câu hỏi, $2 = chuỗi câu hỏi, $3 = các nhóm của người dùng
WITH semantic AS (
    SELECT id, row_number() OVER (ORDER BY embedding <=> $1) AS r
    FROM chunks WHERE acl_groups && $3
    ORDER BY embedding <=> $1 LIMIT 40
), q AS (
    SELECT websearch_to_tsquery('simple', unaccent($2)) AS tsq
), keyword AS (
    SELECT id, row_number() OVER (ORDER BY ts_rank(tsv, tsq) DESC) AS r
    FROM chunks, q WHERE tsv @@ tsq AND acl_groups && $3
    ORDER BY ts_rank(tsv, tsq) DESC LIMIT 40
)
SELECT c.id, c.document_id, c.page, c.content,
       coalesce(1.0 / (60 + s.r), 0) + coalesce(1.0 / (60 + k.r), 0) AS score
FROM semantic s
FULL JOIN keyword k USING (id)
JOIN chunks c USING (id)
ORDER BY score DESC LIMIT 20;
```

**Phân quyền phải nằm trong truy vấn.** Truy xuất rồi nhờ model "đừng tiết lộ" là đã rò rỉ. Khi quyền thay đổi, ACL trên chunk phải cập nhật theo.

**Các kỹ thuật cải thiện:**

| Kỹ thuật | Làm gì | Giá phải trả |
|---|---|---|
| Query rewriting | Biến "thế còn cái kia?" thành câu đầy đủ theo lịch sử | Thêm một lần gọi model |
| Multi-query | Sinh 3-4 cách hỏi, gộp kết quả | Nhiều truy vấn hơn |
| Reranking | Cross-encoder đọc cặp (câu hỏi, chunk), chấm lại top 20-50 rồi giữ 5-8 | Độ trễ; thường đáng thử nhất |
| Threshold | Loại chunk điểm thấp | Phải hiệu chỉnh trên dữ liệu |

*Bi-encoder* (embedding) mã hóa câu hỏi và tài liệu riêng nên nhanh. *Cross-encoder* (reranker) đọc cùng lúc nên chính xác hơn nhưng chậm, chỉ dùng cho danh sách ngắn.

## 6.5 Trả lời có trích dẫn

```text
Trả lời chỉ dựa trên các nguồn dưới đây. Sau mỗi khẳng định, ghi [S1], [S2]...
Nếu nguồn không đủ, trả lời "Tôi không tìm thấy thông tin này trong tài liệu" và nêu còn thiếu gì.
Nếu các nguồn mâu thuẫn, nêu cả hai kèm ngày hiệu lực.

<source id="S1" title="Chính sách đổi trả" page="3" effective="2026-01-01">...</source>
```

Code phải kiểm tra sau khi sinh: mọi `[Sn]` đều nằm trong tập đã gửi; ánh xạ `Sn → chunk → document, page` do **code** giữ, không để model tự viết tên file hay URL. Trích dẫn tồn tại chưa chắc đã *ủng hộ* khẳng định, điều đó phải đo bằng eval.

## 6.6 Đánh giá

Đánh giá **retrieval** và **generation** riêng, để biết sửa chỗ nào.

| Metric | Câu hỏi nó trả lời |
|---|---|
| Recall@k | Bao nhiêu phần tài liệu đúng nằm trong top k? |
| Precision@k | Bao nhiêu phần trong top k là đúng? |
| MRR | Kết quả đúng đầu tiên ở vị trí nào? |
| nDCG@k | Thứ tự có tốt không, khi mức liên quan có nhiều bậc? |
| Faithfulness | Câu trả lời có được nguồn ủng hộ không? |
| Answer relevance | Có trả lời đúng câu hỏi không? |
| Citation correctness | Nguồn được trích có đúng là chỗ nói điều đó không? |

```python title="retrieval_metrics.py"
import math
from collections import defaultdict
from collections.abc import Sequence


def recall_at_k(ranked: Sequence[str], relevant: set[str], k: int) -> float:
    if not relevant:
        raise ValueError("câu không có đáp án phải đánh giá riêng")
    return len(set(ranked[:k]) & relevant) / len(relevant)


def precision_at_k(ranked: Sequence[str], relevant: set[str], k: int) -> float:
    return len(set(ranked[:k]) & relevant) / k


def reciprocal_rank(ranked: Sequence[str], relevant: set[str]) -> float:
    return next((1 / i for i, doc in enumerate(ranked, 1) if doc in relevant), 0.0)


def ndcg_at_k(ranked: Sequence[str], gains: dict[str, float], k: int) -> float:
    def dcg(values: Sequence[float]) -> float:
        return sum(v / math.log2(i + 1) for i, v in enumerate(values, 1))

    ideal = dcg(sorted(gains.values(), reverse=True)[:k])
    return dcg([gains.get(d, 0.0) for d in ranked[:k]]) / ideal if ideal else 0.0


def rrf(rankings: Sequence[Sequence[str]], k: int = 60) -> list[str]:
    scores: dict[str, float] = defaultdict(float)
    for ranking in rankings:
        for rank, doc in enumerate(ranking, 1):
            scores[doc] += 1 / (k + rank)
    return sorted(scores, key=lambda d: scores[d], reverse=True)


if __name__ == "__main__":
    ranked = ["d3", "d1", "d9", "d2"]
    assert recall_at_k(ranked, {"d1", "d2"}, 3) == 0.5
    assert precision_at_k(ranked, {"d1", "d2"}, 4) == 0.5
    assert reciprocal_rank(ranked, {"d1", "d2"}) == 0.5
    assert ndcg_at_k(["a", "b"], {"a": 3, "b": 1}, 2) == 1.0
    assert rrf([["a", "b"], ["b", "c"]])[0] == "b"    # có mặt ở cả hai danh sách
```

**Golden dataset** cho 30-50 câu đầu tiên nên chia: câu trực tiếp, diễn đạt khác tài liệu, cần nhiều đoạn, gõ không dấu, mơ hồ, **không có đáp án**, tài liệu mâu thuẫn, và **không có quyền đọc**. Mỗi ca ghi `question, tenant, user_groups, relevant_chunks, expected_facts, answerable`. Gắn nhãn theo document và đoạn trích thay vì chunk ID, vì đổi cách chunk là ID đổi hết.

Khi thử nghiệm, **đổi một thứ mỗi lần** và ghi cả chất lượng lẫn chi phí, độ trễ:

| Cấu hình | Recall@5 | MRR | Faithfulness | p95 | Chi phí/câu |
|---|---|---|---|---|---|
| Baseline: 500 token, vector | *đo* | *đo* | *đo* | *đo* | *đo* |
| + hybrid | | | | | |
| + reranker | | | | | |

## 6.7 Dự án: Knowledge API

| Endpoint | Hành vi |
|---|---|
| `POST /documents` | Kiểm tra loại và kích thước, lưu, trả `202` |
| `GET /documents/{id}` | Trạng thái ingestion |
| `POST /search` | Trả chunk và điểm, để debug |
| `POST /answer` | Trả lời, trích dẫn, hoặc "không đủ thông tin" |
| `DELETE /documents/{id}` | Xóa toàn bộ dữ liệu dẫn xuất |

Test bắt buộc: hai tenant có tài liệu gần giống nhau; tenant A hỏi đúng câu chữ trong tài liệu của B và không nhận được gì, cả ở `/search`, `/answer`, cache và khi đoán `document_id` (trả 404, không phải 403, để không lộ sự tồn tại).

## Tự kiểm tra

<details markdown>
<summary>Recall@5 = 0,9 nhưng câu trả lời vẫn sai nhiều. Xem ở đâu?</summary>

Retrieval ổn, nên lỗi ở generation: quá nhiều chunk nhiễu, chunk mất ngữ cảnh, prompt chưa cho phép nói "không biết", hoặc các nguồn mâu thuẫn. Đo faithfulness và đọc trực tiếp những ca sai.

</details>

<details markdown>
<summary>Vì sao dùng RRF thay vì cộng điểm BM25 với cosine?</summary>

Hai thang điểm khác nhau: BM25 không có chặn trên, cosine nằm trong [-1, 1]. RRF chỉ dùng thứ hạng nên không cần chuẩn hóa.

</details>

**Tài liệu:** [pgvector](https://github.com/pgvector/pgvector) · [PostgreSQL full-text search](https://www.postgresql.org/docs/current/textsearch.html) · [Row Level Security](https://www.postgresql.org/docs/current/ddl-rowsecurity.html)
