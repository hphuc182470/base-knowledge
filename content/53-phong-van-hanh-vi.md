---
number: 53
title: "Phỏng vấn hành vi"
part: H
core: "Họ không hỏi bạn có phải người tốt không. Họ cần một ví dụ thật, chính bạn đã làm gì, và điều gì đã thay đổi."
ideas:
- "Chuẩn bị **tám câu chuyện** rồi dùng lại cho nhiều câu hỏi."
- "Phần lớn câu trả lời là điều **chính bạn** đã làm. Nói \"tôi\", đừng chỉ nói \"chúng tôi\"."
- "Kết thúc bằng kết quả, có con số nếu được, và bài học rút ra."
- "Không bao giờ bịa chuyện: các câu hỏi tiếp theo sẽ làm lộ ngay."
quiz:
- q: "STAR là gì, mỗi phần dài bao lâu?"
  a: "Situation và Task: tổng khoảng 20 giây. Action: khoảng 60–70 giây, phần quan trọng nhất. Result: khoảng 20 giây, gồm cả bài học. Tổng cộng hai phút."
- q: "Trả lời câu \"Kể về một lần thất bại\" thế nào?"
  a: "Chọn một lần thật mà bạn có một phần trách nhiệm. Nói mình đã sai ở đâu, đã sửa thế nào, và từ đó làm khác đi ra sao, kèm ví dụ. Đừng chọn điểm mạnh trá hình như \"tôi làm việc quá chăm\"."
sources:
- title: 'Google SRE Book: Postmortem Culture'
  url: https://sre.google/sre-book/postmortem-culture/
---

Mọi ví dụ ở đây đều là chuyện tưởng tượng, chỉ để minh hoạ cách kể. Hãy dùng chuyện của chính bạn.

### 53.1 Khung của một câu trả lời: STAR

```
 Situation   ở đâu, khi nào, chuyện gì đang bị đe doạ  ─┐ 20 s
 Task        CHÍNH BẠN chịu trách nhiệm phần nào       ─┘
 Action      bạn đã làm gì, từng bước, và VÌ SAO        ── 60–70 s
 Result      điều gì thay đổi (con số), bài học         ── 20 s
```

**Yếu:** "Bọn em gặp vấn đề hiệu năng, bọn em tối ưu database và nó tốt hơn."

**Mạnh:** "Tìm kiếm mất 3 giây vào buổi trưa và ngày nào bộ phận hỗ trợ cũng nhận phàn nàn. Em được giao tìm nguyên nhân. Em xem slow query log và thấy một query đọc cả bảng. Có hai lựa chọn: cache hoặc index. Em chọn index vì dữ liệu đổi từng phút. Em thử trên bản sao của production, tạo bằng `CONCURRENTLY`, và thêm một cảnh báo. p95 giảm từ 3 giây xuống 200 ms và không còn phàn nàn. Từ đó khi review code, em luôn xem plan của query mới."

Câu mạnh có một lựa chọn, một lý do, một bước kiểm tra và một con số.

### 53.2 Tám câu chuyện cần chuẩn bị

| Câu chuyện | Trả lời được cả |
| --- | --- |
| Bài toán kỹ thuật bạn tự hào nhất | bug khó nhất, kiến thức sâu, điều tự hào |
| Một lỗi bạn gây ra ở production | thất bại, trung thực, học hỏi |
| Một lần bất đồng với đồng nghiệp hoặc quản lý | xung đột, giao tiếp |
| Một deadline không kịp | ưu tiên, biết từ chối, lập kế hoạch |
| Một thứ bạn cải thiện dù không ai yêu cầu | chủ động, tinh thần làm chủ |
| Một thứ bạn học rất nhanh | công nghệ mới, tình huống chưa rõ ràng |
| Giúp đỡ hoặc hướng dẫn ai đó | làm việc nhóm, dẫn dắt |
| Một quyết định khi thiếu thông tin | rủi ro, khả năng phán đoán |

Mỗi chuyện viết năm dòng ngắn, không viết nguyên bài: học thuộc thì nghe ra ngay là học thuộc. Nói to từng chuyện, có bấm giờ.

### 53.3 "Giới thiệu về bản thân"

Chín mươi giây: **hiện tại** (vai trò, sản phẩm, phần việc của bạn) → **trước đó** (một hai chặng có liên quan tới vị trí này) → **sắp tới** (vì sao là công ty này). Đừng đọc lại CV.

> "Em là backend developer, bốn năm làm Java. Hiện em làm service đơn hàng của một trang bán hàng, chủ yếu là Spring và Kafka, và em phụ trách phần thanh toán. Trước đó em làm công cụ nội bộ, ở đó em học được cách nói chuyện với người không làm kỹ thuật. Em muốn làm hệ thống có tải lớn hơn, và bài viết của công ty về việc chuyển sang event là lý do em ứng tuyển."

### 53.4 Những câu khó

- **"Vì sao bạn nghỉ?"** Nói điều bạn đang tìm, không nói điều tệ ở chỗ cũ. Không bao giờ nói xấu đồng nghiệp.
- **"Điểm yếu?"** Một điểm thật, và bạn đang làm gì với nó: "Trước đây em hay viết code quá sớm. Giờ em viết mười dòng kế hoạch trước và đưa cho một người xem."
- **"Một lần xung đột?"** Cho thấy bạn hiểu phía bên kia, dùng dữ kiện (một thử nghiệm nhỏ, con số), và ủng hộ quyết định chung kể cả khi đó không phải ý của bạn.
- **"Bạn chưa có kinh nghiệm với X."** "Đúng ạ. Em đã dùng Y, nó giải quyết cùng bài toán. Theo em hiểu thì điểm khác là… Em sẽ bắt đầu từ…"
- **Không biết câu trả lời.** Hãy nói thật, rồi nghĩ thành tiếng: "Em chưa dùng. Em đoán là… và em sẽ kiểm tra bằng cách…"

### 53.5 Câu hỏi để hỏi lại họ

Chọn ba câu. Chúng cũng giúp bạn quyết định.

1. Sau ba tháng, anh chị muốn người mới đã làm được gì?
2. Một thay đổi đi từ laptop tới production thế nào, mất bao lâu?
3. Sự cố nghiêm trọng gần nhất là gì, sau đó có gì thay đổi?
4. Phần nào của hệ thống anh chị muốn viết lại nhất?
5. Khi hai kỹ sư không đồng ý với nhau thì quyết định thế nào?

### 53.6 Lương

- Tìm hiểu mức lương cho vị trí và thành phố của bạn trước cuộc gọi đầu tiên.
- Nếu bị hỏi sớm: "Em muốn hiểu rõ công việc trước. Bên mình dự kiến khoảng nào ạ?" Nếu buộc phải nói số, đưa một khoảng mà **mức thấp** bạn vẫn chấp nhận.
- Nhìn cả gói: lương cứng, thưởng, bảo hiểm, ngày nghỉ, làm từ xa, thời gian thử việc.
- Xin thời gian suy nghĩ và xin đề nghị bằng văn bản. Chưa ký thì chưa nộp đơn nghỉ việc.

### 53.7 Ngày cuối trước phỏng vấn

- Nói to bốn câu chuyện
- Đọc lại bản mô tả công việc, ghép mỗi yêu cầu với một ví dụ
- Dùng thử sản phẩm, đọc một bài kỹ thuật của công ty
- Thử camera, micro và chia sẻ màn hình
- Đi ngủ thay vì học thêm chủ đề mới
