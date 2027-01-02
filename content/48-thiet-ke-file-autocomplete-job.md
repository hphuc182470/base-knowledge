---
number: 48
title: "Lưu file, gợi ý tìm kiếm, lập lịch job"
core: "Ba thiết kế ngắn. Rất hay được hỏi, và bạn sẽ dùng lại các phần của chúng trong bài lớn hơn."
ideas:
- "File đi **thẳng** từ client tới object storage. API của bạn chỉ cấp quyền và giữ metadata."
- "Autocomplete chỉ là tra cứu. Gợi ý tốt nhất cho mỗi phần đầu đã được chuẩn bị trước khi bạn gõ."
- "Bộ lập lịch job là một bảng, một khoá có hạn, và các worker có thể chết bất cứ lúc nào."
- "Worker đã mất khoá thì không được phép hoàn tất job: kiểm tra **fencing token** khi ghi."
quiz:
- q: "Vì sao dùng presigned URL thay vì upload qua API của mình?"
  a: "Upload 2 GB sẽ giữ thread, bộ nhớ và băng thông của bạn. Với presigned URL, client gửi thẳng tới kho lưu, chỉ cho một object và trong thời gian ngắn, còn API vẫn nhẹ."
- q: "Hai worker cùng lấy một job vì worker đầu bị khựng. Bảo vệ kết quả thế nào?"
  a: "Mỗi lần job được lấy thì token tăng lên. Chỉ ghi kết quả khi token vẫn như cũ, nên worker cũ cập nhật được 0 dòng."
- q: "Gợi ý tìm kiếm trả lời dưới 100 ms bằng cách nào?"
  a: "Top 10 của từng tiền tố được tính sẵn và đọc theo key từ bộ nhớ. Client còn chờ khoảng 200 ms sau phím cuối cùng và cache lại kết quả."
sources:
- title: 'Amazon S3: presigned URLs'
  url: https://docs.aws.amazon.com/AmazonS3/latest/userguide/using-presigned-url.html
- title: 'Amazon S3: multipart upload limits'
  url: https://docs.aws.amazon.com/AmazonS3/latest/userguide/qfacts.html
- title: 'PostgreSQL: SELECT … FOR UPDATE SKIP LOCKED'
  url: https://www.postgresql.org/docs/current/sql-select.html
---

### 48.1 Tải file lên và phục vụ file

```
 1. client ─▶ API       POST /files (tên, cỡ, kiểu, hash)
              API       kiểm tra hạn mức, lưu dòng PENDING, trả về file id + presigned URL
 2. client ═▶ S3        PUT các phần, nhiều phần một lúc (không đi qua API)
 3. client ─▶ API       POST /files/{id}/complete
              API       ghép các phần, kiểm tra cỡ và hash
              worker    quét virus → READY
 4. client ─▶ API       GET /files/{id}: có quyền xem? → link tải có hạn ngắn
    client ◀═ CDN ◀═ S3
```

| Câu hỏi | Trả lời |
| --- | --- |
| Mạng đứt ở 80%? | File lớn được chia phần (S3: 5 MiB đến 5 GiB mỗi phần, tối đa 10.000 phần). Chỉ gửi lại phần còn thiếu |
| Client không bao giờ gọi "complete"? | Một job xoá các dòng `PENDING` sau một ngày, và một quy tắc ở kho lưu dọn các phần dở dang |
| Hai người tải lên cùng một file? | Lưu một lần theo SHA-256 và đếm số tham chiếu. ⚠️ Đừng báo "file này đã có": như vậy là lộ người khác đang có gì |
| Ai đó tải lên `invoice.pdf.exe`? | Đừng tin tên hay kiểu file do client gửi. Kiểm tra nội dung, tự đặt tên object, và phục vụ file từ **domain riêng** |
| Phiên bản cũ? | Mỗi phiên bản là một object mới. Bảng metadata trỏ tới bản hiện tại |

**Đồng bộ thư mục giữa các thiết bị** (kiểu Dropbox): cắt file thành khối khoảng 4 MB rồi băm từng khối. Chỉ gửi khối đã đổi. Mỗi thay đổi nhận một số tăng dần theo người dùng, thiết bị hỏi "có gì đổi sau số N?", cùng ý tưởng với chat (46.4). Hai người cùng sửa lúc offline thì giữ cả hai file và đánh dấu một bản là bản xung đột.

### 48.2 Gợi ý tìm kiếm

**Yêu cầu:** gợi ý ngay khi đang gõ, dưới 100 ms, 10 kết quả phổ biến nhất, cập nhật trong vài giờ.

```
 ĐƯỜNG GHI (chậm, chạy nền)
  log tìm kiếm ─▶ Kafka ─▶ đếm theo giờ ─▶ làm sạch, lọc ─▶ top 10 mỗi tiền tố ─▶ lưu
 ĐƯỜNG ĐỌC (nhanh)
  "ha n" ─▶ cache CDN / trình duyệt ─▶ Suggest service ─▶ Redis  sug:han → [hanoi, hanoi hotel, …]
```

- Sao không dùng `LIKE 'han%' ORDER BY popularity`? Với tiền tố ngắn, nó phải đọc và sắp xếp rất nhiều dòng, ở mỗi lần gõ phím.
- **Trie** là cấu trúc kinh điển: mỗi node là một chữ cái và lưu sẵn top 10 của riêng nó, nên khi đọc không phải đi hết nhánh. Bảng key–value "tiền tố → top 10" cũng là ý đó mà dễ chia ra nhiều máy hơn.
- Chỉ giữ tiền tố tới khoảng 20 ký tự, và chỉ giữ từ khoá đã xuất hiện quá vài lần.
- Chuẩn hoá cả hai phía: chữ thường, bỏ dấu, để "hà nội" và "ha noi" ra cùng kết quả.
- Từ khoá đang nổi: trộn số đếm dài hạn với số đếm của giờ vừa qua.
- Lọc từ xúc phạm và dữ liệu cá nhân **trước** khi lưu. Người ta gõ cả chuyện riêng tư vào ô tìm kiếm.
- Cần chịu lỗi gõ sai hoặc tìm ở giữa từ thì dùng Elasticsearch (41.5).

### 48.3 Bộ lập lịch job phân tán

**Yêu cầu:** chạy job đúng giờ hẹn, worker chết vẫn không sao, có thử lại, không bao giờ mất job.

```sql
CREATE TABLE jobs (
  id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  run_at       timestamptz NOT NULL,
  status       text NOT NULL DEFAULT 'WAITING',
  attempts     int  NOT NULL DEFAULT 0,
  locked_until timestamptz,
  token        bigint NOT NULL DEFAULT 0,
  payload      jsonb NOT NULL
);
CREATE INDEX jobs_due ON jobs (run_at) WHERE status IN ('WAITING', 'RUNNING');
INSERT INTO jobs (run_at, payload) VALUES (now(), '{"send": "ticket-10"}');

-- worker lấy tối đa 10 job; worker khác bỏ qua các dòng đã bị khoá
UPDATE jobs SET status = 'RUNNING', attempts = attempts + 1, token = token + 1,
                locked_until = now() + interval '5 minutes'
WHERE id IN (
  SELECT id FROM jobs
  WHERE (status = 'WAITING' AND run_at <= now())
     OR (status = 'RUNNING' AND locked_until < now())     -- worker của nó đã chết
  ORDER BY run_at
  LIMIT 10
  FOR UPDATE SKIP LOCKED
)
RETURNING id, token, payload;

-- hoàn tất: chỉ worker còn giữ job mới được ghi
UPDATE jobs SET status = 'DONE' WHERE id = 1 AND token = 1 AND status = 'RUNNING';
```

```
 giờ       worker 1                          worker 2
 09:00     lấy job 1 (token 1)
 09:01     khựng lâu
 09:05     khoá hết hạn                      lấy job 1 (token 2)
 09:06                                       DONE ✔
 09:07     ghi xong: token 1 ≠ 2 → 0 dòng
```

- Job vẫn có thể **chạy hai lần**. Token bảo vệ bảng này, không bảo vệ thế giới bên ngoài, nên lời gọi sang đối tác thanh toán vẫn cần idempotency key riêng (13.23).
- Lỗi thì đưa về `WAITING` với `run_at = now() + backoff`. Sau N lần thì `FAILED` và báo cho người xử lý.
- Job dài thì vừa làm vừa gia hạn `locked_until`.
- Một bảng PostgreSQL gánh được nhiều: hàng nghìn job mỗi giây nếu lấy theo lô. Vượt mức đó thì chia theo `hash(id)`, hoặc đưa job đến hạn vào Kafka hay SQS, còn bảng giữ các job tương lai.
- Job lặp lại: lưu chuỗi cron, và thêm lần chạy kế tiếp trong **cùng transaction** với việc hoàn tất lần này.
- Quá nhiều job đúng 00:00? Rải chúng ra ngẫu nhiên vài phút.

🎤 **"Sao không dùng luôn `@Scheduled`?"** "Nó sống trong bộ nhớ của một process: khởi động lại là mất việc, còn ba instance thì chạy ba lần. Một bảng thì sống qua khởi động lại, cho thấy việc nào đang chờ, và `SKIP LOCKED` chia việc giữa các instance."
