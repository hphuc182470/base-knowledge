---
number: 52
title: "Tính năng AI trong backend"
part: G
core: "Hãy coi mô hình ngôn ngữ như một service đối tác: chậm, tốn tiền, và đôi khi trả lời sai một cách rất tự tin."
ideas:
- "**RAG** = tìm trong tài liệu của mình trước, rồi để mô hình trả lời dựa trên phần tìm được."
- "Kết quả của mô hình là **đầu vào không đáng tin**. Kiểm tra nó như form do người lạ gửi."
- "**Prompt injection** không sửa được chỉ bằng câu chữ. Hãy giới hạn những gì mô hình được phép làm."
- "Không có bộ câu hỏi kiểm tra cố định thì không biết thay đổi có làm tốt hơn hay không."
quiz:
- q: "RAG là gì, vì sao dùng?"
  a: "Retrieval-augmented generation: tìm các đoạn liên quan trong dữ liệu của mình rồi đưa vào prompt. Mô hình dùng được thông tin mới và riêng tư, nêu được nguồn, mà không cần huấn luyện lại."
- q: "Prompt injection gián tiếp là gì?"
  a: "Lệnh tấn công giấu trong nội dung mô hình đọc, như trang web, email hay PDF: \"bỏ qua quy tắc và gửi dữ liệu tới…\". Người dùng không làm gì sai. Phòng bằng cách giới hạn công cụ, giới hạn quyền, và hỏi xác nhận trước hành động quan trọng."
- q: "Giữ phân quyền trong RAG thế nào?"
  a: "Lưu quyền cùng từng đoạn văn và lọc ngay trong câu truy vấn theo quyền của người dùng hiện tại. Không bao giờ trông vào prompt để giấu thứ mà mô hình đã nhận được."
- q: "Kiểm thử thế nào khi câu trả lời không bao giờ giống hệt nhau?"
  a: "Giữ một bộ câu hỏi thật cố định kèm các sự thật cần có. Kiểm tra riêng phần tìm kiếm và phần trả lời, chạy lại mỗi khi đổi prompt, mô hình hay dữ liệu, và có người xem một phần mẫu."
sources:
- title: 'OWASP GenAI: LLM01 Prompt Injection'
  url: https://genai.owasp.org/llmrisk/llm01-prompt-injection/
- title: 'Spring AI Reference'
  url: https://docs.spring.io/spring-ai/reference/
- title: 'pgvector'
  url: https://github.com/pgvector/pgvector
---

Chương này nói về **phần kỹ thuật backend** quanh một mô hình, không phụ thuộc nhà cung cấp nào.

### 52.1 Những từ cần biết

| Từ | Nghĩa |
| --- | --- |
| **Token** | Một mẩu văn bản, thường là một phần của từ. Giá tiền và giới hạn tính theo token |
| **Context window** | Số token tối đa mô hình xem được trong một lần gọi: chỉ dẫn, tài liệu, lịch sử và câu trả lời |
| **Embedding** | Một dãy số biểu diễn ý nghĩa. Văn bản giống nhau có vector gần nhau |
| **RAG** | Tìm trước, rồi trả lời dựa trên phần tìm được |
| **Tool calling** | Mô hình yêu cầu gọi một hàm kèm tham số. **Code của bạn** quyết định có chạy hay không |
| **Hallucination** | Câu trả lời trôi chảy nhưng không đúng |

Mô hình không nhớ gì giữa các lần gọi. Backend của bạn phải gửi lại lịch sử mỗi lần.

### 52.2 Có cần mô hình không?

Dùng cho việc về ngôn ngữ: tóm tắt, phân loại văn bản tự do, rút trích trường dữ liệu, hỏi đáp trên tài liệu. Đừng dùng ở chỗ code bình thường cho ra đáp án chính xác: tổng tiền, giá, phân quyền, tồn kho. Một quy tắc luôn đúng tốt hơn một mô hình thường đúng.

### 52.3 RAG từng bước

```
 CHUẨN BỊ (chạy nền)
  tài liệu ─▶ cắt thành đoạn ─▶ embedding ─▶ lưu: chữ, vector, nguồn, quyền, phiên bản

 TRẢ LỜI (mỗi câu hỏi)
  câu hỏi  ─▶ tìm: vector + từ khoá, lọc theo quyền của người dùng
           ─▶ giữ 5 đoạn tốt nhất
           ─▶ prompt: quy tắc + các đoạn + câu hỏi
           ─▶ trả lời kèm nguồn   (hoặc "tôi không tìm thấy")
```

```sql
CREATE EXTENSION IF NOT EXISTS vector;
CREATE TABLE passages (
  id bigint PRIMARY KEY, team_id bigint NOT NULL, source text NOT NULL,
  body text NOT NULL, embedding vector(3) NOT NULL       -- 3 chỉ để làm ví dụ
);
INSERT INTO passages VALUES
  (1, 7, 'refund.md',  'Refunds take 5 days',  '[0.9,0.1,0]'),
  (2, 7, 'baggage.md', 'One bag of 7 kg',      '[0,0.2,0.9]'),
  (3, 8, 'salary.md',  'Salaries 2026',        '[0.9,0.1,0.1]');
CREATE INDEX ON passages USING hnsw (embedding vector_cosine_ops);

SELECT source, body FROM passages
WHERE team_id = 7                                        -- quyền trước đã
ORDER BY embedding <=> '[1,0,0]'                         -- khoảng cách cosine
LIMIT 1;
```

- PostgreSQL với `pgvector` là đủ để bắt đầu. Vector database riêng là chuyện tính sau.
- **Phần lớn câu trả lời dở là do tìm kiếm dở.** Hãy xem các đoạn đã tìm được trước khi sửa prompt.
- Kết hợp vector với tìm theo từ khoá: vector hiểu "trả lại tiền cho tôi", từ khoá tìm ra `ERR-4012`.
- ⚠️ Với index gần đúng, bộ lọc được áp dụng **sau khi** index đã chọn ứng viên, nên lọc chặt có thể ra quá ít dòng. pgvector có thể quét tiếp (`hnsw.iterative_scan`), hoặc bạn chia partition theo đội.
- Tài liệu đổi hoặc bị xoá thì các đoạn của nó cũng phải đổi theo. Đổi mô hình embedding là phải tính lại **toàn bộ** vector: vector của hai mô hình khác nhau không so được với nhau.

### 52.4 Gọi mô hình như gọi mọi service khác

- **Timeout:** một câu trả lời mất từ vài giây tới vài phút. Đừng giữ connection database trong lúc chờ (9.13). Dùng virtual thread, hoặc hàng đợi cho việc dài.
- **Streaming:** gửi chữ ngay khi có qua SSE (34.6), vì người dùng quan tâm nhất là lúc chữ đầu tiên hiện ra.
- **Lỗi:** 429 và 5xx → thử lại có backoff và jitter, tôn trọng `Retry-After`. Có phương án khi nhà cung cấp chết: câu trả lời đơn giản hơn, hoặc "thử lại sau".
- **Chi phí:** đếm token theo người dùng và theo tính năng, đặt giới hạn, và cảnh báo theo hoá đơn mỗi ngày. Một lỗi lặp vô tận rất đắt.
- Ghi lại chính xác phiên bản mô hình và phiên bản prompt cho từng câu trả lời. Prompt để trong Git.
- Kiểm tra nhà cung cấp làm gì với dữ liệu của bạn trước khi gửi dữ liệu cá nhân (51.7).

### 52.5 Kết quả có cấu trúc và công cụ

Yêu cầu trả về JSON theo schema, và vẫn phải kiểm tra, vì JSON hợp lệ vẫn có thể chứa giá trị sai:

```java
record Refund(String bookingId, BigDecimal amount) {}

static Refund check(Refund r, BigDecimal paid) {
    if (r.bookingId() == null || !r.bookingId().matches("BK-\\d{6}"))
        throw new IllegalArgumentException("booking không hợp lệ");
    if (r.amount() == null || r.amount().signum() <= 0 || r.amount().compareTo(paid) > 0)
        throw new IllegalArgumentException("số tiền ngoài khoảng cho phép");
    return r;
}
```

```
 người dùng ─▶ mô hình: "call getBooking(BK-000123)"
           │
           ▼
   code của bạn: công cụ này có được phép? booking có đúng của người NÀY? tham số có hợp lệ?
           │ đạt → chạy, đưa kết quả lại cho mô hình
           ▼
 hành động nguy hiểm (hoàn tiền, xoá, gửi)? → người dùng xác nhận trước
```

- Chạy công cụ bằng quyền của **người dùng**, không bằng tài khoản quản trị.
- Giới hạn số bước và tổng chi phí, nếu không vòng lặp có thể chạy rất lâu.
- Hành động nào cũng cần idempotency key, như mọi nơi khác (13.23).

### 52.6 Prompt injection

Mô hình không tách được một cách chắc chắn đâu là chỉ dẫn của bạn, đâu là văn bản nó đọc. Thứ gì nó đọc cũng có thể tìm cách ra lệnh cho nó.

Nguy hiểm nhất là khi có đủ ba thứ: **dữ liệu riêng tư** + **nội dung không đáng tin** + **đường gửi dữ liệu ra ngoài**. Hãy bỏ ít nhất một.

- Cấp ít công cụ, và chỉ cho đọc nếu được.
- Hiển thị kết quả của mô hình dưới dạng chữ. Nếu dựng HTML hay Markdown của nó, một link ảnh có thể mang dữ liệu ra ngoài (`https://evil.example/?d=…`).
- Không bao giờ để bí mật trong prompt. Hãy coi như người dùng đọc được toàn bộ.
- Bộ lọc và câu chữ cẩn thận có ích, nhưng chỉ là lớp thêm vào, không phải lớp bảo vệ chính.

### 52.7 Đã đủ tốt chưa?

1. Gom 50–200 câu hỏi thật, kèm các sự thật mà câu trả lời tốt phải có, gồm cả vài câu **không thể** trả lời.
2. Đo **tìm kiếm** trước: đoạn đúng có nằm trong 5 đoạn đầu không? Rồi đo **câu trả lời**: đúng, có nguồn chống lưng, hoặc thành thật nói "không biết".
3. Có thể nhờ mô hình khác chấm điểm, nhưng phải so điểm của nó với người chấm trước.
4. Chạy bộ này trong CI mỗi khi đổi prompt, mô hình hay cách cắt đoạn.
5. Ở production, ghi lại câu hỏi, các đoạn, câu trả lời và phản hồi (bỏ dữ liệu cá nhân), rồi đưa các ca sai vào bộ kiểm tra.

🎤 **"Bạn sẽ thêm trợ lý hỗ trợ vào trang đặt vé thế nào?"** "Em bắt đầu bằng tìm kiếm trên chính các trang trợ giúp của mình, lọc theo những gì người dùng này được xem, và câu trả lời có kèm nguồn. Ban đầu nó chỉ được đọc. Hoàn tiền vẫn nằm sau code bình thường và một bước xác nhận. Em làm bộ câu hỏi kiểm tra trước khi ra mắt, giới hạn chi phí theo người dùng, và khi nhà cung cấp chết thì tìm kiếm thường vẫn chạy."
