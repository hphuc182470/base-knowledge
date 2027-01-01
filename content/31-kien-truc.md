---
number: 31
title: Kiến trúc & mô hình thiết kế
part: G
core: Kiến trúc là chọn chỗ đặt ranh giới. Ranh giới theo nghiệp vụ thì sống lâu, theo kỹ thuật thì hay phải sửa chéo.
ideas:
- 'Bắt đầu bằng **modular monolith**, tách service khi có lý do rõ: đội khác, nhịp deploy khác, tải khác.'
- '**Hexagonal / Clean**: nghiệp vụ ở giữa, không biết tới framework hay DB.'
- '**CQRS** tách mô hình đọc và ghi; **không** bắt buộc có event sourcing.'
- '**Strangler fig** để thay hệ cũ từng phần thay vì viết lại từ đầu.'
quiz:
- q: Khi nào chưa nên dùng microservices?
  a: Đội nhỏ, nghiệp vụ chưa ổn định, chưa có CI/CD và giám sát tốt. Modular monolith rẻ hơn và tách ra sau được.
- q: CQRS có cần hai database không?
  a: Không. Mức đơn giản nhất chỉ là tách class đọc và class ghi trên cùng một DB.
- q: Aggregate trong DDD là gì?
  a: Nhóm object luôn phải nhất quán cùng nhau, sửa qua một gốc duy nhất và trong một transaction.
sources:
- title: 'Martin Fowler: Monolith First'
  url: https://martinfowler.com/bliki/MonolithFirst.html
- title: 'Martin Fowler: CQRS'
  url: https://martinfowler.com/bliki/CQRS.html
- title: Spring Modulith
  url: https://docs.spring.io/spring-modulith/reference/
---

### 31.1 📊 Layered vs Hexagonal (Ports & Adapters) / Clean Architecture

```
 LAYERED (truyền thống)                      HEXAGONAL (nghiệp vụ ở giữa, không phụ thuộc hạ tầng)
 Controller                                      ┌───────────────── Adapters (ngoài) ────────────────┐
     ▼                                           │  REST Controller   Kafka Listener   CLI           │
 Service ────────▶ phụ thuộc xuống               │        │ gọi            │ gọi          │           │
     ▼                                           │   ┌────▼────────────────▼──────────────▼─────┐    │
 Repository ─▶ DB                                │   │   Ports vào (use case interface)         │    │
 Nghiệp vụ dễ dính vào JPA/Spring               │   │   ┌────────── DOMAIN (thuần Java) ──────┐ │    │
                                                 │   │   │ entity, value object, quy tắc      │ │    │
                                                 │   │   └─────────────────────────────────────┘ │    │
                                                 │   │   Ports ra (OrderRepository, PaymentPort)  │    │
                                                 │   └────▲────────────────▲──────────────▲─────┘    │
                                                 │  JPA Adapter      HTTP Client Adapter  Kafka Producer
                                                 └────────────────────────────────────────────────────┘
 Lợi ích: test nghiệp vụ không cần DB/Spring; đổi DB/gateway chỉ đổi adapter (chính là Dependency Inversion).
```

### 31.2 📊 CQRS (tách đường Ghi và đường Đọc)

```
 Command (ghi)                                   Query (đọc)
 Client ─▶ POST /orders ─▶ Command Handler ─▶ [Write DB: chuẩn hoá, ACID]
                                   │ publish event (Outbox/CDC)
                                   ▼
                              Kafka ──▶ Projector ──▶ [Read model: denormalized / ES / Redis]
 Client ─▶ GET /orders ──────────────────────────────▶ đọc thẳng Read model (nhanh, đúng dạng UI cần)
 Đổi lại: read model chỉ ĐỒNG BỘ SAU (eventual). Hợp khi tỷ lệ đọc:ghi chênh lớn (chính là Search + Booking).
```

### 31.3 📊 Event Sourcing (lưu SỰ KIỆN thay vì trạng thái)

```
 Truyền thống: bảng account(balance=70)  — chỉ thấy kết quả cuối
 Event Sourcing: event store (chỉ thêm, bất biến):
   1. AccountOpened(0)   2. Deposited(100)   3. Withdrawn(30)
   Trạng thái hiện tại = REPLAY: 0 +100 −30 = 70
   Snapshot định kỳ (VD mỗi 100 event) để replay nhanh.
 + Có audit trail trọn vẹn, "quay ngược thời gian" được, dễ tạo read model mới.
 − Phức tạp, truy vấn trạng thái phải qua projection, thay đổi schema event khó. Thường đi cùng CQRS.
 (Sổ cái kép ở mục 21 là cùng tinh thần: chỉ INSERT, không UPDATE.)
```

### 31.4 📊 Strangler Fig (chuyển monolith sang microservice từng bước)

```
 Giai đoạn 1:  Client ─▶ [Proxy/Gateway] ─▶ Monolith (làm hết)
 Giai đoạn 2:  Client ─▶ [Proxy/Gateway] ─┬─▶ Service mới "Payment" (đường /payments)
                                          └─▶ Monolith (phần còn lại)
 Giai đoạn 3:  ...cắt dần từng chức năng ... ─▶ monolith teo dần rồi tắt.
 Nguyên tắc: không viết lại "big bang"; mỗi bước đều chạy được và có thể quay lui.
```

### 31.5 📊 Load Balancer và các thuật toán

```
 Client ─▶ [Load Balancer] ─┬─▶ Server 1 (health ✔)
                            ├─▶ Server 2 (health ✔)
                            └─▶ Server 3 (health ✖  ← bị loại khỏi vòng quay)
```

| Thuật toán | Cách chọn | Hợp khi |
| --- | --- | --- |
| **Round-robin** | Lần lượt 1,2,3,1,2,3… | Server đồng đều, request đồng đều |
| **Weighted RR** | Server mạnh nhận nhiều hơn | Server không đồng đều |
| **Least connections** | Server đang ít kết nối nhất | Request có thời gian xử lý chênh lệch |
| **IP hash / Consistent hash** | Cùng client/key → cùng server | Cần **sticky** (cache cục bộ, session) |

- **L4** (TCP, nhanh, không đọc nội dung) vs **L7** (HTTP, route theo path/header, TLS termination).
- **Health check** chủ động (`/health`) và thụ động (theo lỗi thực tế) để loại server hỏng.

### 31.6 📊 Caching nhiều tầng

```
 Browser cache ─▶ CDN (ảnh/JS/CSS gần user) ─▶ API Gateway cache ─▶ App (Caffeine, in-process, ~ns)
      ─▶ Redis (dùng chung, ~ms) ─▶ DB buffer pool (cache của DB) ─▶ đĩa
 Càng gần user càng nhanh nhưng càng khó huỷ (invalidate). Quy tắc: cache dữ liệu đọc nhiều, ít đổi; đặt TTL; có chiến lược xoá.
```

### 31.7 📊 Reverse proxy / API Gateway / BFF

```
 Mobile ─▶ [BFF mobile] ─┐                       Reverse proxy (Nginx): TLS, nén, cache tĩnh, chuyển tiếp
 Web    ─▶ [BFF web   ] ─┼─▶ [API Gateway] ─▶ services    API Gateway: auth, rate limit, routing, tổng hợp
                          │                                BFF: gộp/biến đổi dữ liệu đúng dạng từng loại client
```

### 31.8 Cập nhật và mở rộng

**Dấu hiệu tách service sai chỗ:** một tính năng phải sửa và deploy nhiều service cùng lúc, hai service dùng chung bảng, hoặc một request phải gọi đồng bộ qua năm service. Khi đó bạn có một "distributed monolith": đủ nhược điểm của cả hai phía.

**Kiểm tra ranh giới module tự động.** Spring Modulith và ArchUnit cho phép viết test để module này không gọi vào phần nội bộ của module kia.
