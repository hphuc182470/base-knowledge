---
number: 15
title: Microservice, REST, Saga, Resilience, Observability, CDC
core: "Khi tách app thành nhiều service, một lời gọi hàm đơn giản biến thành lời gọi qua mạng. Nó có thể chậm, bị mất, hoặc tới hai lần. Gần như mọi pattern trong chương này sinh ra vì ba vấn đề đó."
ideas:
- "Mỗi lời gọi sang hệ thống khác cần **timeout**, retry **chờ lâu dần (backoff + jitter)**, và **circuit breaker**. Chỉ retry việc làm hai lần cũng không sao."
- "**Saga** thay một transaction lớn bằng nhiều bước nhỏ. Bước nào cũng có bước hoàn tác. Nhưng Saga **không có isolation**: người khác nhìn thấy việc đang làm dở."
- "**Outbox** lưu dữ liệu và sự kiện cùng lúc. **Inbox** bỏ đi message tới lần thứ hai."
- "Ba tín hiệu: **metrics** báo có gì đó sai, **traces** chỉ ra ở đâu, **logs** cho biết vì sao."
quiz:
- q: Choreography hay Orchestration?
  a: "Choreography: luồng ngắn, ít service. Orchestration: nhiều bước, nhiều nhánh, và bạn muốn nhìn cả luồng ở một chỗ."
- q: Vì sao cần outbox thay vì lưu DB rồi gửi Kafka?
  a: "Database và Kafka không chung transaction. App chết ở giữa thì sự kiện mất, hoặc có sự kiện cho một việc chưa từng xảy ra. Outbox ghi cả hai trong một transaction của DB."
- q: Có outbox rồi thì hết trùng chưa?
  a: "Chưa. Relay có thể gửi xong rồi chết trước khi ghi \"đã gửi\", và gửi lại lần nữa. Consumer vẫn phải idempotent."
- q: Liveness probe có nên kiểm tra DB không?
  a: "Không. DB chậm là mọi pod cùng restart. Kiểm tra DB thuộc về readiness, và cả ở đó cũng nên cân nhắc kỹ."
- q: Retry không có jitter thì gây ra gì?
  a: "Mọi client lỗi cùng lúc thì cũng thử lại cùng lúc. Service bị dội hết đợt này tới đợt khác và không hồi lại được."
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

- Theo **mảng nghiệp vụ** (trong DDD gọi là **Bounded Context**).
- Thứ gì đi cùng nhau thì ở cùng nhau (**high cohesion**). Các service biết ít về nhau (**low coupling**).
- **Mỗi service có database riêng.** Ai cần dữ liệu thì **hỏi qua API**.

**Sai lầm hay gặp:**

- Tách **theo việc kỹ thuật** (`UserService`, `ValidationService`…).
- Tách **quá nhỏ** (nano-service).
- **Hai service lén dùng chung một database.** Vậy là chưa tách thật.

**Dùng chung DB hoặc Redis thì hỏng những gì:**

1. **Một service hư làm chậm tất cả** (noisy neighbour): nó chiếm hết connection và khoá.
2. Sửa một bảng phải hỏi mọi team. Vậy là **không tự deploy được nữa**.
3. Dễ bị cám dỗ viết **một transaction ACID xuyên nhiều service**. Sau này muốn tách thì rất đau, và lúc đó mới biết là cần Saga.
4. Không thể **mở rộng riêng một service**, cũng không chọn được database hợp nhất cho từng cái (**polyglot persistence**).
5. **Bảo mật:** mọi người dùng chung một mật khẩu. Lộ ra là bảng `payments` cũng lộ theo.
6. Dữ liệu nhạy cảm và dữ liệu thường phải **chung backup, chung quy định**.
7. **Trong Redis dùng chung, service này có thể đẩy mất key của service kia** khi hết bộ nhớ.
8. **Test nặng nề:** phải có cả bảng của service khác.
   → **Dùng chung DB là bạn lại dựng một khối monolith, chỉ khác là nằm trong database.**

**Không có khoá ngoại giữa hai database.** `payments.booking_id` chỉ là con số bạn tự tin tưởng. Muốn ghép dữ liệu thì **gọi API rồi ghép lại** ở BFF hoặc read model. Booking có thể đã mất mà payment vẫn còn (**bản ghi mồ côi**). Code và sự kiện của bạn phải lo chuyện đó.

### 15.2 REST API

**URL gọi tên một thứ (danh từ):**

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
| **URI** (`/v1/orders`) | Dễ nhìn, dễ định tuyến. Ngân hàng hay dùng |
| **Header** | URL sạch, nhưng khó test hơn |
| **Query param** | Dễ quên |

**Idempotency:** gọi GET, PUT, DELETE nhiều lần thì kết quả vẫn như gọi một lần. **POST thì khác**: gọi hai lần là ra hai thứ. **PATCH** cũng có thể khác (ví dụ "cộng 1"). Vì vậy client gửi một **`Idempotency-Key`** (UUID). Server lưu key kèm kết quả. Key tới lần nữa thì **trả lại kết quả cũ**. Ràng buộc `UNIQUE` trong DB là chốt chặn cuối.

**Errors:**

- Dùng **đúng HTTP status:** 400 (request sai), 401 (bạn là ai?), 403 (bạn không được phép), 404 (không có), 409 (xung đột), 422 (hiểu rồi, nhưng nghiệp vụ không cho), 500 (lỗi của chúng tôi).
- ❌ **Không** trả `200` kèm `success:false`.
- Body theo **RFC 9457** (Problem Details, thay thế RFC 7807 từ 2023), `Content-Type: application/problem+json`:

```json
{"type":"/errors/out-of-stock","title":"Out of stock","status":409,"detail":"Seat 12A đã bị giữ","traceId":"abc123"}
```

**Pagination:**

| | Offset | Cursor |
| --- | --- | --- |
| Cách | `?offset=100&limit=20` | `?cursor=<token>&limit=20` |
| Lợi | Đơn giản | **Không bị xô lệch**, và vẫn nhanh khi dữ liệu nhiều |
| Hại | Có dòng thêm hoặc xoá là bạn thấy trùng hoặc bị sót. **Chậm ở trang xa** | Không nhảy thẳng tới trang 50 được |

- Luôn đặt **mặc định và tối đa** cho `limit`.

### 15.3 Sync vs Async

- **Sync (REST):** khi cần câu trả lời **ngay**. Nhưng cả hai bên phải cùng đang chạy. Và một bên chậm thì **sự cố lan** sang mọi bên đang chờ, trừ khi có circuit breaker.
- **Async (Kafka):** bên kia có thể chậm, thậm chí đang sập. Nó đọc message sau.
  - **Event Notification:** sự kiện **chỉ có id**. Bên đọc **gọi lại** để lấy dữ liệu. Message nhỏ, thêm một lời gọi.
  - **Event-Carried State Transfer:** sự kiện **mang đủ dữ liệu**. Ít lời gọi hơn, nhưng phải cẩn thận khi **đổi schema**.

### 15.4 Data consistency: Saga, Outbox, Eventual Consistency

#### 15.4.1 Vấn đề: các service không dùng chung một transaction được

Mỗi service có **database riêng**. Nên không thể gói Order, Seat và Payment trong một `BEGIN ... COMMIT`. Có một cách commit nhiều database cùng lúc là two-phase commit (**2PC / XA**). Nhưng nó giữ khoá ở mọi nơi, chậm, và một bên không trả lời là tất cả phải chờ. Vì vậy người ta thường dùng **Saga**.

> **Saga** = một chuỗi **transaction nhỏ**. Mỗi bước **commit** trong service của nó. Nếu bước sau hỏng, Saga chạy **bước hoàn tác (compensating transaction)** cho từng bước đã làm.

💡 **Saga có A, C và D, nhưng không có I.** Mỗi bước nhỏ là một transaction thật. Nhưng **cả chuỗi thì không có Isolation**: một bước vừa commit là ai cũng thấy, dù Saga chưa xong. Mọi rắc rối ở mục **15.4c** đều từ đây mà ra.

🧪 **Ví dụ của chúng ta: đặt vé** (dùng suốt mục này):

| Bước | Lưu cái gì | Hoàn tác thế nào nếu bước sau hỏng |
| --- | --- | --- |
| 1. Order | Tạo order `PENDING` | `CancelOrder` |
| 2. Seat | `ReserveSeat` (ghế `AVAILABLE` → `RESERVED`) | `ReleaseSeat` |
| 3. Payment | `ChargePayment` (trừ 150.000 đồng) | `RefundPayment` |
| 4. Order | `ConfirmOrder` (`CONFIRMED`) | Không còn step sau |

#### 15.4.2 Ba loại bước (chúng quyết định thứ tự)

| Loại | Ý nghĩa | Ví dụ |
| --- | --- | --- |
| **Compensable transaction** | Hoàn tác được | `ReserveSeat`, `CreateOrder` |
| **Pivot transaction** | Điểm không quay lại. Qua đây, Saga phải đi tới cùng | `ChargePayment` |
| **Retriable transaction** | Nằm sau pivot. **Thử lại tới khi được**. Không cần hoàn tác | `ConfirmOrder`, gửi email, xuất vé |

✅ **Thứ tự:** bước hoàn tác được thì làm **trước**. Rồi tới pivot. Bước không hoàn tác được thì làm **cuối**.

#### 15.4.3 Hai kiểu Saga: Choreography và Orchestration

**Choreography** giống các vũ công thuộc bài. Mỗi service **nghe sự kiện**, làm phần của mình, rồi **phát sự kiện tiếp theo** (qua Kafka). Không ai làm sếp.

- ✅ Không có một điểm nào chết là dừng tất cả (**SPOF**). Các service biết ít về nhau. Muốn thêm Notification? Chỉ **thêm một consumer**. Payment không phải sửa.
- ❌ Không ai thấy được **cả luồng**, vì nó rải rác ở nhiều service. Khó test, khó debug. Và các topic có thể chạy thành **vòng tròn**.
- 💡 Vì vậy hãy thêm một service nhỏ chỉ để **ghi lại chuyện gì đã xảy ra** (saga log). Nó không ra lệnh gì.

**Orchestration** giống dàn nhạc có nhạc trưởng. **Orchestrator** gọi từng bước và quyết định làm gì tiếp, hay phải hoàn tác gì. Nó giữ **trạng thái của Saga** trong **database riêng** (cache thì chưa đủ an toàn). Nó **ghi trạng thái trước mỗi lời gọi**, nên chết giữa chừng vẫn biết phải làm tiếp từ đâu.

- ✅ Logic nằm **ở một chỗ**. Dễ theo dõi, dễ test.
- ❌ Thêm một service phải vận hành. Thêm bước mới là **phải sửa orchestrator**. Và đừng nhồi hết luật nghiệp vụ vào nó, không thì nó thành **God object**. Nó chỉ nên điều phối. Luật nằm ở từng service.

| | Choreography | Orchestration |
| --- | --- | --- |
| Ai quyết định step kế tiếp | Mỗi service tự quyết | Orchestrator quyết |
| Có biết nhau không? | Ít (chỉ qua sự kiện) | Nhiều hơn (orchestrator biết mọi service) |
| Quan sát toàn flow | Khó | Dễ |
| Thêm một bước | Thêm consumer. Không sửa gì khác | Sửa orchestrator |
| Hợp với | **Luồng đơn giản, ít service** (2–4 bước), hoặc một sự kiện cho nhiều bên nghe | **Luồng dài, nhiều bước, nhiều nhánh**, khi muốn thấy mọi thứ ở một chỗ |

Có khi bạn đã tự nghĩ ra cách này: "A gửi vào topic A. B đọc rồi gửi vào topic B. A đọc cái đó." Đó chính là **Choreography**.

#### 15.4.4 Bước hoàn tác (compensation)

- Hoàn tác theo **thứ tự ngược lại**: bước cuối trước (LIFO).
- Nó là **một hành động nghiệp vụ mới** (trả lại tiền, huỷ đơn, nhả ghế). Nó **không phải rollback của database**.
- **Hoàn tác cũng có thể hỏng.** Thử lại, mỗi lần chờ lâu hơn. Vẫn không được? Đưa vào **Dead Letter Queue (DLQ)** và báo cho người xử lý. Bạn cần một **màn hình hiện các Saga bị kẹt**.
- Nó phải **idempotent**: làm hai lần cũng như làm một lần.
- **Bước nào cũng cần timeout.** Nhưng cẩn thận: bạn hoàn tác một bước vì nó chậm, rồi sau đó nó lại chạy xong. Xem **Case 5** (15.4c).

#### 15.4.5 Outbox, delivery semantics, eventual consistency

- **Dual write:** bạn lưu database, rồi gọi `kafka.send()`. Đó là **hai việc riêng**. App chết ở giữa là **mất sự kiện**. Cách giải là **Transactional Outbox** (**Case 4**, hình ở **15.12**).
- **Một message tới mấy lần?** Kafka chỉ hứa **ít nhất một lần**, nên có khi hai lần. Ta làm cho việc đó **idempotent** (**Case 3**), thì tác dụng chỉ như một lần (**effectively-once**). "Đúng một lần" thật sự giữa các service thì không có.
- **Eventual consistency:** các service không khớp nhau ở mọi lúc, nhưng **sau một lát** thì khớp. Vì vậy màn hình cần một chữ cho lúc chờ, ví dụ **"Đang xử lý…"**.
- **Saga khi đặt vé:** giữ ghế, bắt đầu thanh toán. Thành công? Xác nhận. Thất bại? Nhả ghế. Với Choreography, trong hình **không có ô nào tên là "Saga"**. Logic nằm trong hai consumer.

### 15.4b Orchestration hay Choreography: nói gì khi phỏng vấn

🎤 "Luồng này ngắn, chỉ có Booking và Payment, nên tôi chọn **Choreography**. Các service vẫn tách rời. Nếu có nhiều bước, nhiều nhánh, tôi sẽ chọn **Orchestration**, để thấy cả luồng ở một chỗ." **Lý do quan trọng hơn lựa chọn.**

*(Ghi chú: trong bản gốc mục này tên là "Distributed lock & ở ranh giới" nhưng nội dung nói về Orchestration vs Choreography; đã đổi tên cho đúng.)*

### 15.4c Race condition trong Saga (8 trường hợp hay gặp, mỗi cái một cách giải tốt)

**Nói một câu:** kết quả đúng hay sai tuỳ vào **ai tới trước**. Mỗi bước của Saga được lưu ngay. Bước sau chỉ chạy khi message tới. Ở giữa, ai cũng đã thấy dữ liệu, dù chưa có gì là chắc chắn.

💡 Bạn đã gặp chuyện này trong Java: hai thread cùng làm `count++`, một cái chen vào giữa lúc **đọc** và lúc **ghi** của cái kia. Trong Saga, "thread" là **hai Saga** (hoặc một Saga và một job, hoặc một message tới hai lần). "Biến" là một cái ghế, số tiền, hoặc trạng thái đơn. Và khoảng hở **dài hơn nhiều**, vì message phải đi qua mạng.

✅ **Trong mục này mỗi trường hợp chỉ có một cách giải:** cách **được dùng nhiều nhất**. Bạn khỏi phải phân vân.

#### Câu chuyện của chúng ta

Còn **đúng 1 ghế: A1**. Giá **150.000đ**. Hai khách, **An** và **Bình**, cùng bấm "Đặt". Một ghế có thể là `AVAILABLE`, rồi `RESERVED(holder=sagaId)`, rồi `CONFIRMED`.

```
 Order          Seat            Payment          Order
 PENDING   →   RESERVED   →    CHARGED     →    CONFIRMED
   │              │               │                │
   └─ commit      └─ commit       └─ commit        └─ commit
        ▲               ▲               ▲
        └─ khoảng giữa các commit: ai cũng đọc được dữ liệu đã commit,
           mà saga vẫn có thể fail và chạy compensation
```

#### Cả 8 trường hợp trong một bảng

| # | Race condition | Cách dùng duy nhất | Chặn ở đâu |
| - | --- | --- | --- |
| 1 | **Client gửi request hai lần** (bấm đúp, retry), thế là có 2 Saga | **Idempotency-Key** + `UNIQUE` | API của service đầu tiên |
| 2 | **Một ghế bán hai lần** (2 Saga cùng đọc "còn 1") | **Conditional UPDATE** (`WHERE status = 'AVAILABLE'`) | Database của Seat |
| 3 | **Message tới hai lần** (at-least-once) | **Idempotent Consumer** với **bảng Inbox** | Consumer |
| 4 | **Đã lưu DB, nhưng message bị mất** (dual write) | **Transactional Outbox** + **Debezium** | Producer |
| 5 | **Message tới sai thứ tự, hoặc quá muộn** (Cancel tới trước Reserve, "đã trả tiền" tới sau timeout) | **State machine guard** (chỉ UPDATE khi trạng thái cho phép) | Mọi handler |
| 6 | **Ai đó dùng dữ liệu của Saga chưa xong** | **Semantic Lock** (chỉ làm khi `CONFIRMED`, không làm khi `PENDING`/`RESERVED`) | Mọi bên đọc và job |
| 7 | **Hoàn tác tới quá muộn** (`Release` tới khi ghế đã thuộc về người khác) | **Kiểm tra chủ ghế** (`WHERE holder = :sagaId`) | Handler hoàn tác |
| 8 | **Hai lệnh cho một đơn cùng lúc** (khách huỷ đúng lúc tiền tới) | **Optimistic Locking** (`@Version`) | Order |

---

#### Case 1: Client gửi request hai lần

**Chuyện gì xảy ra:** An bấm "Đặt" hai lần. Hoặc app không nhận được trả lời nên **thử lại**. Hai `POST /bookings` giống hệt nhau tới. Không bảo vệ thì có **hai đơn, hai Saga**, và An trả tiền hai lần.

```
 t1  POST /bookings (lần 1) ──▶ tạo order #1, start saga #1
 t2  POST /bookings (lần 2, retry) ──▶ tạo order #2, start saga #2   ← 2 saga cho 1 ý định
```

✅ **Cách giải: Idempotency-Key.** Với mỗi lần đặt, client tạo một UUID và gửi trong header `Idempotency-Key`. Server lưu key vào bảng có ràng buộc **`PRIMARY KEY`/`UNIQUE`**, **trong cùng transaction** với đơn hàng. Request thứ hai cố lưu đúng key đó và đổi được 0 dòng. Nên nó nhận **câu trả lời đã lưu**.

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

- **Vì sao dùng `UNIQUE`, mà không "xem trước rồi chèn", hay Redis `SETNX`?** Hai request có thể tới **cùng một lúc**, và cả hai đều thấy "chưa có". `UNIQUE` là một bước duy nhất, và nằm **trong cùng transaction** với đơn hàng.
- Cùng `Idempotency-Key` mà **nội dung khác**: trả `422`. Request đầu **đang chạy**: trả `409`, hoặc `202` kèm "đang xử lý".
- Xoá key cũ sau một thời gian (ví dụ 24–48 giờ).

---

#### Case 2: Một ghế bán hai lần

**Chuyện gì xảy ra:** Seat Service **đọc ghế, quyết định trong Java, rồi mới ghi**:

```java
// ❌ read-then-write: TOCTOU
Seat seat = repo.findById("A1").orElseThrow();   // status = AVAILABLE
if (seat.getStatus() != AVAILABLE) throw new SoldOutException();
seat.setStatus(RESERVED);
seat.setHolder(sagaId);
repo.save(seat);
```

`findById` và `save` nằm trong một transaction. Nhưng **hai transaction vẫn chạy cùng lúc được**. Với `READ COMMITTED`, An và Bình cùng đọc ra `AVAILABLE` trước khi có ai ghi.

```
 t1  An   đọc A1 = AVAILABLE
 t2  Bình đọc A1 = AVAILABLE
 t3  An   ghi  RESERVED, holder=An
 t4  Bình ghi  RESERVED, holder=Bình     ← đè lên An
 t5  Payment trừ tiền An; t6 Payment trừ tiền Bình   → 1 ghế, 2 lần trừ tiền
```

✅ **Cách giải: UPDATE có điều kiện.** Hỏi và ghi trong **một câu SQL**. Không ai chen vào giữa được.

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

💡 **Vì sao đúng:** hai câu `UPDATE` cùng muốn một dòng, nên **câu thứ hai phải chờ**. Khi câu đầu commit xong, database **kiểm tra lại `WHERE`**. `status` không còn là `AVAILABLE`, nên đổi được **0 dòng**. Saga thua nhận `0` và dừng với `SOLD_OUT`, **trước khi** ai phải trả tiền. (Đây là `READ COMMITTED`. Ở `REPEATABLE READ`, PostgreSQL báo lỗi `40001`, và bạn phải thử lại.)

⚠️ **Luôn xem đã đổi được mấy dòng.** Đặt nhiều ghế một lần? Để mọi câu `UPDATE` trong **một transaction**. Có câu nào trả về `0` thì rollback tất cả.

---

#### Case 3: Message tới hai lần

**Chuyện gì xảy ra:** consumer làm xong `ReserveSeat` rồi chết **trước khi commit offset** (hoặc có rebalance). Kafka gửi lại message. Consumer không nhận ra thì làm lại: thu tiền lần nữa, gửi email lần nữa.

✅ **Cách giải: bảng Inbox.** Lưu `messageId` vào bảng **inbox** (`PRIMARY KEY`), **trong cùng transaction** với việc thật. Message tới lần nữa thì id đã có sẵn. Bỏ qua.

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

- Inbox và việc thật **phải nằm trong một transaction**. Không thì chết ở giữa là hỏng.
- **Inbox không chọn giữa hai khách.** An và Bình có `sagaId` khác nhau, và cả hai message đều hợp lệ. Đó là việc của **Case 2**.
- Xoá dòng cũ sau một thời gian (ví dụ 7 ngày).
- **Message tới ít nhất một lần + consumer bỏ qua bản trùng = tác dụng như đúng một lần.**

---

#### Case 4: Đã lưu DB, nhưng message bị mất

**Chuyện gì xảy ra:** Seat Service lưu `RESERVED`. Rồi gọi `kafka.send(SeatReserved)`. App chết **ở giữa hai việc**. Ghế là `RESERVED`, nhưng **Payment không hề hay biết**. Saga treo, và không ai mua được ghế đó. Làm ngược lại cũng hỏng: gửi trước, rồi commit lỗi. Thế là có message về một việc **chưa từng xảy ra**.

```
 SAI (dual write):   BEGIN; UPDATE seat ...; COMMIT;   rồi   kafka.send(event)   ← chết ở giữa = mất event
```

✅ **Cách giải: Transactional Outbox + Debezium (CDC).** Lưu sự kiện vào bảng tên là **outbox**, **trong cùng transaction** với ghế. Debezium đọc log của database (**WAL**) và gửi sự kiện lên Kafka (bằng **Outbox Event Router**).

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

- **Key của message = aggregate id** (ví dụ `sagaId` hoặc `orderId`). Nhờ vậy mọi sự kiện của một đơn nằm trong **một partition**, đúng thứ tự.
- Debezium có thể gửi một sự kiện hai lần. Nên consumer cần **inbox** (Case 3). Hai cái này luôn đi cùng nhau.
- Cần dọn bảng outbox định kỳ.
- Nói thêm về Debezium và Event Router: **15.21 và 15.22**. Hình vẽ: **15.12**.

---

#### Case 5: Message tới sai thứ tự, hoặc quá muộn

Trong Saga, message **không phải lúc nào cũng tới đúng thứ tự** các việc đã xảy ra. Hai trường hợp hay gặp:

**5a. Câu trả lời tới sau timeout.** Payment mất hơn 30 giây. Saga **bỏ cuộc**, đơn thành `CANCELLED`, ghế được nhả. Rồi `PaymentSucceeded` mới tới. Nếu code cứ thế đổi đơn thành `CONFIRMED`, khách **đã trả tiền cho tấm vé bị huỷ**.

**5b. Hoàn tác tới trước hành động.** `CancelSaga` tới Seat **trước** `ReserveSeat`. Chưa có gì để nhả, nên không có gì xảy ra. Rồi `ReserveSeat` tới và **giữ ghế cho một Saga đã huỷ**. Không bao giờ có ai nhả ghế đó.

✅ **Cách giải: state machine guard.** Ghi rõ thay đổi nào được phép (ví dụ từ `PENDING` sang `PAID`). Mỗi lần đổi là một câu UPDATE **có kiểm tra trạng thái cũ**. Message không hợp thì đổi được **0 dòng**. Vậy là biết: nó tới muộn. Không có gì hỏng.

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

⚠️ Dùng **aggregate id làm key** giữ đúng thứ tự trong **một topic**. Cần làm vậy, nhưng **chưa đủ**: còn có timeout, còn có nhiều topic. Kiểm tra trạng thái mới là lớp bảo vệ thật.

---

#### Case 6: Ai đó dùng dữ liệu của Saga chưa xong

**Chuyện gì xảy ra:** Payment đã thu 150.000đ của An. Message tới Order bị **chậm**, nên đơn vẫn là `PENDING`. Một **job xuất vé** nhìn dữ liệu: ghế của An, tiền đã trả. Nó in vé và gửi email. Rồi bước sau hỏng, mọi thứ bị hoàn tác: trả tiền, nhả ghế. Giờ An có email nói "bạn đã có vé", nhưng ghế lại đang được bán.

```
 t1  Payment commit: số dư An -150k, order vẫn PENDING
 t2  Job xuất vé đọc thấy "đã trừ tiền" → in vé, gửi email      ← hành động không thu hồi được
 t3  Step sau lỗi → compensation: refund + release seat
 t4  An cầm email "đã có vé", ghế đã release
```

💡 Đây là dirty read, nhưng **ở mức nghiệp vụ, không phải ở database**. **Không isolation level nào chặn được**, vì Payment đã commit thật.

✅ **Cách giải: Semantic Lock.** Chính trạng thái là cái khoá. `PENDING` hoặc `RESERVED` nghĩa là: "cẩn thận, chưa xong, còn có thể bị hoàn tác". Quy tắc cho **mọi bên đọc và mọi job**: việc **không lấy lại được** (xuất vé, gửi email cuối, giao hàng) chỉ làm khi trạng thái là **`CONFIRMED`**.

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

- Cái khoá này phải có lúc **mở**. Hoặc Saga xong (`CONFIRMED`, hoặc quay về `AVAILABLE`), hoặc một job **nhả nó sau một thời gian**. Job đó cũng phải kiểm tra chủ ghế, như **Case 7**.
- Nhớ thứ tự ở **15.4.2**. Email và vé không hoàn tác được, nên phải làm **sau** `CONFIRMED`.

---

#### Case 7: Hoàn tác tới quá muộn

**Chuyện gì xảy ra:** An giữ A1, nhưng An thanh toán hỏng. `ReleaseSeat(A1)` được gửi đi, rồi nằm chờ rất lâu trong hàng đợi. Trong lúc đó **job hết hạn** nhả A1. **Bình** lấy ghế và trả tiền. Giờ `ReleaseSeat` cũ của An mới tới. Nếu code chỉ nói "nhả ghế" **mà không hỏi ghế của ai**, thì **Bình mất ghế**.

```
 t1  An giữ A1                          status=RESERVED  holder=An
 t2  Payment An fail, gửi Release(A1)   (message nằm trong queue)
 t3  Job hết hạn release ghế của An     status=AVAILABLE
 t4  Bình giữ A1 và trả tiền            status=CONFIRMED holder=Bình
 t5  Release của An tới và chạy         status=AVAILABLE holder=NULL   ← xoá vé của Bình
```

✅ **Cách giải: kiểm tra chủ ghế.** Message hoàn tác luôn mang theo `sagaId`. Nó chỉ có tác dụng nếu ghế **vẫn thuộc về Saga này**.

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

- **0 dòng ở đây là bình thường.** Ghế đã được nhả, hoặc đã thuộc về người khác. **Đừng ném lỗi**, không thì message cứ quay lại mãi.
- **Job hết hạn cũng kiểm tra** `holder = :sagaId`.
- Giờ hoàn tác đã an toàn, kể cả khi tới muộn hoặc tới hai lần.

---

#### Case 8: Hai lệnh cho một đơn cùng lúc

**Chuyện gì xảy ra:** An bấm **Huỷ**, đúng lúc đó `PaymentSucceeded` tới. Cả hai handler đọc đơn (`RESERVED`, `version = 5`). Một bên ghi `CANCELLED`, bên kia ghi `PAID`. Lần ghi sau **đè lên** lần ghi trước. Đơn giờ bị sai.

```
 t1  Handler Cancel  đọc order (RESERVED, v5)
 t2  Handler Payment đọc order (RESERVED, v5)
 t3  Handler Cancel  ghi CANCELLED, v6
 t4  Handler Payment ghi PAID                ← đè CANCELLED nếu không có version check
```

✅ **Cách giải: Optimistic Locking** (`@Version`). Mỗi lần ghi đều kiểm tra: `version` có còn như lúc tôi đọc không? Bên thua nhận **0 dòng / `OptimisticLockException`**. Nó **đọc lại đơn** và **quyết định lại**, theo luật ở **Case 5**.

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

- **Khác gì Case 2?** Ở đó chỉ kiểm tra **một điều đơn giản** (ghế còn trống không?), nên viết vừa trong `WHERE`. Ở đây bạn đọc nhiều field, suy nghĩ, rồi mới ghi. Nên phải hỏi bằng `version`: "từ lúc tôi đọc tới giờ, có ai sửa gì không?"
- **Sao không dùng pessimistic lock?** Chuyện này hiếm khi xảy ra. Và các bước của Saga là những transaction **riêng**, nên không thể giữ khoá từ message này sang message khác.
- **Chỉ thử lại 2–3 lần.** Sau đó đưa vào **DLQ**.
- Retry phải nằm **bên ngoài** transaction, vì mỗi lần thử cần một transaction mới. Chắc nhất: `@Retryable` ở bean gọi, `@Transactional` ở bean được gọi. `@Retryable` ở trên là của Spring Retry. **Spring Framework 7** có cái riêng, dùng `maxRetries` thay cho `maxAttempts`.

---

#### Các câu hay bị hỏi

Trả lời theo thứ tự: **câu trả lời ngắn, ví dụ ghế A1, cách chặn, cái giá phải trả**.

**Hỏi: Saga khác two-phase commit (2PC) ở chỗ nào?**

🎤 "Saga là một chuỗi **transaction nhỏ**. Mỗi cái tự commit. Có cái nào hỏng thì tôi chạy **các bước hoàn tác**. Với 2PC, mọi bên giữ khoá và **bỏ phiếu**, rồi cùng commit. Cách đó có Isolation. Nhưng một bên không trả lời là tất cả phải chờ. Saga giữ cho hệ thống **luôn chạy**, cái giá là **không có Isolation**. Nên tôi phải tự xử lý race condition, ví dụ bằng semantic lock."

**Hỏi: Service nào cũng có transaction rồi. Vậy race ở đâu?**

🎤 "Transaction chỉ đúng **bên trong một service**. Seat commit, rồi Payment commit, sau đó đơn mới thành `CONFIRMED`. **Giữa các lần commit đó**, Saga khác đọc được ghế, job thấy được khoản tiền, và message có thể tới hai lần hoặc sai thứ tự. Race nằm ở đó."

**Hỏi: Hai người mua cùng một ghế, anh/chị thiết kế thế nào?**

🎤 "Tôi dùng một câu **UPDATE có điều kiện**: `WHERE status = 'AVAILABLE'`, và nó đặt `holder = sagaId`. Ai nhận `0 rows` thì dừng với `SOLD_OUT` và không phải trả tiền. Tôi lưu ghế và sự kiện cùng lúc bằng **Transactional Outbox**. Consumer có **Inbox**, nên message tới hai lần cũng không sao. `ReleaseSeat` chỉ có tác dụng khi `holder = sagaId`, và job hết hạn cũng kiểm tra như vậy. Còn vé thì chỉ gửi khi đơn đã `CONFIRMED`."

**Hỏi: Idempotency có chặn được hai người mua cùng ghế không?**

🎤 "Không. Idempotency chặn **cùng một message có tác dụng hai lần**. Hai khách có hai `sagaId` khác nhau, và cả hai message đều hợp lệ. Câu UPDATE có điều kiện mới chọn ai thắng."

**Hỏi: Dirty read trong saga có phải lỗi isolation của database không?**

🎤 "Không. Payment đã commit thật. Chưa xong là chuyện nghiệp vụ. Nên tôi dùng **semantic lock**: `PENDING` hoặc `RESERVED` nghĩa là 'chưa xong', và việc không hoàn tác được thì chỉ làm khi trạng thái là `CONFIRMED`."

**Hỏi: Hoàn tác tới quá muộn thì sao?**

🎤 "Lệnh hoàn tác mang theo `sagaId`: `UPDATE ... WHERE holder = :sagaId`. Nếu ghế đã thuộc về người khác, nó đổi `0 rows`, và không có gì xảy ra. Gặp `0 rows` tôi không ném lỗi. Và làm hai lần cũng phải an toàn."

**Hỏi: Làm sao để dữ liệu và message luôn đi cùng nhau?**

🎤 "Bằng **Transactional Outbox**. Tôi lưu sự kiện vào bảng outbox, trong cùng transaction với dữ liệu. Debezium gửi nó lên Kafka. Debezium sập thì sự kiện tới muộn, nhưng không mất. Nó có thể tới hai lần, nên consumer phải idempotent."

**Hỏi: Có exactly-once không?**

🎤 "Kafka chỉ hứa **ít nhất một lần**. Tôi có được **tác dụng như một lần** nhờ Inbox: lưu `messageId` và sửa dữ liệu trong **một transaction**."

**Hỏi: Saga đã bỏ cuộc và huỷ đơn. Rồi Payment báo "đã trả tiền". Làm sao?**

🎤 "Câu UPDATE sang `PAID` chỉ chạy nếu trạng thái cũ cho phép. Đơn đã `CANCELLED`, nên đổi được `0 rows`. Vậy là tôi biết phải trả lại tiền bằng `RefundPayment`."

**Hỏi: Race trong Orchestration và Choreography có khác nhau không?**

🎤 "Race trên dữ liệu thì **như nhau**, vì cả hai đều commit từng bước. Với Orchestration, một chỗ quyết định làm gì tiếp, nên dễ kiểm soát thứ tự hơn. Với Choreography, sự kiện có thể tới các service vào lúc khác nhau. Cả hai đều cần **Inbox, Outbox, kiểm tra trạng thái và kiểm tra chủ**."

### 15.5 Resilience

**Mọi lời gọi ra ngoài đều cần timeout.** Con số hợp lý:

```
Redis: 50–100ms  <  DB fallback: 2–3s  <  Gateway: 10–15s
```

Chờ Redis quá lâu thì cache **không còn ý nghĩa**.

**Retry:**

- Chỉ khi trục trặc **có thể tự hết**.
- **Mỗi lần chờ lâu hơn, cộng chút ngẫu nhiên** (1s, 2s, 4s… + random). Không thì mọi client quay lại cùng lúc (**retry storm / thundering herd**).
- Gửi kèm **Idempotency-Key**.
- ⚠️ **Cổng thanh toán không trả lời? Đừng cứ thế gửi lại.** Có thể nó **đã trừ tiền rồi**. Hãy **hỏi trạng thái** giao dịch trước (verify before retry).

**Circuit Breaker** (cầu dao):

```
CLOSED  → (lỗi vượt ngưỡng) →  OPEN  (chặn, trả fallback ngay)
OPEN    → (hết thời gian chờ) → HALF-OPEN (thử vài request)
HALF-OPEN → thành công: CLOSED | thất bại: OPEN
```

Dùng **Resilience4j** (Hystrix đã cũ). 🧪 Người dùng thấy: "Hệ thống thanh toán tạm thời không dùng được, vui lòng thử lại sau." Booking vẫn là `PENDING`.

**Bulkhead:** cho mỗi hệ thống đối tác một **thread pool hoặc connection pool riêng**. Một cái bị treo cũng không ăn hết mọi thứ.

**Dead Letter Queue (DLQ):** đưa message lúc nào cũng lỗi sang hàng đợi riêng. Không thì một message hỏng (**"poison pill"**) chặn cả partition.

**Graceful degradation: làm ít đi, nhưng vẫn chạy:**

| Cái gì sập | Dùng gì thay |
| --- | --- |
| Redis | Khoá trong **DB** (pessimistic) |
| Elasticsearch | **Aurora Reader** |
| Payment | **Circuit Breaker** mở ra |
| Kafka publish | Gọi **API nội bộ** / chờ **scheduled job** |
| Reader | Load balancer chuyển sang Reader khác (cần **≥2 Reader**) |

**Health check:** endpoint có hỏi DB, Redis, Kafka chỉ dành cho **load balancer và `readinessProbe`**. **Đừng** dùng cho `livenessProbe`. DB chậm là Kubernetes restart hết pod của bạn (xem 33.4).

**Redis sập. Không chỉ là "chậm hơn chút":**

1. Có **2 kiểu hỏng khác nhau**: **không có key** (script trả về `-1`), và **Redis không trả lời** (exception). Phải xử lý cả hai.
2. Khi đông người dùng, **mọi request giờ dồn vào DB**. Connection cạn, và một số người gặp lỗi. Không bán trùng, vì khoá trong DB vẫn bảo vệ. Nhưng hệ thống **sập một phần**.
3. **Việc trả ghế** (`INCR`/`SREM`) cũng cần đường dự phòng.

### 15.6 Observability

**Ba tín hiệu:**

- **Logs:** Splunk, OpenSearch, Datadog, Loki…
- **Metrics:** nhớ chữ **RED**. **R**ate (số request mỗi giây), **E**rrors (bao nhiêu cái lỗi), **D**uration (mất bao lâu).
- **Traces:** đường đi của 1 request qua nhiều service.

**Tracing chạy thế nào:**

- Gateway cho request một **Trace ID**. Mỗi service thêm một **Span** của mình (có id riêng, và id của cái trước). Ghép lại thì thấy ai đã gọi ai.
- Id đi theo trong **HTTP header** (`traceparent`, chuẩn W3C) và trong **header của message Kafka**.
- ⚠️ **Consumer phải tự đọc header** và đưa id vào ngữ cảnh log (**MDC**). **ThreadLocal không tự đi qua hàng đợi được.**
- Công cụ: Jaeger, Zipkin, Datadog APM, AppDynamics.

🧪 **Ví dụ:** người dùng báo lỗi. Bạn lấy `traceId` trong câu trả lời (RFC 9457) rồi tìm. Bạn thấy `Gateway → Booking → Payment`, và Payment mất 8s. Tìm ra rồi.

### 15.7 Debezium / CDC

**Debezium** đọc thay đổi trong database rồi gửi lên Kafka. Nó là một **connector của Kafka Connect** có sẵn. Nó chạy trong **cluster Kafka Connect**. **Bạn không phải viết nó.**

- Cần Postgres `wal_level=logical` + quyền `REPLICATION`.
- Đọc **WAL** của DB → produce **thẳng vào Kafka topic**.
- Nó bắt đầu thế nào (snapshot), nhớ chỗ đang đọc ra sao (slot), sự kiện trông thế nào (`op = c/u/d/r`), và vì sao slot bị kẹt làm đầy đĩa: **15.21**.

**Phần tiếp theo bạn phải tự viết:** một service nhỏ đọc Kafka rồi ghi vào Elasticsearch. Nó xem sự kiện (`op = c/u/d` = thêm/sửa/xoá), tạo document, rồi gọi Elasticsearch. Để nó **tách khỏi Search Service**, mỗi bên một việc. Team nhỏ thì có thể gộp làm phần chạy nền của service khác.

**3 cách giữ Elasticsearch luôn mới:**

1. **App ghi cả hai nơi** (dual write): sớm muộn gì cũng **lệch nhau**.
2. **CDC với Debezium**: **nên chọn**. Gần như tức thì, và đọc từ **dữ liệu gốc**.
3. **Một job (`@Scheduled`)** nhìn vào `updated_at`: đơn giản, nhưng **trễ hơn**, và phải nhớ lần trước dừng ở đâu.

**Hai kiểu chữ trong Elasticsearch:**

- **`keyword`:** nguyên cả chuỗi, khớp chính xác. Để lọc, sắp xếp, đếm. Nó **không tách thành từ**: tìm "vietnam" thì **không** ra "Vietnam Airlines".
- **`text`:** tách thành từng từ. Để tìm kiếm như Google, có chấm điểm, gõ sai chút vẫn ra.
- Dùng **cả hai cho một field** (`airline` và `airline.keyword`). Ngày tháng thì dùng `date`.

**Elasticsearch hay read replica?** Elasticsearch rất giỏi tìm kiếm, lọc và đếm. Nhưng thêm một hệ thống phải vận hành, cần đường ống CDC, **kém join và không có transaction**, và luôn trễ hơn một chút.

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

Nói thêm về Event Router, và vì sao key phải là aggregate id: **15.22**. Cặp đôi **Outbox (bên gửi) + Inbox (bên nhận)**: **15.4c Case 3 và Case 4**.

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
| **Service Discovery** | Service tìm nhau bằng tên, không bằng IP | Eureka, Consul, **K8s Service/DNS** |
| **Config Server** | Mọi cấu hình ở một chỗ | Spring Cloud Config, K8s ConfigMap/Secret |
| **API Gateway** | Cửa chính: đăng nhập, rate limit, định tuyến | Spring Cloud Gateway, Kong, AWS API Gateway |
| **BFF** (Backend For Frontend) | Một backend nhỏ riêng cho web, một cái riêng cho app. Nó ghép dữ liệu lại |  |
| **Service Mesh** | Mỗi service có một "trợ lý" đi kèm lo mTLS, retry, tracing, **không phải sửa code** | Istio, Linkerd |

### 15.19 Mở rộng: SLI / SLO / SLA

- **SLI** (Indicator): **thứ bạn đo**. Ví dụ: % request nhanh hơn 200ms.
- **SLO** (Objective): **mục tiêu của bạn**. Ví dụ: 99,9% request nhanh hơn 200ms.
- **SLA** (Agreement): **lời hứa với khách hàng**. Không giữ được thì phải đền.
- **Error budget** = 100% − SLO. Với 99,9% thì bạn được phép lỗi 0,1%, khoảng 43 phút mỗi tháng. Dùng hết rồi? Dừng làm tính năng mới, lo cho hệ thống ổn định trước.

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

- **Entity:** có id, và thay đổi được. Đơn hàng đổi trạng thái vẫn là đơn hàng đó. **Value Object:** không có id và không bao giờ đổi. 100 đồng là 100 đồng (`Money`). **Aggregate:** nhóm object thuộc về nhau, như đơn hàng và các món trong đơn. Chỉ sửa chúng **qua cái chính (Aggregate Root)**, và **mỗi transaction chỉ sửa 1 aggregate**.

### 15.21 Debezium chi tiết

**Vấn đề.** Search service cần dữ liệu của Booking, nhưng không được đọc database của Booking. Làm sao? Job chạy `SELECT * WHERE updated_at > ?` mỗi phút thì bị sót: dòng đổi hai lần trong một phút chỉ thấy lần cuối, còn `DELETE` thì không thấy gì. Trigger trong database làm transaction nào cũng dài ra. Còn app ghi cả hai nơi thì một nơi có thể hỏng.

**Ý tưởng: đọc nhật ký của chính database.** Postgres ghi mọi thay đổi vào một cuốn log, gọi là **WAL**. Nó cần log này để hồi phục sau khi sập, và để nuôi replica. Debezium đọc đúng cuốn log đó, như một replica. Nó thấy mọi lần thêm, sửa, xoá, đúng thứ tự. Code nghiệp vụ không phải sửa. (Bản ngắn: **15.7**.)

**Bạn được gì.**

- Mọi thay đổi trong các bảng bạn chọn đều thành sự kiện trên Kafka, kể cả xoá.
- Connector dừng rồi chạy lại thì đi tiếp từ chỗ cũ (nó nhớ một vị trí, gọi là LSN).
- Search, audit và kho dữ liệu cùng đọc một dòng sự kiện. Booking không phải gọi từng nơi.

Đây không phải cùng một transaction: Elasticsearch trễ vài trăm ms tới vài giây. Chuyện đó bình thường. Nhưng connector ngừng lâu thì Postgres không xoá được log cũ.

**Cách hoạt động.**

Có hai cách chép một database Postgres. **Vật lý (physical)**: gửi các trang đĩa. **Logic (logical)**: gửi những câu như "dòng A1, remaining từ 1 xuống 0". Debezium cần cách logic, nên phải đặt `wal_level=logical` và khởi động lại Postgres.

| Thành phần | Vai trò |
| --- | --- |
| Publication | Danh sách bảng Debezium được thấy. Bảng khác không tạo sự kiện |
| Replication slot | Dấu trang: connector đã đọc tới đâu? Postgres **giữ lại** mọi log từ đó trở đi |
| Kafka Connect | Chạy connector. Nó cũng có dấu trang riêng, trong topic `connect-offsets` |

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

Trước hết Debezium đặt dấu trang (slot). Rồi nó đọc mọi dòng đã có sẵn (**snapshot**, chế độ `initial`) và gửi từng dòng với `op = "r"`. Sau đó nó đi theo log. Nhờ vậy không sót gì ở giữa. Nhưng lúc chuyển từ bước này sang bước kia, một dòng có thể tới hai lần. Vì vậy hãy ghi bằng **upsert** (theo khoá chính), đừng insert thẳng.

🧪 **Một cái ghế thay đổi:**

```json
{
  "op": "u",
  "before": {"id": "A1", "remaining": 1, "holder": null},
  "after":  {"id": "A1", "remaining": 0, "holder": "saga-An"},
  "source": {"db": "booking", "schema": "public", "table": "seat", "lsn": 24781920}
}
```

Muốn thấy cả giá trị cũ (`before`)? Bảng cần `REPLICA IDENTITY FULL`, như ví dụ này. Với cài đặt thường (`DEFAULT`), `before` là **null** khi update (`u`), trừ khi khoá chính đổi. Còn delete (`d`) chỉ mang khoá chính. Với `NOTHING` và không có khoá thì còn không biết là dòng nào.

| `op` | Khi nào |
| --- | --- |
| `c` | insert |
| `u` | update |
| `d` | delete. `after` là null. Sau đó thường có thêm một message chỉ có key và null (**tombstone**), để log compaction quên key đó |
| `r` | dòng đọc lúc snapshot |

Topic có tên `{topic.prefix}.{schema}.{table}`. Log thì đúng thứ tự. Nhưng Kafka chỉ giữ thứ tự trong một partition. Vì vậy key của message phải là key của dòng (`A1`).

⚠️ **Đĩa có thể đầy.** Postgres giữ toàn bộ log tới khi Debezium nói "tôi đọc rồi". Log này **mọi bảng dùng chung**. Giả sử Debezium chỉ theo dõi bảng `outbox`, và ở đó không có gì xảy ra. Nhưng bảng `seat` thì thay đổi liên tục. Debezium không nhận sự kiện nào, dấu trang đứng yên, và log cứ phình ra. **Cách tránh:** `heartbeat.interval.ms` giúp dấu trang nhích lên cả khi không có gì. Bảng bận rộn nằm ở **database khác** trên cùng server? Khi đó cần thêm `heartbeat.action.query`, để tạo một thay đổi nhỏ có thật. Chốt chặn cuối là `max_slot_wal_keep_size`: thà mất slot còn hơn đầy đĩa. Không dùng connector nữa thì xoá slot của nó. Và đừng bao giờ cho hai connector dùng chung một slot.

⚠️ **Bảng lớn.** Với `initial`, Debezium đọc cả bảng trước. Mất vài giờ thì Postgres phải giữ log của vài giờ. Với outbox thì không cần dòng cũ. Dùng `snapshot.mode=no_data` (tên cũ: `schema_only`), nó sẽ bắt đầu từ bây giờ.

**Nên học tiếp.**

- WAL và LSN: cuốn log và vị trí trong log. Replica và Debezium đều dùng.
- Replication logic và vật lý, và `wal_level` thay đổi điều gì.
- Kafka Connect: source connector, converter, SMT (sửa nhỏ trên từng message), và ba topic riêng của nó.
- `REPLICA IDENTITY`: quyết định bạn thấy gì trong `before`.
- Theo dõi `pg_replication_slots`: slot đang chậm bao xa, và bao nhiêu log đang bị giữ?

🎤 **Hỏi: Sao dùng Debezium mà không dùng job quét `updated_at`?** "Job chỉ thấy tình trạng lúc nó chạy. Nó sót thay đổi ở giữa, và không bao giờ thấy lệnh xoá thật. Debezium đọc mọi thay đổi từ log của database, và nhớ mình đọc tới đâu. Nhưng tôi phải theo dõi slot, không thì đầy đĩa."

### 15.22 Outbox chi tiết

**Vấn đề.** Transaction của Postgres không gộp được Kafka. Nên cả hai cách đơn giản đều hỏng:

```
 A. COMMIT ghế xong mới kafka.send     → chết giữa hai bước: ghế đã giữ, Payment không bao giờ biết
 B. kafka.send xong mới COMMIT          → send xong rồi rollback ghế: Payment trừ tiền một ghế không tồn tại
```

2PC (XA) có thể commit cả hai cùng lúc. Nhưng nó giữ khoá ở cả hai hệ thống, khó vận hành, và khi người điều phối chết thì không ai biết đâu là đúng. Saga không cần tới mức đó. Nó chỉ cần **một sự kiện chắc chắn sẽ tới** sau khi ghế được lưu. Hình ngắn: **15.12**.

**Ý tưởng: ghi sự kiện vào một cái bảng.** Dòng trong `outbox` và dòng của ghế được lưu trong **một** transaction. Cả hai cùng có, hoặc không có gì. Rồi một trợ lý (**relay**) đọc bảng và gửi sự kiện lên Kafka. Nó có thể gửi trùng. Không sao, vì inbox của consumer sẽ bỏ qua. Không sự kiện nào bị mất, và không có sự kiện cho việc đã bị rollback.

**Bạn được gì.**

- Ghế và lời nhắn "báo cho Payment" được lưu cùng nhau, hoặc không có gì cả.
- Relay chết thì sự kiện vẫn còn đó. Chạy lại là nó làm tiếp.
- `SELECT` trên outbox cho thấy sự kiện nào còn chờ. Tốt để đặt cảnh báo.

Bạn không có: khách không biết ngay thanh toán có được không. Sự kiện vẫn có thể tới hai lần, việc đó do **inbox** lo (**13.23**). Còn hai người cùng muốn một ghế là chuyện khác (**15.4c**).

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

Câu `UPDATE` đổi 0 dòng? Rollback. Outbox vẫn trống, và Payment không bao giờ nghe về cái ghế không ai lấy được.

Có hai kiểu relay. Chúng nhớ chỗ đang làm theo cách khác nhau.

**Polling:** một job cứ nhìn vào bảng liên tục. Nó đánh dấu từng dòng bằng `published`.

```sql
SELECT id, aggregatetype, aggregateid, type, payload
FROM outbox
WHERE published = false
ORDER BY seq          -- cột BIGINT GENERATED ALWAYS AS IDENTITY, KHÔNG phải id kiểu UUID
FOR UPDATE SKIP LOCKED
LIMIT 100;
```

`SKIP LOCKED`: hai instance không bao giờ lấy cùng một dòng. Chỉ đặt `published = true` sau khi Kafka đã báo "OK".

```
 T1  đọc dòng, gửi Kafka, broker đã ghi
 T2  process chết trước UPDATE published=true
 T3  process mới đọc lại dòng, gửi lần hai
```

Consumer cần inbox. Và cẩn thận khi có nhiều worker: sự kiện mới của ghế A1 có thể vượt lên trước sự kiện cũ. Muốn giữ thứ tự cho từng ghế, dùng một thread cho mỗi aggregate, hoặc đừng dùng polling.

**Debezium Outbox Event Router:** nó đọc log, nên không cần cột `published`. **Đừng bao giờ sửa dòng trong outbox.** Sửa chỉ tạo thêm một sự kiện thừa. Debezium chỉ theo dõi bảng `outbox`. Một plug-in nhỏ (`io.debezium.transforms.outbox.EventRouter`) bỏ phần kỹ thuật (`before/after/op`) và chỉ gửi sự kiện của bạn.

| Cột | Trên Kafka |
| --- | --- |
| `aggregatetype` | Topic. Bình thường là `outbox.event.seat`. Cấu hình bên dưới đổi thành `seat` |
| `aggregateid` | Key. Mọi sự kiện của ghế A1 vào một partition |
| `payload` | Value |
| `type` | Một header, `eventType=SeatReserved`. Nhờ vậy consumer biết đó là gì trước khi đọc nội dung. (Phải khai báo trong `additional.placement`) |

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

Dùng `no_data`, không thì lúc bật lên Debezium gửi lại hết dòng cũ. Xoá dòng cũ để bảng không phình, và đặt `tombstones.on.delete=false`: lệnh xoá này chỉ là dọn dẹp. Router bỏ qua lệnh xoá. Nên app chỉ **insert** vào outbox. Có update ở đó là bug.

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

🧪 **Vì sao key là `A1`, không phải id của dòng outbox?** `SeatReserved` phải tới trước `SeatReleased`. Lấy id ngẫu nhiên làm key thì chúng vào hai partition khác nhau, và `Released` có thể tới trước. Với `aggregateid=A1`, cả hai ở một partition, đúng thứ tự.

| Relay | Chọn khi | Trả giá |
| --- | --- | --- |
| Polling | Chưa có Kafka Connect, chỉ vài chục sự kiện mỗi giây, một service | Tự viết retry. Dễ sai thứ tự. Có lúc đã gửi mà chưa kịp đánh dấu |
| Debezium router | Đã chạy Connect, có nhiều loại sự kiện, cần đúng thứ tự | Phải trông slot, WAL và heartbeat (**15.21**) |

**Nên học tiếp.**

- "Transactional outbox" của Chris Richardson (microservices.io): bài viết gốc về pattern này.
- Inbox với unique key. Outbox luôn cần nó: **13.23**.
- `FOR UPDATE SKIP LOCKED`: lấy dòng chưa ai khoá, và không chờ các dòng khác. Cũng hợp với bảng chứa việc cần làm.
- Partition key cho từng aggregate. Xem quy tắc về thứ tự ở **13.1**.
- Dọn bảng outbox. Không dọn thì bảng lớn mãi, và một lần snapshot nhầm là gửi lại tất cả.
- Choreography (**15.10**). Không có outbox, mất một sự kiện là cả Saga dừng, và không ai chạy bước hoàn tác.

🎤 **Hỏi: Có outbox rồi, sự kiện còn mất được không?** "Không mất giữa database và Kafka: sự kiện đã nằm trong bảng. Nó chỉ mất khi không ai chạy relay, hoặc có người xoá slot. Nhưng nó có thể tới hai lần. Việc đó do inbox lo."

Nguồn cho 13.20–13.24 và 15.21–15.22: [Kafka design](https://kafka.apache.org/38/design/design/) (page cache, `sendfile`, idempotent producer), [KIP-98](https://cwiki.apache.org/confluence/display/KAFKA/KIP-98+-+Exactly+Once+Delivery+and+Transactional+Messaging), [Avro specification, Schema Resolution](https://avro.apache.org/docs/1.12.0/specification/), [Confluent Avro serializer](https://docs.confluent.io/platform/current/schema-registry/fundamentals/serdes-develop/serdes-avro.html) (magic byte + schema id), [Debezium PostgreSQL](https://debezium.io/documentation/reference/stable/connectors/postgresql.html), [Debezium Outbox Event Router](https://debezium.io/documentation/reference/stable/transformations/outbox-event-router.html).

### 15.23 Cập nhật và mở rộng

**OpenTelemetry giờ là ngôn ngữ chung** cho traces, metrics và logs. App gửi theo một định dạng (OTLP). Bạn đổi công cụ phía sau (Jaeger, Tempo, Prometheus, Datadog…) mà không phải sửa code. Header `traceparent` (W3C) nối các service lại.

**Retry có sẵn trong Spring Framework 7** (Spring Boot 4):

```java
@Retryable(includes = TransientDataAccessException.class,
           maxRetries = 3, delay = 200, multiplier = 2, jitter = 50)
public Seat reserve(long seatId) { … }      // tối đa 4 lần gọi: 1 lần đầu + 3 lần thử lại
```

Bật bằng `@EnableResilientMethods`. Cẩn thận con số: `maxRetries` chỉ đếm **lần thử thêm**. Còn `maxAttempts` cũ của Spring Retry đếm **mọi lần gọi**, kể cả lần đầu.

**`Idempotency-Key` vẫn chỉ là bản nháp** của IETF, chưa phải RFC chính thức. Bản nháp nói: thiếu key thì trả `400`. Cùng key mà khác nội dung: `422`. Request đầu còn đang chạy: `409`.
