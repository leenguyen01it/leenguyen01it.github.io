# Checklist kiến thức

Đánh dấu mục bạn đã **tự giải thích được**, không chỉ đã đọc. Dấu tích được lưu trong trình duyệt này.

## Tuần 1 — Python và LLM fundamentals (48h)

[Mở bài học](01-python.md)

### Python cho AI engineering (16h)
- [ ] Type hints: Protocol, TypedDict, Generic, Union, type narrowing.
- [ ] Pydantic: schema, validation, serialization, nested model, settings.
- [ ] Asyncio: coroutine, event loop, task, gather, TaskGroup, semaphore, cancellation, timeout.
- [ ] Phân biệt I/O-bound và CPU-bound; thread/process; tránh blocking event loop.
- [ ] Context manager, decorator, generator, async generator, dependency injection.
- [ ] uv, pyproject.toml, lockfile, virtual environment, pytest, Ruff, logging.
- [ ] FastAPI: dependency, lifespan, streaming SSE, exception handler, async HTTP client.

### LLM fundamentals (16h)
- [ ] Tokenization, vocabulary, token budget; thử đếm token với tokenizer phù hợp.
- [ ] Embedding, vector, cosine similarity, dot product.
- [ ] Transformer, self-attention, positional encoding, autoregressive decoding, KV cache ở mức khái niệm.
- [ ] Pretraining, instruction tuning, preference optimization; phân biệt inference và training.
- [ ] Sampling: temperature, top-p, giới hạn đầu ra; hiểu tính bất định.
- [ ] Context window, hallucination, knowledge cutoff, multimodal, reasoning models.
- [ ] Fine-tuning, LoRA, quantization: biết khi nào cần, chưa cần tự huấn luyện.
- [ ] Đánh đổi chất lượng, độ trễ, chi phí, quyền riêng tư giữa các model.

### LLM API (16h)
- [ ] Message roles, instruction hierarchy, response lifecycle, usage metadata.
- [ ] Streaming, cancellation, rate limits, retry có exponential backoff và jitter.
- [ ] Structured output và JSON Schema; kiểm tra schema và quy tắc nghiệp vụ riêng.
- [ ] Provider adapter, model routing, fallback có điều kiện, budget, caching.
- [ ] Phân biệt lỗi provider, lỗi mạng, lỗi validation và refusal.

**Thực hành:** ModelGateway với hai provider adapter, mock provider, streaming, timeout, thống kê token, test lỗi. Không hard-code API key.

**Tự kiểm tra:** Vì sao async không đồng nghĩa với chạy song song CPU? Vì sao JSON hợp lệ chưa chắc đúng nghiệp vụ? Khi nào retry làm tăng chi phí?

## Tuần 2 — Context engineering và Agent Loop (48h)

[Mở bài học](04-context-engineering.md)

### Context engineering (16h)
- [ ] System instructions, few-shot examples, prompt templates, versioning.
- [ ] Context assembly: instruction, user request, history, retrieved evidence, tool schema, tool result.
- [ ] Context selection, truncation, summarization, compaction, token budgeting.
- [ ] Short-term memory, long-term memory, episodic và semantic memory; TTL, provenance, consent.
- [ ] Context isolation giữa tenant, user, session và subagent.
- [ ] Phân biệt dữ liệu không đáng tin với instruction; không đưa secret vào prompt.
- [ ] Prompt regression tests; đo hiệu quả thay vì tối ưu bằng cảm tính.

### Tool calling (12h)
- [ ] Tool schema, description, arguments, call ID, result correlation.
- [ ] Tool registry, discovery, adapter, typed input/output, error contract.
- [ ] Parallel tool calls, dependency giữa tool, timeout, cancellation.
- [ ] Read-only vs write tools; authorization phía server, confirmation, idempotency key.
- [ ] Không tin tham số do LLM sinh; validate và kiểm tra quyền trước khi thực thi.

### Agent runtime (20h)
- [ ] Vòng lặp: model → tool request → policy → execution → result → model.
- [ ] State, termination condition, max steps, deadline, token/cost budget.
- [ ] Event streaming, state transitions, retry, checkpoint và resume.
- [ ] Deterministic workflow vs autonomous agent; ưu tiên workflow khi quy trình cố định.
- [ ] Routing, prompt chaining, parallelization, ReAct, plan-and-execute, evaluator-optimizer.
- [ ] Human-in-the-loop: interrupt, approval, reject, edit, resume.
- [ ] Xử lý tool lỗi, output quá dài, loop vô hạn, duplicate side effects.

**Thực hành:** Viết agent loop không dùng framework, có tool tra cứu đơn hàng giả lập, tool tạo ticket cần phê duyệt, max steps, log và test.

**Tự kiểm tra:** Ai thực thi tool? Tool result được gắn với call nào? Làm sao tránh tạo hai ticket khi retry?

## Tuần 3 — RAG & Knowledge Engineering (48h)

[Mở bài học](06-rag.md)

### Ingestion (12h)
- [ ] PDF, DOCX, HTML, CSV, OCR; bảng biểu, layout, encoding tiếng Việt.
- [ ] Cleaning, deduplication, document ID, checksum, version, incremental indexing.
- [ ] Fixed-size, recursive, semantic, parent-child chunking; overlap và metadata.
- [ ] Embedding model selection, dimension, batch, normalization, multilingual retrieval.
- [ ] Pipeline bất đồng bộ; trạng thái ingestion, retry, dead-letter, reindex và delete.

### Retrieval (16h)
- [ ] PostgreSQL + pgvector: vector type, distance operators, HNSW/IVFFlat, exact vs approximate search.
- [ ] Keyword/BM25, semantic search, hybrid search, reciprocal rank fusion.
- [ ] Metadata filters, tenant filters, document ACL trước khi đưa dữ liệu vào context.
- [ ] Query rewriting, multi-query, reranking, top-k, relevance threshold.
- [ ] Citation mapping đến document/chunk/page; xử lý không đủ bằng chứng.
- [ ] Phân biệt RAG với SQL/tool calling; dữ liệu giao dịch nên truy vấn nguồn có thẩm quyền.

### Evaluation (12h)
- [ ] Golden dataset gồm câu hỏi, tài liệu đúng, câu trả lời kỳ vọng.
- [ ] Recall@k, Precision@k, MRR, nDCG; faithfulness, answer relevance, citation correctness.
- [ ] Kiểm thử tiếng Việt, câu hỏi mơ hồ, không có đáp án, tài liệu mâu thuẫn, quyền truy cập.
- [ ] So sánh chunk size, embedding, hybrid, reranker theo chất lượng và chi phí.

### Dự án (8h)
- [ ] Knowledge API: upload, index, search, answer, delete.
- [ ] Trả lời có nguồn, không suy diễn khi thiếu dữ liệu.
- [ ] Kiểm thử hai tenant không đọc được dữ liệu của nhau.

**Đầu ra:** Knowledge Engine; bộ 30–50 câu hỏi đánh giá ban đầu.

## Tuần 4 — LangChain, LangGraph và orchestration (48h)

[Mở bài học](07-langgraph.md)

### LangChain (12h)
- [ ] Model abstraction, messages, tools, structured output.
- [ ] Agent creation, middleware, runtime context, tool/model interception.
- [ ] Streaming và callbacks/tracing; phân biệt abstraction với provider API.
- [ ] Đọc source đường đi từ agent invocation tới model và tool execution.

### LangGraph (24h)
- [ ] State schema, node, edge, conditional edge, START/END.
- [ ] Reducer, state update, message accumulation, conflict khi chạy song song.
- [ ] Graph compilation, invocation, streaming events, routing.
- [ ] Checkpointer, thread ID, persistence, durable execution.
- [ ] Interrupt/resume, human approval, replay; hiểu node có thể chạy lại.
- [ ] Subgraph, state boundary, parent/child state, parallel fan-out/fan-in.
- [ ] Retry policy, timeout, error recovery, recursion limit.
- [ ] Phân biệt checkpoint với long-term store; không xem checkpoint là bảo đảm exactly-once.

### Thực hành (12h)
- [ ] Chuyển agent tuần 2 sang graph có router, retrieval, tool execution và approval.
- [ ] Restart process giữa chừng và resume từ checkpoint.
- [ ] Test lỗi tool, timeout, state merge và side effects trùng lặp.

**Đầu ra:** Agent Runtime có state và khả năng phục hồi.

## Tuần 5 — MCP, Multi-Agent, Agent Harness (48h)

[Mở bài học](08-mcp.md)

### MCP (16h)
- [ ] Host, client, server; lifecycle (`initialize` ở bản cũ, stateless từ 2026-07-28), capability negotiation.
- [ ] JSON-RPC 2.0: request, response, notification, error, ID.
- [ ] Tools, resources, prompts; discovery và invocation.
- [ ] stdio và Streamable HTTP; session, transport, connection lifecycle.
- [ ] Authentication/authorization theo transport và phiên bản giao thức; OAuth, scopes, token audience.
- [ ] Tool metadata, input/output schema, error handling.
- [ ] Trust boundary, server allowlist, prompt injection từ tool result, không chuyển tiếp token tùy tiện.
- [ ] Viết MCP server và client, kiểm thử bằng MCP Inspector.

### Multi-Agent (12h)
- [ ] Supervisor, subagent-as-tool, handoff, router, parallel specialists.
- [ ] Message passing, shared state, isolated context, task/result contract.
- [ ] Correlation ID, delegation, completion, cancellation, timeout.
- [ ] Phân quyền riêng cho agent; không tự mở rộng quyền khi delegate.
- [ ] So sánh single agent, workflow và multi-agent bằng cùng bộ eval.
- [ ] Tìm hiểu A2A ở mức giao thức liên tác giữa agent khi có nhu cầu; phân biệt với MCP.

### Agent Harness (20h)
- [ ] Runtime vs harness vs model; thuật ngữ có thể khác nhau giữa framework.
- [ ] Context builder, memory manager, planning, task tracking.
- [ ] Tool registry/gateway, policy engine, permission, approval.
- [ ] Execution environment, sandbox, giới hạn filesystem/network/process.
- [ ] Checkpoint, recovery, budget, stop conditions, event bus.
- [ ] Skills/capability packages, versioning, configuration, evaluation hooks.
- [ ] Nghiên cứu Deep Agents hoặc một harness hiện có; chỉ custom phần cần thiết.

**Thực hành:** MCP gateway kết nối CRM giả lập, supervisor điều phối hai subagent, policy kiểm soát write action. So sánh với single agent.

## Tuần 6 — AI Automation & Enterprise Integration (48h)

[Mở bài học](10-automation.md)

### n8n (16h)
- [ ] Trigger, action, webhook, schedule, expressions, JSON mapping.
- [ ] HTTP Request, pagination, branching, loop, merge, sub-workflow.
- [ ] Credential management, error workflow, retry, execution history.
- [ ] Human approval, callback, timeout, queue mode, worker, self-hosting.
- [ ] AI nodes vs deterministic nodes; khi nào gọi AI service riêng.
- [ ] Version control/export workflow; kiểm tra điều khoản license trước khi nhúng hoặc bán lại n8n.

### Integration engineering (16h)
- [ ] REST, webhook signature, OAuth refresh, rate limits, pagination.
- [ ] Event-driven architecture, producer/consumer, at-least-once delivery.
- [ ] Idempotency, deduplication, outbox, dead-letter queue, reconciliation.
- [ ] Mapping schema giữa hệ thống, connector interface, credential rotation.
- [ ] CRM: lead, contact, ticket; ERP: invoice, purchase order, inventory.
- [ ] HRM: employee, leave, policy; MES: work order, downtime, quality, OEE.
- [ ] Zalo OA, email, spreadsheet: permission và API constraints.

### Business process (8h)
- [ ] AS-IS/TO-BE, BPMN: event, task, gateway, swimlane.
- [ ] SOP, business rules, exception path, approval matrix, SLA.
- [ ] Xác định dữ liệu đầu vào, chủ sở hữu, quyền, điểm nghẽn, tiêu chí nghiệm thu.
- [ ] ROI = (lợi ích đo được - chi phí) / chi phí; tính cả vận hành và kiểm tra của con người.

### Dự án (8h)
- [ ] Email → OCR → structured extraction → validate → approval → ERP giả lập.
- [ ] Chống xử lý trùng hóa đơn; lưu audit và xử lý lỗi.
- [ ] Đo thời gian xử lý, tỷ lệ lỗi và chi phí mỗi hóa đơn.

## Tuần 7 — Security, Evaluation, Observability (48h)

[Mở bài học](11-security.md)

### Security & governance (16h)
- [ ] Threat modeling: prompt injection trực tiếp/gián tiếp, data exfiltration, excessive agency.
- [ ] Least privilege, RBAC/ABAC, tenant isolation, document ACL.
- [ ] OAuth 2.0, OIDC, JWT verification, Keycloak; phân biệt authentication/authorization.
- [ ] Server-side authorization cho mọi tool; không dùng prompt làm ranh giới bảo mật.
- [ ] Secrets manager, encryption, redaction, retention, audit log.
- [ ] Sandbox, egress allowlist, SSRF protection, input validation.
- [ ] Human approval cho hành động có hậu quả; ràng buộc approval với đúng tham số.
- [ ] Kiểm thử cross-tenant access, injection, tool escalation, replay.

### Evaluation (16h)
- [ ] Golden dataset, baseline, offline/online eval, regression gate.
- [ ] Deterministic assertions, human review, LLM-as-judge; hiệu chỉnh judge bằng nhãn người.
- [ ] Task success, tool selection, argument correctness, trajectory, groundedness.
- [ ] Safety violation, approval bypass, cost/task, p50/p95 latency.
- [ ] Test normal, edge, adversarial, unavailable tool, partial failure.
- [ ] So sánh model/prompt/graph version; lưu dataset và config tái lập được.

### Observability & reliability (16h)
- [ ] Trace, span, correlation ID, structured logs, metrics.
- [ ] OpenTelemetry; Langfuse hoặc LangSmith cho trace LLM.
- [ ] Token usage, cost, latency, error rate, queue depth, tool failure.
- [ ] Timeout, backoff, circuit breaker, concurrency limit, backpressure.
- [ ] SLO, alerting, incident runbook, rollback, graceful shutdown.
- [ ] Không ghi secret hoặc dữ liệu nhạy cảm vào trace.

**Đầu ra:** Eval suite, dashboard, threat model, runbook và test report.

## Docker và CI/CD

[Mở bài học](14-docker-cicd.md)

### Docker

- [ ] Image, layer, container, volume, registry; phân biệt tag và digest.
- [ ] Dockerfile multi-stage, non-root, layer cache, exec form, `.dockerignore`.
- [ ] Healthcheck, liveness và readiness, graceful shutdown.
- [ ] Compose: mạng nội bộ, `depends_on`, volume, giới hạn tài nguyên.
- [ ] Gỡ lỗi container; cô lập tool chạy code không tin cậy.

### CI/CD

- [ ] Phân biệt integration, delivery, deployment; build một lần, deploy nhiều nơi.
- [ ] GitHub Actions: job, service, cache, environment, `permissions` tối thiểu.
- [ ] Bảo mật pipeline: pin action, OIDC, pull request từ fork.
- [ ] Test với model giả lập và eval gate trong CI.
- [ ] Rolling, blue-green, canary; migration expand/contract; rollback.
- [ ] Reverse proxy cho SSE, TLS, backup và diễn tập restore.
