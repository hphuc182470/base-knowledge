---
number: 17
title: Flight Booking
core: "Tìm chuyến bay thì dễ. Phần khó: hai người không bao giờ được mua cùng một ghế, kể cả khi tiền tới muộn hoặc tới hai lần."
ideas:
- "Rất nhiều người **tìm kiếm**, nên tìm kiếm đọc từ cache hoặc Elasticsearch, dữ liệu hơi cũ cũng được. Còn khi **đặt vé**, chỉ DB mới là sự thật."
- "**Giữ ghế** vài phút trước. Rồi khách mới trả tiền."
- "Một câu lệnh trong DB bảo đảm không ghế nào bán hai lần: **`UPDATE … WHERE available >= n`**. Redis chỉ chặn bớt đám đông trước DB."
- "Tin \"đã trả tiền\" có thể tới hai lần, tới muộn, hoặc sai thứ tự. Nên bước nào làm hai lần cũng phải an toàn (**idempotent**), và có job **đối chiếu lại** sau (reconciliation)."
quiz:
- q: Redis đã trừ chỗ rồi, sao DB còn phải kiểm tra lại?
  a: "Redis có thể mất dữ liệu, hoặc nói khác DB. DB có tiếng nói cuối cùng, nên không bán trùng."
- q: Webhook thanh toán tới hai lần thì sao?
  a: "Lần thứ hai không đổi được gì: trạng thái đã khác, hoặc unique key payment_id + status từ chối. Trả 200 và không làm gì thêm."
- q: Gateway timeout, không biết đã trừ tiền chưa?
  a: "Để nguyên PENDING. Đừng báo \"thất bại\". Hỏi lại cổng thanh toán với đúng idempotency key cũ, rồi để job đối soát quyết định."
- q: Vì sao cần TTL cho chỗ đang giữ?
  a: "Khách bỏ đi thì ghế phải tự được nhả. Không có TTL thì ghế bị giữ mà chẳng ai mua."
sources:
- title: 'PostgreSQL: Explicit Locking'
  url: https://www.postgresql.org/docs/current/explicit-locking.html
- title: 'Stripe: Webhooks'
  url: https://docs.stripe.com/webhooks
- title: 'Redis: Scripting with Lua'
  url: https://redis.io/docs/latest/develop/programmability/eval-intro/
---

### 17.1 Clarify & Estimate

- **Phải làm được gì:** tìm chuyến (kể cả **nối chuyến**), đặt cho nhiều người, chọn hạng ghế, thanh toán, huỷ vé.
- **Phải tốt tới đâu:** một ghế **không bao giờ bán hai lần**. Tìm kiếm mất **< 200ms**.
- **Bao nhiêu:** 10 triệu lượt tìm mỗi ngày. 1% trong đó đặt vé: **100 nghìn lượt đặt mỗi ngày**, chỉ **1–2 lần ghi mỗi giây**. Nhưng **~115 lượt đọc mỗi giây**, giờ cao điểm ×10 là khoảng **1.200**.
  - **Vậy:** **tách Search khỏi Booking**. Đọc nhiều không được làm chậm vài lần ghi quan trọng.

### 17.2 Các từ dùng trong bài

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

**Vì sao thanh toán có lời gọi riêng, `initiate-payment`?** Sao không trả luôn link thanh toán từ `POST /bookings`?

1. Mỗi API làm **một việc** (SRP).
2. **Cổng thanh toán sập thì ghế vẫn được giữ.** Người dùng thử trả tiền lại được.
3. Người dùng **chọn cách trả tiền** sau cũng được.
4. Link chỉ tạo khi cần, nên **không hết hạn** trong lúc người dùng còn suy nghĩ.

- Kết quả thanh toán tới **sau, qua webhook**.

### 17.4 Các bảng (đếm ghế theo hạng, hoặc từng ghế cụ thể)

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

- **`price_locked`:** giá lúc người dùng **bắt đầu đặt**. Nó nằm **trong DB**, vì cần cho hoá đơn và khi có khiếu nại. Redis chỉ giữ tạm.
- **`booking.expires_at`** cũng nằm trong DB, để **job dọn dẹp** dùng.
- **Hai mô hình.** **Theo hạng:** đếm còn bao nhiêu ghế. Đơn giản, khi khách không được chọn ghế. **Theo từng ghế:** 12A, 12B… khi khách chọn ghế.

### 17.5 Kiến trúc

```
Client → API Gateway → LB riêng của từng service → service
```

- **API Gateway:** đưa `/bookings` và `/search` tới đúng service. **Bên ngoài không gọi được Payment.**
- **Booking:** Redis + Aurora (Writer/Reader). **Payment:** Redis (pending) + Payment DB. **Search:** Elasticsearch.
- Mọi service của ta, kể cả service nạp Elasticsearch, nằm **bên trong mạng nội bộ**. **Debezium và Kafka** dùng chung. **Payment Gateway** là công ty khác, nên ở **bên ngoài**. Webhook của nó gọi vào Payment Service của ta.
- **Booking gọi Payment trong mạng nội bộ** (`payment-service.internal`). Nhờ vậy kẻ tấn công có **ít cửa hơn**, và request nào cũng đã được kiểm tra ở Booking.
  - **Chỉ webhook phải mở ra ngoài.** Cho nó **địa chỉ riêng** (`webhooks.domain.com`), chỉ cho **IP của cổng thanh toán** vào (WAF), đặt rate limit riêng, và kiểm tra chữ ký (**HMAC**).
- **Vì sao Search tách riêng?** Để nó không giành CPU và connection của Booking. Có thể thêm máy cho riêng nó. Và nó trễ một chút cũng được, vì số ghế thật sẽ **được kiểm tra lại khi đặt**.
- 💡 Vẽ **2 hình**: một hình cho thấy **ai giữ cái gì**, hình kia cho thấy **ai gọi ai**.

### 17.6 Redis khi đếm theo hạng

| Key | Mục đích | TTL |
| --- | --- | --- |
| `seat_lock:{flightId}:{seatClass}` | **Bộ đếm** ghế trống (`DECR/INCR`) | Không có TTL ngắn (sống tới khi chuyến bay hết bán) |
| `booking:pending:{bookingId}` | Giữ chỗ chờ thanh toán | 5' |
| `payment:pending:{paymentId}` | Chờ webhook | 15' |

**Nhiều chuyến bay trong một lần đặt: được hết hoặc không gì cả.** Một Lua script trừ ghế ở mọi chuyến, hoặc không trừ chuyến nào:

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

- Khi trả ghế, `INCRBY` đúng bằng `n`. Trong Redis Cluster, các key này phải nằm cùng một slot, mà không thể làm vậy cho mọi cách ghép chuyến (`seat_lock:{F1-F2-F3}:…`). Nên ta dùng 1 primary với replica.
- Script trả `1`: giữ được ghế. `0`: hết ghế. `-1`: Redis không biết, nên hỏi DB.
- ⚠️ **Một lỗi đã sửa:** `GET ... or 0` coi **key không có** như "0 ghế". **Nhưng "không biết" không phải là một con số.** Hãy trả `-1` và **hỏi DB** (`SELECT FOR UPDATE`, rồi `SET` lại key trong Redis).
- 🎤 Khi **cache được quyền quyết định**, luôn hỏi: *"Cache trống thì sao? Nó nói có, hay nói không?"* Hãy chọn **phía an toàn: hỏi DB**.

**Con số vào Redis bằng cách nào?**

- Khi **tạo chuyến bay**, `SET` luôn (mỗi hạng ghế 1 lệnh).
- Khi script trả `-1`, nạp lại từ DB (**tự lành**).
- Một **job** thỉnh thoảng kiểm tra, dùng `SET ... NX`. Lệnh này không bao giờ đè lên giá trị đang có.

**Giữ ghế ngay khi tạo booking**, đừng đợi tới lúc thanh toán. Không thì **2 người cùng điền hết thông tin, rồi một người mới biết: xin lỗi, hết ghế**.

### 17.7 Model ghế cụ thể (12A…)

| Key | Ý nghĩa |
| --- | --- |
| `seat_cache_ready:{flightId}` | Cờ: "cache này đã nạp". Không có nó thì không phân biệt được **"chưa ai đặt"** với **"Redis mất dữ liệu"**, vì cả hai đều trống (`EXISTS=0`) |
| `unavailable_seats:{flightId}` | **Set** các ghế đã có người. Lúc đầu trống rồi **lớn dần**. Nhờ vậy không phải nạp hết ghế trống từ đầu |

- Sơ đồ ghế **cố định theo loại máy bay** (`aircraft_type`). Không phải lưu lại cho từng chuyến.
- **Lua script:** có `seat_cache_ready` chưa? Có ghế nào đã bị lấy không (`SISMEMBER`)? **Trống hết thì lấy hết (`SADD`)**, trong một bước.
  - Nếu `-1` / connection fail → DB: `SELECT ... status='AVAILABLE' FOR UPDATE` từng ghế → `UPDATE status='RESERVED', version+1`.
- **Trả ghế:** `SREM`. Quên một lần thì chỉ sai **1 ghế**, và job sẽ sửa. Còn với bộ đếm, quên một lần `INCR` là **sai cả con số**.
- **Optimistic lock trên từng ghế:** hai người chỉ đụng nhau khi muốn **đúng cùng một ghế**. Vẫn có thể giữ bộ đếm, để hiện nhanh "hạng này còn ghế".
- **Sơ đồ ghế** lấy từ Booking Service, không phải từ Elasticsearch. Search chỉ cần biết "còn hay hết".
- Nạp nhiều ghế bằng **1 lệnh `SADD`**, đừng gọi mạng cho từng ghế.

### 17.8 Từng bước một

**F1 – Create Booking**

1. Check `idempotency_key` (đã có thì trả kết quả cũ).
2. Lua Redis (multi-leg).
3. Nếu `-1`/Redis lỗi → **DB fallback** `FOR UPDATE`.
4. `SET booking:pending` TTL 5'.
5. **Một transaction ngắn:** `UPDATE seat_inventory … WHERE available_seats >= n` cho từng chuyến, và `INSERT bookings PENDING_PAYMENT`. Có chuyến nào đổi 0 dòng? Rollback, trả ghế trong Redis, và báo "hết ghế". **Bước này mới thật sự bảo vệ bạn.** Redis chỉ chặn bớt đám đông.
6. Trả `{bookingId, expiresAt}`.

**F2 – Bắt đầu thanh toán.** Booking **đọc từ DB**, không đọc cache, vì phải đúng:

- Có phải booking của bạn không (`user_id` trong JWT)? Không: **403**.
- Còn là `PENDING_PAYMENT` không? Không: **409**.
- Còn hạn không (`expires_at`)? Hết: **410**.
  → Rồi Payment lưu `INSERT payment PENDING` và `SET payment:pending` trong 15', xin cổng thanh toán một `redirectUrl`, và trình duyệt chuyển tới đó.

**F3 – Đã trả tiền (Choreography)**

1. Cổng thanh toán gọi **webhook** của ta.
2. Ta kiểm tra chữ ký (**HMAC**), **thời gian**, và đã gặp nó chưa (`processed_webhooks`).
3. `GET payment:pending` lấy `bookingId`; `UPDATE SUCCEEDED`; `DEL` cache.
4. Ta ghi sự kiện vào **outbox, trong cùng transaction** với `UPDATE SUCCEEDED`. Sau đó nó mới lên `payment-events` (xem 15.4c Case 4).

   ⚠️ Booking được giữ 5', nhưng thanh toán có thể kéo 15'. Nên khách có thể trả tiền khi booking đã `EXPIRED`. Lúc đó `UPDATE … WHERE status='PENDING_PAYMENT'` đổi 0 dòng. **Tự động trả lại tiền.** Đừng làm booking sống lại. Tốt hơn nữa: trang thanh toán hết hạn không muộn hơn `expires_at`.
5. Booking đọc sự kiện (mới không? `processed_events`), đặt `CONFIRMED`, đánh dấu ghế `BOOKED`, và xoá `booking:pending`. **Ghế vẫn bị giữ.**
6. Trình duyệt nhận tin qua **WebSocket**.

**F4 – Thanh toán thất bại (hoàn tác):** Booking đặt `CANCELLED`, **trả ghế** (`INCR`/`SREM`, hoặc trong DB nếu Redis sập), và báo cho trình duyệt.

**F5 – Không ai trả tiền** (`@Scheduled`, mỗi phút): tìm `PENDING_PAYMENT AND expires_at < now()` trong DB, đặt `EXPIRED`, trả ghế. Việc này chạy được cả khi Kafka và Redis sập.

**F6 – Search luôn mới:** mọi thay đổi trong DB → Debezium → **topic CDC** (không phải `payment-events`) → Indexer → Elasticsearch.

**Nhớ thêm:**

- **Job sửa lỗi** (khi lưu từng ghế): DB nói `AVAILABLE` mà ghế vẫn nằm trong `unavailable_seats` thì bỏ ra bằng `SREM`. Làm hai lần cũng không sao.
- **Trả tiền xong, có hai việc xảy ra.** Trình duyệt quay lại trang của ta (`redirect_uri`). **Đừng tin nó**: người dùng có thể đóng tab, và ai cũng giả được. Và cổng thanh toán gọi **webhook** của ta, từ server tới server. **Đây mới là sự thật.** Sau đó trang web hỏi server trạng thái thật.
- **Key trong Redis hết hạn thì chỉ mất cái key. Ghế không tự được nhả.** Phải có ai đó làm:
  - **Keyspace Notifications** báo khi key hết hạn, nhưng có thể **bị lỡ** (Redis khởi động lại, hoặc không ai nghe), hoặc
  - ✅ tốt hơn: **job đọc DB**.
  - Job luôn chép **từ DB sang Redis**, không bao giờ ngược lại. **DB mới đúng.**

### 17.9 Khi nào Redis và DB nói khác nhau?

- Redis **khởi động lại và mất vài key** (với AOF `everysec`, nhiều nhất khoảng 1s).
- **Bạn lỡ một thông báo.**
- Redis đã đổi, nhưng `INSERT` vào DB **lỗi**, hoặc ngược lại.

**Cách xử lý:** job đối chiếu với DB, **luôn hỏi DB khi Redis không biết**, và chỉ dùng các bước **làm lại vẫn an toàn**.

### 17.10 Cùng một request tới hai lần (3 chỗ)

| Chỗ | Cách làm |
| --- | --- |
| **1. Khách hàng** | `Idempotency-Key` trên `POST /bookings` (bấm đúp, thử lại). Lưu vào `bookings` (UNIQUE) và trả lại câu trả lời cũ |
| **2. Webhook** | Lưu `event_id` của cổng thanh toán vào `processed_webhooks`. Họ gửi lại tới ~3 ngày, nên **giữ 7 ngày**. Bảng lớn? **Partition theo ngày rồi `DROP PARTITION`** |
| **3. Kafka consumer** | `processed_events` với key `paymentId-status`. Giữ **lâu hơn thời gian topic giữ message** (mặc định 7 ngày) |

- ✅ Bảo vệ **mọi cửa mà request có thể vào hai lần**. Và khi **bạn gọi người khác và có thể thử lại**, hãy gửi kèm một key.
- Cổng thanh toán có key riêng, nhưng nó chỉ bảo vệ chiều **từ bạn tới họ**.

🧪 **Webhook tới hai lần:** cổng thanh toán gửi "đã trả tiền" hai lần. Lần 1: lưu được `processed_webhooks(event_id=E1)`, và ta xử lý. Lần 2: `E1` đã có, nên bỏ qua. Booking chỉ được xác nhận một lần.

### 17.11 Webhook này có thật không?

1. **Địa chỉ riêng**, và chỉ cho IP đã biết đi vào (WAF).
2. **Chữ ký.** Cổng thanh toán tính **HMAC-SHA256**(secret, `timestamp + "." + rawBody`). Bạn cũng tính lại. Giống nhau? Vậy là thật.
3. Dùng **nguyên văn** nội dung request, trước khi Jackson đọc. Chữ ký tính trên **đúng từng byte đó**.
4. So sánh bằng `MessageDigest.isEqual`. Nó **luôn mất thời gian như nhau**, nên kẻ tấn công không đoán được gì từ tốc độ (**timing attack**).
5. **Thời gian** trong đó có gần lúc này không (±5')? Không thì có thể ai đó gửi lại webhook cũ (**replay**).

### 17.12 Multi-leg bằng SQL (câu hỏi phỏng vấn thật)

**Đề bài:** đặt 3 chuyến, mỗi chuyến 2 ghế. Hoặc cả 3 cùng được, hoặc không đổi gì.

**Cách 1 — 2 bước trong `@Transactional`:**

```sql
-- Bước 1: lock mọi chặng bằng 1 câu (thứ tự nhất quán → giảm deadlock)
SELECT * FROM seat_inventory WHERE flight_id IN (1,2,3) AND seat_class=? ORDER BY flight_id FOR UPDATE;
-- Bước 2 (ở app): check TẤT CẢ đủ chỗ; thiếu → throw (rollback, chưa có UPDATE nào)
UPDATE seat_inventory SET available_seats = available_seats - 2 WHERE flight_id=? AND seat_class=?;  -- lần lượt từng chặng
```

- Ở đây chọn **pessimistic**. Với optimistic, vướng 1 chuyến là **phải làm lại tất cả**.

**Cách 2 — 1 câu:**

```sql
UPDATE seat_inventory SET available_seats = available_seats - :n
WHERE flight_id IN (...) AND seat_class=? AND available_seats >= :n;
```

- Kiểm tra và ghi là **một bước**. **Nhưng** mỗi dòng được xử lý riêng: 2 chuyến được, chuyến thứ ba thì không. Nên phải kiểm tra **`rowsAffected == số chuyến`**. Ít hơn thì `throw`, và `@Transactional` **trả lại ghế đã trừ**.
- **Nhanh hơn** (1 lượt tới DB). Cách 1 thì biết **chuyến nào hết ghế trước khi ghi**, tiện để ghi log.
- ⚠️ `UPDATE … IN (...)` **khoá các dòng theo thứ tự bất kỳ**, nên hai lượt đặt có thể chặn nhau (deadlock). DB huỷ một cái (`40P01` ở PostgreSQL), và bạn thử lại. Cách 1 dùng `ORDER BY … FOR UPDATE` nên không bị.

**Tóm lại:**

- Cả hai cách đều an toàn **trong 1 transaction**. Khác nhau chủ yếu ở tốc độ.
- 🎤 "Nếu tôi xem trước rồi mới ghi, hai request có thể cùng đọc 'còn 5', rồi cái này đè cái kia. Đó gọi là **TOCTOU**."
- Nhiều chuyến trong **1 database** chỉ là transaction bình thường. **Chỉ giữa Booking và Payment mới cần Saga.**

### 17.13 Ba cách chặn race

| Approach | Latency | Consistency | Độ phức tạp |
| --- | --- | --- | --- |
| **Khoá trong DB** | Nhanh, nếu ít người tranh cùng dòng | Luôn đúng | Dễ |
| **Redis đứng trước + TTL** | Rất nhanh | Đúng, nếu Redis và DB khớp nhau | Vừa |
| **Outbox + polling hoặc CDC** | Chậm hơn | Luôn đúng, không mất request nào | Khó |

- **Redis đứng trước** là thêm một thứ có thể hỏng. Nó có thể nói khác DB. Và nhiều key thì phải dùng Lua.
- **Khoá không chặn đọc:** `SELECT` thường vẫn chạy. Elasticsearch gánh phần lớn lượt đọc, nhưng chính Booking luôn kiểm tra trong DB.
- **Flash sale:** dùng optimistic thì ai cũng lỗi rồi thử lại (**retry storm**). Hãy dùng pessimistic hoặc `SKIP LOCKED`.
- ❌ **Đừng bao giờ giữ transaction mở trong lúc khách trả tiền.** Transaction chỉ mất **vài ms**. Việc chờ đợi là của TTL và webhook.

### 17.14 Cả bài trình bày trong 9 bước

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

**Hãy nhấn mạnh:** Payment nằm *bên trong* mạng, chỉ Booking gọi nó. Webhook là **cửa mở duy nhất**. Search tách riêng, nên không làm chậm Booking.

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

### 17.24 X sập thì sao?

| Thành phần sập | Triệu chứng | Cách hệ thống xử lý |
| --- | --- | --- |
| **Redis** | Lỗi, hoặc `-1` | Dùng **DB với `FOR UPDATE`**. Chậm hơn, nhưng đúng. Trả ghế (`INCR/SREM`) cũng đi qua DB |
| **Kafka** | Không gửi được sự kiện | Chúng chờ trong outbox. Job dọn dẹp không cần Kafka. Khi Kafka chạy lại, consumer bỏ qua bản trùng |
| **Payment Service** | Gọi bị timeout | Circuit breaker mở: "vui lòng thử lại sau". Booking vẫn PENDING, rồi ghế được nhả |
| **Elasticsearch** | Lỗi tìm kiếm | Tìm trong **Aurora Reader**. Chậm hơn và đơn giản hơn |
| **Aurora Writer** | Không ghi được | Một replica lên làm writer (thường dưới 60 giây). Thử lại với đúng key cũ |
| **Aurora Reader** | Đọc lỗi | LB chuyển sang Reader khác (cần ≥ 2) |
| **Cổng thanh toán** | Webhook tới muộn hoặc mất | Họ gửi lại trong ~3 ngày. Job của ta kết thúc booking cũ, trang web hỏi trạng thái, và ta có thể tự hỏi cổng thanh toán |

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

**Trước khi kết thúc, xem đã nói đủ chưa:**

- Một lần đặt có thể cho **n người**. Trừ và trả đúng `n` ghế, không phải 1.
- Nhiều chuyến bay: khoá theo `ORDER BY flight_id` để không deadlock.
- Khách trả tiền khi booking **đã hết hạn**: trả lại tiền.
- Redis mất dữ liệu: nạp lại từ DB. "Không có key" không có nghĩa là "còn ghế".
- Lưu booking và sự kiện trong một transaction (outbox).
