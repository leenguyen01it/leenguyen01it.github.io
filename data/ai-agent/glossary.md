# Thuật ngữ và tài liệu

## Thuật ngữ

| Thuật ngữ | Nghĩa ngắn gọn |
|---|---|
| A2A | Giao thức để các agent độc lập phối hợp |
| ABAC / RBAC | Phân quyền theo thuộc tính / theo vai trò |
| ACL | Danh sách ai được truy cập tài nguyên |
| ADR | Bản ghi một quyết định kiến trúc và lý do |
| Agent loop | Vòng lặp model → tool → kết quả → model |
| At-least-once | Message được giao ít nhất một lần, có thể trùng |
| Backpressure | Báo ngược để giảm tốc khi quá tải |
| BM25 | Thuật toán xếp hạng keyword có xét độ hiếm của từ và độ dài văn bản |
| Checkpoint | Ảnh chụp state để chạy tiếp |
| Chunk | Đoạn tài liệu, đơn vị truy xuất trong RAG |
| Compaction | Thay lịch sử dài bằng bản tóm tắt |
| Correlation ID | Mã nối các log và trace của cùng một yêu cầu |
| DLQ | Nơi chứa message xử lý lỗi nhiều lần |
| Egress | Lưu lượng đi ra ngoài hệ thống |
| Embedding | Vector biểu diễn ngữ nghĩa |
| Faithfulness / groundedness | Mức câu trả lời được nguồn ủng hộ |
| Golden dataset | Bộ ca kiểm thử có nhãn đáng tin |
| Hallucination | Nội dung nghe hợp lý nhưng không có căn cứ |
| Harness | Hệ thống bọc quanh model để nó làm việc |
| HNSW / IVFFlat | Hai loại index tìm vector gần đúng |
| Idempotent | Làm nhiều lần cho cùng kết quả như một lần |
| Inference | Chạy model đã huấn luyện |
| KV cache | Lưu Key/Value để không tính lại khi sinh token |
| LoRA | Fine-tune bằng ma trận hạng thấp |
| MCP | Giao thức nối ứng dụng AI với tool và dữ liệu |
| OIDC | Lớp xác thực danh tính trên OAuth 2.0 |
| Outbox | Ghi message cùng transaction với dữ liệu, gửi sau |
| p95 | Mức mà 95% giá trị nhỏ hơn hoặc bằng |
| Prompt injection | Dữ liệu chứa chỉ dẫn khiến model làm sai ý |
| Provenance | Nguồn gốc của một thông tin |
| RAG | Truy xuất tài liệu rồi sinh câu trả lời dựa trên đó |
| Reducer | Hàm gộp cập nhật vào state |
| Reranker | Model chấm lại thứ tự kết quả tìm kiếm |
| RLS | Phân quyền theo dòng trong PostgreSQL |
| RRF | Gộp nhiều bảng xếp hạng theo thứ hạng |
| Side effect | Thay đổi ra bên ngoài: ghi DB, gửi email |
| SLI / SLO | Số đo / mục tiêu dịch vụ |
| SSE | Stream một chiều từ server qua HTTP |
| SSRF | Lừa server gọi tới địa chỉ nội bộ |
| Span / trace | Một thao tác / toàn bộ cây thao tác của một yêu cầu |
| Token | Đơn vị văn bản của model |
| TTFT | Thời gian tới token đầu tiên |

## Tài liệu chính thức

| Chủ đề | Liên kết |
|---|---|
| Python, asyncio | <https://docs.python.org/3/library/asyncio.html> |
| Pydantic | <https://docs.pydantic.dev/> |
| uv | <https://docs.astral.sh/uv/> |
| FastAPI | <https://fastapi.tiangolo.com/> |
| OpenAI API | <https://platform.openai.com/docs/> |
| Claude API | <https://platform.claude.com/docs/> |
| LLM Course | <https://huggingface.co/learn/llm-course> |
| LangChain, LangGraph, Deep Agents | <https://docs.langchain.com/> |
| MCP | <https://modelcontextprotocol.io/> |
| OpenAI Agents SDK | <https://openai.github.io/openai-agents-python/> |
| PostgreSQL | <https://www.postgresql.org/docs/> |
| pgvector | <https://github.com/pgvector/pgvector> |
| n8n | <https://docs.n8n.io/> |
| BPMN | <https://www.bpmn.org/> |
| NestJS | <https://docs.nestjs.com/> |
| Prisma | <https://www.prisma.io/docs/> |
| BullMQ | <https://docs.bullmq.io/> |
| Keycloak | <https://www.keycloak.org/documentation> |
| OWASP GenAI | <https://genai.owasp.org/> |
| Langfuse | <https://langfuse.com/docs> |
| OpenTelemetry | <https://opentelemetry.io/docs/> |
| Docker | <https://docs.docker.com/> |
| GitHub Actions | <https://docs.github.com/actions> |

## Tạm hoãn

Huấn luyện LLM từ đầu, CUDA, toán deep learning chuyên sâu, Kubernetes, Kafka, GraphRAG, fine-tuning nâng cao, nhiều agent framework cùng lúc. Chỉ học khi có bài toán chứng minh nhu cầu.
