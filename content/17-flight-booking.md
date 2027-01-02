---
number: 17
title: Flight Booking
core: Bài toán không nằm ở tìm chuyến bay mà ở chỗ hai người không được mua cùng một ghế, kể cả khi thanh toán tới trễ hoặc tới hai lần.
ideas:
- '**Đọc** nhiều nên phục vụ từ cache/Elasticsearch và chấp nhận hơi cũ; **đặt** thì DB là nguồn sự thật.'
- '**Giữ chỗ tạm có hạn** tách việc chọn ghế khỏi việc trả tiền.'
- Chốt cuối chống oversell là **một câu `UPDATE … WHERE available >= n`** trong DB, Redis chỉ là lớp chắn tải.
- Callback thanh toán có thể trùng, trễ hoặc sai thứ tự. Mọi bước phải **idempotent** và có **đối soát**.
quiz:
- q: Redis đã trừ chỗ rồi, sao DB còn phải kiểm tra lại?
  a: Redis có thể mất dữ liệu khi failover hoặc lệch với DB. DB là chốt cuối bảo đảm không oversell.
- q: Webhook thanh toán tới hai lần thì sao?
  a: Lần hai cập nhật 0 row vì trạng thái đã đổi, hoặc trùng khoá payment_id + status. Trả 200 và không làm gì.
- q: Gateway timeout, không biết đã trừ tiền chưa?
  a: Giữ trạng thái PENDING, không báo thất bại. Hỏi lại gateway bằng cùng idempotency key, và để job đối soát chốt.
- q: Vì sao cần TTL cho chỗ đang giữ?
  a: Khách bỏ ngang thì chỗ phải tự quay lại kho. Không có TTL thì hết chỗ ảo.
sources:
- title: 'PostgreSQL: Explicit Locking'
  url: https://www.postgresql.org/docs/current/explicit-locking.html
- title: 'Stripe: Webhooks'
  url: https://docs.stripe.com/webhooks
- title: 'Redis: Scripting with Lua'
  url: https://redis.io/docs/latest/develop/programmability/eval-intro/
---

### 17.1 Clarify & Estimate

- **Chức năng:** search (có **transit**), đặt nhiều hành khách, chọn hạng ghế, thanh toán qua gateway, huỷ vé.
- **Phi chức năng:** **strong consistency** khi giữ ghế (không bán trùng); search **< 200ms**.
- **Estimate:** 10M search/ngày, convert 1% → **100k booking/ngày** ≈ **1–2 QPS ghi** vs **~115 QPS đọc trung bình, peak ×10 ≈ 1.200 QPS**.
  - **Kết luận:** **tách Search path khỏi Booking path** (đọc rất nhiều không được làm chậm ghi quan trọng).

### 17.2 Domain model (sửa thuật ngữ)

| Khái niệm | Định nghĩa | Ví dụ |
| --- | --- | --- |
| **Flight** | 1 **leg**: 1 máy bay, 1 flight number, A→B | `VN123: HAN→SIN` |
| **Itinerary** | **Chuỗi flight** | `HAN→SIN→LON` (2 flight) |
| **Booking** | Giao dịch của khách, tham chiếu **1 itinerary** | Khách An đặt itinerary trên |

### 17.3 API

```
GET    /flights?origin=&destination=&date=&passengers=&limit=&cursor=
POST   /bookings {itineraryId, passengers}        (Idempotency-Key)
POST   /bookings/{id}/initiate-payment
GET    /bookings/{id}
DELETE /bookings/{id}
```

**Vì sao `initiate-payment` tách khỏi tạo booking** (không trả redirect URL ở `POST /bookings`)?

1. **SRP:** mỗi API 1 việc.
2. **Lỗi gateway không làm fail việc giữ ghế** (ghế vẫn giữ, user thử thanh toán lại).
3. **FE linh hoạt:** chọn phương thức thanh toán sau.
4. **URL không hết hạn** khi user chần chừ (tạo URL lúc cần).

- Payment thật là **async + webhook**.

### 17.4 DB (model theo tier → model ghế cụ thể)

```
flights(flight_id, flight_number, aircraft_id, origin, destination, depart_time, arrive_time)
itineraries(itinerary_id, leg_order, flight_id)
bookings(booking_id, itinerary_id, user_id, status, price_locked, expires_at, idempotency_key UNIQUE)
processed_events(kafka_message_id PK, processed_at)        -- Booking service

-- Model tier (theo hạng vé):
seat_inventory(flight_id, seat_class, total_seats, available_seats, version)

-- Model ghế cụ thể:
seats(flight_id, seat_code, seat_class, status, version, PK(flight_id,seat_code))  -- AVAILABLE/RESERVED/BOOKED
booking_seats(booking_id, flight_id, seat_code, passenger_name)

-- Payment service (DB riêng):
payments(payment_id, booking_id, amount, status, created_at)
processed_webhooks(webhook_event_id PK, processed_at)
```

- **`price_locked`:** giá lúc user **bắt đầu đặt**, **lưu DB** (bằng chứng hoá đơn / khiếu nại); Redis chỉ giữ tạm trước khi confirm.
- **`booking.expires_at`** lưu DB (không phải TTL kiểu Redis) để **job dọn dẹp** dùng.
- **Hai model:** **tier** (đếm số ghế còn theo hạng — đơn giản, hợp khi chưa cho chọn ghế) và **ghế cụ thể** (12A, 12B… — khi cho chọn ghế).

### 17.5 Kiến trúc

```
Client → API Gateway → LB riêng của từng service → service
```

- **API Gateway:** route `/bookings`, `/search`; **không route Payment ra ngoài**.
- **Booking:** Redis + Aurora (Writer/Reader). **Payment:** Redis (pending) + Payment DB. **Search:** Elasticsearch.
- Tất cả nằm trong **Backend boundary** (kể cả Consumer/Indexer service). **Debezium + Kafka** là hạ tầng dùng chung. **Payment Gateway** (bên thứ 3) **nằm ngoài boundary**; webhook đi vào Payment Service.
- **Booking gọi Payment qua LB nội bộ** (`payment-service.internal`): Payment là **internal service** → **giảm bề mặt tấn công**; mọi request đi qua Booking đã được **xác thực/kiểm quyền**.
  - **Ngoại lệ — webhook phải public:** dùng **domain/path riêng** (`webhooks.domain.com`), **WAF / IP whitelist**, rate limit riêng, bảo vệ bằng **HMAC**.
- **Vì sao tách Search:** *noisy neighbor* (CPU, connection pool, lock contention); **scale độc lập**; chấp nhận **eventual consistency** (số ghế thật luôn **verify lại lúc đặt**).
- 💡 Nên vẽ **2 sơ đồ riêng**: **structure** (ai sở hữu gì) và **flow** (ai gọi ai).

### 17.6 Redis cho model tier

| Key | Mục đích | TTL |
| --- | --- | --- |
| `seat_lock:{flightId}:{seatClass}` | **Counter atomic** `DECR/INCR` | Không TTL ngắn (suốt vòng đời bán) |
| `booking:pending:{bookingId}` | Giữ chỗ chờ thanh toán | 5' |
| `payment:pending:{paymentId}` | Chờ webhook | 15' |

**Lua multi-key all-or-nothing** (đặt vé nhiều chặng: hoặc trừ đủ mọi chặng, hoặc không trừ gì):

```lua
local n = tonumber(ARGV[1])                            -- số hành khách
for i,key in ipairs(KEYS) do
  local v = redis.call('GET', key)
  if not v then return -1 end                          -- cache miss, KHÔNG coi là còn chỗ
  if tonumber(v) < n then return 0 end                 -- không đủ chỗ cho cả nhóm
end
for i,key in ipairs(KEYS) do redis.call('DECRBY', key, n) end
return 1
```

- Hoàn ghế cũng phải `INCRBY` đúng `n`. Với Redis Cluster, các key phải cùng hash slot (VD `seat_lock:{F1-F2-F3}:…` không khả thi cho mọi tổ hợp) → bài này giả định 1 primary + replica.
- Giá trị trả về: `1` = đã giữ thành công; `0` = hết chỗ; `-1` = cache thiếu (chưa biết) → fallback DB.
- ⚠️ **Bug đã sửa:** `GET ... or 0` coi **key thiếu** như "hết" hoặc "còn" nhầm. **Nguyên tắc: key thiếu ≠ "còn trống"** → trả `-1` và **fallback DB** (`SELECT FOR UPDATE`, rồi `SET` lại Redis).
- 🎤 Bất kỳ khi nào **cache là "nguồn quyết định"**, hãy hỏi: *"cache trống thì hệ thống hiểu sai theo hướng permissive hay strict?"* → luôn **fail về strict / fallback DB**.

**Seed (nạp dữ liệu ban đầu vào Redis):**

- Chủ động `SET` khi **tạo flight** (1 lệnh/seat class, không loop từng ghế).
- **Self-heal:** khi script trả `-1` → nạp lại từ DB.
- **Scheduler** định kỳ dùng `SET ... NX` (không ghi đè giá trị đang đúng — tránh race với `DECR`).

**Lock ngay lúc tạo booking** (không đợi payment): nếu đợi, **2 người cùng nhập xong thông tin rồi mới phát hiện hết ghế** → trải nghiệm tệ.

### 17.7 Model ghế cụ thể (12A…)

| Key | Ý nghĩa |
| --- | --- |
| `seat_cache_ready:{flightId}` | Cờ "cache đã init". Phân biệt **"chưa ai đặt"** với **"Redis mất data"** (vì Set rỗng và key không tồn tại đều trả `EXISTS=0`) |
| `unavailable_seats:{flightId}` | **Set** ghế đã giữ/đã bán; seed rỗng, **lớn dần**. Cache **unavailable** thay vì available để khỏi seed N ghế cho mỗi chuyến |

- Sơ đồ ghế là **template tĩnh** theo `aircraft_type` (tính bằng hàm, không lưu động).
- **Lua:** check `seat_cache_ready` → `SISMEMBER` từng ghế → **nếu tất cả free thì `SADD`** (atomic).
  - Nếu `-1` / connection fail → DB: `SELECT ... status='AVAILABLE' FOR UPDATE` từng ghế → `UPDATE status='RESERVED', version+1`.
- **Hoàn ghế:** `SREM`. (Quên `SREM` chỉ sai **1 ghế** và job reconcile tự sửa — **nhẹ hơn** counter quên `INCR` làm lệch **cả tổng**.)
- **Optimistic lock theo từng ghế** (conflict chỉ xảy ra khi 2 người chọn **đúng 1 ghế**); counter tier có thể giữ để hiển thị nhanh "còn chỗ ở tier này".
- **Seat map** xem ở Booking Service (không đi qua ES); Search chỉ cần biết "còn/hết ở mức tier".
- Seed ghế cụ thể: **1 lệnh `SADD` nhiều member** (không 1 round-trip/ghế).

### 17.8 Các flow

**F1 – Create Booking**

1. Check `idempotency_key` (đã có thì trả kết quả cũ).
2. Lua Redis (multi-leg).
3. Nếu `-1`/Redis lỗi → **DB fallback** `FOR UPDATE`.
4. `SET booking:pending` TTL 5'.
5. Trong **một transaction ngắn, đóng ngay**: `UPDATE seat_inventory … WHERE available_seats >= n` cho từng chặng + `INSERT bookings PENDING_PAYMENT`. Có chặng nào ra 0 row → rollback, trả ghế lại Redis, báo hết ghế. **Đây mới là lớp chặn bán trùng**; Redis chỉ che tải.
6. Trả `{bookingId, expiresAt}`.

**F2 – Initiate Payment** — Booking **đọc thẳng DB** (không qua cache: quan trọng cần đúng, tần suất thấp):

- `user_id` khớp JWT (nếu không → **403**);
- `status = PENDING_PAYMENT` (nếu không → **409**);
- `expires_at` còn hạn (nếu hết → **410**);
  → gọi Payment API → Payment `INSERT payment PENDING` + `SET payment:pending` 15' → gọi Gateway lấy `redirectUrl` → FE redirect.

**F3 – Payment OK (Choreography)**

1. Gateway → **webhook** vào Payment API.
2. Verify **HMAC + timestamp + `processed_webhooks`**.
3. `GET payment:pending` lấy `bookingId`; `UPDATE SUCCEEDED`; `DEL` cache.
4. Ghi event vào **outbox cùng transaction** với `UPDATE SUCCEEDED`, rồi mới phát lên `payment-events` (tránh dual write, xem 15.4c Case 4).

   ⚠️ `booking:pending` sống 5' còn `payment:pending` sống 15', nên khách có thể trả tiền **sau khi** booking đã `EXPIRED`. Khi đó `UPDATE … WHERE status='PENDING_PAYMENT'` ra 0 row → **hoàn tiền tự động**, không hồi sinh booking. Cách gọn hơn: đặt hạn phiên thanh toán ở gateway ≤ `expires_at` của booking.
5. Booking consumer (check `processed_events`) → `UPDATE CONFIRMED` (+ seats → `BOOKED`), `DEL booking:pending` (**seat lock giữ nguyên**).
6. **WebSocket** báo FE.

**F4 – Payment fail (compensation):** Booking `UPDATE CANCELLED`, **trả ghế** (`INCR`/`SREM`; Redis lỗi → fallback DB), `DEL` pending, WebSocket báo lỗi.

**F5 – Expiry cleanup** (`@Scheduled` mỗi phút): quét DB `PENDING_PAYMENT AND expires_at < now()` → `EXPIRED`, hoàn ghế, `DEL` cache. Đây là **lớp bảo vệ độc lập** khỏi Kafka/Redis.

**F6 – CDC:** mọi thay đổi Aurora → Debezium (WAL) → **topic CDC** (khác `payment-events`) → Indexer → ES.

**Các điểm cần nhớ thêm:**

- **Scheduler reconcile** (mô hình ghế cụ thể): `SREM` các ghế mà DB đã `AVAILABLE` nhưng còn nằm trong `unavailable_seats` (**idempotent**).
- **UI sau thanh toán:** gateway **redirect browser** về `redirect_uri` (chỉ là **tín hiệu UX**, có thể bị tắt tab/giả mạo) **và** gateway gọi **webhook server-to-server** (**nguồn sự thật**). FE **poll/WebSocket** để lấy trạng thái thật.
- **Payment hết TTL/Redis:** TTL **không tự "release room/seat"** — chỉ xoá chính key. Phải có:
  - **Keyspace Notification** (có thể **miss** khi Redis restart hoặc subscriber down; Pub/Sub không lưu lịch sử), hoặc
  - ✅ đáng tin hơn: **scheduler đọc DB**.
  - Scheduler luôn **một chiều DB → Redis**; **DB là nguồn sự thật**.

### 17.9 Redis và DB lệch nhau khi nào

- Redis **restart mất key** (AOF `everysec` mất ≤ 1s) trước khi hết hạn.
- **Keyspace Notification bị miss.**
- Ghi Redis **thành công** nhưng `INSERT` DB **thất bại** (hoặc ngược lại).

**Cách xử lý:** scheduler đọc DB, **luôn có fallback DB**, thao tác **idempotent** (chạy lại nhiều lần không sao).

### 17.10 Idempotency (3 chỗ)

| Chỗ | Cách làm |
| --- | --- |
| **1. Client** | `Idempotency-Key` khi `POST /bookings` (chống double-submit/retry) → lưu key vào `bookings` (UNIQUE), trả kết quả cũ |
| **2. Webhook** | Dùng `event_id` của gateway làm khoá, bảng `processed_webhooks`. Gateway retry tối đa ~3 ngày → **giữ 7 ngày** rồi cleanup bằng scheduler; bảng lớn → **partition theo ngày + `DROP PARTITION`** |
| **3. Kafka consumer** | `processed_events` (key `paymentId-status`; giữ **lâu hơn retention của topic**, mặc định 7 ngày) |

- ✅ Đặt idempotency ở **mọi điểm nhận request có thể bị gọi lại**; khi **tự gọi ra ngoài có retry** thì gửi kèm key.
- Gateway có idempotency key riêng nhưng chỉ bảo vệ chiều **bạn → gateway**.

🧪 **Ví dụ webhook trùng:** Gateway gửi webhook "payment OK" 2 lần (do retry). Lần 1 → insert `processed_webhooks(event_id=E1)` thành công, xử lý. Lần 2 → insert vào `E1` vi phạm PK → bỏ qua. Booking chỉ được xác nhận 1 lần.

### 17.11 Webhook security

1. **Domain riêng**, WAF / IP whitelist.
2. **HMAC-SHA256**(secret, `timestamp + "." + rawBody`) — gateway ký, bạn tính lại và so khớp.
3. Đọc **raw body** (không để Jackson parse trước — signature tính trên **byte nguyên văn**).
4. So sánh **constant-time** (`MessageDigest.isEqual`) chống **timing attack**.
5. Check **timestamp** (≈ ±5') chống **replay** (kẻ xấu gửi lại webhook cũ).

### 17.12 Multi-leg bằng SQL (câu hỏi phỏng vấn thật)

**Bài toán:** đặt vé 3 chặng, mỗi chặng cần trừ 2 ghế; hoặc trừ đủ cả 3 chặng, hoặc không trừ gì.

**Cách 1 — 2 bước trong `@Transactional`:**

```sql
-- Bước 1: lock mọi chặng bằng 1 câu (thứ tự nhất quán → giảm deadlock)
SELECT * FROM seat_inventory WHERE flight_id IN (1,2,3) AND seat_class=? ORDER BY flight_id FOR UPDATE;
-- Bước 2 (ở app): check TẤT CẢ đủ chỗ; thiếu → throw (rollback, chưa có UPDATE nào)
UPDATE seat_inventory SET available_seats = available_seats - 2 WHERE flight_id=? AND seat_class=?;  -- lần lượt từng chặng
```

- Chọn **Pessimistic** vì Optimistic khi 1 chặng conflict phải **retry cả giao dịch**.

**Cách 2 — 1 câu:**

```sql
UPDATE seat_inventory SET available_seats = available_seats - :n
WHERE flight_id IN (...) AND seat_class=? AND available_seats >= :n;
```

- Check + ghi **atomic** trong 1 statement, **nhưng** UPDATE xử lý **độc lập từng row** → phải check **`rowsAffected == số chặng`**; nếu thiếu thì `throw` để `@Transactional` **rollback các chặng đã lỡ trừ**.
- **Nhanh hơn** (1 round-trip); Cách 1 biết **chặng nào thiếu trước khi ghi**, dễ log.
- ⚠️ `UPDATE … IN (...)` **không đảm bảo thứ tự khoá row**, nên hai giao dịch nhiều chặng chồng nhau vẫn có thể deadlock. DB sẽ huỷ một bên (`40P01` ở PostgreSQL) → cần retry. Cách 1 có `ORDER BY … FOR UPDATE` nên tránh được.

**Nhận định chung:**

- Cả hai an toàn **nếu nằm trong 1 transaction**; khác biệt chủ yếu là hiệu năng.
- 🎤 Giải thích rõ: tách **check-then-act** là **TOCTOU** — 2 request cùng đọc "còn 5" rồi cùng ghi đè.
- Multi-leg trong **1 DB** dùng ACID bình thường; **Saga chỉ cần ở ranh giới sang Payment**.

### 17.13 So sánh các cách chống race

| Approach | Latency | Consistency | Độ phức tạp |
| --- | --- | --- | --- |
| **Pessimistic Lock trực tiếp** | Nhanh nếu ít contention | Rất cao | Thấp |
| **Redis gate + TTL** | Rất nhanh | Cao (nếu đồng bộ đúng) | Trung bình |
| **Outbox + Polling/CDC** | Chậm hơn | Rất cao (không mất request) | Cao |

- **Nhược của Redis gate:** thêm dependency (cần fallback), đồng bộ 2 nguồn dễ lệch, multi-key cần Lua/MULTI.
- **Pessimistic lock trong lúc đọc:** `SELECT` thường không bị chặn; ES giải quyết phần lớn read traffic nhưng bước **verify của chính Booking** vẫn đọc DB gốc.
- **Flash-sale:** Optimistic có thể gây **retry storm** → dùng Pessimistic / `SKIP LOCKED`.
- ❌ **Không bao giờ giữ DB transaction để chờ payment:** transaction chỉ **vài ms** ở bước tạo booking; chờ thanh toán là **async** qua TTL + webhook.

### 17.14 Trình bày tóm tắt (kịch bản 9 bước)

`1 Clarify → 2 Estimate → 3 API → 4 DB → 5 Kiến trúc 3 service → 6 Bad→Good (1 cluster → writer/reader → CDC+ES) → 7 Race condition (Redis+Lua+fallback+Optimistic) → 8 Idempotency & webhook → 9 Saga Choreography + scheduler dọn dẹp → Resilience`

### 17.15 📊 Sơ đồ kiến trúc tổng thể (structure — ai sở hữu gì)

```
                          ┌───────────────────────────── BACKEND BOUNDARY ──────────────────────────────┐
 Client ─▶ API Gateway ──▶│ LB ─▶ Booking Service ──▶ Redis (seat/booking pending)                       │
 (web/app)   (route:      │            │  └────────▶ Aurora (Writer ◀─ ghi | Reader ◀─ đọc)             │
             /bookings,   │            │ (LB nội bộ payment-service.internal)                            │
             /search)     │            ▼                                                                 │
                ┃         │       Payment Service ─▶ Redis (payment pending) + Payment DB (riêng)        │
                ┃         │            ▲   │ produce "payment-events"                                   │
                ┃         │   webhook  │   ▼                                                             │
                ┃         │  (domain   │  Kafka ──▶ Booking consumer ;  Kafka ◀─ Debezium ◀─ Aurora WAL  │
                ┃         │   riêng)   │              └─▶ Indexer ─▶ Elasticsearch ◀─ Search Service    │
                ┃         └────────────┼───────────────────────────────────────────────────────────────┘
                ┃                      │
                ┗━ /search ───────────▶ Search Service                  Payment Gateway (bên thứ 3, NGOÀI boundary)
                                                    ──redirect/webhook──▲
```

**Điểm nhấn khi nói:** Payment là *internal* (chỉ Booking gọi); webhook là **ngoại lệ public**; Search tách để không tranh tài nguyên với Booking.

### 17.16 📊 Sequence F1: Create Booking

```
 Client      Gateway     Booking              Redis                     Aurora
   │ POST /bookings (Idempotency-Key) │                                    │
   │────────▶│──────────▶│ check idempotency_key ─────────────────────────▶│ (đã có? trả kết quả cũ)
   │         │           │ Lua: giữ ghế tất cả chặng ▶│                    │
   │         │           │◀──── 1 (OK) / 0 (hết) / -1 (cache thiếu) ───────│
   │         │           │ [-1 hoặc Redis lỗi] ─▶ DB fallback: SELECT … FOR UPDATE ─▶│
   │         │           │ SET booking:pending TTL 5' ▶│                   │
   │         │           │ UPDATE ghế (available >= n) + INSERT bookings ─▶│ (1 transaction NGẮN; 0 row ⇒ rollback)
   │◀────────│◀──────────│ 201 {bookingId, expiresAt}                      │
 Hết ghế (0) ─▶ trả 409 Conflict ngay, không tạo booking.
```

### 17.17 📊 Sequence F2–F4: Thanh toán → webhook → xác nhận / compensation

```
 Client     Booking      Payment        Gateway        Kafka          Booking(consumer)
   │ POST /bookings/{id}/initiate-payment │              │                  │
   │───────▶│ đọc DB: đúng user? PENDING? chưa hết hạn?   │                  │
   │        │───────────▶│ INSERT payment PENDING; SET payment:pending 15'   │
   │        │            │──────────────▶│ tạo phiên thanh toán              │
   │◀── redirectUrl ─────│◀──────────────│                                  │
   │ (khách trả tiền ở trang Gateway)    │                                  │
   │                     │◀── WEBHOOK (HMAC) ──│  ← nguồn sự thật, server-to-server
   │                     │ verify HMAC+timestamp+processed_webhooks (idempotent)
   │                     │ UPDATE SUCCEEDED; DEL cache ──────────▶│ produce payment-events
   │                     │                                         │─────────▶│ check processed_events
   │                     │                                         │          │ UPDATE CONFIRMED; seats→BOOKED
   │◀──────────── WebSocket "CONFIRMED" ───────────────────────────────────────│
   Nhánh lỗi (PaymentFailed): Booking → CANCELLED, trả ghế (INCR/SREM, Redis lỗi → DB), DEL pending, báo lỗi qua WebSocket.
```

### 17.18 📊 Máy trạng thái của Booking

```
                    tạo booking
   (bắt đầu) ─────────────────────────▶ PENDING_PAYMENT
                                          │        │         │
                           webhook OK ────┘        │         └─── quá expires_at (scheduler mỗi phút)
                                 ▼                  │ webhook FAIL / user huỷ        ▼
                            CONFIRMED               ▼                              EXPIRED
                                 │               CANCELLED                    (đều hoàn ghế)
                                 │ user huỷ vé (có phí/hoàn tiền)
                                 ▼
                            CANCELLED / REFUNDED
 Nguyên tắc: chỉ cho các bước chuyển hợp lệ ở trên (kiểm tra trạng thái hiện tại trong UPDATE ... WHERE status = 'PENDING_PAYMENT').
```

### 17.19 📊 ER Diagram (quan hệ giữa các bảng)

```
 flights ─┐                         bookings ──┬──▶ booking_seats ──▶ seats (flight_id, seat_code)
 (flight_id) ◀─ itineraries ─▶ itinerary_id ◀─┘        (booking_id)         (status AVAILABLE/RESERVED/BOOKED)
        └────────────────▶ seat_inventory (flight_id, seat_class)   [model tier]

 ─────────── Ranh giới service ───────────
 Booking DB:  bookings, booking_seats, seats, seat_inventory, processed_events
 Payment DB:  payments(booking_id ← THAM CHIẾU LOGIC, không có FK xuyên DB), processed_webhooks
```

### 17.20 📊 Sơ đồ Lua multi-key (all-or-nothing)

```
 Đặt vé 3 chặng: KEYS = [seat_lock:F1:ECO, seat_lock:F2:ECO, seat_lock:F3:ECO]

 Bước A (kiểm tra TOÀN BỘ, chưa sửa gì):          Bước B (chỉ khi A đều qua):
  với từng key:                                     với từng key: DECRBY n
    key KHÔNG TỒN TẠI? ─▶ return -1 (fallback DB)    return 1 (thành công cả 3 chặng)
    giá trị < n?        ─▶ return 0  (không đủ chỗ)
 Lua chạy như MỘT lệnh atomic ⇒ không ai chen vào giữa A và B ⇒ không bao giờ "giữ 2/3 chặng".
```

### 17.21 📊 Sơ đồ ba tầng idempotency

```
 Client ──(Idempotency-Key=K1)──▶ Booking ──▶ bookings.idempotency_key UNIQUE   ① chống double-submit
                                                                                        │
 Gateway ──(webhook event_id=E1)──▶ Payment ──▶ processed_webhooks PK(E1)        ② chống webhook trùng
                                                                                        │
 Kafka ──(message payment-123-SUCCEEDED)──▶ Booking ──▶ processed_events PK(...)  ③ chống message trùng
 Mọi điểm "có thể bị gọi lại" đều cần: INSERT khoá duy nhất → thất bại (trùng) = bỏ qua / trả kết quả cũ.
```

### 17.22 📊 Sơ đồ xác minh webhook

```
 Gateway gửi:   POST /webhooks  Headers: X-Timestamp: T, X-Signature: S   Body: {...raw...}
                         │
                         ▼
   ① Đọc RAW BODY (chưa parse JSON)       ④ So khớp CONSTANT-TIME(S, expected)
   ② |now − T| ≤ 5 phút? (chống replay)   ⑤ INSERT processed_webhooks(event_id) (chống trùng)
   ③ expected = HMAC_SHA256(secret, T + "." + rawBody)       ⑥ Xử lý nghiệp vụ (CÙNG transaction với ⑤) → 200 OK
 Sai bất kỳ bước nào ① – ④ ─▶ 401, không xử lý.
```

### 17.23 📊 Sơ đồ các scheduler (lớp bảo vệ độc lập)

```
 Mỗi phút:  DB ─▶ tìm PENDING_PAYMENT quá hạn ─▶ EXPIRED + hoàn ghế + xoá cache pending
 Vài phút:  DB ─▶ ghế AVAILABLE mà Redis vẫn ghi "unavailable" ─▶ SREM (reconcile, idempotent)
 Định kỳ :  SET seat counters ... NX (seed thiếu, KHÔNG ghi đè giá trị đang đúng)
 Luôn một chiều DB ─▶ Redis (DB là nguồn sự thật). Hoạt động ngay cả khi Kafka/Redis từng trục trặc.
```

### 17.24 Bảng "cái gì sập thì sao?" (failure matrix)

| Thành phần sập | Triệu chứng | Cách hệ thống xử lý |
| --- | --- | --- |
| **Redis** | Lua/connection lỗi, hoặc `-1` | Fallback **DB `FOR UPDATE`**; chấp nhận chậm hơn; đường hoàn trả (`INCR/SREM`) cũng fallback |
| **Kafka** | Publish lỗi | Outbox/job quét lại; scheduler không phụ thuộc Kafka; consumer idempotent khi bật lại |
| **Payment Service** | Gọi timeout | Circuit Breaker + fallback "thử lại sau"; booking vẫn PENDING, hết hạn thì nhả ghế |
| **Elasticsearch** | Search lỗi | Fallback **Aurora Reader** (chấp nhận chậm/kém linh hoạt) |
| **Aurora Writer** | Mất khả năng ghi | Failover sang replica (thường dưới 60 giây); retry với idempotency |
| **Aurora Reader** | Đọc lỗi | LB chuyển sang Reader khác (cần ≥ 2) |
| **Gateway thanh toán** | Webhook trễ/mất | Webhook retry ~3 ngày; scheduler hết hạn; FE poll trạng thái; có thể chủ động hỏi trạng thái giao dịch |

### 17.25 📊 Sơ đồ tiến hoá kiến trúc (bad → good)

```
 V1: Client ─▶ App ─▶ [ 1 Postgres ]            đọc/ghi tranh nhau, peak nghẽn
        ▼
 V2: Client ─▶ App ─▶ Aurora Writer / Reader    đọc tách khỏi ghi; nhưng search phức tạp vẫn chậm
        ▼
 V3: + Debezium ─▶ Kafka ─▶ Indexer ─▶ ES       search nhanh/linh hoạt; thêm hệ thống + eventual
        ▼
 V4: + Redis atomic (Lua) phía trước DB         chịu tải ghi cao ở giờ cao điểm; DB lock vẫn là nguồn sự thật
        ▼
 V5: + Saga/Choreography + Scheduler + Resilience   chịu lỗi từng phần, tự dọn dẹp, tự hồi phục
```

### 17.26 Cập nhật và mở rộng

**Bảng kiểm khi trình bày bài này**

- Khách đặt **n người**: giữ và hoàn đúng `n`, không phải 1.
- Nhiều chặng: khoá theo `ORDER BY flight_id` để tránh deadlock.
- Khách trả tiền **sau khi** booking hết hạn: hoàn tiền, không hồi sinh booking.
- Redis mất dữ liệu: nạp lại từ DB, không coi "không có key" là "còn chỗ".
- Chốt booking và phát event trong cùng transaction nhờ outbox.
