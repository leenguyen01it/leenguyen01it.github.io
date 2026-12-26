# 15. Ôn tập: 22 câu hỏi tổng hợp

> Hãy tự trả lời trước khi mở đáp án. Mỗi đáp án là bản tóm tắt, liên kết ở cuối dẫn tới chương giải thích đầy đủ. Câu trả lời tốt luôn nêu được **đánh đổi**.

## Agent cơ bản

<details markdown>
<summary><strong>1. Agent khác chatbot và workflow như thế nào?</strong></summary>

Chatbot trả lời bằng văn bản. Workflow có các bước do **code** định trước. Agent để **model** chọn bước tiếp theo trong vòng lặp có tool và điều kiện dừng. Agent linh hoạt hơn, nhưng khó đoán, đắt và khó test hơn, nên quy trình đã biết trước thì dùng workflow. → [Chương 5](05-agent-loop.md)

</details>

<details markdown>
<summary><strong>2. LLM gọi tool thực sự bằng cơ chế nào? Ai thực thi?</strong></summary>

Schema của tool nằm trong context. Model sinh ra token biểu diễn tên tool và tham số kèm call ID. Runtime parse, validate, kiểm tra quyền, thực thi, rồi gửi kết quả lại với đúng call ID. Model không chạy gì cả. → [Chương 5](05-agent-loop.md)

</details>

<details markdown>
<summary><strong>3. Structured output khác tool calling ra sao?</strong></summary>

Cùng dựa trên schema, khác mục đích. Structured output định dạng câu trả lời cuối. Tool calling yêu cầu hành động, và vòng lặp tiếp tục sau khi có kết quả. Cả hai chỉ bảo đảm hình dạng, không bảo đảm đúng nghiệp vụ. → [Chương 3](03-llm-api.md)

</details>

<details markdown>
<summary><strong>4. Context engineering khác prompt engineering thế nào?</strong></summary>

Prompt engineering là câu chữ của chỉ dẫn. Context engineering quản lý toàn bộ token ở mỗi bước: lịch sử, tài liệu, tool schema, kết quả, memory, và cả việc bỏ gì, nén gì, ai được thấy gì. → [Chương 4](04-context-engineering.md)

</details>

<details markdown>
<summary><strong>5. Khi context quá dài, chọn và nén thông tin thế nào?</strong></summary>

Theo thứ tự ít mất mát nhất: không đưa dữ liệu thừa vào; offload kết quả lớn và giữ ID; xóa tool result cũ; tóm tắt có cấu trúc và giữ nguyên các lượt gần; tách subagent. Không cắt giữa cặp tool call và result. Kiểm tra bằng eval rằng dữ kiện quan trọng còn sau khi nén. → [Chương 4](04-context-engineering.md)

</details>

## RAG

<details markdown>
<summary><strong>6. RAG khác fine-tuning? Khi nào dùng SQL thay vì RAG?</strong></summary>

RAG đưa **kiến thức** vào lúc chạy: cập nhật, trích dẫn và phân quyền được. Fine-tuning đổi **hành vi** của model. SQL dùng cho dữ liệu có cấu trúc cần chính xác: đếm, tổng, trạng thái hiện tại. RAG chỉ thấy top-k đoạn nên không tổng hợp đúng được. → [Chương 6](06-rag.md)

</details>

<details markdown>
<summary><strong>7. Hybrid search, reranking, Recall@k hoạt động ra sao?</strong></summary>

Hybrid chạy song song keyword (mạnh với mã, tên riêng) và vector (mạnh với diễn đạt khác), gộp bằng RRF theo thứ hạng. Reranker là cross-encoder đọc cặp câu hỏi và đoạn, chấm lại top 20-50. Recall@k là phần tài liệu đúng nằm trong top k; nó là trần cho chất lượng câu trả lời, vì model không thể dùng thứ không truy xuất được. → [Chương 6](06-rag.md)

</details>

## Orchestration

<details markdown>
<summary><strong>8. LangGraph state reducer và checkpoint giải quyết vấn đề gì?</strong></summary>

Reducer định nghĩa cách gộp nhiều cập nhật vào một key, nhất là khi các nhánh chạy song song. Checkpoint lưu state sau mỗi superstep theo thread, để chạy tiếp sau crash hoặc sau khi chờ người duyệt. → [Chương 7](07-langgraph.md)

</details>

<details markdown>
<summary><strong>9. Resume có thể gây side effect trùng lặp như thế nào?</strong></summary>

Hai đường. Một: node chạy lại từ đầu khi resume từ interrupt, nên side effect đặt trước interrupt lặp lại. Hai: process chết sau khi API thành công nhưng trước khi ghi checkpoint. Cách xử lý: tách side effect ra node riêng, dùng idempotency key ổn định và ràng buộc UNIQUE. → [Chương 7](07-langgraph.md)

</details>

<details markdown>
<summary><strong>10. Khi nào multi-agent làm hệ thống kém hơn?</strong></summary>

Khi các bước phụ thuộc chặt, thông tin mất lúc bàn giao, hoặc các agent quyết định mâu thuẫn. Token, độ trễ và độ khó debug đều tăng. Chỉ tách khi cần cách ly context, song song thật sự hoặc khác quyền, và chứng minh bằng cùng bộ eval. → [Chương 9](09-multi-agent-harness.md)

</details>

<details markdown>
<summary><strong>11. Subagent trả kết quả về supervisor bằng cách nào?</strong></summary>

Supervisor gọi subagent như một tool. Runtime chạy vòng lặp con với context riêng, rồi đặt kết quả cuối, có schema gồm status, tóm tắt và ID bằng chứng, vào tool result cùng call ID. Timeout và lỗi cũng là kết quả, để supervisor xử lý được phần thiếu. → [Chương 9](09-multi-agent-harness.md)

</details>

<details markdown>
<summary><strong>12. MCP khác REST và A2A ở mục đích nào?</strong></summary>

REST là kiểu API chung giữa các hệ thống. MCP chuẩn hóa cách ứng dụng AI khám phá và gọi tool, đọc resource; thường bọc REST có sẵn. A2A để các agent độc lập giao việc cho nhau. Lưu ý: spec MCP 2026-07-28 đã bỏ handshake `initialize` và session, chuyển sang stateless. → [Chương 8](08-mcp.md)

</details>

<details markdown>
<summary><strong>13. Agent harness gồm những trách nhiệm gì?</strong></summary>

Mọi thứ quanh model: lắp context, memory, theo dõi task, tool gateway, policy và approval, sandbox, checkpoint, budget và điều kiện dừng, event cho trace và UI. Phần lớn độ tin cậy của agent đến từ đây. → [Chương 9](09-multi-agent-harness.md)

</details>

## Production

<details markdown>
<summary><strong>14. Làm sao chống prompt injection và kiểm soát tool permission?</strong></summary>

Giả định model sẽ bị lừa. Prompt và bộ lọc chỉ giảm xác suất. Kiểm soát thật: quyền kiểm tra trong code theo người dùng, mặc định từ chối, approval gắn hash tham số cho hành động ghi, chặn egress, và không để một agent vừa đọc nội dung lạ, vừa có dữ liệu riêng, vừa gửi ra ngoài được. Test bằng model giả lập luôn làm điều xấu. → [Chương 11](11-security.md)

</details>

<details markdown>
<summary><strong>15. Làm sao bảo đảm tenant A không truy xuất tài liệu tenant B?</strong></summary>

Tenant lấy từ token đã xác minh, không từ model. Lọc trong truy vấn trước khi dữ liệu vào context. Thêm Row Level Security làm lớp hai. Cache, thread ID, object storage và job nền đều gắn tenant. Có test tự động với tài liệu gần giống nhau ở hai tenant. → [Chương 6](06-rag.md), [Chương 11](11-security.md)

</details>

<details markdown>
<summary><strong>16. Đánh giá agent không tất định bằng cách nào?</strong></summary>

Mỗi ca chạy nhiều lần; chấm trạng thái cuối, tool, tham số bằng code; judge đã hiệu chỉnh với nhãn người cho phần ngôn ngữ. Báo cáo tỷ lệ kèm khoảng tin cậy, so theo cặp với baseline. Vi phạm an toàn có ngưỡng 0. → [Chương 12](12-evaluation.md)

</details>

<details markdown>
<summary><strong>17. Thiết kế retry, timeout, idempotency cho thao tác tạo đơn hàng?</strong></summary>

1. Sinh idempotency key ổn định và **lưu ý định** trước khi gọi.
2. Gọi với timeout. Lỗi 4xx nghiệp vụ thì dừng.
3. Timeout nghĩa là **không rõ kết quả**: thử lại bằng cùng key, có backoff và jitter, trong deadline.
4. Bên nhận có UNIQUE trên key và trả lại kết quả cũ. Cùng key khác payload thì trả lỗi.
5. Nếu bên nhận không hỗ trợ key: tra cứu theo mã tham chiếu trước khi thử lại.
6. Reconciliation định kỳ.

→ [Chương 5](05-agent-loop.md), [Chương 10](10-automation.md)

</details>

<details markdown>
<summary><strong>18. Theo dõi cost/task, latency và chất lượng ra sao?</strong></summary>

Trace mỗi run, mỗi lần gọi model là một span có token, model và prompt version. Chi phí cộng theo run, chia cho số task **thành công**. Latency theo p50/p95 và TTFT. Chất lượng bằng eval offline trước phát hành, lấy mẫu online và phản hồi người dùng sau đó. → [Chương 13](13-observability.md)

</details>

<details markdown>
<summary><strong>19. Khi nào dùng n8n, khi nào dùng code hoặc durable workflow?</strong></summary>

n8n để nối SaaS với logic đơn giản và người vận hành tự sửa. Code khi cần test, logic phức tạp, lượng lớn. Durable workflow khi quy trình dài ngày, nhiều bước ghi, phải sống qua crash. Kết hợp được: n8n nhận trigger, gọi AI service viết bằng code. Lưu ý license khi nhúng n8n. → [Chương 10](10-automation.md)

</details>

<details markdown>
<summary><strong>20. Làm sao chứng minh automation đem lại ROI?</strong></summary>

Đo baseline **trước** khi làm: số ca, phút/ca, tỷ lệ lỗi. Chạy thử có nhóm so sánh hoặc chạy song song. Tính cả chi phí model, hạ tầng, bảo trì và thời gian người kiểm tra. Trình bày giả định và khoảng dao động; tách tiền thật tiết kiệm được với thời gian được giải phóng. → [Chương 10](10-automation.md)

</details>

<details markdown>
<summary><strong>21. Đóng gói một agent service bằng Docker thế nào cho đúng?</strong></summary>

Multi-stage, cài dependency từ lockfile trước khi copy source, chạy non-root, `CMD` dạng mảng để nhận `SIGTERM`, tách liveness và readiness, không có secret trong image. Tool chạy code do model sinh ra ở container riêng, không mạng. → [Chương 14](14-docker-cicd.md)

</details>

<details markdown>
<summary><strong>22. Pipeline CI/CD cho hệ thống AI gồm những gì?</strong></summary>

PR chạy lint, type check, test với model giả lập và eval nhỏ khi đổi prompt. Merge thì build **một** image gắn commit SHA, deploy staging, chạy smoke test và eval đầy đủ, rồi đưa đúng image đó lên production qua canary. Migration theo expand/contract. Rollback gồm cả prompt, model và index. → [Chương 14](14-docker-cicd.md)

</details>

## Bài tập thiết kế hệ thống

**"Thiết kế trợ lý CSKH cho 100 doanh nghiệp."** Đi theo khung:

1. **Làm rõ:** quy mô, kênh, hành động nào được ghi, dữ liệu nhạy cảm, SLO.
2. **Phương án đơn giản nhất** và vì sao chưa đủ.
3. **Vẽ luồng:** kênh → API → queue → runtime → tool, knowledge → approval.
4. **Đi sâu:** cách ly tenant, idempotency, giới hạn chi phí theo tenant.
5. **Hỏng thì sao:** provider chết, tool chậm, model sai.
6. **Đo:** eval, trace, chuyển cho người.
7. **Đánh đổi** và điều gì khiến bạn đổi thiết kế.
