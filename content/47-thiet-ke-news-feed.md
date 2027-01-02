---
number: 47
title: "News feed"
core: "Làm việc lúc có người đăng bài, hay lúc có người đọc? Hệ thống thật làm cả hai. Tuỳ tác giả có bao nhiêu người theo dõi."
ideas:
- "**Push (fan-out on write)**: bỏ bài vào feed của từng người theo dõi. Đọc rất nhanh. Nhưng tốn kém khi tác giả có nhiều người theo dõi."
- "**Pull (fan-out on read)**: lưu bài một lần. Đăng thì rẻ, đọc thì chậm."
- "Làm cả hai: push cho người thường, pull cho người nổi tiếng, rồi ghép lại khi có người đọc."
- "Feed chỉ lưu **id bài viết**. Nội dung tải sau, nên sửa và xoá bài tự nhiên đúng."
quiz:
- q: "Fan-out khi ghi gặp chuyện gì với tác giả 50 triệu người theo dõi?"
  a: "Một bài đăng thành 50 triệu lượt ghi. Hàng đợi dồn lại, bài của người khác tới trễ, và nhiều công sức bỏ ra cho người không bao giờ mở ứng dụng."
- q: "Vì sao feed lưu id chứ không lưu cả bài?"
  a: "Vì nhỏ gọn, và sửa hay xoá chỉ ở một chỗ. Khi đọc thì tải bài theo id từ cache và bỏ những bài đã mất hoặc bị ẩn."
- q: "Vì sao phân trang theo số trang là sai với feed?"
  a: "Bài mới đẩy mọi thứ xuống dưới, nên trang 2 lặp lại bài của trang 1. Dùng cursor: cho tôi các bài cũ hơn bài này."
sources:
- title: 'Designing Data-Intensive Applications'
  url: https://dataintensive.net/
- title: 'Redis sorted sets'
  url: https://redis.io/docs/latest/develop/data-types/sorted-sets/
---

### 47.1 Làm rõ đề và ước lượng

**Hỏi:** sắp theo thời gian hay có xếp hạng? Một người theo dõi tối đa bao nhiêu người? Feed phải mới tới mức nào? Có ảnh và video không?

```
người đọc      300 triệu/ngày × 10 lần mở = 3 tỷ/ngày  ≈ 35.000 lượt đọc/s
bài đăng       50 triệu/ngày                            ≈ 580 bài/s
trung bình     200 người theo dõi → 580 × 200           ≈ 116.000 lượt ghi feed/s
nổi tiếng      1 bài × 50 triệu người theo dõi          = 50 triệu lượt ghi cho MỘT bài
```

Đọc nhiều hơn đăng khoảng 60 lần, nên hãy chuẩn bị feed từ trước. Dòng cuối cho thấy kế hoạch đó gãy ở đâu.

### 47.2 Hai cách cơ bản

```
FAN-OUT KHI GHI (đẩy)                          FAN-OUT KHI ĐỌC (kéo)
 An đăng  ─▶ worker ─▶ feed người theo dõi 1    An đăng ─▶ lưu vào danh sách của An
                   ├─▶ feed người theo dõi 2
                   └─▶ feed người theo dõi 3    Chi mở app ─▶ đọc danh sách của mọi người
 Chi mở app ─▶ đọc feed làm sẵn                            mình theo dõi ─▶ trộn ─▶ sắp xếp
```

| | Đẩy | Kéo |
| --- | --- | --- |
| Lúc đọc | Rất nhanh, tra một lần | Chậm khi theo dõi nhiều người |
| Lúc đăng | Chi phí tăng theo số người theo dõi | Rẻ |
| Người không quay lại | Phí công | Không tốn gì |
| Độ mới | Trễ theo hàng đợi | Có ngay |

### 47.3 Đáp án thường dùng: kết hợp

- Tác giả dưới một ngưỡng (ví dụ 100.000 người theo dõi): **đẩy**.
- Người nổi tiếng: **không đẩy**. Khi có người đọc, lấy các bài mới nhất của vài người nổi tiếng mà họ theo dõi (để sẵn trong cache) rồi trộn vào feed có sẵn.
- Bỏ qua người đã không hoạt động cả tháng. Họ quay lại thì dựng feed bằng cách kéo.

### 47.4 Thiết kế

```
 POST /posts ─▶ Post service ─▶ posts DB + outbox ─▶ Kafka "post-created"
                                                          │
                                       Fan-out workers ◀──┘  đọc người theo dõi theo lô
                                          │
                                          ▼
                     Redis sorted set feed:{user}   score = thời gian, member = postId, giữ 800 bài mới nhất

 GET /feed?cursor ─▶ Feed service
      1. lấy id từ feed:{user}
      2. + id bài của người nổi tiếng họ theo dõi
      3. tải bài và tác giả theo id từ cache (một lô, không phải N lần gọi)
      4. bỏ bài đã xoá, bị chặn, bị ẩn
      5. xếp hạng, trả 20 bài + cursor kế tiếp
```

- **Database là nguồn gốc.** Feed trong Redis dựng lại được bằng cách kéo, nên mất nó chỉ tốn thời gian, không mất dữ liệu.
- Job fan-out có thể chạy hai lần. `ZADD` cùng một id bài không làm gì thay đổi, nên job idempotent.
- Cursor = (thời gian, id bài) của bài cuối, vì hai bài có thể trùng giờ (12.16).
- **Xoá bài và chặn người** được kiểm tra lúc đọc (bước 4). Đuổi theo 50 triệu bản sao vừa chậm hơn vừa kém chắc chắn hơn.

### 47.5 Lượt thích và bộ đếm

Một bài nổi tiếng có thể nhận hàng nghìn lượt thích mỗi giây, tất cả cùng sửa **một dòng**.

- Lưu ai thích bài nào trong bảng có khoá chính `(post_id, user_id)`. Nhờ vậy không thích hai lần được.
- Gom số đếm trong Redis hoặc một stream, vài giây ghi tổng xuống database một lần.
- Một bộ đếm vẫn quá nóng thì chia thành 16 bộ đếm, lúc đọc cộng lại.
- Hiện 10.412 thay vì 10.415 là chấp nhận được. Hãy nói điều đó khi phỏng vấn: đây là lựa chọn, không phải lỗi.

### 47.6 Xếp hạng

Bắt đầu bằng thứ tự thời gian. Nếu cần xếp hạng: gom khoảng 500 bài ứng viên → bỏ bài không được hiện → chấm điểm từng bài (độ mới, mức thân với tác giả, khả năng quan tâm) → xen kẽ tác giả để một người không chiếm hết màn hình. Giữ danh sách theo thời gian làm phương án dự phòng khi service chấm điểm chậm.

### 47.7 Nếu… thì sao?

| Câu hỏi | Trả lời |
| --- | --- |
| Người dùng vừa theo dõi ai đó? | Trộn các bài mới nhất của người đó vào feed ở chế độ nền |
| Vừa đăng bài mà không thấy bài của mình? | Client tự chèn bài của mình, hoặc đọc thẳng danh sách của chính họ |
| Hàng đợi trễ 10 phút? | Feed vẫn chạy, chỉ kém mới. Cảnh báo theo lag (13.18), thêm worker, hạ ngưỡng đẩy |
| Ảnh và video? | Để trong object storage sau CDN. Feed chỉ mang đường link (48.1) |

🎤 **"Đẩy hay kéo?"** "Đẩy với tác giả bình thường, vì đọc nhiều hơn đăng rất nhiều. Kéo với số ít người có hàng triệu người theo dõi, vì một bài sẽ thành hàng triệu lượt ghi. Lúc đọc em trộn hai nguồn, và chỉ lưu id nên xoá bài có hiệu lực ngay."
