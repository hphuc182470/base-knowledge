---
number: 34
title: Network & giao thức
part: G
core: Mỗi chuyến đi về trên mạng tốn thời gian thật. Phần lớn tối ưu giao thức là bớt số chuyến đi về.
ideas:
- '**TCP** tin cậy và có thứ tự; **UDP** nhanh và không hứa gì. HTTP/3 dựng lại độ tin cậy trên UDP (QUIC).'
- '**TLS 1.3** bắt tay 1 RTT. Tái sử dụng kết nối (keep-alive, pool) là tối ưu rẻ nhất.'
- '**HTTP/2** ghép nhiều request trên một kết nối; **HTTP/3** bỏ luôn nghẽn đầu hàng ở tầng TCP.'
- '**REST** cho API công khai, **gRPC** giữa các service, **GraphQL** khi client cần tự chọn dữ liệu.'
quiz:
- q: Vì sao TIME_WAIT tồn tại?
  a: Để ACK cuối có thể gửi lại nếu mất, và để gói tin trễ của kết nối cũ không lẫn vào kết nối mới cùng cổng.
- q: HTTP/2 còn nghẽn đầu hàng không?
  a: 'Còn ở tầng TCP: mất một gói thì mọi stream trên kết nối đó phải chờ. HTTP/3 giải quyết bằng QUIC.'
- q: SSE hay WebSocket?
  a: Chỉ server đẩy xuống thì SSE, đơn giản và tự kết nối lại. Hai chiều thường xuyên thì WebSocket.
- q: 502, 503, 504 khác nhau thế nào?
  a: '502: upstream trả lời sai. 503: dịch vụ đang không phục vụ được. 504: chờ upstream quá lâu.'
sources:
- title: 'RFC 9110: HTTP Semantics'
  url: https://www.rfc-editor.org/rfc/rfc9110
- title: 'RFC 9114: HTTP/3'
  url: https://www.rfc-editor.org/rfc/rfc9114
- title: 'JEP 517: HTTP/3 for the HTTP Client API'
  url: https://openjdk.org/jeps/517
- title: 'JEP 527: Post-Quantum Hybrid Key Exchange for TLS 1.3'
  url: https://openjdk.org/jeps/527
---

### 34.1 📊 Điều gì xảy ra khi gõ một URL?

```
 https://api.example.com/orders/5
   ① DNS: api.example.com ─▶ (cache) ─▶ resolver ─▶ ... ─▶ IP 203.0.113.10
   ② TCP: 3-way handshake  (SYN ─▶ SYN-ACK ─▶ ACK)
   ③ TLS: handshake (thoả thuận phiên bản, server gửi chứng chỉ, client kiểm tra, sinh khoá phiên)
   ④ HTTP: GET /orders/5  Host: api.example.com  ─▶ Load Balancer ─▶ Gateway ─▶ Service ─▶ DB
   ⑤ Response: 200 + JSON  ─▶ browser xử lý
```

### 34.2 📊 TCP 3-way handshake và đóng kết nối

```
 Client                 Server                         Đóng:  Client ─FIN─▶ ; ◀─ACK─ ; ◀─FIN─ Server ; ─ACK─▶
   │──── SYN ─────────▶│  (xin kết nối)                       (4 bước, có trạng thái TIME_WAIT)
   │◀─── SYN-ACK ──────│  (đồng ý)
   │──── ACK ─────────▶│  (xác nhận) ⇒ kết nối sẵn sàng
 Client gửi được dữ liệu sau 1 RTT (kèm luôn ACK cuối), cộng thêm 1 RTT cho TLS 1.3 ⇒ vì vậy dùng KEEP-ALIVE / connection pool để tái sử dụng kết nối.
```

### 34.3 📊 TLS handshake (rút gọn, TLS 1.3)

```
 Client                                        Server
   │── ClientHello (phiên bản, cipher, key share) ─▶│
   │◀─ ServerHello + chứng chỉ + key share + Finished ─│  (client kiểm chứng chỉ: do CA tin cậy ký? đúng domain? chưa hết hạn?)
   │── Finished ──────────────────────────────────▶│
   │══ từ đây mọi dữ liệu mã hoá bằng khoá phiên (đối xứng, nhanh) ══│
 TLS 1.3 chỉ cần 1 RTT (1.2 cần 2). Bất đối xứng dùng để THOẢ THUẬN khoá; đối xứng dùng để MÃ HOÁ dữ liệu.
```

### 34.4 HTTP/1.1 vs HTTP/2 vs HTTP/3

| | HTTP/1.1 | HTTP/2 | HTTP/3 |
| --- | --- | --- | --- |
| Truyền | Text, 1 request/kết nối tại 1 thời điểm | **Binary, multiplexing** nhiều request trên 1 kết nối | Như HTTP/2 nhưng trên **QUIC (UDP)** |
| Vấn đề | Head-of-line blocking, mở nhiều kết nối | HOL blocking ở tầng TCP | Khắc phục HOL của TCP, kết nối nhanh hơn (1 RTT gộp cả TLS, 0-RTT khi nối lại) |
| Header | Gửi lặp lại | Nén (HPACK) | Nén (QPACK) |

### 34.5 📊 REST vs gRPC vs GraphQL

```
 REST (HTTP+JSON)                 gRPC (HTTP/2 + Protobuf nhị phân)      GraphQL (1 endpoint, client chọn field)
 GET /users/1                      service UserService { rpc Get(Id) }    POST /graphql
 GET /users/1/orders  ─ nhiều call  ─ nhanh, hợp CÂU GỌI NỘI BỘ giữa       { user(id:1){ name orders{ total } } }
                                       microservice, có streaming          ─ 1 call lấy đúng dữ liệu cần
 Dễ dùng, cache được, phổ biến     Cần file .proto, browser hỗ trợ kém    Linh hoạt cho nhiều loại client; khó cache,
                                                                         dễ query nặng ⇒ cần giới hạn độ sâu
```

| | REST | gRPC | GraphQL |
| --- | --- | --- | --- |
| Hợp | API công khai | Service ↔ service | Frontend cần dữ liệu linh hoạt |
| Hiệu năng | Tốt | **Rất tốt** | Tuỳ query |
| Hợp đồng | OpenAPI (tuỳ chọn) | **.proto (bắt buộc, sinh code)** | Schema |

### 34.6 📊 Ba cách "đẩy" dữ liệu realtime tới client

```
 Short/Long POLLING        SSE (Server-Sent Events)          WEBSOCKET
 Client ─hỏi─▶ Server      Client ─1 request─▶ Server        Client ◀═══ 2 chiều, kết nối giữ mở ═══▶ Server
 (hỏi lặp lại, tốn)        Server ──đẩy liên tục (1 chiều)──▶  Hợp: chat, giá realtime, trạng thái booking
 Đơn giản, hợp thay đổi    Đơn giản, tự reconnect, qua HTTP   Mạnh nhất nhưng phức tạp hơn (scale, sticky, heartbeat)
 hiếm
```

🧪 **Trạng thái thanh toán trong bài Booking:** WebSocket/SSE để báo `CONFIRMED`; nếu mất kết nối thì FE **poll** `GET /bookings/{id}` làm phương án dự phòng.

### 34.7 Mã trạng thái HTTP hay dùng

| Nhóm | Mã | Ý nghĩa |
| --- | --- | --- |
| 2xx | 200 OK · 201 Created · 202 Accepted (nhận, xử lý sau) · 204 No Content | Thành công |
| 3xx | 301 vĩnh viễn · 302 tạm thời · 304 Not Modified | Chuyển hướng/cache |
| 4xx | 400 sai request · 401 chưa xác thực · 403 không có quyền · 404 · 409 xung đột · 410 Gone · 422 ·**429 quá nhiều request** | Lỗi phía client |
| 5xx | 500 · 502 Bad Gateway · 503 Service Unavailable · 504 Gateway Timeout | Lỗi phía server |

### 34.8 Cập nhật và mở rộng

**HTTP/3 trong Java.** `java.net.http.HttpClient` hỗ trợ HTTP/3 từ **Java 26** (JEP 517), phải chọn rõ:

```java
HttpClient client = HttpClient.newBuilder().version(HttpClient.Version.HTTP_3).build();
```

**Kết nối TLS chuẩn bị cho máy tính lượng tử.** Java 27 thêm trao đổi khoá lai (X25519 kết hợp ML-KEM) cho TLS 1.3 (JEP 527), chống kiểu "thu thập hôm nay, giải mã sau này".

**Chọn mã trạng thái hay nhầm:** `201` khi tạo xong, `202` khi mới nhận việc, `204` khi không có nội dung trả về, `409` khi xung đột trạng thái, `422` khi cú pháp đúng nhưng nội dung không hợp lệ.
