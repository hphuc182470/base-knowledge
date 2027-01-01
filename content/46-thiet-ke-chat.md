---
number: 46
title: "Hệ thống chat và thông báo"
part: E
core: "Cái khó của chat không phải là gửi. Cái khó là thứ tự, trùng lặp và những người đang offline."
ideas:
- "**Lưu** tin nhắn trước, rồi mới giao. Giao lại được nhiều lần; tin đã mất thì không lấy lại được."
- "Server cấp cho mỗi cuộc trò chuyện một số tăng dần riêng (`seq`). Thứ tự và việc đồng bộ lại đều dựa vào nó."
- "Trạng thái đã đọc là **một con số cho mỗi thành viên**, không phải một dòng cho mỗi tin."
- "Thông báo cần hàng đợi riêng cho từng kênh, tuỳ chọn của người dùng, và cách chống gửi trùng."
quiz:
- q: "Điện thoại offline một lúc rồi đồng bộ lại thế nào?"
  a: "Nó nhớ `seq` cuối của từng cuộc trò chuyện và xin mọi tin sau số đó. Chính lời gọi này cũng vá được lỗ hổng khi tin trực tiếp bị lỡ."
- q: "Client gửi lại thì làm sao để tin không hiện hai lần?"
  a: "Client tự tạo id cho tin nhắn. Server có ràng buộc unique trên (người gửi, id của client) và trả về tin đã có khi gặp lại id đó."
- q: "Tin nhắn tới người đang kết nối ở máy chủ khác bằng cách nào?"
  a: "Một sổ đăng ký chung (Redis) cho biết gateway nào đang giữ kết nối của người đó. Tin đi tới máy ấy qua pub/sub hoặc hàng đợi, rồi máy ấy ghi xuống WebSocket."
- q: "Sao không sắp thứ tự tin theo đồng hồ điện thoại?"
  a: "Đồng hồ điện thoại hay sai và sửa được. Hiển thị giờ cho người xem, còn thứ tự thì theo số mà server cấp."
sources:
- title: 'RFC 6455: The WebSocket Protocol'
  url: https://www.rfc-editor.org/rfc/rfc6455
- title: 'Redis Pub/Sub'
  url: https://redis.io/docs/latest/develop/pubsub/
- title: 'Firebase Cloud Messaging'
  url: https://firebase.google.com/docs/cloud-messaging
---

### 46.1 Làm rõ đề và ước lượng

**Hỏi:** chỉ chat hai người hay có nhóm (lớn cỡ nào)? Lịch sử giữ mãi không? Một người dùng nhiều thiết bị? Có báo đã đọc, gửi file, mã hoá đầu cuối không?

**Giả sử:** 50 triệu người dùng mỗi ngày, mỗi người 40 tin, nhóm tối đa 500 người.

```
tin nhắn      50 triệu × 40 = 2 tỷ/ngày  ≈ 23.000/s, cao điểm × 3 ≈ 70.000/s
lưu trữ       2 tỷ × 200 byte            ≈ 400 GB/ngày, chưa tính bản sao
kết nối       10 triệu cùng online, 100.000 mỗi máy → khoảng 100 máy gateway
```

Con số cho biết: ghi rất nhiều, luôn đọc theo cuộc trò chuyện và thời gian, và hàng triệu kết nối mở. Từ đó dẫn tới kho lưu chia theo cuộc trò chuyện (41.4) và một lớp riêng chỉ lo kết nối.

### 46.2 Kiến trúc

```
 phone A ══ WebSocket ══▶ Gateway 1 ──▶ Chat service ──▶ Kho tin nhắn (theo cuộc trò chuyện)
                                            │
                                            ├─▶ sổ đăng ký trong Redis: B → Gateway 7
 phone B ══ WebSocket ══▶ Gateway 7 ◀───────┤
                                            └─▶ offline → hàng đợi → Push service → APNs / FCM
```

- **Gateway** chỉ giữ kết nối. Nó không chứa nghiệp vụ, nên deploy chat service không làm đứt 100.000 kết nối.
- Client mở WebSocket (34.6) sau khi đăng nhập bình thường. Kiểm tra token lúc mở kết nối, và đóng kết nối khi phiên bị thu hồi.
- Một gateway chết thì 100.000 client cùng kết nối lại. Chúng phải chờ một khoảng ngẫu nhiên trước (jitter, 15.14).

### 46.3 Gửi một tin nhắn

```
 A                Gateway          Chat service                     B
 │ send(clientId=x1, "hi") ─────────▶│
 │                                   │ seq = số kế tiếp của cuộc trò chuyện (121)
 │                                   │ lưu (cuộc trò chuyện, 121, x1, "hi")
 │◀──────────── ack(x1, seq=121) ────│  ← chỉ sau khi đã lưu   ✓ đã gửi
 │                                   │──── deliver(121, "hi") ───────▶│
 │                                   │◀─── received(121) ─────────────│  ✓✓ đã nhận
```

- Không nhận được ack? A gửi lại với **đúng** `clientId` cũ. Ràng buộc unique đảm bảo tin chỉ lưu một lần.
- `seq` lấy từ một nơi duy nhất cho mỗi cuộc trò chuyện: lệnh `INCR` nguyên tử trong Redis, hoặc partition đang giữ cuộc trò chuyện đó. Redis mất dữ liệu mới nhất thì số có thể bị lặp, nên kho lưu cũng phải từ chối cặp `(cuộc trò chuyện, seq)` trùng.
- `seq` bị thủng lỗ thì không sao. Bị lặp thì có.

### 46.4 Offline và nhiều thiết bị

Mỗi thiết bị nhớ `seq` cuối của mình và hỏi khi kết nối lại: `GET /conversations/42/messages?after=120&limit=100`. Nhờ vậy, giao trực tiếp chỉ là một bước **tối ưu**: nó hỏng thì lời gọi này vẫn mang đủ tin về. Thiết bị nhận 123 ngay sau 121 thì biết còn thiếu 122 và hỏi lại.

### 46.5 Nhóm

- **Tới vài trăm người:** lưu tin một lần, rồi giao cho từng thành viên đang online.
- **Kênh rất lớn:** đừng đẩy nội dung cho tất cả. Chỉ báo "có tin mới", để client tự tải khi mở kênh.

### 46.6 Đã đọc, số chưa đọc, đang online

```sql
CREATE TABLE members (
  conversation_id bigint,
  user_id         bigint,
  last_read_seq   bigint NOT NULL DEFAULT 0,
  PRIMARY KEY (conversation_id, user_id)
);
-- không bao giờ lùi lại, kể cả khi request tới sai thứ tự
UPDATE members SET last_read_seq = GREATEST(last_read_seq, 121)
WHERE conversation_id = 42 AND user_id = 7;
```

- Chưa đọc = `seq` mới nhất − `last_read_seq`. Mỗi thành viên một dòng, thay vì mỗi tin mỗi người một dòng. Con số này chỉ gần đúng khi `seq` có lỗ hoặc có tin bị xoá, dùng cho chấm đỏ thì ổn.
- **Đang online:** client gửi heartbeat mỗi 30 giây, Redis giữ `online:7` với TTL 60–90 giây. Hết heartbeat thì key tự mất. Chỉ báo cho những ai đang xem người đó.

### 46.7 Service thông báo

```
 các service ─▶ topic "notifications" ─▶ Notification service
                                        │ 1. đã gặp id sự kiện này? → dừng
                                        │ 2. người dùng có muốn nhận? giờ yên lặng? ngôn ngữ?
                                        │ 3. đã gửi quá nhiều? → gộp lại
                                        ├─▶ push queue  ─▶ APNs / FCM
                                        ├─▶ email queue ─▶ nhà cung cấp email
                                        └─▶ SMS queue   ─▶ nhà cung cấp SMS (tốn tiền)
```

- **Mỗi kênh một hàng đợi**, để nhà cung cấp SMS chậm không làm trễ push (bulkhead, 15.15). Mã đăng nhập đi làn riêng, nhanh hơn tin quảng cáo.
- Thử lại có backoff, rồi vào dead letter queue. Mã đăng nhập thì có thêm nhà cung cấp thứ hai.
- Nhà cung cấp vẫn có thể gửi hai lần: timeout không cho biết tin đã đi hay chưa. Mục tiêu là "hiếm khi trùng", và đừng để trong tin thứ gì gây hại nếu lặp lại.
- Nhà cung cấp push báo token không còn hợp lệ thì xoá token đó.

### 46.8 Nếu… thì sao?

| Câu hỏi | Trả lời |
| --- | --- |
| Mất sổ đăng ký trong Redis? | Client kết nối lại và đăng ký lại. Tin nhắn vẫn an toàn trong kho lưu |
| B kết nối từ hai thiết bị? | Sổ đăng ký giữ một tập kết nối, không phải một. Giao cho tất cả |
| Phải xoá một tin? | Giữ dòng đó, đánh dấu đã xoá, và gửi sự kiện "đã xoá" có `seq` riêng |
| Mã hoá đầu cuối? | Server lưu nội dung mà chính nó không đọc được, nên không còn tìm kiếm hay kiểm duyệt ở server |
| Có bắt buộc WebSocket? | Chỉ khi client cũng gửi nhiều. Chỉ nhận thông báo thì SSE đơn giản hơn (34.6) |

🎤 **Câu mở đầu:** "Em lưu trước, giao sau. Thứ tự dựa vào một số tăng dần theo từng cuộc trò chuyện, và cũng con số đó giúp thiết bị đồng bộ lại, nên việc giao trực tiếp được phép hỏng."
