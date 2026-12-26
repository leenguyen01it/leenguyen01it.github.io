# 2. LLM Fundamentals

> **Tuần 1 · 16 giờ.** Sau chương này bạn giải thích được LLM tạo văn bản ra sao, vì sao nó sai, và chọn model dựa trên đo lường.

## 2.1 LLM làm gì?

LLM nhận một dãy token và tính **phân phối xác suất của token kế tiếp**. Lặp lại nhiều lần thì thành văn bản.

```mermaid
flowchart LR
    A["Văn bản"] --> B["Tokenizer"]
    B --> C["Token ID"]
    C --> D["Embedding"]
    D --> E["N lớp Transformer"]
    E --> F["Logits: điểm cho mỗi token"]
    F --> G["Softmax và sampling"]
    G --> H["Token mới"]
    H -->|"nối vào input, lặp lại"| C
```

Hệ quả thực tế:

- Model **không tra cứu sự thật**. Nó tạo ra phần tiếp nối hợp lý.
- Model **không có trạng thái** giữa các lần gọi. "Nhớ" hội thoại là do ứng dụng gửi lại lịch sử.
- Model **không tự làm được gì**. Nó chỉ sinh token; code của bạn mới gọi API hoặc ghi database.

## 2.2 Tokenization

Token là mảnh văn bản trong một *vocabulary* cố định, thường là một phần của từ. Phần lớn tokenizer dùng biến thể của BPE (Byte Pair Encoding): bắt đầu từ byte, gộp dần các cặp hay xuất hiện.

```python
import tiktoken

enc = tiktoken.get_encoding("o200k_base")
for text in ["Tôi muốn tra cứu đơn hàng ngày hôm qua", "I want to look up yesterday's order"]:
    ids = enc.encode(text)
    print(len(ids), [enc.decode([i]) for i in ids])
```

Cần nhớ:

- Mỗi họ model có tokenizer riêng. `tiktoken` chỉ đúng cho model của OpenAI; model khác dùng API đếm token của nhà cung cấp.
- Tiếng Việt thường tốn nhiều token hơn tiếng Anh cho cùng nội dung, mức chênh tùy tokenizer. **Hãy đo trên dữ liệu của bạn**, đừng dùng quy tắc "4 ký tự = 1 token".
- Chuẩn hóa Unicode về **NFC**. Chữ "ế" có thể là một ký tự hoặc `e` cộng hai dấu; hai dạng nhìn giống nhau nhưng token hóa và so sánh chuỗi khác nhau.
- Model thấy token, không thấy chữ cái. Vì vậy đếm ký tự hay đảo chuỗi dễ sai; giao việc đó cho code.

**Token budget:**

```text
input (system + tool schema + lịch sử + tài liệu + câu hỏi) + output (gồm cả reasoning) ≤ context window
```

Tool schema cũng tốn token ở **mọi** lượt gọi.

## 2.3 Embedding

Embedding biến văn bản thành vector sao cho nội dung gần nghĩa nằm gần nhau.

- **Dot product:** `a · b = Σ aᵢbᵢ`
- **Cosine similarity:** `cos(a, b) = (a · b) / (‖a‖ ‖b‖)`, nằm trong [-1, 1], bỏ qua độ dài vector.
- Nếu vector đã chuẩn hóa độ dài 1 thì dot product **bằng** cosine, và xếp hạng theo khoảng cách L2 cũng cho cùng thứ tự.

```python
import math


def cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    return dot / (math.hypot(*a) * math.hypot(*b))


print(cosine([1, 0], [1, 1]))   # 0.707...
```

Cạm bẫy:

- "Gần nghĩa" không phải "đúng". "Được hoàn tiền" và "Không được hoàn tiền" có embedding rất gần.
- Mã như `INV-2026-0012` không có ngữ nghĩa, nên tìm bằng keyword.
- Không so sánh vector của hai model khác nhau. Đổi model thì phải index lại toàn bộ.
- Ngưỡng điểm (ví dụ 0,75) không chuyển được giữa các model.

*Embedding trong LLM* là vector đầu vào cho từng token. *Embedding model* cho RAG trả một vector cho cả đoạn. Cùng tên, khác vai trò.

## 2.4 Transformer

**Self-attention.** Mỗi token tạo ba vector: Query (tôi cần gì), Key (tôi có gì), Value (nội dung tôi mang).

```text
Attention(Q, K, V) = softmax(QKᵀ / √dₖ) · V
```

`QKᵀ` cho biết mỗi token nên chú ý tới token nào. Chia `√dₖ` để giá trị không quá lớn làm softmax bão hòa. *Multi-head* là làm việc này nhiều lần song song để học nhiều kiểu quan hệ.

- **Causal mask:** khi sinh văn bản, token chỉ nhìn được các token phía trước.
- **Positional encoding:** attention tự nó không biết thứ tự, nên phải đưa thông tin vị trí vào. Nhiều model hiện đại dùng RoPE.
- **Feed-forward, residual, normalization:** các phần còn lại của mỗi lớp.

**KV cache.** Khi sinh token thứ n+1, Key và Value của n token trước không đổi, nên lưu lại để không tính lại. Hệ quả:

| Pha | Việc | Ảnh hưởng |
|---|---|---|
| Prefill | Xử lý toàn bộ prompt, song song | Quyết định *time to first token* (TTFT) |
| Decode | Sinh từng token, tuần tự | Quyết định tốc độ token/giây |

**Prompt caching** của nhà cung cấp tái dùng kết quả prefill cho phần *đầu* prompt giống hệt nhau. Vì vậy đặt phần ổn định (instruction, tool schema) trước, phần thay đổi (câu hỏi, giờ hiện tại) sau. Đặt timestamp lên đầu system prompt là phá cache.

## 2.5 Model được tạo ra thế nào

1. **Pretraining:** dự đoán token kế tiếp trên lượng văn bản khổng lồ. Kết quả biết nhiều nhưng chỉ biết "viết tiếp".
2. **Instruction tuning (SFT):** học từ cặp chỉ dẫn và câu trả lời để làm theo yêu cầu.
3. **Preference optimization:** RLHF, DPO và các phương pháp tương tự, học từ so sánh câu nào tốt hơn.
4. **Reinforcement learning** với phần thưởng kiểm chứng được (toán, code), thường dùng cho reasoning model.

**Training** thay đổi weights. **Inference** dùng weights cố định. Gửi tài liệu trong prompt không làm model học gì lâu dài.

## 2.6 Sampling

| Tham số | Tác dụng |
|---|---|
| `temperature` | Chia logits cho T. T thấp: tập trung vào token xác suất cao. T cao: đa dạng hơn |
| `top_p` | Chỉ lấy mẫu trong nhóm token nhỏ nhất có tổng xác suất ≥ p |
| `max tokens` | Giới hạn cứng. Chạm giới hạn thì câu trả lời **bị cắt**, không được tóm gọn |

```python
import math


def softmax(logits: list[float], temperature: float) -> list[float]:
    scaled = [x / temperature for x in logits]
    peak = max(scaled)
    exps = [math.exp(x - peak) for x in scaled]
    return [x / sum(exps) for x in exps]


for t in (0.2, 1.0, 2.0):
    print(t, [round(p, 3) for p in softmax([2.0, 1.0, 0.1], t)])
```

- `temperature=0` **không** bảo đảm kết quả giống hệt nhau: phép tính số thực song song, batching và cập nhật hạ tầng đều gây khác biệt.
- `temperature` thấp không làm model đúng hơn. Nó có thể sai một cách ổn định.
- Nhiều model reasoning mới **không nhận** các tham số này. Ví dụ, [tài liệu Claude Opus 5.6](https://platform.claude.com/docs/en/models/opus-5-6/migration-guide) nói model từ chối tham số sampling và prefill. Adapter của bạn phải biết khả năng từng model.

## 2.7 Giới hạn cần thiết kế quanh nó

**Hallucination:** nội dung nghe hợp lý nhưng không có căn cứ. Giảm bằng cách cung cấp bằng chứng, cho phép trả lời "không đủ thông tin", yêu cầu trích dẫn, kiểm chứng bằng code. Không có cách loại bỏ hoàn toàn.

**Knowledge cutoff:** model không biết sự kiện sau thời điểm huấn luyện và không tự biết hôm nay là ngày mấy. Đưa ngày giờ và dữ liệu hiện hành vào context.

**Context window không phải bộ nhớ hoàn hảo:** context càng dài thì càng đắt, càng chậm, và thông tin quan trọng dễ bị lẫn giữa phần nhiễu. "Vừa cửa sổ" khác với "dùng tốt".

**Multimodal:** ảnh và âm thanh cũng thành token. Với hóa đơn chụp, model có thể đọc nhầm số; luôn kiểm tra chéo tổng tiền.

**Reasoning models:** sinh thêm phần suy luận trước khi trả lời. Tốt cho bài toán nhiều bước; tốn thời gian và token. Không cần cho phân loại đơn giản. Phần suy luận hiển thị không phải bằng chứng đáng tin về lý do thật sự.

## 2.8 Fine-tuning, LoRA, quantization

| Kỹ thuật | Là gì | Dùng khi |
|---|---|---|
| Prompt / few-shot | Hướng dẫn trong context | Luôn thử trước |
| RAG | Đưa kiến thức vào lúc chạy | Kiến thức thay đổi, cần trích dẫn, cần phân quyền |
| Fine-tuning | Huấn luyện tiếp trên dữ liệu riêng | Cần **hành vi, văn phong, định dạng** ổn định; có dữ liệu sạch và bộ eval |
| LoRA | Chỉ học ma trận hạng thấp `W + BA`, giữ nguyên W | Fine-tune ít bộ nhớ; nhiều adapter trên một model gốc |
| Quantization | Giảm số bit của weights (16 → 8 → 4) | Tự host với ít VRAM; đổi lại có thể giảm chất lượng |

Sai lầm phổ biến là fine-tune để "dạy" tài liệu công ty. Kiến thức đó không trích dẫn được, khó cập nhật, và không phân quyền được theo người dùng.

Ước lượng VRAM cho weights: `số tham số × số byte mỗi tham số`. Model 7 tỷ tham số ở 16 bit cần khoảng 14 GB, ở 4 bit khoảng 3,5 GB, chưa tính KV cache.

## 2.9 Chọn model

```mermaid
flowchart TD
    A["Xác định tác vụ và 30-50 ca test"] --> B{"Dữ liệu được phép gửi ra ngoài?"}
    B -->|"Không"| C["Model tự host hoặc vùng riêng"]
    B -->|"Có"| D["Chạy eval với model mạnh"]
    C --> D
    D --> E{"Đạt chất lượng?"}
    E -->|"Chưa"| F["Sửa context, tool, chia nhỏ tác vụ"]
    F --> D
    E -->|"Đạt"| G["Thử model nhỏ và rẻ hơn"]
    G --> H["Chọn model rẻ nhất vẫn đạt ngưỡng"]
```

Đánh đổi bốn chiều: **chất lượng, độ trễ, chi phí, quyền riêng tư**. Về quyền riêng tư, hãy đọc điều khoản: dữ liệu có dùng để train không, lưu bao lâu, xử lý ở vùng nào.

Chi phí nên tính trên **một tác vụ thành công**, không phải trên một triệu token. Model rẻ nhưng phải gọi lại ba lần có thể đắt hơn.

## Tự kiểm tra

<details markdown>
<summary>Vì sao cùng prompt mà hai lần chạy cho kết quả khác nhau?</summary>

Do lấy mẫu ngẫu nhiên từ phân phối, và do khác biệt số học khi chạy song song trên GPU. Một token khác sớm sẽ kéo theo cả phần sau khác. Vì vậy test phải kiểm tra *tính chất* (đúng tool, đúng số tiền) thay vì so chuỗi, và chạy nhiều lần để có tỷ lệ.

</details>

<details markdown>
<summary>Vì sao prompt dài làm tăng TTFT, còn output dài làm tăng tổng thời gian?</summary>

Prompt được xử lý trong pha prefill trước khi có token đầu tiên. Output sinh tuần tự từng token, nên thời gian tỷ lệ với số token sinh ra.

</details>

<details markdown>
<summary>Khách muốn bot trả lời theo bảng giá thay đổi hằng tuần. Fine-tune hay không?</summary>

Không. Bảng giá là dữ liệu có cấu trúc và thay đổi, nên truy vấn qua tool hoặc SQL. Fine-tune chỉ hợp lý nếu sau đó cần văn phong đặc thù mà prompt không đạt được.

</details>

**Tài liệu:** [Hugging Face LLM Course](https://huggingface.co/learn/llm-course) · [Attention Is All You Need](https://arxiv.org/abs/1706.03762) · [LoRA](https://arxiv.org/abs/2106.09685)
