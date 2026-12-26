# Tổng quan và cách học

Tài liệu chi tiết cho [lộ trình 7 tuần](checklist.md), dành cho Software Engineer muốn nắm vững kiến thức **Applied AI, AI Agent và AI Automation**.

> **Nguyên tắc:** hiểu nguyên lý → tự viết bản tối giản → dùng framework → đọc source → đo lường → triển khai.

## Lộ trình

```mermaid
flowchart LR
    A["Tuần 1: Python, LLM, API"] --> B["Tuần 2: Context, agent loop"]
    B --> C["Tuần 3: RAG"]
    C --> D["Tuần 4: LangGraph"]
    D --> E["Tuần 5: MCP, multi-agent"]
    E --> F["Tuần 6: Automation"]
    F --> G["Tuần 7: Security, eval, ops"]
    G --> H["Docker, CI/CD, ôn tập"]
```

| Tuần | Chương | Bạn làm được |
|---|---|---|
| 1 | [1. Python cho AI](01-python.md) | Gọi song song có giới hạn, stream qua SSE |
| 1 | [2. LLM fundamentals](02-llm-fundamentals.md) | Giải thích model hoạt động và sai ở đâu |
| 1 | [3. LLM API](03-llm-api.md) | Model gateway có retry, fallback, budget |
| 2 | [4. Context engineering](04-context-engineering.md) | Quyết định model thấy gì |
| 2 | [5. Tool calling và agent loop](05-agent-loop.md) | Agent không cần framework |
| 3 | [6. RAG](06-rag.md) | Trả lời có trích dẫn và phân quyền |
| 4 | [7. LangGraph](07-langgraph.md) | Agent dừng, chờ duyệt, chạy tiếp |
| 5 | [8. MCP](08-mcp.md) | Server, client, gateway |
| 5 | [9. Multi-agent và harness](09-multi-agent-harness.md) | Biết khi nào nên và không nên tách agent |
| 6 | [10. Automation](10-automation.md) | Workflow hóa đơn chống trùng |
| 7 | [11. Security](11-security.md) | An toàn cả khi model bị lừa |
| 7 | [12. Evaluation](12-evaluation.md) | Chứng minh thay đổi là tốt hơn |
| 7 | [13. Observability](13-observability.md) | Tìm nguyên nhân lỗi, chịu được sự cố |
| 7+ | [14. Docker và CI/CD](14-docker-cicd.md) | Đóng gói, kiểm tra tự động, phát hành, rollback |
| Cuối | [15. Ôn tập 22 câu hỏi](15-review.md) | Tự kiểm tra toàn bộ kiến thức |

Tra cứu nhanh: [Thuật ngữ và tài liệu](glossary.md).

## Cách học mỗi chương

1. Đọc phần **Tự kiểm tra** trước. Trả lời được hết thì chuyển sang phần thực hành.
2. Đọc nội dung, rồi **gõ lại và chạy** code. Khối code có tên file là chương trình hoàn chỉnh; khối không có tên file là đoạn minh họa.
3. Làm phần **Thực hành**, gồm cả việc cố ý làm hỏng.
4. Đánh dấu tiến độ ở [checklist](checklist.md). Dấu tích được lưu trong trình duyệt của bạn.

## Cài đặt để chạy code

Cần Python 3.12 trở lên và [uv](https://docs.astral.sh/uv/).

```bash
uv init --bare --python 3.12 ai-lab && cd ai-lab
uv add pydantic pydantic-settings httpx fastapi uvicorn tiktoken anthropic openai \
       langchain langgraph langgraph-checkpoint-sqlite mcp "pyjwt[crypto]" pytest pytest-asyncio
printf '\n[tool.pytest.ini_options]\nasyncio_mode = "auto"\npythonpath = ["."]\n' >> pyproject.toml
uv run pytest
```

## Phiên bản

Nội dung viết tháng 12/2026, đối chiếu với LangChain 1.7, LangGraph 1.3, MCP Python SDK 2.4, spec MCP 2026-07-28 và OWASP LLM Top 10 2026. Lĩnh vực này thay đổi nhanh: khi code không chạy, kiểm tra phiên bản thư viện trước.
