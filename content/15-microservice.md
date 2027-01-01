---
number: 15
title: Microservice, REST, Saga, Resilience, Observability, CDC
part: D
core: Tách service thì mỗi lời gọi hàm thành một lời gọi mạng có thể chậm, mất hoặc lặp. Phần lớn pattern ở đây để sống chung với ba điều đó.
ideas:
- Mọi lời gọi ra ngoài cần **timeout**, retry có **backoff + jitter**, và **circuit breaker**. Chỉ retry thứ idempotent.
- '**Saga** thay transaction phân tán bằng chuỗi bước cục bộ, mỗi bước có bước bù. Saga **không có isolation**.'
- '**Outbox** giải quyết ghi DB và phát event cùng lúc; **Inbox** giải quyết nhận trùng.'
- 'Quan sát bằng ba tín hiệu: **metrics** báo có chuyện, **traces** chỉ chỗ, **logs** nói lý do.'
quiz:
- q: Choreography hay Orchestration?
  a: Flow ngắn, ít service thì choreography. Flow nhiều bước, nhiều nhánh, cần theo dõi tập trung thì orchestration.
- q: Vì sao cần outbox thay vì lưu DB rồi gửi Kafka?
  a: Hai hệ thống không có transaction chung. Chết giữa hai bước là mất event hoặc có event ma. Outbox ghi cả hai vào cùng một transaction DB.
- q: Có outbox rồi thì hết trùng chưa?
  a: Chưa. Relay có thể gửi xong rồi chết trước khi đánh dấu, nên gửi lại. Consumer vẫn phải idempotent.
- q: Liveness probe có nên kiểm tra DB không?
  a: Không. DB chậm sẽ khiến mọi pod bị restart cùng lúc. Kiểm tra DB thuộc về readiness, và cũng nên cân nhắc.
- q: Retry không có jitter thì gây ra gì?
  a: Các client lỗi cùng lúc sẽ thử lại cùng lúc, tạo từng đợt sóng tải làm service không hồi được.
sources:
- title: 'Microsoft: Saga pattern'
  url: https://learn.microsoft.com/en-us/azure/architecture/patterns/saga
- title: 'microservices.io: Transactional Outbox'
  url: https://microservices.io/patterns/data/transactional-outbox.html
- title: 'Debezium: Outbox Event Router'
  url: https://debezium.io/documentation/reference/stable/transformations/outbox-event-router.html
- title: 'RFC 9457: Problem Details for HTTP APIs'
  url: https://www.rfc-editor.org/rfc/rfc9457
- title: 'IETF draft: Idempotency-Key Header'
  url: https://datatracker.ietf.org/doc/draft-ietf-httpapi-idempotency-key-header/
- title: OpenTelemetry
  url: https://opentelemetry.io/docs/what-is-opentelemetry/
---

### 15.1 Service boundary

**Nguyên tắc chia service:**

- Dựa trên **DDD Bounded Context** (ranh giới nghiệp vụ).
- **High cohesion** (bên trong gắn kết) / **low coupling** (bên ngoài lỏng lẻo).
- **Data ownership:** mỗi service **sở hữu DB riêng**; service khác phải **đi qua API**.

**Sai lầm hay gặp:**

- Chia **theo tầng kỹ thuật** (`UserService`, `ValidationService`…).
- Chia **quá nhỏ** (nano-service).
- **Shared database ẩn** — coupling ở tầng dữ liệu.

**Shared DB/Redis — ngoài vi phạm ownership còn gây nhiều hậu quả:**

1. **Noisy neighbor:** 1 service tệ chiếm connection pool/lock → làm service khác chậm.
2. **Migrate schema phải phối hợp** → mất **independent deploy**.
3. Cám dỗ **ACID xuyên service** (coupling ẩn; sau này tách rất đau, lúc đó mới cần Saga).
4. **Không scale độc lập**; không chọn được công nghệ phù hợp (**polyglot persistence**).
5. **Bảo mật:** 1 credential dùng chung → lộ là lộ cả bảng `payments`.
6. **Backup / retention / compliance** không tách được theo độ nhạy cảm.
7. **Redis chung bị eviction chéo:** key quan trọng của service này bị đẩy ra vì áp lực của service kia.
8. **Testing / CI-CD nặng:** Testcontainers phải biết schema của service khác.
   → **Shared DB = tái tạo lại monolith ở tầng dữ liệu.**

**Không có FK xuyên DB:** `payments.booking_id` chỉ là **tham chiếu logic**. Muốn JOIN thì **gọi API + gộp ở BFF/read model**; chấp nhận rủi ro **orphan reference**, tự đảm bảo bằng event/code.

### 15.2 REST API

**Resource là danh từ:**

```
GET    /orders          → danh sách
GET    /orders/{id}     → 1 đơn
POST   /orders          → tạo mới
PUT    /orders/{id}     → thay TOÀN BỘ
PATCH  /orders/{id}     → sửa MỘT PHẦN
DELETE /orders/{id}     → xoá
GET    /orders/{id}/items   → lồng khi có quan hệ
```

❌ Tránh `/getOrder`, `/createOrder`. Search: `GET /flights?origin=&destination=&date=` đúng REST hơn `GET /flights/search`.

**Versioning:**

| Cách | Ưu / nhược |
| --- | --- |
| **URI** (`/v1/orders`) | Dễ route/audit, banking hay dùng |
| **Header** | URL sạch nhưng khó test |
| **Query param** | Dễ nhầm |

**Idempotency:** GET/PUT/DELETE vốn idempotent (gọi nhiều lần = kết quả như 1 lần). **POST thì không**, và **PATCH cũng không được đảm bảo** (VD "cộng thêm 1") → dùng **`Idempotency-Key`** (UUID do client sinh): server lưu key + kết quả; gọi trùng key thì **trả lại kết quả cũ**. `UNIQUE` constraint ở DB là lớp bảo vệ cuối.

**Errors:**

- Dùng **HTTP status đúng nghĩa:** 400 (request sai), 401 (chưa xác thực), 403 (không có quyền), 404, 409 (xung đột), 422 (không hợp lệ về nghiệp vụ), 500.
- ❌ **Không** trả `200` kèm `success:false`.
- Body theo **RFC 9457** (Problem Details, thay thế RFC 7807 từ 2023), `Content-Type: application/problem+json`:

```json
{"type":"/errors/out-of-stock","title":"Out of stock","status":409,"detail":"Seat 12A đã bị giữ","traceId":"abc123"}
```

**Pagination:**

| | Offset | Cursor |
| --- | --- | --- |
| Cách | `?offset=100&limit=20` | `?cursor=<token>&limit=20` |
| Ưu | Đơn giản | **Ổn định**, nhanh với data lớn/traffic cao |
| Nhược | **Lệch** khi data đổi (thêm/xoá giữa chừng), **chậm khi offset lớn** | Không nhảy tới trang bất kỳ |

- Luôn có `limit` **mặc định và tối đa**.

### 15.3 Sync vs Async

- **Sync (REST):** cần **kết quả ngay**; nhưng có **coupling về thời gian**, và **cascading failure** (lỗi dây chuyền) nếu thiếu circuit breaker.
- **Async (Kafka):** **decouple** thời gian & khả dụng.
  - **Event Notification:** event **chỉ chứa ID**; consumer **gọi lại** để lấy data (message nhỏ, nhưng thêm 1 call).
  - **Event-Carried State Transfer:** event **mang đủ data** (giảm số call; cần quản lý **schema evolution**).

### 15.4 Data consistency: Saga, Outbox, Eventual Consistency

#### 15.4.1 Vấn đề: không có một ACID transaction xuyên service

Mỗi microservice có **database riêng**, nên không thể mở một `BEGIN ... COMMIT` bao trùm cả Order, Seat và Payment. Hai-phase commit (**2PC / XA**) tồn tại, nhưng nó giữ lock xuyên service, chậm, và nếu một bên không trả lời thì cả nhóm bị treo. Vì vậy hệ thống phân tán thường dùng **Saga**.

> **Saga** = một chuỗi **local transaction**. Mỗi step tự **commit** trong database của service đó. Nếu một step sau thất bại, Saga chạy **compensating transaction** để hoàn tác nghiệp vụ của các step đã commit trước đó.

💡 **Saga chỉ có ACD, thiếu chữ I.** Mỗi local transaction vẫn Atomic, Consistent, Durable với chính nó. Nhưng **Isolation xuyên suốt cả saga không có**: dữ liệu của step đã commit lộ ra cho người khác đọc ngay, trong khi saga chưa kết thúc. Toàn bộ mục **15.4c** (race condition trong Saga) là hệ quả trực tiếp của điều này.

🧪 **Ví dụ đặt vé** (dùng xuyên suốt):

| Step | Local transaction đã commit | Compensating transaction nếu step sau lỗi |
| --- | --- | --- |
| 1. Order | Tạo order `PENDING` | `CancelOrder` |
| 2. Seat | `ReserveSeat` (ghế `AVAILABLE` → `RESERVED`) | `ReleaseSeat` |
| 3. Payment | `ChargePayment` (trừ 150.000 đồng) | `RefundPayment` |
| 4. Order | `ConfirmOrder` (`CONFIRMED`) | Không còn step sau |

#### 15.4.2 Ba loại transaction trong một Saga (quyết định thứ tự step)

| Loại | Ý nghĩa | Ví dụ |
| --- | --- | --- |
| **Compensable transaction** | Có thể hoàn tác bằng compensating transaction | `ReserveSeat`, `CreateOrder` |
| **Pivot transaction** | Điểm "không quay đầu": nếu nó commit thì saga phải chạy tới cuối (go/no-go) | `ChargePayment` |
| **Retriable transaction** | Đứng sau pivot, **luôn retry được cho đến khi thành công**, không cần compensation | `ConfirmOrder`, gửi email, xuất vé |

✅ **Quy tắc sắp xếp step:** compensable (dễ tranh chấp, dễ hoàn tác) đứng **trước** → pivot → retriable (không hoàn tác được) đứng **sau**.

#### 15.4.3 Hai kiểu Saga: Choreography và Orchestration

**Choreography** — mỗi service **lắng nghe event** và tự **publish event kế tiếp** (qua Kafka). Không có người điều phối.

- ✅ Không có **SPOF**, **loose coupling**: thêm Notification chỉ cần **thêm một consumer**, không phải sửa Payment.
- ❌ Khó thấy **toàn bộ flow** (logic rải rác trong nhiều service); khó test và debug; có nguy cơ **cyclic dependency** giữa các topic.
- 💡 Cần một **saga log / tracking service** chỉ để quan sát (không điều khiển).

**Orchestration** — một **orchestrator** gọi từng step và quyết định **step tiếp theo hoặc compensation**. Orchestrator lưu **saga state** vào **database riêng** (không chỉ cache, vì cần **durability**) và **ghi state trước khi gọi step tiếp**, để crash giữa chừng vẫn resume được.

- ✅ Logic **tập trung** một chỗ, dễ audit, dễ test.
- ❌ Thêm một service phải vận hành; thêm step mới (VD Notification) phải **sửa orchestrator**; nếu nhồi cả logic nghiệp vụ vào thì thành **God object** (orchestrator chỉ nên điều phối, quy tắc nghiệp vụ để ở từng service).

| | Choreography | Orchestration |
| --- | --- | --- |
| Ai quyết định step kế tiếp | Mỗi service tự quyết | Orchestrator quyết |
| Coupling | Thấp (qua event) | Cao hơn (orchestrator biết các service con) |
| Quan sát toàn flow | Khó | Dễ |
| Thêm step mới | Thêm consumer, không sửa service cũ | Sửa orchestrator |
| Hợp với | Flow **đơn giản, ít service** (2–4 bước), hoặc chỉ cần phát event cho nhiều bên nghe | Flow **phức tạp, nhiều bước/nhánh điều kiện**, cần theo dõi và xử lý lỗi tập trung |

**Cách tự thiết kế** "A produce lên topic A, B consume rồi produce lên topic state của B, A consume lại" chính là **Choreography chuẩn**.

#### 15.4.4 Compensation (compensating transaction)

- Chạy theo **thứ tự ngược lại (LIFO)** của các step đã commit.
- Là **hành động nghiệp vụ ngược** (refund, cancel order, release seat), **không phải rollback** của database.
- Compensation **cũng có thể fail** → **retry với exponential backoff** → vẫn lỗi thì đẩy vào **Dead Letter Queue (DLQ)** và cảnh báo để người can thiệp. Cần **dashboard theo dõi stuck saga**.
- Compensation phải **idempotent** (chạy 2 lần kết quả như 1 lần) và **retryable** (chạy lại được bao nhiêu lần cũng an toàn).
- Cần **timeout cho từng step**. Rủi ro của timeout: compensate nhầm một step thực ra vẫn đang chạy → xử lý ở **Case 5** (15.4c).

#### 15.4.5 Outbox, delivery semantics, eventual consistency

- **Dual write problem:** ghi database rồi `kafka.send()` là **hai thao tác không atomic**. Database commit xong, app chết → **mất event**. Giải pháp là **Transactional Outbox** (xem **Case 4**, sơ đồ **15.12**).
- **Delivery semantics:** message broker chỉ đảm bảo **at-least-once** (có thể giao lặp). Ở tầng nghiệp vụ ta đạt **effectively-once** bằng **idempotent consumer** (xem **Case 3**). "Exactly-once" thuần túy giữa các service gần như không tồn tại.
- **Eventual consistency:** dữ liệu của các service nhất quán **sau một khoảng thời gian**, không phải ngay lập tức. UI phải có trạng thái trung gian như **"Processing…"**.
- **Saga trong Booking:** reserve resource → initiate payment → thành công: confirm; thất bại: compensation (release seat). Với Choreography, sơ đồ **không có "hộp" riêng** cho Saga: logic nằm trong hai consumer.

### 15.4b Chọn Orchestration hay Choreography khi trình bày

🎤 Chọn **Choreography** khi flow ngắn, tuyến tính và muốn thể hiện **decoupling** (Booking ↔ Payment là ví dụ vừa vặn). Chọn **Orchestration** khi có nhiều bước, nhiều nhánh, cần nhìn thấy trạng thái toàn flow ở một chỗ. **Quan trọng là nói rõ lý do** của lựa chọn.

*(Ghi chú: trong bản gốc mục này tên là "Distributed lock & ở ranh giới" nhưng nội dung nói về Orchestration vs Choreography; đã đổi tên cho đúng.)*

### 15.4c Race condition trong Saga (8 trường hợp hay gặp, mỗi trường hợp một cách dùng phổ biến nhất)

**Một câu:** race condition trong Saga là kết quả đúng hay sai phụ thuộc vào **thứ tự xen kẽ** giữa các lần commit, các message, và các request. Mỗi step là một local transaction đã commit. Step sau chỉ chạy khi message tới. Trong khoảng giữa hai lần commit, dữ liệu đã lộ ra ngoài trong khi nghiệp vụ chưa có kết quả cuối.

💡 Trong Java, race là hai thread xen vào giữa lúc **read** và lúc **write** của một biến dùng chung (`count++`). Trong Saga, "hai thread" là **hai saga** (hoặc một saga và một job, hoặc một message bị giao hai lần), còn "biến dùng chung" là ghế, số dư, status của order. Cửa sổ race **dài hơn nhiều**, vì nó trải qua cả message queue.

✅ **Nguyên tắc của mục này:** mỗi trường hợp chỉ giữ **một** cách làm, là cách **phổ biến và được khuyên dùng nhất** trong thực tế. Không liệt kê phương án thay thế để tránh phân vân.

#### Bối cảnh dùng xuyên suốt

Còn **đúng 1 ghế A1**, giá **150.000 đồng**. Hai khách **An** và **Bình** cùng bấm đặt. Seat có ba status: `AVAILABLE` → `RESERVED(holder=sagaId)` → `CONFIRMED`.

```
 Order          Seat            Payment          Order
 PENDING   →   RESERVED   →    CHARGED     →    CONFIRMED
   │              │               │                │
   └─ commit      └─ commit       └─ commit        └─ commit
        ▲               ▲               ▲
        └─ khoảng giữa các commit: ai cũng đọc được dữ liệu đã commit,
           mà saga vẫn có thể fail và chạy compensation
```

#### Bảng tổng quan 8 case (mỗi case một cách)

| # | Race condition | Cách dùng duy nhất | Chặn ở đâu |
| - | --- | --- | --- |
| 1 | **Duplicate request** từ client (double click, retry) tạo 2 saga | **Idempotency-Key** + `UNIQUE` constraint | API của service khởi tạo saga |
| 2 | **Lost update / oversell** (2 saga cùng đọc còn 1 ghế) | **Conditional UPDATE** (`WHERE status = 'AVAILABLE'`) | Database của Seat |
| 3 | **Duplicate message** (at-least-once giao lặp) | **Idempotent Consumer** với **Inbox table** | Consumer |
| 4 | **Dual write** (DB commit nhưng message mất) | **Transactional Outbox** + **Debezium** | Producer |
| 5 | **Out-of-order / late reply** (Cancel tới trước Reserve, success tới sau timeout) | **State machine guard** (conditional UPDATE theo status) | Mọi handler |
| 6 | **Dirty read nghiệp vụ** (đọc dữ liệu saga chưa xong rồi hành động) | **Semantic Lock** (status `PENDING`/`RESERVED`, chỉ hành động khi `CONFIRMED`) | Mọi reader/job |
| 7 | **Late compensation** (lệnh `Release` tới sau khi ghế thuộc saga khác) | **Compensation có điều kiện owner** (`WHERE holder = :sagaId`) | Handler của compensation |
| 8 | **Concurrent commands trên cùng một aggregate** (user Cancel cùng lúc Payment success) | **Optimistic Locking** (`@Version`) | Aggregate (Order) |

---

#### Case 1 — Duplicate request từ client

**Tình huống:** An bấm "Đặt vé" hai lần, hoặc app mobile bị timeout rồi **retry**. Hai request `POST /bookings` giống hệt nhau tới. Nếu không chặn, hệ thống tạo **hai order và hai saga**, giữ chỗ và trừ tiền hai lần.

```
 t1  POST /bookings (lần 1) ──▶ tạo order #1, start saga #1
 t2  POST /bookings (lần 2, retry) ──▶ tạo order #2, start saga #2   ← 2 saga cho 1 ý định
```

✅ **Cách dùng: Idempotency-Key.** Client sinh một UUID cho mỗi ý định đặt vé, gửi trong header `Idempotency-Key`. Server lưu key vào bảng có **`PRIMARY KEY`/`UNIQUE`** **trong cùng transaction** với việc tạo order. Request thứ hai insert trùng key → 0 row → trả lại **response đã lưu**.

```java
@Transactional
public BookingResponse create(String idempotencyKey, CreateBooking req) {
    // INSERT ... ON CONFLICT (key) DO NOTHING  → trả về số row đã ghi
    if (idempotencyRepo.insertIfAbsent(idempotencyKey, hash(req)) == 0) {
        return idempotencyRepo.findResponse(idempotencyKey, hash(req)); // trả kết quả cũ, không start saga mới
    }
    Order order = orderRepo.save(Order.pending(req));
    outbox.add(new StartSaga(order.getId()));                // xem Case 4
    idempotencyRepo.saveResponse(idempotencyKey, response(order));
    return response(order);
}
```

⚠️ **Lưu ý:**

- Vì sao **UNIQUE constraint của database** mà không phải check-rồi-insert hay Redis `SETNX`: hai request đến **cùng lúc** thì check-rồi-insert vẫn race (TOCTOU). `UNIQUE` là atomic và nằm **cùng transaction** với việc ghi order.
- Cùng `Idempotency-Key` nhưng **payload khác** → trả `422`. Request đầu vẫn **đang xử lý** → trả `409` hoặc `202` kèm trạng thái "in progress".
- Key cần **TTL/cleanup** (ví dụ 24–48 giờ).

---

#### Case 2 — Lost update / oversell (hai saga cùng giành ghế cuối)

**Tình huống:** Seat Service **đọc ra ứng dụng rồi mới ghi lại**:

```java
// ❌ read-then-write: TOCTOU
Seat seat = repo.findById("A1").orElseThrow();   // status = AVAILABLE
if (seat.getStatus() != AVAILABLE) throw new SoldOutException();
seat.setStatus(RESERVED);
seat.setHolder(sagaId);
repo.save(seat);
```

`findById` và `save` nằm trong một transaction, nhưng **hai transaction của hai saga vẫn xen vào nhau được**. Với `READ COMMITTED`, cả An và Bình cùng đọc `AVAILABLE` trước khi ai kịp ghi.

```
 t1  An   đọc A1 = AVAILABLE
 t2  Bình đọc A1 = AVAILABLE
 t3  An   ghi  RESERVED, holder=An
 t4  Bình ghi  RESERVED, holder=Bình     ← đè lên An
 t5  Payment trừ tiền An; t6 Payment trừ tiền Bình   → 1 ghế, 2 lần trừ tiền
```

✅ **Cách dùng: Conditional UPDATE** (atomic check-and-set trong **một câu SQL**). Việc kiểm tra điều kiện và ghi diễn ra **nguyên tử** trong database.

```sql
UPDATE seat
SET    status = 'RESERVED', holder = :sagaId
WHERE  id = 'A1' AND status = 'AVAILABLE';
-- Với tồn kho dạng số lượng:
-- UPDATE stock SET quantity = quantity - :n WHERE sku = :sku AND quantity >= :n;
```

```java
@Modifying
@Query("update Seat s set s.status = 'RESERVED', s.holder = :sagaId " +
       "where s.id = :id and s.status = 'AVAILABLE'")
int reserveIfAvailable(String id, String sagaId);   // trả về rows affected

// Handler
if (seatRepo.reserveIfAvailable("A1", cmd.sagaId()) == 0) {
    return SeatReserveFailed.soldOut(cmd.sagaId());  // saga dừng, CHƯA gọi Payment
}
```

💡 **Vì sao đúng:** hai `UPDATE` cùng lúc trên một row thì **update thứ hai chờ row lock**, sau khi update thứ nhất commit nó **đánh giá lại** `WHERE` và thấy `status` không còn `AVAILABLE` → **0 rows affected**. Saga thua nhận `0` và kết thúc `SOLD_OUT` ngay, **trước khi** gọi Payment. (Đây là `READ COMMITTED`. Ở `REPEATABLE READ`, PostgreSQL báo lỗi `40001` thay vì trả 0 dòng, nên phải thử lại.)

⚠️ **Lưu ý:** luôn kiểm tra **rows affected**. Với **nhiều ghế trong một booking** (multi-seat) thì chạy nhiều `UPDATE` trong **một transaction** và rollback nếu bất kỳ cái nào trả `0`.

---

#### Case 3 — Duplicate message (at-least-once giao lặp)

**Tình huống:** Kafka giao **at-least-once**. Consumer xử lý xong `ReserveSeat` nhưng crash **trước khi commit offset** (hoặc có rebalance) → message được giao lại. Nếu consumer không nhận ra, lần hai có thể thực hiện lại side effect (trừ tiền lần nữa, gửi email lần nữa).

✅ **Cách dùng: Idempotent Consumer với Inbox table.** Ghi `messageId` vào bảng **inbox** (`PRIMARY KEY`) **trong cùng local transaction** với thay đổi nghiệp vụ. Lần giao thứ hai insert trùng → bỏ qua.

```sql
CREATE TABLE inbox (
  message_id   VARCHAR(100) PRIMARY KEY,   -- ví dụ  sagaId + ":" + step
  processed_at TIMESTAMP NOT NULL
);
```

```java
@Transactional
public void on(ReserveSeat cmd) {
    // INSERT ... ON CONFLICT (message_id) DO NOTHING
    if (inboxRepo.insertIfAbsent(cmd.messageId()) == 0) return;          // đã xử lý, bỏ qua
    int n = seatRepo.reserveIfAvailable(cmd.seatId(), cmd.sagaId());     // Case 2
    outbox.add(n == 1 ? new SeatReserved(cmd.sagaId())                   // Case 4
                      : SeatReserveFailed.soldOut(cmd.sagaId()));
}   // commit: inbox + seat + outbox cùng nhau, rồi mới ack/commit offset
```

⚠️ **Lưu ý:**

- Inbox insert và thay đổi nghiệp vụ **phải cùng một transaction**. Nếu tách ra, crash ở giữa sẽ mất tính idempotent.
- **Idempotency không chọn người thắng** giữa hai khách (An và Bình có `sagaId` khác nhau, cả hai message đều hợp lệ). Việc đó thuộc về **Case 2**.
- Inbox cần **cleanup/retention** theo thời gian (ví dụ 7 ngày).
- Kết quả: **at-least-once delivery + idempotent consumer = effectively-once**.

---

#### Case 4 — Dual write (DB commit nhưng message mất)

**Tình huống:** Seat Service commit `RESERVED` vào database rồi mới `kafka.send(SeatReserved)`. App chết **giữa hai việc** → ghế đã `RESERVED` nhưng **Payment không bao giờ nhận được message**. Saga treo, ghế bị giữ vô ích. Ngược lại, nếu `send` trước rồi commit lỗi → message cho một thay đổi **chưa từng xảy ra**.

```
 SAI (dual write):   BEGIN; UPDATE seat ...; COMMIT;   rồi   kafka.send(event)   ← chết ở giữa = mất event
```

✅ **Cách dùng: Transactional Outbox + Debezium (CDC).** Ghi event vào bảng **outbox** **trong cùng transaction** với thay đổi dữ liệu. Debezium đọc **WAL** của database và publish lên Kafka (dùng **Outbox Event Router**).

```java
@Transactional
public void reserve(ReserveSeat cmd) {
    int n = seatRepo.reserveIfAvailable(cmd.seatId(), cmd.sagaId());  // thay đổi nghiệp vụ
    String type = n == 1 ? "SeatReserved" : "SeatReserveFailed";      // đừng bỏ qua rows affected
    outboxRepo.save(new OutboxEvent(                                  // cùng transaction
        "seat-events", cmd.sagaId() /* aggregate id */, type, payload));
}   // cả hai cùng commit hoặc cùng rollback
```

⚠️ **Lưu ý:**

- Message **key = aggregate id** (ví dụ `sagaId` hoặc `orderId`) để các event của cùng một aggregate vào **cùng partition** và giữ thứ tự.
- Debezium giao **at-least-once**, nên consumer phải **idempotent** (Case 3). Hai case này luôn đi thành cặp.
- Cần dọn bảng outbox định kỳ.
- Chi tiết Debezium và Outbox Event Router: **15.21 và 15.22**; sơ đồ: **15.12**.

---

#### Case 5 — Out-of-order message và late reply

Message trong Saga **không đảm bảo tới đúng thứ tự** xảy ra (retry, nhiều topic, timeout). Hai biến thể hay gặp:

**5a. Late reply sau timeout.** Payment chậm hơn 30 giây. Saga **timeout** → order thành `CANCELLED`, seat được release. Sau đó `PaymentSucceeded` mới tới. Nếu handler vô tư chuyển order sang `CONFIRMED` thì khách **bị trừ tiền mà vé đã huỷ**.

**5b. Compensation tới trước action.** `CancelSaga` tới Seat **trước** `ReserveSeat` (do retry hoặc delay). Cancel không có gì để release → bỏ qua. Rồi `ReserveSeat` tới và **giữ ghế cho một saga đã huỷ** → ghế kẹt vĩnh viễn.

✅ **Cách dùng: State machine guard.** Mọi thay đổi status đều là **conditional UPDATE theo status hiện tại** (chỉ cho phép các transition hợp lệ). Message không hợp lệ ở trạng thái hiện tại thì **0 rows affected** → xử lý như "đến muộn", không phá dữ liệu.

```
 PENDING ──▶ RESERVED ──▶ PAID ──▶ CONFIRMED
    │           │           │
    └───────────┴───────────┴──▶ CANCELLED      (CONFIRMED và CANCELLED là trạng thái cuối)
```

```sql
-- 5a. Chỉ được CONFIRM khi đang PAID
UPDATE orders SET status = 'CONFIRMED' WHERE id = :id AND status = 'PAID';
```

```java
// 5a: PaymentSucceeded tới muộn
int n = orderRepo.markPaid(orderId);        // UPDATE ... SET status='PAID' WHERE status = 'RESERVED'
if (n == 0) {                                // order đã CANCELLED → không confirm
    commands.send(new RefundPayment(orderId));   // chạy compensation: refund
}
```

```sql
-- 5b. Seat Service giữ một dòng trạng thái cho từng saga
-- Cancel (kể cả khi tới trước Reserve) ghi CANCELLED:
INSERT INTO saga_state(saga_id, state) VALUES (:id, 'CANCELLED')
ON CONFLICT (saga_id) DO UPDATE SET state = 'CANCELLED';

-- Reserve chỉ chạy nếu saga CHƯA bị huỷ:
INSERT INTO saga_state(saga_id, state) VALUES (:id, 'RESERVING')
ON CONFLICT (saga_id) DO NOTHING;           -- 0 rows nếu đã có (CANCELLED) → bỏ qua Reserve
```

⚠️ **Lưu ý:** đặt **partition key = aggregate id** để giữ thứ tự trong **một topic** là điều kiện nền, nhưng **không đủ** (timeout và nhiều topic vẫn đảo thứ tự). Guard theo status mới là lớp bảo vệ thật.

---

#### Case 6 — Dirty read nghiệp vụ

**Tình huống:** Payment đã commit trừ 150.000 đồng của An. Message "trừ tiền xong" tới Order bị **chậm**, order vẫn `PENDING`. Một **job xuất vé** thấy "ghế đã gán An, tiền đã trừ" → in vé, gửi email. Sau đó step sau lỗi → compensation: refund, release ghế. An cầm email "đã có vé" nhưng ghế đã được trả về kho.

```
 t1  Payment commit: số dư An -150k, order vẫn PENDING
 t2  Job xuất vé đọc thấy "đã trừ tiền" → in vé, gửi email      ← hành động không thu hồi được
 t3  Step sau lỗi → compensation: refund + release seat
 t4  An cầm email "đã có vé", ghế đã release
```

💡 Đây là **dirty read ở mức nghiệp vụ**. **Isolation level của database không bắt được**, vì Payment đã commit thật.

✅ **Cách dùng: Semantic Lock.** Status `PENDING` / `RESERVED` đóng vai trò **semantic lock**: nó đánh dấu "dữ liệu này đang nằm trong một saga chưa xong, có thể bị compensation". Quy tắc cho **mọi reader và mọi job**: chỉ thực hiện **hành động không thu hồi được** (xuất vé, gửi email chốt, giao hàng) khi status là **`CONFIRMED`**.

```
 AVAILABLE ──reserve──▶ RESERVED(saga-An) ──charge OK──▶ CONFIRMED
                              │
                              └── fail / expire ──▶ AVAILABLE

 Job xuất vé:  thấy RESERVED  → KHÔNG in vé, KHÔNG gửi email
               thấy CONFIRMED → in vé
```

```sql
SELECT id FROM orders WHERE status = 'CONFIRMED' AND ticket_issued = false;   -- job chỉ nhìn CONFIRMED
```

⚠️ **Lưu ý:**

- Semantic lock cần **được giải phóng**: khi saga kết thúc (`CONFIRMED` hoặc compensation đưa về `AVAILABLE`) hoặc khi **hết hạn** bởi một job. Job hết hạn dùng đúng điều kiện owner của **Case 7**.
- Sắp xếp step theo **15.4.2**: compensable → pivot → retriable. Email và xuất vé là **retriable**, nên đứng **sau** `CONFIRMED`.

---

#### Case 7 — Late compensation

**Tình huống:** An giữ A1. Payment của An fail → gửi `ReleaseSeat(A1)`. Message nằm lâu trong queue. Trong lúc đó **job hết hạn** đã release A1, **Bình** giữ A1 và thanh toán xong. Rồi `ReleaseSeat` cũ của An mới tới. Nếu handler viết "set `AVAILABLE`, xoá holder" mà **không hỏi ghế đang của ai**, nó **xoá ghế của Bình**.

```
 t1  An giữ A1                          status=RESERVED  holder=An
 t2  Payment An fail, gửi Release(A1)   (message nằm trong queue)
 t3  Job hết hạn release ghế của An     status=AVAILABLE
 t4  Bình giữ A1 và trả tiền            status=CONFIRMED holder=Bình
 t5  Release của An tới và chạy         status=AVAILABLE holder=NULL   ← xoá vé của Bình
```

✅ **Cách dùng: Compensation có điều kiện owner.** Compensation luôn mang theo `sagaId` và chỉ có tác dụng nếu ghế **vẫn thuộc đúng saga đó**.

```sql
UPDATE seat
SET    status = 'AVAILABLE', holder = NULL
WHERE  id = 'A1' AND holder = :sagaId AND status = 'RESERVED';
-- Ở t5: holder là Bình → 0 rows affected → vô hại
```

```java
@Transactional
public void on(ReleaseSeat cmd) {
    if (!inbox.tryInsert(cmd.messageId())) return;              // Case 3
    seatRepo.releaseIfHeldBy(cmd.seatId(), cmd.sagaId());      // 0 rows = no-op, KHÔNG throw exception
}
```

⚠️ **Lưu ý:**

- **0 rows affected là kết quả bình thường** của compensation (đã release rồi, hoặc ghế đã thuộc người khác). Handler **không được throw** vì sẽ gây retry vô tận.
- **Job hết hạn dùng cùng điều kiện** `holder = :sagaId`.
- Compensation vì vậy **idempotent và an toàn khi tới muộn**.

---

#### Case 8 — Concurrent commands trên cùng một aggregate

**Tình huống:** An bấm **Cancel order** ngay lúc event `PaymentSucceeded` tới Order Service. Hai handler cùng đọc order (`RESERVED`, `version = 5`) rồi cùng quyết định theo hiểu biết cũ: một bên ghi `CANCELLED`, bên kia ghi `PAID`. Lần ghi sau **đè** lần ghi trước, order còn lại ở trạng thái sai.

```
 t1  Handler Cancel  đọc order (RESERVED, v5)
 t2  Handler Payment đọc order (RESERVED, v5)
 t3  Handler Cancel  ghi CANCELLED, v6
 t4  Handler Payment ghi PAID                ← đè CANCELLED nếu không có version check
```

✅ **Cách dùng: Optimistic Locking** (`@Version`). Mỗi lần ghi kiểm tra `version` chưa đổi kể từ lúc đọc. Bên thua nhận **0 rows / `OptimisticLockException`**, **đọc lại** order và **đánh giá lại** bằng state machine của **Case 5**.

```java
@Entity
public class Order {
    @Id  private String id;
    private String status;
    @Version private long version;      // Hibernate tự sinh: WHERE id=? AND version=?
}

@Retryable(retryFor = OptimisticLockingFailureException.class, maxAttempts = 3,
           backoff = @Backoff(delay = 50))
@Transactional
public void on(PaymentSucceeded e) {
    Order o = orderRepo.findById(e.orderId()).orElseThrow();
    if (o.getStatus().equals("CANCELLED")) {          // đọc lại sau khi thua → thấy CANCELLED
        commands.send(new RefundPayment(o.getId()));  // compensation
        return;
    }
    o.markPaid();
}   // UPDATE ... SET status='PAID', version=6 WHERE id=? AND version=5
```

⚠️ **Lưu ý:**

- **Khác Case 2:** Case 2 là **một phép kiểm tra đơn giản trên một cột** (ghế còn trống không) nên nhét được vào `WHERE`. Case 8 là **read-modify-write nhiều field của cả aggregate**, nên dùng `version` để biết "có ai đổi gì kể từ lúc tôi đọc không".
- **Vì sao Optimistic, không Pessimistic:** conflict hiếm, và các step của saga là các transaction **riêng biệt**, không giữ được lock xuyên nhiều message.
- **Giới hạn số lần retry** (2–3 lần), sau đó đẩy vào **DLQ**.
- Retry phải bọc **bên ngoài** transaction (mỗi lần thử là một transaction mới). Cách chắc chắn nhất là đặt `@Retryable` ở bean gọi, `@Transactional` ở bean được gọi. `@Retryable` ở trên là của Spring Retry; **Spring Framework 7** đã có `@Retryable` sẵn trong lõi, với tham số `maxRetries` thay cho `maxAttempts`.

---

#### Câu phỏng vấn hay gặp

Nói theo thứ tự: **kết luận → ví dụ ghế A1 → cách chặn → cái giá phải trả**.

**Hỏi: Saga khác two-phase commit (2PC) ở chỗ nào?**

🎤 Saga chia nghiệp vụ thành các **local transaction**. Mỗi step tự commit. Step lỗi thì chạy **compensating transaction**. 2PC giữ lock và chờ mọi bên **vote** rồi mới commit chung: có Isolation nhưng khóa tài nguyên xuyên service và chịu lỗi kém khi một bên không trả lời. Saga chọn **availability**, đổi lại **không có Isolation xuyên suốt**: nó chỉ có ACD. Race condition là hệ quả của lựa chọn đó, và ta xử lý bằng các countermeasure như semantic lock.

**Hỏi: Mỗi service đã có transaction rồi, race còn ở đâu?**

🎤 Transaction cục bộ chỉ đúng với **một service tại một lần commit**. Saga commit seat ở Seat, commit tiền ở Payment, rồi mới `CONFIRMED` ở Order. Giữa các lần commit, saga khác đọc được status, job đọc được khoản đã trừ, message có thể bị giao lặp hoặc đảo thứ tự. Race nằm ở **khoảng trống giữa các commit**.

**Hỏi: Hai người mua cùng một ghế, anh/chị thiết kế thế nào?**

🎤 Seat dùng **conditional UPDATE** `WHERE status = 'AVAILABLE'` gán `holder = sagaId`. Saga nhận `0 rows` thì kết thúc `SOLD_OUT`, không gọi Payment. Thay đổi và event ghi cùng transaction qua **Transactional Outbox**. Consumer có **Inbox** nên message giao lặp không giữ ghế lần hai. `ReleaseSeat` chỉ khớp khi `holder = sagaId`, và job hết hạn dùng cùng điều kiện. Email và xuất vé chỉ chạy khi `CONFIRMED`.

**Hỏi: Idempotency có chặn được hai người mua cùng ghế không?**

🎤 Không. Idempotency chặn **cùng một message bị xử lý hai lần**. Hai khách có hai `sagaId` khác nhau, cả hai message đều hợp lệ. Chọn người thắng là việc của conditional UPDATE.

**Hỏi: Dirty read trong saga có phải lỗi isolation của database không?**

🎤 Không. Payment đã commit thật. Nghiệp vụ mới là cái chưa xong. Cách xử lý là **semantic lock**: status `PENDING`/`RESERVED` báo "đang trong saga", và hành động không thu hồi được chỉ chạy khi `CONFIRMED`.

**Hỏi: Compensation đến muộn thì sao?**

🎤 Compensation mang `sagaId` và chạy `UPDATE ... WHERE holder = :sagaId`. Nếu ghế đã thuộc saga khác, `0 rows`, no-op. Compensation phải **idempotent** và không throw khi `0 rows`.

**Hỏi: Làm sao một thay đổi và một message đi cùng nhau?**

🎤 **Transactional Outbox**: ghi event vào bảng outbox trong cùng transaction với dữ liệu, Debezium publish lên Kafka. Relay chết chỉ làm chậm, không mất event. Delivery là at-least-once nên consumer phải idempotent.

**Hỏi: Có exactly-once không?**

🎤 Ở tầng broker là **at-least-once**. Ở tầng nghiệp vụ ta đạt **effectively-once** bằng Inbox: ghi `messageId` và đổi dữ liệu trong **cùng một transaction**.

**Hỏi: Payment trả về sau khi saga đã timeout và huỷ order?**

🎤 Handler dùng **state machine guard**: chuyển `PAID` chỉ khi status hiện tại cho phép. Order đã `CANCELLED` thì `0 rows`, và handler chạy compensation `RefundPayment`.

**Hỏi: Orchestration và Choreography, race condition có khác không?**

🎤 Race trên dữ liệu **giống nhau**, vì cả hai đều commit từng step. Orchestration gom quyết định "step tiếp hay compensation" vào một chỗ nên dễ kiểm soát thứ tự. Choreography có thêm nguy cơ các event tới các service không cùng lúc. Cả hai đều cần **Inbox, Outbox, state machine guard, và compensation có điều kiện owner**.

### 15.5 Resilience

**Timeout mọi external call.** Thang timeout hợp lý:

```
Redis: 50–100ms  <  DB fallback: 2–3s  <  Gateway: 10–15s
```

Redis timeout dài sẽ **mất lợi ích fail nhanh**.

**Retry:**

- Chỉ với lỗi **transient** (tạm thời).
- **Exponential backoff + jitter** (1s, 2s, 4s… + random) → tránh **retry storm / thundering herd**.
- Kèm **Idempotency-Key**.
- ⚠️ **Không tự retry** khi gọi **cổng thanh toán** mà **không rõ đã charge chưa** → **verify before retry** (hỏi trạng thái giao dịch trước).

**Circuit Breaker** (cầu dao):

```
CLOSED  → (lỗi vượt ngưỡng) →  OPEN  (chặn, trả fallback ngay)
OPEN    → (hết thời gian chờ) → HALF-OPEN (thử vài request)
HALF-OPEN → thành công: CLOSED | thất bại: OPEN
```

Dùng **Resilience4j** (thay Hystrix). 🧪 Fallback: "Hệ thống thanh toán gián đoạn, thử lại sau" — booking vẫn ở `PENDING`.

**Bulkhead:** cô lập **thread pool / connection pool** theo từng dependency (LB/pool riêng cho từng service) để 1 dependency lỗi không kéo sập mọi thứ.

**Dead Letter Queue (DLQ):** chuyển message xử lý lỗi sang một queue riêng, tránh **"poison pill"** (1 message hỏng chặn cả partition).

**Graceful degradation (suy giảm có kiểm soát):**

| Khi... sập | Fallback |
| --- | --- |
| Redis | **Pessimistic DB** |
| Elasticsearch | **Aurora Reader** |
| Payment | **Circuit Breaker** |
| Kafka publish | Gọi **API nội bộ** / chờ **scheduled job** |
| Reader | LB chuyển Reader khác (cần **≥2 Reader**) |

**Health check:** endpoint có kiểm tra DB/Redis/Kafka chỉ dùng cho **LB và `readinessProbe`**. **Không** dùng nó cho `livenessProbe`: DB chậm sẽ khiến K8s restart hàng loạt pod (xem 33.4).

**Redis sập ≠ "chỉ chậm":**

1. Có **2 loại lỗi** cần catch: **key miss** (script trả `-1`) và **connection exception**.
2. Ở tải cao, **toàn bộ request dồn xuống DB** → hết connection pool → **suy giảm khả dụng thật** (partial outage). Tính **đúng đắn** vẫn giữ được nhờ DB lock.
3. **Đường hoàn trả** (`INCR`/`SREM`) cũng cần fallback.

### 15.6 Observability

**3 trụ cột:**

- **Logs:** Splunk, OpenSearch, Datadog, Loki…
- **Metrics:** theo **RED** — **R**ate (số request/s), **E**rrors (tỷ lệ lỗi), **D**uration (độ trễ).
- **Traces:** đường đi của 1 request qua nhiều service.

**Distributed tracing:**

- **Trace ID** sinh từ gateway; mỗi service tạo **Span** (Span ID + Parent Span ID) → ghép thành cây gọi.
- **Propagate** qua **HTTP header** (W3C `traceparent`) và **Kafka message header**.
- ⚠️ **Consumer phải tự đọc lại** header và đặt vào **MDC**, vì **ThreadLocal không tự đi qua ranh giới message queue**.
- Công cụ: Jaeger, Zipkin, Datadog APM, AppDynamics.

🧪 **Ví dụ:** user báo lỗi → lấy `traceId` từ response (RFC 9457) → tìm trong log/trace → thấy chuỗi `Gateway → Booking → Payment` và biết Payment chậm 8s.

### 15.7 Debezium / CDC

**Debezium** là **Kafka Connect source connector** — chạy trong **Kafka Connect cluster**, **không phải service tự viết**.

- Cần Postgres `wal_level=logical` + quyền `REPLICATION`.
- Đọc **WAL** của DB → produce **thẳng vào Kafka topic**.
- Snapshot, replication slot, dạng event `op = c/u/d/r`, và vì sao slot bị kẹt làm đầy đĩa: **15.21**.

**Phần consume Kafka → index Elasticsearch phải tự viết** (Consumer/Indexer service): parse event (`op = c/u/d` = create/update/delete), map document, gọi ES. Đặt trong **Backend boundary**, **tách khỏi Search Service** cho đúng single-responsibility & scale độc lập; team nhỏ có thể gộp thành module nền.

**3 cách đồng bộ sang ES:**

1. **Dual write** (ghi DB + ES từ app) — rủi ro **lệch dữ liệu**.
2. **CDC Debezium** — **khuyến nghị**: gần real-time, đọc từ **nguồn sự thật**.
3. **Batch `@Scheduled`** theo `updated_at` — đơn giản, **trễ hơn**, cần cursor.

**ES mapping:**

- **`keyword`:** exact match / filter / sort / aggregate, **không tách từ** (tìm "vietnam" **không** ra "Vietnam Airlines").
- **`text`:** tokenized, tìm **gần đúng**, có scoring.
- Dùng **cả hai cho 1 field** (`airline` text + `airline.keyword`). `date` cho range query.

**ES vs Read Replica:** ES mạnh ở search/filter/aggregation phức tạp. Nhược điểm: thêm hệ thống cần vận hành, thêm pipeline CDC, **không hợp join/transaction**, **eventual consistency**.

### 15.8 📊 Kiến trúc microservice điển hình

```
 Client (web/mobile)
        │ HTTPS
        ▼
 ┌───────────────┐  auth, rate limit, routing, TLS
 │  API Gateway  │───────────────┐
 └──────┬────────┘               │
        │                        │
   ┌────▼─────┐   ┌─────────┐   ┌▼────────┐        ┌───────────────┐
   │ Booking  │──▶│ Payment │   │ Search  │        │ Service       │ ← mỗi service:
   │ service  │   │ service │   │ service │        │ Discovery /   │   code riêng, DB riêng,
   └──┬───────┘   └────┬────┘   └────┬────┘        │ Config Server │   deploy độc lập
      │DB riêng        │DB riêng     │ES           └───────────────┘
   ┌──▼───┐        ┌───▼──┐       ┌──▼──┐
   │ DB 1 │        │ DB 2 │       │ ES  │            Giao tiếp:  ──▶ REST/gRPC (đồng bộ)
   └──────┘        └──────┘       └─────┘                        ══▶ Kafka (bất đồng bộ)
```

### 15.9 📊 Anti-pattern: shared database

```
 ✖ SAI                                          ✔ ĐÚNG
 Booking ──┐                                     Booking ──▶ [DB Booking]
 Payment ──┼──▶ [ 1 DB dùng chung ]                 │ API/event
 Search  ──┘     (JOIN xuyên bảng, FK chéo)        Payment ──▶ [DB Payment]
 ⇒ đổi schema phải báo cả đội; 1 service chiếm       Search  ──▶ [ES] (đồng bộ qua CDC)
   connection là các service khác chậm                 ⇒ mỗi service tự chủ dữ liệu của mình
```

### 15.10 📊 Sequence: Saga Choreography (đặt vé)

```
 Client     Booking              Kafka                 Payment
   │ POST /bookings (Idempotency-Key)                                    
   │──────────▶│ reserve seat (conditional UPDATE), status=PENDING + outbox 
   │◀──────────│ 201 {bookingId}                                         
   │ initiate-payment ───────────────────────▶│ create payment, call Gateway
   │                                          │                           
   │          (user pays at Gateway ─▶ webhook ─▶ Payment)                
   │                                          │──▶ publish "PaymentSucceeded" (via outbox)
   │          Booking ◀── consume (inbox: bỏ qua nếu duplicate) ───│      
   │          CONFIRMED, seat=CONFIRMED                                   
   │ ─ ─ ─ ─ ─ Failure branch ─ ─ ─ ─ ─                                   
   │                                          │──▶ publish "PaymentFailed"   
   │          Booking ◀── consume ────────────│                           
   │          COMPENSATION: order=CANCELLED + ReleaseSeat (WHERE holder = sagaId)
 No orchestrator: each service listens to events and decides the next step itself.
```

### 15.11 📊 Sequence: Saga Orchestration

```
 Client ─▶ Orchestrator (persists saga state in its own DB)
              │ 1. state=STARTED ─▶ call Booking.reserve() ──▶ OK
              │ 2. state=RESERVED ─▶ call Payment.charge() ──▶ ✖ FAIL
              │ 3. state=COMPENSATING ─▶ call Booking.release()  (compensation in reverse order)
              │ 4. state=CANCELLED
 The orchestrator knows the whole flow; each step writes the state BEFORE calling the next step
 (so it can resume after a crash).
 Compare:  Choreography = "dancers coordinate themselves"   |   Orchestration = "a conductor leads"
```

### 15.12 📊 Transactional Outbox: giải quyết dual write

```
 WRONG (dual write):  BEGIN; UPDATE seat; COMMIT;  then  kafka.send(event)  ← app dies in between: event LOST
 RIGHT (outbox):
  ┌──────────────── 1 local transaction ──────────────────┐
  │ UPDATE seat SET status='RESERVED' ...                 │
  │ INSERT INTO outbox(aggregate_id, type, payload)       │   ← both commit or both roll back
  └───────────────────────────────────────────────────────┘
          │  Debezium (CDC reads WAL) + Outbox Event Router
          ▼
   outbox row ─▶ publish to Kafka (key = aggregate id) ⇒ at-least-once ⇒ consumer must be idempotent (Inbox)
```

Chi tiết Debezium Outbox Event Router, vì sao key phải là aggregate id: **15.22**. Cặp **Outbox (producer) + Inbox (consumer)** xem **15.4c Case 3 và Case 4**.

### 15.13 📊 Circuit Breaker: máy trạng thái

```
            lỗi vượt ngưỡng (VD 50% trong 10 req)
   ┌────────┐ ─────────────────────────────────▶ ┌────────┐
   │ CLOSED │   (cho request đi qua bình thường)   │  OPEN  │ (chặn NGAY, trả fallback, không gọi downstream)
   └───▲────┘                                      └───┬────┘
       │ các request thử đều OK                        │ hết thời gian chờ (VD 30s)
       │                                                ▼
       │                                         ┌────────────┐
       └─────────────────────────────────────────│ HALF-OPEN  │ (cho vài request thử)
                       thử lại vẫn lỗi ──▶ quay về OPEN └────────────┘
```

### 15.14 📊 Retry với exponential backoff + jitter

```
 Không jitter (1000 client đồng bộ):         Có jitter (rải ngẫu nhiên):
 t=1s  ▇▇▇▇▇▇▇▇▇▇ (1000 req cùng lúc)         t=1s   ▃▂▃▂▃▂▃▂
 t=2s  ▇▇▇▇▇▇▇▇▇▇                              t=2s   ▂▃▂▃▂▃▂▃     ← tải được trải đều
 t=4s  ▇▇▇▇▇▇▇▇▇▇  ⇒ retry storm                t=4s   ▂▂▃▂▂▃▂▂
 Công thức:  delay = min(cap, base × 2^n) + random(0..jitter)
```

### 15.15 📊 Bulkhead: cô lập tài nguyên

```
 KHÔNG có bulkhead:                       CÓ bulkhead:
 ┌──────────── 1 thread pool ────────┐     ┌─ pool email (10) ─┐ ┌─ pool payment API (20) ─┐
 │ API ngoài treo → chiếm HẾT thread │     │ vẫn chạy bình thường│ │ treo → chỉ mình pool này │
 │ → email, mọi thứ khác đều đứng    │     └────────────────────┘ └─────────────────────────┘
 └───────────────────────────────────┘     (như khoang kín trên tàu: thủng 1 khoang, tàu vẫn nổi)
```

### 15.16 📊 Distributed tracing: Trace và Span

```
 Trace ID = abc123  (đi xuyên mọi service)
 │
 ├─ Span 1: Gateway           [██████████████████████████████] 320ms
 │   └─ Span 2: Booking       [  ██████████████████████      ] 250ms   (parent = span 1)
 │       ├─ Span 3: Redis     [    █                          ] 8ms
 │       └─ Span 4: Payment   [        █████████████████      ] 200ms  ◀── điểm nghẽn
 │           └─ Span 5: Gateway ngoài [    ███████████████    ] 180ms
 Truyền Trace ID: HTTP header `traceparent`; Kafka: message header (consumer tự đọc → đặt vào MDC).
```

### 15.17 📊 Pipeline CDC: Postgres → Debezium → Kafka → ES

```
 ┌────────────┐ WAL (wal_level=logical)  ┌──────────────────────────┐   ┌────────┐   ┌───────────┐   ┌────────────┐
 │ PostgreSQL │ ───────────────────────▶ │ Debezium (Kafka Connect) │──▶│ Kafka  │──▶│ Indexer   │──▶│Elasticsearch│
 │ (Aurora)   │  mọi INSERT/UPDATE/DELETE │ source connector         │   │ topic  │   │ (tự viết) │   │ (search)    │
 └────────────┘                           └──────────────────────────┘   └────────┘   └───────────┘   └────────────┘
 Ứng dụng KHÔNG ghi trực tiếp vào ES ⇒ không lệch dữ liệu do dual write; trễ gần real-time (eventual).
```

### 15.18 Mở rộng: Service Discovery, Config, API Gateway, Service Mesh

| Thành phần | Vai trò | Ví dụ |
| --- | --- | --- |
| **Service Discovery** | Service tìm nhau mà không hardcode IP | Eureka, Consul, **K8s Service/DNS** |
| **Config Server** | Cấu hình tập trung | Spring Cloud Config, K8s ConfigMap/Secret |
| **API Gateway** | Cổng vào duy nhất: auth, rate limit, routing | Spring Cloud Gateway, Kong, AWS API Gateway |
| **BFF** (Backend For Frontend) | Gateway riêng cho từng loại client (web/mobile), gộp dữ liệu | |
| **Service Mesh** | Sidecar lo mTLS, retry, tracing giữa các service **không đổi code** | Istio, Linkerd |

### 15.19 Mở rộng: SLI / SLO / SLA

- **SLI** (Indicator): số đo thực tế (VD % request < 200ms).
- **SLO** (Objective): mục tiêu nội bộ (VD 99.9% request < 200ms).
- **SLA** (Agreement): cam kết với khách + hậu quả nếu vi phạm.
- **Error budget** = 100% − SLO (VD 99.9% → được "phép" lỗi 0.1%, ≈ 43 phút/tháng). Hết budget → ưu tiên độ tin cậy hơn tính năng mới.

| Availability | Downtime cho phép / năm | / tháng |
| --- | --- | --- |
| 99% | 3.65 ngày | 7.3 giờ |
| 99.9% | 8.76 giờ | 43.8 phút |
| 99.99% | 52.6 phút | 4.4 phút |

### 15.20 Mở rộng: DDD tóm tắt

```
 Bounded Context "Booking"                          Bounded Context "Payment"
 ┌──────────────────────────┐                        ┌──────────────────────────┐
 │ Aggregate: Booking (root)│                        │ Aggregate: Payment (root)│
 │   ├ Entity: BookingSeat  │   tham chiếu bằng ID   │   ├ Entity: Refund        │
 │   └ Value Object: Money  │ ─────────────────────▶ │   └ Value Object: Money   │
 └──────────────────────────┘   (không giữ object)    └──────────────────────────┘
```

- **Entity:** có danh tính (id), thay đổi theo thời gian. **Value Object:** định nghĩa bởi giá trị, bất biến (`Money`). **Aggregate:** cụm object luôn nhất quán cùng nhau, truy cập **chỉ qua Aggregate Root**; **mỗi transaction chỉ sửa 1 aggregate**.

### 15.21 Debezium đi sâu

**Vấn đề.** Service Search không được đọc DB của Booking. Job `SELECT * WHERE updated_at > ?` mỗi phút thì bỏ sót dòng bị sửa hai lần trong phút đó (chỉ thấy lần cuối), và không thấy `DELETE` nếu không có cột xóa mềm. Trigger trong DB đẩy Kafka thì logic phát tán nằm trong database, transaction kéo dài, và vẫn dễ lệch khi trigger lỗi. Dual-write từ ứng dụng (ghi DB rồi gọi ES) mất một trong hai bên.

**Vì sao đọc WAL.** Postgres đã ghi mọi commit vào WAL để tự phục hồi và để nuôi replica. Logical decoding đọc cuốn đó thành từng thay đổi dòng (insert, update, delete), đúng thứ tự commit, không thêm đường ghi thứ hai trong code nghiệp vụ. Debezium là một connector của Kafka Connect làm vai trò client replication đó. Khung ngắn nằm ở **15.7**.

**Sau khi chạy được gì.**

- Mọi commit trên bảng đã chọn trở thành event trên Kafka, gồm cả xóa.
- Connector chết rồi sống lại thì đọc tiếp từ LSN đã xác nhận, không quét lại cả bảng.
- Search, audit, warehouse bám cùng một dòng sự kiện, Booking không gọi từng chỗ.

Cái không nhận được: gần thời gian thực, không phải cùng transaction với người đọc ES. ES trễ vài trăm ms đến vài giây là bình thường. Connector dừng lâu thì WAL không được xóa.

**Cách hoạt động.**

Physical replication gửi các page đĩa. Logical replication gửi "dòng A1, remaining từ 1 thành 0". Logical cần `wal_level=logical` vì WAL mặc định không đủ thông tin để dựng lại từng cột. Đổi tham số này phải restart Postgres.

| Thành phần | Vai trò |
| --- | --- |
| Publication | Tập bảng `pgoutput` được phép phát. Bảng ngoài publication không thành event |
| Replication slot | Nhớ LSN connector đã xác nhận. Mọi WAL sau LSN đó bị **giữ lại** |
| Kafka Connect | Chạy connector, lưu offset riêng ở topic nội bộ (`connect-offsets`), ngoài slot |

```
 COMMIT trên primary
      │
      ▼
 WAL (một chuỗi cho cả instance, không phải từng bảng)
      │  pgoutput chỉ giải những bảng trong publication
      ▼
 Slot "booking_seat" đang đứng ở LSN 1000
      │  Debezium kéo thay đổi, ghi Kafka, rồi xác nhận LSN 2500
      ▼
 Postgres xóa được WAL có LSN < 2500, nếu không replica nào khác còn cần
```

Slot được tạo **trước** snapshot. WAL sinh ra trong lúc quét bảng không rơi mất. Snapshot mặc định `initial` đọc bảng trong transaction repeatable read, mỗi dòng phát với `op = "r"`, rồi chuyển sang stream. Sự kiện vừa nằm trong snapshot vừa xuất hiện ở đầu stream có thể trùng. Consumer CDC phải chịu được trùng (upsert theo khóa chính, không insert mù).

🧪 **Một update ghế.**

```json
{
  "op": "u",
  "before": {"id": "A1", "remaining": 1, "holder": null},
  "after":  {"id": "A1", "remaining": 0, "holder": "saga-An"},
  "source": {"db": "booking", "schema": "public", "table": "seat", "lsn": 24781920}
}
```

Ví dụ trên cần `REPLICA IDENTITY FULL`. Với `DEFAULT`, event `u` có `before` là **null** trừ khi khóa chính đổi, còn event `d` chỉ mang khóa chính. Muốn `before` đủ mọi cột (audit "giá cũ là bao nhiêu"), đặt `REPLICA IDENTITY FULL` cho bảng đó. Không có khóa và identity là `NOTHING` thì update/delete không đủ dữ liệu để biết dòng nào đổi.

| `op` | Khi nào |
| --- | --- |
| `c` | insert |
| `u` | update |
| `d` | delete. `after` null. Có thể thêm tombstone (key, value null) để log compaction quên key |
| `r` | dòng đọc lúc snapshot |

Topic mặc định `{topic.prefix}.{schema}.{table}`. Thứ tự WAL là thứ tự trên primary. Kafka chỉ giữ thứ tự trong một partition, nên key message phải là khóa của dòng (`A1`). Hai ghế khác nhau đi hai partition vẫn đúng.

⚠️ **Slot và đĩa.** WAL là một chuỗi chung. Publication chỉ có bảng `outbox` thì connector chỉ nhận event của `outbox`, nhưng slot vẫn chặn xóa WAL của **mọi** bảng cho đến khi LSN được xác nhận. Bảng outbox im, bảng `seat` ghi liên tục, connector không nhận event nên không nhích slot, đĩa đầy. `heartbeat.interval.ms` để connector xác nhận LSN cả khi bảng nó theo dõi không có thay đổi; nếu ghi nhiều nằm ở **database khác** trên cùng server thì cần thêm `heartbeat.action.query` để tạo một thay đổi thật. Chốt an toàn phía Postgres: `max_slot_wal_keep_size` (mất slot còn hơn đầy đĩa). Connector bỏ hẳn thì phải xóa slot. Hai connector không chia sẻ một slot: xác nhận của một bên làm bên kia mất vị trí.

⚠️ **Snapshot bảng lớn.** `initial` giữ slot suốt thời gian quét. Quét vài giờ thì WAL vài giờ nằm trên đĩa. Outbox không cần phát lịch sử: `snapshot.mode=no_data` (bản cũ gọi `schema_only`) chỉ lấy schema rồi stream từ LSN hiện tại.

**Nên học tiếp.**

- WAL và LSN: con trỏ byte trong log, vì sao replica và Debezium cùng dựa vào nó.
- Logical và physical replication: page và dòng khác nhau thế nào, `wal_level` đổi cái gì.
- Kafka Connect: source connector, converter, SMT, ba topic nội bộ offsets / configs / status. Debezium không chạy một mình ngoài Connect.
- `REPLICA IDENTITY`: nội dung `before` phụ thuộc cấu hình này.
- Heartbeat và giám sát `pg_replication_slots` (độ trễ LSN, dung lượng WAL bị giữ).

🎤 **Hỏi: Debezium khác job quét `updated_at`?** Job quét thấy trạng thái lúc nó chạy, mất các update trung gian và mất delete cứng. Debezium phát từng commit đã có trong WAL và đánh dấu tiếp tục bằng LSN. Đổi lại phải trông slot, nếu không đĩa primary đầy.

### 15.22 Outbox đi sâu

**Vấn đề.** Một transaction của Postgres không bao gồm Kafka. Hai cách viết thẳng đều hỏng:

```
 A. COMMIT ghế xong mới kafka.send     → chết giữa hai bước: ghế đã giữ, Payment không bao giờ biết
 B. kafka.send xong mới COMMIT          → send xong rồi rollback ghế: Payment trừ tiền một ghế không tồn tại
```

2PC (XA) cho DB và Kafka cùng commit được, nhưng giữ khóa qua hai hệ thống, coordinator chết thì heuristic, và vận hành nặng. Saga cần một sự kiện chắc chắn sau khi ghế đã commit, không cần hai resource lock cùng lúc. Sơ đồ ngắn ở **15.12**.

**Vì sao thêm một bảng outbox.** Dòng outbox và dòng ghế commit trong **một** transaction local. Sự kiện trở thành dữ liệu. Một relay đọc bảng đó và publish. Relay chỉ cần at-least-once: gửi lại thì consumer inbox bỏ qua. Không còn cửa sổ "commit rồi mất event", cũng không còn event ma cho transaction đã rollback.

**Sau khi áp dụng được gì.**

- Ghế và ý định "báo cho Payment" cùng sống hoặc cùng mất.
- Relay chết thì dòng vẫn nằm trong bảng (polling) hoặc vẫn nằm sau LSN (Debezium). Chạy lại là phát tiếp, không cần khách bấm lại.
- `SELECT` bảng outbox ra các event chưa đi, dùng để cảnh báo saga kẹt.

Cái không nhận được: khách chưa được xác nhận đồng bộ là Payment đã trừ tiền. Đó vẫn là eventual consistency. Event vẫn có thể tới hai lần. Đúng một lần ở nghiệp vụ là inbox (**13.23**), không phải outbox. Race hai người mua một ghế cũng không được outbox giải quyết (**15.4c**).

**Cách hoạt động.**

```sql
BEGIN;
UPDATE seat
SET remaining = remaining - 1, holder = 'saga-An'
WHERE id = 'A1' AND remaining > 0;

INSERT INTO outbox (id, aggregatetype, aggregateid, type, payload)
VALUES (
  'b7e1c2a0-6f4a-4d1e-9c3a-1f0a9e8d77ab',
  'seat',
  'A1',
  'SeatReserved',
  '{"sagaId":"saga-An","seatId":"A1"}'
);
COMMIT;
```

`UPDATE` ra 0 dòng thì ứng dụng rollback. Outbox không có dòng. Payment không thấy ghế mà thực ra không giữ được.

Relay có hai kiểu. Con trỏ của chúng khác nhau.

**Polling.** Con trỏ là cột `published` do chính service cập nhật.

```sql
SELECT id, aggregatetype, aggregateid, type, payload
FROM outbox
WHERE published = false
ORDER BY seq          -- cột BIGINT GENERATED ALWAYS AS IDENTITY, KHÔNG phải id kiểu UUID
FOR UPDATE SKIP LOCKED
LIMIT 100;
```

`SKIP LOCKED` để hai instance không lấy cùng một dòng. Gửi Kafka thành công rồi mới `published = true`.

```
 T1  đọc dòng, gửi Kafka, broker đã ghi
 T2  process chết trước UPDATE published=true
 T3  process mới đọc lại dòng, gửi lần hai
```

Consumer phải có inbox. Nhiều worker `SKIP LOCKED` còn có thể gửi ghế A1 và ghế B2 xong trước một event A1 cũ hơn nếu chúng không chung worker. Muốn thứ tự theo ghế thì một luồng cho mỗi aggregate, hoặc bỏ polling.

**Debezium Outbox Event Router.** Con trỏ là LSN của slot, không phải cột `published`. Vì vậy **không update** dòng outbox sau khi gửi. Update vừa thừa vừa thành một event CDC nữa. Connector chỉ xem bảng `outbox`. SMT `io.debezium.transforms.outbox.EventRouter` bỏ envelope `before/after/op`, phát event nghiệp vụ.

| Cột | Trên Kafka |
| --- | --- |
| `aggregatetype` | Topic. Mặc định là `outbox.event.seat`; cấu hình bên dưới đổi thành `seat` |
| `aggregateid` | Key. Mọi event của ghế A1 vào một partition |
| `payload` | Value |
| `type` | Header `eventType=SeatReserved` (phải khai báo ở `additional.placement`) để chọn handler trước khi parse body |

```
plugin.name=pgoutput
slot.name=booking_outbox
publication.name=booking_outbox_pub
table.include.list=public.outbox
snapshot.mode=no_data
tombstones.on.delete=false
transforms=outbox
transforms.outbox.type=io.debezium.transforms.outbox.EventRouter
transforms.outbox.route.by.field=aggregatetype
transforms.outbox.route.topic.replacement=${routedByValue}
transforms.outbox.table.fields.additional.placement=type:header:eventType
transforms.outbox.table.field.event.key=aggregateid
transforms.outbox.table.field.event.payload=payload
```

`no_data` để lần bật connector không phát lại mọi dòng đang nằm trong bảng. Dòng đó là việc đã phát hoặc là việc của relay cũ, không phải snapshot trạng thái ghế. Xóa dòng cho bảng khỏi phình: `tombstones.on.delete=false`, vì xóa là dọn nhà, không phải "ghế đã mất". Router bỏ qua delete. Người ghi chỉ được insert. Update trên outbox là bug.

```
 Một transaction: seat + outbox
        │ WAL
        ▼
 Slot booking_outbox
        │ EventRouter
        ▼
 topic seat, key=A1, header SeatReserved
        │
        ▼
 Payment: INSERT inbox(saga-An:SeatReserved) + trừ tiền, cùng một transaction
```

🧪 **Vì sao key là `A1`, không phải UUID của dòng outbox.** `SeatReserved` rồi `SeatReleased` của cùng ghế phải tới đúng thứ tự. UUID từng dòng hash ra hai partition, `Released` có thể tới trước. `aggregateid=A1` giữ chúng một partition. Trong một transaction DB, Debezium giữ thứ tự các dòng outbox của transaction đó trên cùng partition.

| Relay | Chọn khi | Trả giá |
| --- | --- | --- |
| Polling | Chưa có Connect, vài chục event/giây, một service | Tự viết retry, dễ đảo thứ tự, cửa sổ gửi-rồi-chưa-đánh-dấu |
| Debezium router | Đã chạy Connect, nhiều loại event, cần thứ tự theo aggregate | Slot, WAL, heartbeat khi bảng outbox im (**15.21**) |

**Nên học tiếp.**

- Transactional outbox (Chris Richardson, microservices.io): bài gốc của pattern, gồm vì sao không dùng 2PC cho từng event.
- Inbox và khóa unique: cặp bắt buộc của at-least-once. **13.23**.
- `FOR UPDATE SKIP LOCKED`: khóa hàng mà không chờ hàng người khác đang khóa. Cũng gặp ở bài lấy việc trong queue SQL.
- Partition key theo aggregate: nối với quy tắc thứ tự của Kafka ở **13.1**.
- Dọn bảng outbox: xóa dòng đã phát, nếu không bảng tăng mãi và snapshot lỡ tay sẽ phát lại cả lịch sử.
- Saga choreography (**15.10**): không có outbox thì choreography mất event giữa chừng và không có transaction bù để chạy.

🎤 **Hỏi: Outbox commit cùng DB rồi còn mất event không?** Không mất ở cửa sổ giữa DB và Kafka: dòng đã nằm trong bảng hoặc đã nằm trong WAL. Mất nếu không ai chạy relay, hoặc slot bị xóa. Tới consumer hai lần vẫn xảy ra. Một lần ở nghiệp vụ là việc của inbox.

Nguồn cho 13.20–13.24 và 15.21–15.22: [Kafka design](https://kafka.apache.org/38/design/design/) (page cache, `sendfile`, idempotent producer), [KIP-98](https://cwiki.apache.org/confluence/display/KAFKA/KIP-98+-+Exactly+Once+Delivery+and+Transactional+Messaging), [Avro specification, Schema Resolution](https://avro.apache.org/docs/1.12.0/specification/), [Confluent Avro serializer](https://docs.confluent.io/platform/current/schema-registry/fundamentals/serdes-develop/serdes-avro.html) (magic byte + schema id), [Debezium PostgreSQL](https://debezium.io/documentation/reference/stable/connectors/postgresql.html), [Debezium Outbox Event Router](https://debezium.io/documentation/reference/stable/transformations/outbox-event-router.html).

### 15.23 Cập nhật và mở rộng

**OpenTelemetry là chuẩn chung** cho traces, metrics và logs. App phát dữ liệu qua giao thức OTLP, còn nơi lưu (Jaeger, Tempo, Prometheus, Datadog…) thay được mà không sửa code. `traceparent` là header chuẩn W3C để nối trace qua các service.

**Retry có sẵn trong Spring Framework 7** (Spring Boot 4):

```java
@Retryable(includes = TransientDataAccessException.class,
           maxRetries = 3, delay = 200, multiplier = 2, jitter = 50)
public Seat reserve(long seatId) { … }      // tối đa 4 lần gọi: 1 lần đầu + 3 lần thử lại
```

Cần bật bằng `@EnableResilientMethods`. Lưu ý `maxRetries` đếm số lần **thử lại**, khác `maxAttempts` của Spring Retry đếm **tổng** số lần gọi.

**`Idempotency-Key` vẫn là bản nháp của IETF**, chưa phải RFC. Bản nháp khuyên: thiếu key trả `400`, trùng key nhưng khác nội dung trả `422`, request đầu còn đang chạy trả `409`.
