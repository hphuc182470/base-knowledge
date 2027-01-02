---
number: 34
title: Network & giao thức
core: "Mỗi lượt đi về trên mạng đều mất thời gian. Hầu hết mẹo trong chương này chỉ làm một việc: bớt số lượt."
ideas:
- "**TCP**: thứ gì cũng tới nơi, đúng thứ tự. **UDP**: nhanh, nhưng không hứa gì. HTTP/3 dùng UDP rồi tự thêm lời hứa vào (QUIC)."
- "**TLS 1.3** cần 1 lượt đi về (1 RTT) để lập đường truyền kín. Mẹo rẻ nhất: giữ kết nối lại để dùng tiếp (keep-alive, pool)."
- "**HTTP/2** gửi nhiều request trên một kết nối. **HTTP/3** còn bảo đảm mất một gói tin thì các request khác không phải dừng."
- "**REST** cho bên ngoài, **gRPC** giữa các service, **GraphQL** khi client muốn tự chọn dữ liệu."
quiz:
- q: Vì sao TIME_WAIT tồn tại?
  a: "Tiếng \"OK\" cuối có thể bị mất, và phải gửi lại. Và gói tin tới muộn của kết nối cũ không được lọt vào kết nối mới."
- q: HTTP/2 còn nghẽn đầu hàng không?
  a: "Có, ở tầng TCP: mất một gói là mọi request trên kết nối đó phải chờ. HTTP/3 giải quyết bằng QUIC."
- q: SSE hay WebSocket?
  a: "Chỉ server nói? SSE: đơn giản và tự nối lại. Hai bên cùng nói nhiều? WebSocket."
- q: 502, 503, 504 khác nhau thế nào?
  a: "502: server phía sau trả lời sai. 503: hiện giờ tôi không phục vụ được. 504: server phía sau trả lời quá lâu."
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
| Gửi thế nào | Dạng chữ, mỗi lúc 1 request trên một kết nối | **Nhị phân, nhiều request cùng lúc** trên 1 kết nối (multiplexing) | Như HTTP/2, nhưng chạy trên **QUIC (UDP)** |
| Điểm yếu | Một request chậm chặn các request khác, nên trình duyệt phải mở nhiều kết nối | Mất một gói là tất cả dừng (TCP) | Đã giải quyết. Và kết nối nhanh hơn: 1 RTT gồm cả TLS, 0-RTT ở lần sau |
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

### 34.6 📊 Server muốn nói trước: 3 cách

```
 Short/Long POLLING        SSE (Server-Sent Events)          WEBSOCKET
 Client ─hỏi─▶ Server      Client ─1 request─▶ Server        Client ◀═══ 2 chiều, kết nối giữ mở ═══▶ Server
 (hỏi lặp lại, tốn)        Server ──đẩy liên tục (1 chiều)──▶  Hợp: chat, giá realtime, trạng thái booking
 Đơn giản, hợp thay đổi    Đơn giản, tự reconnect, qua HTTP   Mạnh nhất nhưng phức tạp hơn (scale, sticky, heartbeat)
 hiếm
```

🧪 **Trong bài đặt vé:** trang web nhận tin `CONFIRMED` qua WebSocket hoặc SSE. Mất kết nối thì nó **hỏi lại liên tục** bằng `GET /bookings/{id}`.

### 34.7 HTTP status code cần biết

| Nhóm | Mã | Ý nghĩa |
| --- | --- | --- |
| 2xx | 200 OK · 201 Created · 202 Accepted (nhận, xử lý sau) · 204 No Content | Thành công |
| 3xx | 301 vĩnh viễn · 302 tạm thời · 304 Not Modified | Chuyển hướng/cache |
| 4xx | 400 request sai · 401 bạn là ai? · 403 bạn không được phép · 404 không có · 409 xung đột · 410 đã mất hẳn · 422 nội dung sai · **429 quá nhiều request** | Lỗi phía client |
| 5xx | 500 · 502 Bad Gateway · 503 Service Unavailable · 504 Gateway Timeout | Lỗi phía server |

### 34.8 Cập nhật và mở rộng

**HTTP/3 trong Java.** `java.net.http.HttpClient` hỗ trợ HTTP/3 từ **Java 26** (JEP 517), phải chọn rõ:

```java
HttpClient client = HttpClient.newBuilder().version(HttpClient.Version.HTTP_3).build();
```

**Chuẩn bị cho máy tính lượng tử.** Kẻ tấn công có thể lưu dữ liệu của bạn hôm nay, rồi nhiều năm sau mở bằng máy lượng tử. Java 27 chống lại điều đó trong TLS 1.3: trộn cách trao đổi khoá mới (ML-KEM) với cách cũ (X25519) (JEP 527).

**Các mã hay nhầm:** `201`: đã tạo ra cái mới. `202`: tôi nhận việc rồi, chưa làm xong. `204`: xong, không có gì để trả. `409`: không hợp với trạng thái hiện tại. `422`: đọc được, nhưng nội dung sai.
