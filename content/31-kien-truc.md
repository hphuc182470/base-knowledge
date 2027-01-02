---
number: 31
title: Kiến trúc & mô hình thiết kế
core: "Kiến trúc là quyết định xây tường ở đâu. Tường quanh một mảng nghiệp vụ dùng được nhiều năm. Tường quanh một công nghệ thì tính năng mới nào cũng phải đập."
ideas:
- "Bắt đầu với **một app có tường ngăn rõ bên trong** (modular monolith). Chỉ tách service khi có lý do tốt: team khác, lịch phát hành khác, tải khác hẳn."
- "**Hexagonal / Clean**: luật nghiệp vụ nằm ở giữa. Chúng không biết gì về Spring hay database."
- "**CQRS**: một mô hình để ghi, một mô hình khác để đọc. **Không** bắt buộc phải có event sourcing."
- "**Strangler fig**: thay hệ thống cũ từng mảnh một. Đừng viết lại tất cả cùng lúc."
quiz:
- q: Khi nào chưa nên dùng microservices?
  a: "Khi team còn nhỏ, nghiệp vụ còn thay đổi nhiều, và chưa có CI/CD với giám sát tốt. Một app có tường ngăn rõ thì rẻ hơn, và sau này vẫn tách được."
- q: CQRS có cần hai database không?
  a: "Không. Dạng đơn giản nhất chỉ là tách class đọc và class ghi, vẫn trên cùng một DB."
- q: Aggregate trong DDD là gì?
  a: "Một nhóm object thuộc về nhau. Chỉ sửa chúng qua cái chính, và trong một transaction."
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

### 31.2 📊 CQRS: một đường ghi, một đường đọc

```
 Command (ghi)                                   Query (đọc)
 Client ─▶ POST /orders ─▶ Command Handler ─▶ [Write DB: chuẩn hoá, ACID]
                                   │ publish event (Outbox/CDC)
                                   ▼
                              Kafka ──▶ Projector ──▶ [Read model: denormalized / ES / Redis]
 Client ─▶ GET /orders ──────────────────────────────▶ đọc thẳng Read model (nhanh, đúng dạng UI cần)
 Đổi lại: read model chỉ ĐỒNG BỘ SAU (eventual). Hợp khi tỷ lệ đọc:ghi chênh lớn (chính là Search + Booking).
```

### 31.3 📊 Event Sourcing: lưu chuyện đã xảy ra, không chỉ lưu hiện trạng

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

### 31.4 📊 Strangler Fig: từ một app lớn sang nhiều service, từng bước

```
 Giai đoạn 1:  Client ─▶ [Proxy/Gateway] ─▶ Monolith (làm hết)
 Giai đoạn 2:  Client ─▶ [Proxy/Gateway] ─┬─▶ Service mới "Payment" (đường /payments)
                                          └─▶ Monolith (phần còn lại)
 Giai đoạn 3:  ...cắt dần từng chức năng ... ─▶ monolith teo dần rồi tắt.
 Nguyên tắc: không viết lại "big bang"; mỗi bước đều chạy được và có thể quay lui.
```

### 31.5 📊 Load balancer: ai nhận request kế tiếp?

```
 Client ─▶ [Load Balancer] ─┬─▶ Server 1 (health ✔)
                            ├─▶ Server 2 (health ✔)
                            └─▶ Server 3 (health ✖  ← bị loại khỏi vòng quay)
```

| Thuật toán | Cách chọn | Hợp khi |
| --- | --- | --- |
| **Round-robin** | Lần lượt: 1,2,3,1,2,3… | Server nào, request nào cũng như nhau |
| **Weighted RR** | Server mạnh nhận nhiều hơn | Các server khác nhau |
| **Least connections** | Server đang ít việc nhất | Có request lâu hơn hẳn request khác |
| **IP hash / Consistent hash** | Cùng một client luôn tới cùng một server | Server đó nhớ gì đó về client (cache cục bộ, session) |

- **L4** làm việc với TCP: nhanh, nhưng không nhìn vào bên trong. **L7** hiểu HTTP: chọn được theo path hoặc header, và xử lý được TLS.
- **Health check** tìm ra server hỏng và ngừng gửi request tới. Hoặc nó hỏi `/health` định kỳ, hoặc nó thấy request thật bị lỗi.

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

**Dấu hiệu tách sai chỗ.** Một tính năng mà phải sửa và deploy nhiều service cùng lúc. Hai service dùng chung bảng. Một request phải hỏi lần lượt năm service. Vậy là bạn có một "distributed monolith": gom cái dở của cả hai bên.

**Để test canh tường giúp bạn.** Với Spring Modulith hoặc ArchUnit, bạn viết một test sẽ báo lỗi khi module này dùng ruột của module kia.
