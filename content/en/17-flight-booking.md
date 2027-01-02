---
number: 17
title: Flight Booking
core: "Finding flights is easy. The hard part: two people must never buy the same seat, even when a payment comes late or twice."
ideas:
- "Many people **search**, so search reads from a cache or Elasticsearch, and the data may be a little old. For **booking**, only the DB tells the truth."
- "First **hold** the seat for a few minutes. Then the customer pays."
- "One statement in the DB makes sure that no seat is sold twice: **`UPDATE … WHERE available >= n`**. Redis only keeps the crowd away from the DB."
- "The message \"paid\" can come twice, late, or in the wrong order. So every step must be safe to do twice (**idempotent**), and a job **compares the numbers** later (reconciliation)."
quiz:
- q: "Redis has already deducted the seat, so why must the DB check again?"
  a: "Redis can lose data, or say something different from the DB. The DB has the last word, so nothing is sold twice."
- q: "What if the payment webhook arrives twice?"
  a: "The second one changes nothing: the status is already different, or the unique key payment_id + status refuses it. Answer 200 and do nothing."
- q: "The gateway timed out and you do not know whether the money was charged. What now?"
  a: "Leave it PENDING. Do not say \"failed\". Ask the gateway again with the same idempotency key, and let the reconciliation job decide."
- q: "Why do held seats need a TTL?"
  a: "If the customer goes away, the seat must become free by itself. Without a TTL, seats are blocked that nobody has bought."
sources:
- title: 'PostgreSQL: Explicit Locking'
  url: https://www.postgresql.org/docs/current/explicit-locking.html
- title: 'Stripe: Webhooks'
  url: https://docs.stripe.com/webhooks
- title: 'Redis: Scripting with Lua'
  url: https://redis.io/docs/latest/develop/programmability/eval-intro/
---

### 17.1 Clarify & Estimate

- **What it must do:** search (also with a **change of plane**), book for several people, choose a class, pay, cancel.
- **How good it must be:** a seat is **never sold twice**. Search takes **< 200ms**.
- **How much:** 10M searches a day. 1% of them book: **100k bookings a day**, only **1–2 writes a second**. But **~115 reads a second**, and at the busiest hour ×10, about **1,200**.
  - **So:** **separate Search from Booking**. Many reads must not slow down the few important writes.

### 17.2 The words we use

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

**Why does payment have its own call, `initiate-payment`?** Why not return the payment link from `POST /bookings`?

1. Each API does **one job** (SRP).
2. **If the gateway is down, the seat is still held.** The user can try to pay again.
3. The user can **choose how to pay** later.
4. The link is made only when it is needed, so **it does not end** while the user is thinking.

- The result of a payment comes **later, by webhook**.

### 17.4 The tables (count seats by class, or name each seat)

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

- **`price_locked`:** the price at the moment the user **started to book**. It is **in the DB**, because you need it for the invoice and for complaints. Redis holds it only for a short time.
- **`booking.expires_at`** is in the DB too, so that the **cleaning job** can use it.
- **Two models.** **By class:** count how many seats are left. Simple, when people cannot choose a seat. **By seat:** 12A, 12B… when people choose one.

### 17.5 Architecture

```
Client → API Gateway → A separate LB for each service → service
```

- **API Gateway:** sends `/bookings` and `/search` to the right service. **Nobody outside can reach Payment.**
- **Booking:** Redis + Aurora (Writer/Reader). **Payment:** Redis (pending) + Payment DB. **Search:** Elasticsearch.
- All our services, also the one that fills Elasticsearch, are **inside our own network**. **Debezium and Kafka** are shared by all. The **Payment Gateway** is another company, so it is **outside**. Its webhook comes to our Payment Service.
- **Booking calls Payment inside the network** (`payment-service.internal`). So attackers have **fewer doors**, and every request has already been checked in Booking.
  - **Only the webhook must be open to the outside.** Give it its **own address** (`webhooks.domain.com`), let in **only the IPs of the gateway** (WAF), set its own rate limit, and check the signature (**HMAC**).
- **Why is Search separate?** It cannot take CPU and connections away from Booking. You can give it more machines alone. And it may be a little behind, because the real number of seats is **checked again when you book**.
- 💡 Draw **2 pictures**: one shows **who owns what**, the other shows **who calls whom**.

### 17.6 Redis when you count by class

| Key | Purpose | TTL |
| --- | --- | --- |
| `seat_lock:{flightId}:{seatClass}` | A **counter** of free seats (`DECR/INCR`) | No short TTL (it lives as long as the flight is on sale) |
| `booking:pending:{bookingId}` | A hold waiting for payment | 5' |
| `payment:pending:{paymentId}` | Waiting for the webhook | 15' |

**Several flights in one booking: all or nothing.** One Lua script takes a seat on every flight, or on none:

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

- When you give seats back, `INCRBY` by exactly `n`. In a Redis Cluster all these keys must be in the same slot, and that is not possible for every mix of flights (`seat_lock:{F1-F2-F3}:…`). So we use 1 primary with replicas.
- The script answers `1`: you have the seats. `0`: sold out. `-1`: Redis does not know, so ask the DB.
- ⚠️ **A mistake we fixed:** `GET ... or 0` treats a **missing key** like "0 seats". **But "I do not know" is not a number.** Return `-1` and **ask the DB** (`SELECT FOR UPDATE`, then `SET` the key in Redis again).
- 🎤 If a **cache decides something**, always ask: *"What happens when the cache is empty? Does it say yes, or does it say no?"* Choose the **safe side: ask the DB**.

**How do the numbers get into Redis?**

- When a **flight is created**, `SET` it (1 command for each class).
- When the script says `-1`, load it from the DB (**it heals itself**).
- A **job** checks from time to time, with `SET ... NX`. This never changes a value that is already there.

**Hold the seat as soon as the booking is created**, not at the payment. If not, **2 people type in all their data, and then one of them hears: sorry, no seat**.

### 17.7 The specific-seat model (12A…)

| Key | Meaning |
| --- | --- |
| `seat_cache_ready:{flightId}` | A flag: "this cache is filled". Without it you cannot tell **"nobody has booked yet"** from **"Redis lost its data"**, because both look empty (`EXISTS=0`) |
| `unavailable_seats:{flightId}` | A **Set** of seats that are taken. It starts empty and **grows**. So you do not have to load all free seats first |

- The map of the seats is **fixed for each type of plane** (`aircraft_type`). You do not store it again for each flight.
- **The Lua script:** is `seat_cache_ready` there? Is one of the seats taken (`SISMEMBER`)? **If all are free, take them all (`SADD`)**, in one step.
  - If `-1` / the connection fails → DB: `SELECT ... status='AVAILABLE' FOR UPDATE` for each seat → `UPDATE status='RESERVED', version+1`.
- **Giving a seat back:** `SREM`. If you forget it once, only **1 seat** is wrong, and a job repairs it. With a counter, one forgotten `INCR` makes **the whole number** wrong.
- **Optimistic locking for each seat:** two people disturb each other only when they want **exactly the same seat**. You can keep the counter too, to show quickly "this class has seats".
- The **seat map** comes from the Booking Service, not from Elasticsearch. Search only needs to know "free or full".
- Load many seats with **1 `SADD`**, not with one call for each seat.

### 17.8 Step by step

**F1 – Create Booking**

1. Check `idempotency_key` (if it exists, return the old result).
2. Lua Redis (multi-leg).
3. If `-1`/Redis error → **DB fallback** with `FOR UPDATE`.
4. `SET booking:pending` TTL 5'.
5. **One short transaction:** `UPDATE seat_inventory … WHERE available_seats >= n` for each flight, and `INSERT bookings PENDING_PAYMENT`. Did one flight change 0 rows? Roll back, give the seats back in Redis, and say "sold out". **This step really protects you.** Redis only takes away the crowd.
6. Return `{bookingId, expiresAt}`.

**F2 – Start the payment.** Booking **reads from the DB**, not from the cache, because it must be right:

- Is it your booking (`user_id` in the JWT)? If not: **403**.
- Is it still `PENDING_PAYMENT`? If not: **409**.
- Is there still time (`expires_at`)? If not: **410**.
  → Then Payment saves `INSERT payment PENDING` and `SET payment:pending` for 15', asks the gateway for a `redirectUrl`, and the browser goes there.

**F3 – Paid (Choreography)**

1. The gateway calls our **webhook**.
2. We check the signature (**HMAC**), the **time**, and if we have seen it before (`processed_webhooks`).
3. `GET payment:pending` for the `bookingId`; `UPDATE SUCCEEDED`; `DEL` the cache.
4. We write the event into the **outbox, in the same transaction** as `UPDATE SUCCEEDED`. Only then does it go to `payment-events` (see 15.4c Case 4).

   ⚠️ The booking is held for 5', but the payment may take 15'. So a customer can pay when the booking is already `EXPIRED`. Then `UPDATE … WHERE status='PENDING_PAYMENT'` changes 0 rows. **Give the money back automatically.** Do not bring the booking back to life. Even better: the payment page ends no later than `expires_at`.
5. Booking reads the event (is it new? `processed_events`), sets `CONFIRMED`, marks the seats `BOOKED`, and deletes `booking:pending`. **The seats stay taken.**
6. The browser hears about it through a **WebSocket**.

**F4 – The payment failed (undo):** Booking sets `CANCELLED`, **gives the seats back** (`INCR`/`SREM`, or in the DB if Redis is down), and tells the browser.

**F5 – Nobody paid** (`@Scheduled`, every minute): find `PENDING_PAYMENT AND expires_at < now()` in the DB, set `EXPIRED`, give the seats back. This works even when Kafka and Redis are down.

**F6 – Search stays up to date:** every change in the DB → Debezium → a **CDC topic** (not `payment-events`) → Indexer → Elasticsearch.

**Also remember:**

- **A repair job** (when you store each seat): if the DB says `AVAILABLE` but the seat is still in `unavailable_seats`, remove it with `SREM`. Doing it twice does no harm.
- **After the payment, two things happen.** The browser goes back to our page (`redirect_uri`). **Do not trust this**: the user can close the tab, and anybody can fake it. And the gateway calls our **webhook**, from server to server. **This is the truth.** The page then asks our server for the real status.
- **When a key in Redis expires, only the key is gone. The seat is not free by itself.** Somebody has to do that:
  - **Keyspace Notifications** tell you when a key expires, but you can **miss** one (Redis restarts, or nobody is listening), or
  - ✅ better: a **job that looks into the DB**.
  - The job always copies **from the DB to Redis**, never back. **The DB is right.**

### 17.9 When do Redis and the DB say different things?

- Redis **restarts and loses some keys** (with AOF `everysec`, at most about 1s).
- **You missed a notification.**
- Redis was changed, but the DB `INSERT` **failed**, or the other way round.

**What to do:** a job that compares with the DB, **always ask the DB when Redis does not know**, and only steps that are **safe to do again**.

### 17.10 The same request twice (3 places)

| Place | How |
| --- | --- |
| **1. The customer** | `Idempotency-Key` on `POST /bookings` (double click, retry). Store it in `bookings` (UNIQUE) and return the old answer |
| **2. The webhook** | Store the `event_id` of the gateway in `processed_webhooks`. Gateways try again for up to ~3 days, so **keep it 7 days**. Is the table big? **Partition by day and `DROP PARTITION`** |
| **3. The Kafka consumer** | `processed_events` with the key `paymentId-status`. Keep it **longer than the topic keeps its messages** (7 days by default) |

- ✅ Protect **every door where a request can come twice**. And when **you call somebody and may try again**, send a key with it.
- The gateway has its own key, but that protects only the way **from you to the gateway**.

🧪 **A webhook comes twice:** the gateway sends "paid" two times. First time: `processed_webhooks(event_id=E1)` is saved, and we do the work. Second time: `E1` is already there, so we skip it. The booking is confirmed once.

### 17.11 Is this webhook real?

1. Its **own address**, and only known IPs may come in (WAF).
2. **A signature.** The gateway computes **HMAC-SHA256**(secret, `timestamp + "." + rawBody`). You compute it too. The same? Then it is real.
3. Use the **raw text** of the request, before Jackson reads it. The signature is for **exactly these bytes**.
4. Compare with `MessageDigest.isEqual`. It **always takes the same time**, so an attacker cannot learn anything from the speed (**timing attack**).
5. Is the **time** in it about now (±5')? If not, somebody may be sending an old webhook again (**replay**).

### 17.12 Multi-leg in SQL (a real interview question)

**The task:** book 3 flights, 2 seats on each. Either all 3 work, or nothing changes.

**Way 1: 2 steps inside `@Transactional`:**

```sql
-- Step 1: lock every leg with 1 statement (consistent order → fewer deadlocks)
SELECT * FROM seat_inventory WHERE flight_id IN (1,2,3) AND seat_class=? ORDER BY flight_id FOR UPDATE;
-- Step 2 (in the app): check that ALL have enough seats; if not → throw (rolls back, no UPDATE yet)
UPDATE seat_inventory SET available_seats = available_seats - 2 WHERE flight_id=? AND seat_class=?;  -- one leg at a time
```

- Choose **pessimistic** here. With optimistic, trouble on 1 flight means **doing everything again**.

**Way 2: 1 statement:**

```sql
UPDATE seat_inventory SET available_seats = available_seats - :n
WHERE flight_id IN (...) AND seat_class=? AND available_seats >= :n;
```

- Checking and writing are **one step**. **But** each row is handled alone: 2 flights can work and the third not. So check **`rowsAffected == number of flights`**. If it is less, `throw`, and `@Transactional` **gives back the seats already taken**.
- **Faster** (1 trip to the DB). Way 1 knows **which flight is full before it writes**, which is nice for the log.
- ⚠️ `UPDATE … IN (...)` **locks the rows in any order**, so two bookings can block each other (deadlock). The DB stops one of them (`40P01` in PostgreSQL), and you try again. Way 1 uses `ORDER BY … FOR UPDATE` and has no such problem.

**In short:**

- Both ways are safe **inside 1 transaction**. The difference is mostly speed.
- 🎤 "If I first look and then write, two requests can both read '5 left', and one covers the other. That is called **TOCTOU**."
- Several flights in **1 database** are a normal transaction. **You need a Saga only between Booking and Payment.**

### 17.13 Three ways to stop a race

| Approach | Latency | Consistency | Complexity |
| --- | --- | --- | --- |
| **A lock in the DB** | Fast, if few people want the same row | Always right | Easy |
| **Redis in front + TTL** | Very fast | Right, if Redis and the DB agree | Medium |
| **Outbox + polling or CDC** | Slower | Always right, no request is lost | Hard |

- **Redis in front** is one more thing that can break. It can say something different from the DB. And for several keys you need Lua.
- **A lock does not stop reading:** a normal `SELECT` still works. Elasticsearch takes most of the reads, but Booking itself always checks in the DB.
- **Flash sale:** with optimistic locking, everybody fails and tries again (**retry storm**). Use a pessimistic lock or `SKIP LOCKED`.
- ❌ **Never keep a transaction open while the customer pays.** The transaction takes only **a few ms**. Waiting is done with the TTL and the webhook.

### 17.14 The whole talk in 9 steps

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

**Say this:** Payment is *inside* our network, and only Booking calls it. The webhook is the **only open door**. Search is separate, so it cannot slow down Booking.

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

### 17.24 What if X is down?

| Component down | Symptom | How the system copes |
| --- | --- | --- |
| **Redis** | Errors, or `-1` | Use the **DB with `FOR UPDATE`**. Slower, but right. Giving seats back (`INCR/SREM`) goes through the DB too |
| **Kafka** | Events cannot be sent | They wait in the outbox. The cleaning jobs do not need Kafka. When it is back, the consumers skip doubles |
| **Payment Service** | Calls time out | The circuit breaker opens: "please try again later". The booking stays PENDING, and later its seats become free |
| **Elasticsearch** | Search errors | Search in the **Aurora Reader**. Slower and simpler |
| **Aurora Writer** | Nobody can write | A replica becomes the new writer (usually in less than 60 seconds). Try again with the same key |
| **Aurora Reader** | Read errors | The LB switches to another Reader (needs ≥ 2) |
| **Payment gateway** | The webhook is late or lost | They try again for ~3 days. Our job ends old bookings, the page asks for the status, and we can ask the gateway ourselves |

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

**Before you finish, check that you said this:**

- One booking can be for **n people**. Take and give back exactly `n` seats, not 1.
- Several flights: lock them with `ORDER BY flight_id`, so there is no deadlock.
- The customer pays when the booking is **already over**: give the money back.
- Redis lost its data: load it again from the DB. "No key" does not mean "there are seats".
- Save the booking and the event in one transaction (outbox).
