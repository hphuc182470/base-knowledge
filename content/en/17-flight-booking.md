---
number: 17
title: Flight Booking
core: "The problem is not finding flights; it is that two people must never buy the same seat, even when payments arrive late or twice."
ideas:
- "There are many **reads**, so serve them from a cache/Elasticsearch and accept slightly old data; for **booking**, the DB is the source of truth."
- "A **temporary hold with an expiry** separates choosing a seat from paying for it."
- "The final safeguard against overselling is **one `UPDATE … WHERE available >= n` statement** in the DB; Redis is only a shield against load."
- "Payment callbacks can be duplicated, late or out of order. Every step must be **idempotent** and backed by **reconciliation**."
quiz:
- q: "Redis has already deducted the seat, so why must the DB check again?"
  a: "Redis can lose data on failover or drift from the DB. The DB is the last safeguard that prevents overselling."
- q: "What if the payment webhook arrives twice?"
  a: "The second one updates 0 rows because the status has changed, or hits the unique key payment_id + status. Return 200 and do nothing."
- q: "The gateway timed out and you do not know whether the money was charged. What now?"
  a: "Keep the status PENDING and do not report failure. Ask the gateway again with the same idempotency key, and let the reconciliation job settle it."
- q: "Why do held seats need a TTL?"
  a: "If the customer walks away, the seat must return to stock by itself. Without a TTL you run out of seats that nobody bought."
sources:
- title: 'PostgreSQL: Explicit Locking'
  url: https://www.postgresql.org/docs/current/explicit-locking.html
- title: 'Stripe: Webhooks'
  url: https://docs.stripe.com/webhooks
- title: 'Redis: Scripting with Lua'
  url: https://redis.io/docs/latest/develop/programmability/eval-intro/
---

### 17.1 Clarify & Estimate

- **Functional:** search (with **transit**), booking for several passengers, choosing a cabin class, paying through a gateway, cancelling tickets.
- **Non-functional:** **strong consistency** when holding seats (never sell one twice); search **< 200ms**.
- **Estimate:** 10M searches/day, 1% convert → **100k bookings/day** ≈ **1–2 write QPS** vs **~115 read QPS on average, peak ×10 ≈ 1,200 QPS**.
  - **Conclusion:** **separate the Search path from the Booking path** (huge reads must not slow down critical writes).

### 17.2 Domain model (precise terms)

| Concept | Definition | Example |
| --- | --- | --- |
| **Flight** | 1 **leg**: 1 aircraft, 1 flight number, A→B | `VN123: HAN→SIN` |
| **Itinerary** | A **chain of flights** | `HAN→SIN→LON` (2 flights) |
| **Booking** | The customer's transaction, referring to **1 itinerary** | Customer An books the itinerary above |

### 17.3 API

```
GET    /flights?origin=&destination=&date=&passengers=&limit=&cursor=
POST   /bookings {itineraryId, passengers}        (Idempotency-Key)
POST   /bookings/{id}/initiate-payment
GET    /bookings/{id}
DELETE /bookings/{id}
```

**Why is `initiate-payment` separate from creating the booking** (instead of returning a redirect URL from `POST /bookings`)?

1. **SRP:** each API does one job.
2. **A gateway failure does not fail the seat hold** (the seat is still held and the user can try paying again).
3. **A flexible FE:** the payment method can be chosen later.
4. **The URL does not expire** while the user hesitates (it is created when needed).

- Real payments are **async + webhook**.

### 17.4 DB (tier model → specific-seat model)

```
flights(flight_id, flight_number, aircraft_id, origin, destination, depart_time, arrive_time)
itineraries(itinerary_id, leg_order, flight_id)
bookings(booking_id, itinerary_id, user_id, status, price_locked, expires_at, idempotency_key UNIQUE)
processed_events(kafka_message_id PK, processed_at)        -- Booking service

-- Tier model (by cabin class):
seat_inventory(flight_id, seat_class, total_seats, available_seats, version)

-- Specific-seat model:
seats(flight_id, seat_code, seat_class, status, version, PK(flight_id,seat_code))  -- AVAILABLE/RESERVED/BOOKED
booking_seats(booking_id, flight_id, seat_code, passenger_name)

-- Payment service (its own DB):
payments(payment_id, booking_id, amount, status, created_at)
processed_webhooks(webhook_event_id PK, processed_at)
```

- **`price_locked`:** the price when the user **started booking**, **stored in the DB** (evidence for invoices / complaints); Redis only holds it temporarily before confirmation.
- **`booking.expires_at`** is stored in the DB (not a Redis-style TTL) for the **cleanup job** to use.
- **Two models:** **tier** (count the seats left per class: simple, fits when seats cannot be chosen) and **specific seats** (12A, 12B…: when customers choose a seat).

### 17.5 Architecture

```
Client → API Gateway → A separate LB for each service → service
```

- **API Gateway:** routes `/bookings` and `/search`; **does not expose Payment to the outside**.
- **Booking:** Redis + Aurora (Writer/Reader). **Payment:** Redis (pending) + Payment DB. **Search:** Elasticsearch.
- Everything sits inside the **Backend boundary** (including the Consumer/Indexer service). **Debezium + Kafka** are shared infrastructure. The **Payment Gateway** (a third party) is **outside the boundary**; its webhook enters the Payment Service.
- **Booking calls Payment through an internal LB** (`payment-service.internal`): Payment is an **internal service** → a **smaller attack surface**; every request through Booking has already been **authenticated/authorised**.
  - **The exception: the webhook must be public.** Use a **separate domain/path** (`webhooks.domain.com`), a **WAF / IP allowlist**, its own rate limit, and **HMAC** protection.
- **Why Search is separate:** *noisy neighbour* (CPU, connection pool, lock contention); **independent scaling**; **eventual consistency** is acceptable (the real seat count is always **verified again when booking**).
- 💡 Draw **2 separate diagrams**: **structure** (who owns what) and **flow** (who calls whom).

### 17.6 Redis for the tier model

| Key | Purpose | TTL |
| --- | --- | --- |
| `seat_lock:{flightId}:{seatClass}` | An **atomic counter** with `DECR/INCR` | No short TTL (lives while seats are on sale) |
| `booking:pending:{bookingId}` | A hold waiting for payment | 5' |
| `payment:pending:{paymentId}` | Waiting for the webhook | 15' |

**Multi-key, all-or-nothing Lua** (booking several legs: either deduct every leg or deduct nothing):

```lua
local n = tonumber(ARGV[1])                            -- number of passengers
for i,key in ipairs(KEYS) do
  local v = redis.call('GET', key)
  if not v then return -1 end                          -- cache miss, do NOT treat as available
  if tonumber(v) < n then return 0 end                 -- not enough seats for the whole group
end
for i,key in ipairs(KEYS) do redis.call('DECRBY', key, n) end
return 1
```

- Returning seats must also `INCRBY` exactly `n`. With Redis Cluster, the keys must share a hash slot (e.g. `seat_lock:{F1-F2-F3}:…` is not feasible for every combination) → this design assumes 1 primary + replicas.
- Return values: `1` = held successfully; `0` = sold out; `-1` = missing from the cache (unknown) → fall back to the DB.
- ⚠️ **A bug that was fixed:** `GET ... or 0` mistakes a **missing key** for "sold out" or "available". **The rule: a missing key ≠ "available"** → return `-1` and **fall back to the DB** (`SELECT FOR UPDATE`, then `SET` Redis again).
- 🎤 Whenever a **cache "makes the decision"**, ask: *"if the cache is empty, does the system err towards permissive or strict?"* → always **fail towards strict / fall back to the DB**.

**Seeding (loading the initial data into Redis):**

- `SET` it actively when a **flight is created** (1 command per seat class, no loop over seats).
- **Self-heal:** when the script returns `-1` → reload from the DB.
- A periodic **scheduler** uses `SET ... NX` (never overwrites a correct value, which avoids a race with `DECR`).

**Lock as soon as the booking is created** (do not wait for payment): if you wait, **2 people both fill in their details and only then discover there is no seat** → a poor experience.

### 17.7 The specific-seat model (12A…)

| Key | Meaning |
| --- | --- |
| `seat_cache_ready:{flightId}` | A flag for "the cache is initialised". It tells **"nobody has booked yet"** from **"Redis lost the data"** (because an empty Set and a missing key both return `EXISTS=0`) |
| `unavailable_seats:{flightId}` | A **Set** of held/sold seats; starts empty and **grows**. Caching **unavailable** rather than available seats avoids seeding N seats per flight |

- The seat map is a **static template** per `aircraft_type` (computed by a function, not stored dynamically).
- **Lua:** check `seat_cache_ready` → `SISMEMBER` for each seat → **if all are free, `SADD`** (atomic).
  - If `-1` / the connection fails → DB: `SELECT ... status='AVAILABLE' FOR UPDATE` for each seat → `UPDATE status='RESERVED', version+1`.
- **Returning a seat:** `SREM`. (Forgetting an `SREM` is wrong for only **1 seat**, and the reconcile job fixes it. That is **milder** than a counter with a missed `INCR`, which skews **the whole total**.)
- **Optimistic locking per seat** (a conflict only happens when 2 people choose **exactly the same seat**); the tier counter can stay, to show quickly that "this tier has seats".
- The **seat map** is viewed through the Booking Service (not ES); Search only needs to know "available/sold out per tier".
- Seeding specific seats: **1 `SADD` command with many members** (not 1 round trip per seat).

### 17.8 The flows

**F1 – Create Booking**

1. Check `idempotency_key` (if it exists, return the old result).
2. Lua Redis (multi-leg).
3. If `-1`/Redis error → **DB fallback** with `FOR UPDATE`.
4. `SET booking:pending` TTL 5'.
5. In **one short transaction, closed at once**: `UPDATE seat_inventory … WHERE available_seats >= n` for each leg + `INSERT bookings PENDING_PAYMENT`. If any leg updates 0 rows → roll back, return the seats to Redis, report sold out. **This is what really prevents overselling**; Redis only absorbs load.
6. Return `{bookingId, expiresAt}`.

**F2 – Initiate Payment**: Booking **reads straight from the DB** (not the cache: correctness matters and the rate is low):

- `user_id` matches the JWT (if not → **403**);
- `status = PENDING_PAYMENT` (if not → **409**);
- `expires_at` has not passed (if it has → **410**);
  → call the Payment API → Payment `INSERT payment PENDING` + `SET payment:pending` 15' → call the Gateway for a `redirectUrl` → the FE redirects.

**F3 – Payment OK (Choreography)**

1. Gateway → **webhook** to the Payment API.
2. Verify **HMAC + timestamp + `processed_webhooks`**.
3. `GET payment:pending` for the `bookingId`; `UPDATE SUCCEEDED`; `DEL` the cache.
4. Write the event to the **outbox in the same transaction** as `UPDATE SUCCEEDED`, and only then publish to `payment-events` (avoids a dual write, see 15.4c Case 4).

   ⚠️ `booking:pending` lives 5' but `payment:pending` lives 15', so a customer may pay **after** the booking is `EXPIRED`. Then `UPDATE … WHERE status='PENDING_PAYMENT'` affects 0 rows → **refund automatically**, do not revive the booking. A neater way: make the gateway's payment session expire no later than the booking's `expires_at`.
5. The Booking consumer (checks `processed_events`) → `UPDATE CONFIRMED` (+ seats → `BOOKED`), `DEL booking:pending` (**the seat lock stays**).
6. **WebSocket** notifies the FE.

**F4 – Payment fails (compensation):** Booking `UPDATE CANCELLED`, **returns the seats** (`INCR`/`SREM`; Redis error → DB fallback), `DEL` pending, reports the error over WebSocket.

**F5 – Expiry cleanup** (`@Scheduled` every minute): scan the DB for `PENDING_PAYMENT AND expires_at < now()` → `EXPIRED`, return the seats, `DEL` the cache. This is a **layer of protection independent** of Kafka/Redis.

**F6 – CDC:** every Aurora change → Debezium (WAL) → a **CDC topic** (separate from `payment-events`) → Indexer → ES.

**More points to remember:**

- **Reconcile scheduler** (specific-seat model): `SREM` seats the DB already marks `AVAILABLE` but that are still in `unavailable_seats` (**idempotent**).
- **The UI after payment:** the gateway **redirects the browser** to `redirect_uri` (only a **UX signal**; the tab can be closed or the call forged) **and** calls the **webhook server-to-server** (the **source of truth**). The FE **polls/uses WebSocket** to get the real status.
- **When a payment's TTL expires in Redis:** a TTL **does not "release the room/seat" by itself**; it only deletes its own key. You need:
  - **Keyspace Notifications** (may be **missed** when Redis restarts or the subscriber is down; Pub/Sub keeps no history), or
  - ✅ more reliable: a **scheduler that reads the DB**.
  - The scheduler always goes **one way, DB → Redis**; **the DB is the source of truth**.

### 17.9 When do Redis and the DB drift apart?

- Redis **restarts and loses keys** (AOF `everysec` loses ≤ 1s) before they expire.
- **A Keyspace Notification is missed.**
- The Redis write **succeeds** but the DB `INSERT` **fails** (or the other way round).

**How to handle it:** a scheduler that reads the DB, **always a DB fallback**, and **idempotent** operations (safe to run many times).

### 17.10 Idempotency (3 places)

| Place | How |
| --- | --- |
| **1. Client** | `Idempotency-Key` on `POST /bookings` (against double submits/retries) → store the key in `bookings` (UNIQUE) and return the old result |
| **2. Webhook** | Use the gateway's `event_id` as the key, in a `processed_webhooks` table. Gateways retry for up to ~3 days → **keep 7 days**, then clean up with a scheduler; for a large table → **partition by day + `DROP PARTITION`** |
| **3. Kafka consumer** | `processed_events` (key `paymentId-status`; keep it **longer than the topic's retention**, 7 days by default) |

- ✅ Put idempotency at **every point that receives requests which may be repeated**; when **you call out with retries**, send a key along.
- The gateway has its own idempotency key, but it only protects the **you → gateway** direction.

🧪 **A duplicate webhook:** the Gateway sends the "payment OK" webhook twice (because of a retry). 1st → insert `processed_webhooks(event_id=E1)` succeeds, process it. 2nd → inserting `E1` violates the PK → skip it. The booking is confirmed only once.

### 17.11 Webhook security

1. A **separate domain**, WAF / IP allowlist.
2. **HMAC-SHA256**(secret, `timestamp + "." + rawBody`): the gateway signs; you recompute and compare.
3. Read the **raw body** (do not let Jackson parse it first; the signature covers the **exact bytes**).
4. Compare in **constant time** (`MessageDigest.isEqual`) against **timing attacks**.
5. Check the **timestamp** (≈ ±5') against **replay** (an attacker resending an old webhook).

### 17.12 Multi-leg in SQL (a real interview question)

**The problem:** book 3 legs, deducting 2 seats on each; either deduct all 3 legs or deduct nothing.

**Way 1: 2 steps inside `@Transactional`:**

```sql
-- Step 1: lock every leg with 1 statement (consistent order → fewer deadlocks)
SELECT * FROM seat_inventory WHERE flight_id IN (1,2,3) AND seat_class=? ORDER BY flight_id FOR UPDATE;
-- Step 2 (in the app): check that ALL have enough seats; if not → throw (rolls back, no UPDATE yet)
UPDATE seat_inventory SET available_seats = available_seats - 2 WHERE flight_id=? AND seat_class=?;  -- one leg at a time
```

- Choose **Pessimistic**, because with Optimistic a conflict on 1 leg means **retrying the whole transaction**.

**Way 2: 1 statement:**

```sql
UPDATE seat_inventory SET available_seats = available_seats - :n
WHERE flight_id IN (...) AND seat_class=? AND available_seats >= :n;
```

- Check + write are **atomic** in 1 statement, **but** UPDATE handles **each row independently** → you must check **`rowsAffected == number of legs`**; if it falls short, `throw` so that `@Transactional` **rolls back the legs already deducted**.
- **Faster** (1 round trip); Way 1 knows **which leg is short before writing**, which is easier to log.
- ⚠️ `UPDATE … IN (...)` **does not guarantee the row lock order**, so two overlapping multi-leg transactions can still deadlock. The DB aborts one (`40P01` in PostgreSQL) → you need a retry. Way 1 has `ORDER BY … FOR UPDATE` and avoids this.

**Overall:**

- Both are safe **if they run in 1 transaction**; the difference is mainly performance.
- 🎤 Explain clearly: separating **check and act** is **TOCTOU**: 2 requests both read "5 left" and then overwrite each other.
- Multi-leg within **1 DB** is ordinary ACID; **a Saga is only needed at the boundary with Payment**.

### 17.13 Comparing ways to prevent races

| Approach | Latency | Consistency | Complexity |
| --- | --- | --- | --- |
| **Direct pessimistic lock** | Fast with little contention | Very high | Low |
| **Redis gate + TTL** | Very fast | High (if synced correctly) | Medium |
| **Outbox + Polling/CDC** | Slower | Very high (no lost requests) | High |

- **Downsides of a Redis gate:** one more dependency (needs a fallback), two sources that can drift, and multi-key operations need Lua/MULTI.
- **Pessimistic locks and reading:** an ordinary `SELECT` is not blocked; ES takes most of the read traffic, but **Booking's own verification** still reads the main DB.
- **Flash sales:** Optimistic can cause a **retry storm** → use Pessimistic / `SKIP LOCKED`.
- ❌ **Never hold a DB transaction open while waiting for payment:** the transaction takes only **a few ms** when creating the booking; waiting for payment is **async**, through TTL + webhook.

### 17.14 Short presentation (a 9-step script)

`1 Clarify → 2 Estimate → 3 API → 4 DB → 5 Architecture with 3 services → 6 Bad→Good (1 cluster → writer/reader → CDC+ES) → 7 Race conditions (Redis+Lua+fallback+Optimistic) → 8 Idempotency & webhook → 9 Saga Choreography + cleanup scheduler → Resilience`

### 17.15 📊 Overall architecture (structure: who owns what)

```
                          ┌────────────────────────────── BACKEND BOUNDARY ─────────────────────────────┐
 Client ─▶ API Gateway ──▶│ LB ─▶ Booking Service ──▶ Redis (seat/booking pending)                      │
 (web/app)   (route:      │            │  └────────▶ Aurora (Writer ◀─ write | Reader ◀─ read)          │
             /bookings,   │            │ (internal LB payment-service.internal)                         │
             /search)     │            ▼                                                                │
                ┃         │       Payment Service ─▶ Redis (payment pending) + Payment DB (its own)     │
                ┃         │            ▲   │ produce "payment-events"                                   │
                ┃         │   webhook  │   ▼                                                            │
                ┃         │   (its own │  Kafka ──▶ Booking consumer ;  Kafka ◀─ Debezium ◀─ Aurora WAL │
                ┃         │    domain) │              └─▶ Indexer ─▶ Elasticsearch ◀─ Search Service    │
                ┃         └────────────┼────────────────────────────────────────────────────────────────┘
                ┃                      │
                ┗━ /search ─▶ Search Service
                                       │
                   Payment Gateway ────┘  redirect/webhook  (third party, OUTSIDE the boundary)
```

**What to stress:** Payment is *internal* (only Booking calls it); the webhook is the **public exception**; Search is separate so it does not compete with Booking for resources.

### 17.16 📊 Sequence F1: Create Booking

```
 Client     Gateway     Booking                       Redis                    Aurora
   │ POST /bookings (Idempotency-Key)                   │                        │
   │─────────▶│──────────▶│ check idempotency_key ───────────────────────────────▶│ (exists? return old result)
   │          │           │ Lua: hold seats on all legs ▶│                        │
   │          │           │◀─ 1 (OK) / 0 (sold out) /    │                        │
   │          │           │   -1 (cache miss) ───────────│                        │
   │          │           │ [-1 or Redis error] DB fallback: SELECT … FOR UPDATE ▶│
   │          │           │ SET booking:pending TTL 5' ─▶│                        │
   │          │           │ UPDATE seats (available >= n) + INSERT bookings ─────▶│ (1 SHORT transaction; 0 rows ⇒ rollback)
   │◀─────────│◀──────────│ 201 {bookingId, expiresAt}   │                        │
 Sold out (0) ─▶ return 409 Conflict at once, create no booking.
```

### 17.17 📊 Sequence F2–F4: Payment → webhook → confirm / compensate

```
 Client   Booking      Payment             Gateway        Kafka      Booking(consumer)
   │ POST /bookings/{id}/initiate-payment     │             │             │
   │───────▶│ read DB: right user? PENDING? not expired?    │             │
   │        │───────────▶│ INSERT payment PENDING; SET payment:pending 15'│
   │        │            │───────────────────▶│ create payment session    │
   │◀── redirectUrl ─────│◀───────────────────│             │             │
   │ (customer pays on the Gateway's page)    │             │             │
   │                     │◀── WEBHOOK (HMAC) ─│  ← source of truth, server-to-server
   │                     │ verify HMAC+timestamp+processed_webhooks (idempotent)
   │                     │ UPDATE SUCCEEDED; DEL cache      │             │
   │                     │── produce payment-events ───────▶│────────────▶│ check processed_events
   │                     │                    │             │             │ UPDATE CONFIRMED; seats→BOOKED
   │◀──────────── WebSocket "CONFIRMED" ──────────────────────────────────│

 Error branch (PaymentFailed): Booking → CANCELLED, returns seats (INCR/SREM, Redis error → DB),
 DEL pending, reports the error over WebSocket.
```

### 17.18 📊 The Booking state machine

```
                    create booking
   (start)   ─────────────────────────▶ PENDING_PAYMENT
                                          │        │         │
                           webhook OK ────┘        │         └─── past expires_at (scheduler every minute)
                                 ▼                  │ webhook FAIL / user cancels    ▼
                            CONFIRMED               ▼                              EXPIRED
                                 │               CANCELLED                    (both return the seats)
                                 │ user cancels ticket (fee/refund)
                                 ▼
                            CANCELLED / REFUNDED
 Rule: only the valid transitions above are allowed (check the current status in UPDATE ... WHERE status = 'PENDING_PAYMENT').
```

### 17.19 📊 ER Diagram (how the tables relate)

```
 flights ─┐                         bookings ──┬──▶ booking_seats ──▶ seats (flight_id, seat_code)
 (flight_id) ◀─ itineraries ─▶ itinerary_id ◀─┘        (booking_id)         (status AVAILABLE/RESERVED/BOOKED)
        └────────────────▶ seat_inventory (flight_id, seat_class)   [model tier]

 ─────────── Service boundary  ───────────
 Booking DB:  bookings, booking_seats, seats, seat_inventory, processed_events
 Payment DB:  payments(booking_id ← LOGICAL REFERENCE, no FK across DBs), processed_webhooks
```

### 17.20 📊 Multi-key Lua (all-or-nothing)

```
 Booking 3 legs: KEYS = [seat_lock:F1:ECO, seat_lock:F2:ECO, seat_lock:F3:ECO]

 Step A (check EVERYTHING, change nothing):           Step B (only if all of A passes):
  for each key:                                         for each key: DECRBY n
    key does NOT EXIST? ───▶ return -1 (fallback DB)     return 1 (all 3 legs succeed)
    value < n?           ───▶ return 0  (not enough seats)
 Lua runs as ONE atomic command ⇒ nobody gets in between A and B ⇒ never "holds 2 of 3 legs".
```

### 17.21 📊 Three layers of idempotency

```
 Client ──(Idempotency-Key=K1)──▶ Booking ─────────▶ bookings.idempotency_key UNIQUE   ① against double submits
                                                                                               │
 Gateway ──(webhook event_id=E1)──▶ Payment ─────────▶ processed_webhooks PK(E1)        ② against duplicate webhooks
                                                                                               │
 Kafka ──(message payment-123-SUCCEEDED)──▶ Booking ─────────▶ processed_events PK(...)  ③ against duplicate messages
 Every point that "may be called again" needs: INSERT a unique key → failure (duplicate) = skip / return the old result.
```

### 17.22 📊 Verifying a webhook

```
 Gateway sends:  POST /webhooks     Headers: X-Timestamp: T, X-Signature: S          Body: {...raw...}
                          │
                          ▼
   ① Read the RAW BODY (JSON not parsed yet)         ④ Compare in CONSTANT TIME(S, expected)
   ② |now − T| ≤ 5 minutes? (against replay)         ⑤ INSERT processed_webhooks(event_id) (against duplicates)
   ③ expected = HMAC_SHA256(secret, T + "." + rawBody)           ⑥ Run the business logic (SAME transaction as ⑤) → 200 OK
 Any of steps ① – ④ fails  ─────▶ 401, do not process.
```

### 17.23 📊 The schedulers (an independent layer of protection)

```
 Every minute:    DB ─▶ find expired PENDING_PAYMENT ─────────▶ EXPIRED + return seats + delete pending cache
 Every few min:   DB ─▶ AVAILABLE seats that Redis still marks "unavailable" ──▶ SREM (reconcile, idempotent)
 Periodic:                 SET seat counters ... NX (seed missing ones, do NOT overwrite correct values)
 Always one way: DB ───────────────▶ Redis (the DB is the source of truth). Works even if Kafka/Redis have had trouble.
```

### 17.24 The "what if X is down?" table (failure matrix)

| Component down | Symptom | How the system copes |
| --- | --- | --- |
| **Redis** | Lua/connection errors, or `-1` | Fall back to **DB `FOR UPDATE`**; accept being slower; the return path (`INCR/SREM`) falls back too |
| **Kafka** | Publish errors | The outbox/job scans again; schedulers do not depend on Kafka; consumers are idempotent when it comes back |
| **Payment Service** | Calls time out | Circuit Breaker + "try again later" fallback; the booking stays PENDING and its seats are released on expiry |
| **Elasticsearch** | Search errors | Fall back to the **Aurora Reader** (accept slower/less flexible search) |
| **Aurora Writer** | Cannot write | Fail over to a replica (usually under 60 seconds); retry with idempotency |
| **Aurora Reader** | Read errors | The LB switches to another Reader (needs ≥ 2) |
| **Payment gateway** | Webhook late/lost | The webhook is retried for ~3 days; the scheduler expires bookings; the FE polls the status; you can also query the transaction status yourself |

### 17.25 📊 How the architecture evolves (bad → good)

```
 V1: Client ─▶ App ─▶ [ 1 Postgres ]            reads/writes compete, choke at peak
        ▼
 V2: Client ─▶ App ─▶ Aurora Writer / Reader    reads split from writes; complex search still slow
        ▼
 V3: + Debezium ─▶ Kafka ─▶ Indexer ─▶ ES       fast/flexible search; one more system + eventual
        ▼
 V4: + atomic Redis (Lua) in front of the DB    handles heavy writes at peak; the DB lock is still the source of truth
        ▼
 V5: + Saga/Choreography + Scheduler + Resilience   tolerates partial failure, cleans up and recovers by itself
```

### 17.26 Updates and further notes

**Checklist when presenting this problem**

- The customer books for **n people**: hold and return exactly `n`, not 1.
- Several legs: lock with `ORDER BY flight_id` to avoid deadlocks.
- The customer pays **after** the booking has expired: refund, do not revive the booking.
- Redis loses data: reload from the DB; do not treat "no key" as "seats available".
- Confirm the booking and publish the event in one transaction, thanks to the outbox.
