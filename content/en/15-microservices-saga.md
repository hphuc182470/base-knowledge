---
number: 15
title: Microservice, REST, Saga, Resilience, Observability, CDC
part: D
core: "Once services are split, every function call becomes a network call that can be slow, lost or repeated. Most patterns here exist to live with those three facts."
ideas:
- "Every outbound call needs a **timeout**, retries with **backoff + jitter**, and a **circuit breaker**. Only retry what is idempotent."
- "A **Saga** replaces a distributed transaction with a chain of local steps, each with a compensating step. A Saga **has no isolation**."
- "The **Outbox** solves writing to the DB and publishing an event together; the **Inbox** solves receiving duplicates."
- "Observe with three signals: **metrics** say something is wrong, **traces** show where, **logs** say why."
quiz:
- q: "Choreography or Orchestration?"
  a: "Choreography for short flows with few services. Orchestration for flows with many steps and branches that need central tracking."
- q: "Why an outbox instead of saving to the DB and then sending to Kafka?"
  a: "The two systems share no transaction. Dying between the steps loses the event or creates a ghost event. An outbox writes both in one DB transaction."
- q: "With an outbox, are duplicates gone?"
  a: "No. The relay can send and then die before marking the row, so it sends again. Consumers must still be idempotent."
- q: "Should a liveness probe check the DB?"
  a: "No. A slow DB would make every pod restart at once. Checking the DB belongs in readiness, and even there think twice."
- q: "What does retrying without jitter cause?"
  a: "Clients that failed together retry together, producing waves of load that keep the service from recovering."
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

**How to split services:**

- By **DDD Bounded Context** (business boundaries).
- **High cohesion** (tight inside) / **low coupling** (loose outside).
- **Data ownership:** each service **owns its own DB**; others must **go through its API**.

**Common mistakes:**

- Splitting **by technical layer** (`UserService`, `ValidationService`…).
- Splitting **too small** (nano-services).
- **A hidden shared database**: coupling at the data layer.

**A shared DB/Redis does more harm than breaking ownership:**

1. **Noisy neighbour:** one bad service hogs the connection pool/locks → the others slow down.
2. **Schema migrations need coordination** → you lose **independent deploys**.
3. The temptation of **ACID across services** (hidden coupling; splitting later is painful, and only then do you need a Saga).
4. **No independent scaling**, and no freedom to choose the right technology (**polyglot persistence**).
5. **Security:** one shared credential → if it leaks, so does the `payments` table.
6. **Backup / retention / compliance** cannot be separated by sensitivity.
7. **Cross-eviction in a shared Redis:** one service's important keys are pushed out by another's pressure.
8. **Heavy testing / CI-CD:** Testcontainers must know other services' schemas.
   → **A shared DB rebuilds the monolith at the data layer.**

**No FK across DBs:** `payments.booking_id` is only a **logical reference**. To JOIN, **call the API + merge in a BFF/read model**; accept the risk of **orphan references** and protect against them with events/code.

### 15.2 REST API

**Resources are nouns:**

```
GET    /orders          → list
GET    /orders/{id}     → 1 order
POST   /orders          → create
PUT    /orders/{id}     → replace EVERYTHING
PATCH  /orders/{id}     → change PART of it
DELETE /orders/{id}     → delete
GET    /orders/{id}/items   → nested for a relationship
```

❌ Avoid `/getOrder`, `/createOrder`. Search: `GET /flights?origin=&destination=&date=` is better REST than `GET /flights/search`.

**Versioning:**

| Way | Pros / cons |
| --- | --- |
| **URI** (`/v1/orders`) | Easy to route/audit, common in banking |
| **Header** | Clean URLs but harder to test |
| **Query param** | Easy to get wrong |

**Idempotency:** GET/PUT/DELETE are idempotent by nature (many calls = the effect of one). **POST is not**, and **PATCH is not guaranteed to be** either (e.g. "add 1") → use an **`Idempotency-Key`** (a UUID from the client): the server stores the key + result, and a repeated key **returns the old result**. A `UNIQUE` constraint in the DB is the last line of defence.

**Errors:**

- Use **HTTP statuses for what they mean:** 400 (bad request), 401 (not authenticated), 403 (not allowed), 404, 409 (conflict), 422 (invalid for the business), 500.
- ❌ **Never** return `200` with `success:false`.
- The body follows **RFC 9457** (Problem Details, which replaced RFC 7807 in 2023), `Content-Type: application/problem+json`:

```json
{"type":"/errors/out-of-stock","title":"Out of stock","status":409,"detail":"Seat 12A is already held","traceId":"abc123"}
```

**Pagination:**

| | Offset | Cursor |
| --- | --- | --- |
| Form | `?offset=100&limit=20` | `?cursor=<token>&limit=20` |
| Pros | Simple | **Stable**, fast with large data/high traffic |
| Cons | **Shifts** when data changes (rows added/removed midway), **slow at large offsets** | Cannot jump to an arbitrary page |

- Always have a **default and a maximum** `limit`.

### 15.3 Sync vs Async

- **Sync (REST):** when you need the **result now**; but it brings **coupling in time**, and **cascading failures** without a circuit breaker.
- **Async (Kafka):** **decouples** time & availability.
  - **Event Notification:** the event **carries only an ID**; the consumer **calls back** for the data (small messages, one more call).
  - **Event-Carried State Transfer:** the event **carries all the data** (fewer calls; you must manage **schema evolution**).

### 15.4 Data consistency: Saga, Outbox, Eventual Consistency

#### 15.4.1 The problem: no single ACID transaction across services

Each microservice has its **own database**, so you cannot open one `BEGIN ... COMMIT` around Order, Seat and Payment. Two-phase commit (**2PC / XA**) exists, but it holds locks across services, is slow, and if one side does not answer the whole group hangs. So distributed systems usually use a **Saga**.

> **Saga** = a chain of **local transactions**. Each step **commits** in its own service's database. If a later step fails, the Saga runs **compensating transactions** to undo, in business terms, the steps already committed.

💡 **A Saga has only ACD; the I is missing.** Each local transaction is still Atomic, Consistent and Durable on its own. But there is **no Isolation across the whole saga**: data from a committed step is immediately visible to others while the saga is unfinished. All of section **15.4c** (race conditions in a Saga) follows directly from this.

🧪 **Ticket booking example** (used throughout):

| Step | Local transaction committed | Compensating transaction if a later step fails |
| --- | --- | --- |
| 1. Order | Create the order as `PENDING` | `CancelOrder` |
| 2. Seat | `ReserveSeat` (seat `AVAILABLE` → `RESERVED`) | `ReleaseSeat` |
| 3. Payment | `ChargePayment` (charge 150,000 VND) | `RefundPayment` |
| 4. Order | `ConfirmOrder` (`CONFIRMED`) | No later step |

#### 15.4.2 Three kinds of transaction in a Saga (they decide the step order)

| Kind | Meaning | Example |
| --- | --- | --- |
| **Compensable transaction** | Can be undone by a compensating transaction | `ReserveSeat`, `CreateOrder` |
| **Pivot transaction** | The point of no return: once it commits, the saga must run to the end (go/no-go) | `ChargePayment` |
| **Retriable transaction** | Comes after the pivot, **can be retried until it succeeds**, needs no compensation | `ConfirmOrder`, sending email, issuing tickets |

✅ **Ordering rule:** compensable steps (contended, easy to undo) go **first** → pivot → retriable steps (cannot be undone) go **last**.

#### 15.4.3 Two styles of Saga: Choreography and Orchestration

**Choreography**: each service **listens for events** and **publishes the next event** itself (through Kafka). Nobody coordinates.

- ✅ No **SPOF**, **loose coupling**: adding Notification only takes **one more consumer**, with no change to Payment.
- ❌ Hard to see the **whole flow** (logic is scattered across services); hard to test and debug; a risk of **cyclic dependencies** between topics.
- 💡 You need a **saga log / tracking service** just for observation (it controls nothing).

**Orchestration**: an **orchestrator** calls each step and decides the **next step or compensation**. It stores the **saga state** in **its own database** (not just a cache, because **durability** is needed) and **writes the state before calling the next step**, so it can resume after a crash midway.

- ✅ Logic is **in one place**, easy to audit, easy to test.
- ❌ One more service to operate; a new step (e.g. Notification) means **changing the orchestrator**; stuffing business logic into it creates a **God object** (an orchestrator should only coordinate; business rules stay in each service).

| | Choreography | Orchestration |
| --- | --- | --- |
| Who decides the next step | Each service itself | The orchestrator |
| Coupling | Low (through events) | Higher (the orchestrator knows its services) |
| Seeing the whole flow | Hard | Easy |
| Adding a step | Add a consumer, existing services unchanged | Change the orchestrator |
| Good for | **Simple flows, few services** (2–4 steps), or just publishing an event to many listeners | **Complex flows, many steps/conditional branches**, central tracking and error handling |

**A design you might come up with yourself**, "A produces to topic A, B consumes it and produces to B's state topic, A consumes that", is exactly **standard Choreography**.

#### 15.4.4 Compensation (compensating transaction)

- Runs in **reverse order (LIFO)** of the committed steps.
- Is a **reverse business action** (refund, cancel order, release seat), **not a rollback** of the database.
- Compensation **can fail too** → **retry with exponential backoff** → if it still fails, push to a **Dead Letter Queue (DLQ)** and alert a person. You need a **dashboard for stuck sagas**.
- Compensation must be **idempotent** (running twice = running once) and **retryable** (safe to run any number of times).
- You need a **timeout for each step**. The risk of a timeout: compensating a step that is in fact still running → handled in **Case 5** (15.4c).

#### 15.4.5 Outbox, delivery semantics, eventual consistency

- **Dual write problem:** writing the database and then `kafka.send()` are **two operations that are not atomic together**. The database commits, the app dies → **the event is lost**. The solution is the **Transactional Outbox** (see **Case 4**, diagram **15.12**).
- **Delivery semantics:** a message broker only guarantees **at-least-once** (it may deliver twice). At the business level we reach **effectively-once** with an **idempotent consumer** (see **Case 3**). Pure "exactly-once" between services practically does not exist.
- **Eventual consistency:** the services' data becomes consistent **after some time**, not immediately. The UI needs an intermediate state such as **"Processing…"**.
- **Saga in Booking:** reserve resource → initiate payment → success: confirm; failure: compensation (release seat). With Choreography, the diagram has **no separate "box"** for the Saga: the logic lives in the two consumers.

### 15.4b Choosing Orchestration or Choreography when you present

🎤 Choose **Choreography** when the flow is short and linear and you want to show **decoupling** (Booking ↔ Payment is a neat example). Choose **Orchestration** when there are many steps and branches and you need to see the state of the whole flow in one place. **What matters is stating the reason** for your choice.

*(Note: in the original this section was titled "Distributed lock & at the boundary", but its content is about Orchestration vs Choreography; the title has been corrected.)*

### 15.4c Race conditions in a Saga (8 common cases, each with the most widely used solution)

**In one sentence:** a race condition in a Saga is when the result is right or wrong depending on the **interleaving** of commits, messages and requests. Each step is a committed local transaction. The next step only runs when a message arrives. Between two commits, the data is already visible while the business outcome is not final.

💡 In Java, a race is two threads slipping in between the **read** and the **write** of a shared variable (`count++`). In a Saga, the "two threads" are **two sagas** (or a saga and a job, or a message delivered twice), and the "shared variable" is a seat, a balance, or an order's status. The race window is **much longer**, because it spans a message queue.

✅ **The rule for this section:** each case keeps only **one** solution, the **most common and most recommended** in practice. Alternatives are left out so you do not have to hesitate.

#### The setting used throughout

There is **exactly 1 seat left, A1**, priced at **150,000 VND**. Two customers, **An** and **Binh**, both press book. A Seat has three statuses: `AVAILABLE` → `RESERVED(holder=sagaId)` → `CONFIRMED`.

```
 Order          Seat            Payment          Order
 PENDING   →   RESERVED   →    CHARGED     →    CONFIRMED
   │              │               │                │
   └─ commit      └─ commit       └─ commit        └─ commit
        ▲               ▲               ▲
        └─ between commits: anyone can read the committed data,
           yet the saga may still fail and run compensation
```

#### The 8 cases at a glance (one solution each)

| # | Race condition | The one solution | Where it is stopped |
| - | --- | --- | --- |
| 1 | **Duplicate request** from the client (double click, retry) creates 2 sagas | **Idempotency-Key** + `UNIQUE` constraint | The API of the service that starts the saga |
| 2 | **Lost update / oversell** (2 sagas both read 1 seat left) | **Conditional UPDATE** (`WHERE status = 'AVAILABLE'`) | Seat's database |
| 3 | **Duplicate message** (at-least-once delivers twice) | **Idempotent Consumer** with an **Inbox table** | Consumer |
| 4 | **Dual write** (DB commits but the message is lost) | **Transactional Outbox** + **Debezium** | Producer |
| 5 | **Out-of-order / late reply** (Cancel arrives before Reserve, success arrives after the timeout) | **State machine guard** (conditional UPDATE by status) | Every handler |
| 6 | **Business dirty read** (acting on data from an unfinished saga) | **Semantic Lock** (status `PENDING`/`RESERVED`, act only when `CONFIRMED`) | Every reader/job |
| 7 | **Late compensation** (`Release` arrives after the seat belongs to another saga) | **Owner-conditioned compensation** (`WHERE holder = :sagaId`) | The compensation handler |
| 8 | **Concurrent commands on the same aggregate** (the user cancels just as Payment succeeds) | **Optimistic Locking** (`@Version`) | Aggregate (Order) |

---

#### Case 1: Duplicate request from the client

**Situation:** An presses "Book" twice, or the mobile app times out and **retries**. Two identical `POST /bookings` requests arrive. Without protection, the system creates **two orders and two sagas**, holding seats and charging twice.

```
 t1  POST /bookings (1st)   ──▶ creates order #1, starts saga #1
 t2  POST /bookings (2nd, retry)   ──▶ creates order #2, starts saga #2  ← 2 sagas for 1 intention
```

✅ **Solution: an Idempotency-Key.** The client generates a UUID for each booking intention and sends it in the `Idempotency-Key` header. The server stores the key in a table with a **`PRIMARY KEY`/`UNIQUE`** constraint **in the same transaction** that creates the order. The second request inserts the same key → 0 rows → the **stored response** is returned.

```java
@Transactional
public BookingResponse create(String idempotencyKey, CreateBooking req) {
    // INSERT ... ON CONFLICT (key) DO NOTHING  → returns the number of rows written
    if (idempotencyRepo.insertIfAbsent(idempotencyKey, hash(req)) == 0) {
        return idempotencyRepo.findResponse(idempotencyKey, hash(req)); // return the old result, start no new saga
    }
    Order order = orderRepo.save(Order.pending(req));
    outbox.add(new StartSaga(order.getId()));                // xem Case 4
    idempotencyRepo.saveResponse(idempotencyKey, response(order));
    return response(order);
}
```

⚠️ **Notes:**

- Why a **database UNIQUE constraint** rather than check-then-insert or Redis `SETNX`: when two requests arrive **at the same moment**, check-then-insert still races (TOCTOU). `UNIQUE` is atomic and sits **in the same transaction** as writing the order.
- The same `Idempotency-Key` with a **different payload** → return `422`. The first request is **still in progress** → return `409`, or `202` with an "in progress" status.
- Keys need a **TTL/cleanup** (for example 24–48 hours).

---

#### Case 2: Lost update / oversell (two sagas fight for the last seat)

**Situation:** the Seat Service **reads into the application and then writes back**:

```java
// ❌ read-then-write: TOCTOU
Seat seat = repo.findById("A1").orElseThrow();   // status = AVAILABLE
if (seat.getStatus() != AVAILABLE) throw new SoldOutException();
seat.setStatus(RESERVED);
seat.setHolder(sagaId);
repo.save(seat);
```

`findById` and `save` are in one transaction, but **the transactions of two sagas can still interleave**. With `READ COMMITTED`, An and Binh both read `AVAILABLE` before either has written.

```
 t1  An      reads A1 = AVAILABLE
 t2     Binh reads A1 = AVAILABLE
 t3  An   writes  RESERVED, holder=An
 t4  Binh writes  RESERVED, holder=Binh     ← overwrites An
 t5     Payment charges An; t6 Payment charges Binh     → 1 seat, 2 charges
```

✅ **Solution: a Conditional UPDATE** (an atomic check-and-set in **one SQL statement**). Checking the condition and writing happen **atomically** in the database.

```sql
UPDATE seat
SET    status = 'RESERVED', holder = :sagaId
WHERE  id = 'A1' AND status = 'AVAILABLE';
-- For stock kept as a quantity:
-- UPDATE stock SET quantity = quantity - :n WHERE sku = :sku AND quantity >= :n;
```

```java
@Modifying
@Query("update Seat s set s.status = 'RESERVED', s.holder = :sagaId " +
       "where s.id = :id and s.status = 'AVAILABLE'")
int reserveIfAvailable(String id, String sagaId);   // returns rows affected

// Handler
if (seatRepo.reserveIfAvailable("A1", cmd.sagaId()) == 0) {
    return SeatReserveFailed.soldOut(cmd.sagaId());  // the saga stops, Payment NOT called yet
}
```

💡 **Why it is correct:** when two `UPDATE`s hit the same row at once, **the second waits for the row lock**; after the first commits, it **re-evaluates** the `WHERE` and sees that `status` is no longer `AVAILABLE` → **0 rows affected**. The losing saga gets `0` and ends as `SOLD_OUT` at once, **before** calling Payment. (This is `READ COMMITTED`. At `REPEATABLE READ`, PostgreSQL raises error `40001` instead of returning 0 rows, so you must retry.)

⚠️ **Note:** always check **rows affected**. For **several seats in one booking** (multi-seat), run several `UPDATE`s in **one transaction** and roll back if any returns `0`.

---

#### Case 3: Duplicate message (at-least-once delivers twice)

**Situation:** Kafka delivers **at-least-once**. The consumer finishes `ReserveSeat` but crashes **before committing the offset** (or a rebalance happens) → the message is delivered again. If the consumer does not notice, the second run may repeat the side effect (charge again, send the email again).

✅ **Solution: an Idempotent Consumer with an Inbox table.** Write the `messageId` to an **inbox** table (`PRIMARY KEY`) **in the same local transaction** as the business change. The second delivery hits the existing key → skip it.

```sql
CREATE TABLE inbox (
  message_id   VARCHAR(100) PRIMARY KEY,   -- for example  sagaId + ":" + step
  processed_at TIMESTAMP NOT NULL
);
```

```java
@Transactional
public void on(ReserveSeat cmd) {
    // INSERT ... ON CONFLICT (message_id) DO NOTHING
    if (inboxRepo.insertIfAbsent(cmd.messageId()) == 0) return;          // already processed, skip
    int n = seatRepo.reserveIfAvailable(cmd.seatId(), cmd.sagaId());     // Case 2
    outbox.add(n == 1 ? new SeatReserved(cmd.sagaId())                   // Case 4
                      : SeatReserveFailed.soldOut(cmd.sagaId()));
}   // commit: inbox + seat + outbox together, and only then ack/commit the offset
```

⚠️ **Notes:**

- The inbox insert and the business change **must be in one transaction**. If they are separate, a crash in between breaks idempotency.
- **Idempotency does not pick the winner** between two customers (An and Binh have different `sagaId`s, and both messages are valid). That is the job of **Case 2**.
- The inbox needs time-based **cleanup/retention** (for example 7 days).
- The result: **at-least-once delivery + idempotent consumer = effectively-once**.

---

#### Case 4: Dual write (the DB commits but the message is lost)

**Situation:** the Seat Service commits `RESERVED` to the database and then calls `kafka.send(SeatReserved)`. The app dies **between the two** → the seat is `RESERVED` but **Payment never receives the message**. The saga hangs and the seat is held for nothing. The other way round, sending first and then failing to commit → a message about a change that **never happened**.

```
 WRONG (dual write): BEGIN; UPDATE seat ...; COMMIT;   then  kafka.send(event)   ← dies in between = event lost
```

✅ **Solution: Transactional Outbox + Debezium (CDC).** Write the event to an **outbox** table **in the same transaction** as the data change. Debezium reads the database's **WAL** and publishes to Kafka (with the **Outbox Event Router**).

```java
@Transactional
public void reserve(ReserveSeat cmd) {
    int n = seatRepo.reserveIfAvailable(cmd.seatId(), cmd.sagaId());  // business change
    String type = n == 1 ? "SeatReserved" : "SeatReserveFailed";      // do not ignore rows affected
    outboxRepo.save(new OutboxEvent(                                  // same transaction
        "seat-events", cmd.sagaId() /* aggregate id */, type, payload));
}   // both commit or both roll back
```

⚠️ **Notes:**

- Message **key = aggregate id** (for example `sagaId` or `orderId`) so that events of one aggregate go to **the same partition** and stay in order.
- Debezium delivers **at-least-once**, so consumers must be **idempotent** (Case 3). These two cases always go together.
- The outbox table needs regular cleanup.
- Debezium and the Outbox Event Router in detail: **15.21 and 15.22**; diagram: **15.12**.

---

#### Case 5: Out-of-order messages and late replies

Messages in a Saga are **not guaranteed to arrive in the order** things happened (retries, several topics, timeouts). Two common variants:

**5a. A late reply after a timeout.** Payment takes more than 30 seconds. The saga **times out** → the order becomes `CANCELLED` and the seat is released. Then `PaymentSucceeded` arrives. If the handler blindly moves the order to `CONFIRMED`, the customer **is charged for a cancelled ticket**.

**5b. Compensation arrives before the action.** `CancelSaga` reaches Seat **before** `ReserveSeat` (because of a retry or delay). There is nothing to release → it is ignored. Then `ReserveSeat` arrives and **holds a seat for a cancelled saga** → the seat is stuck forever.

✅ **Solution: a state machine guard.** Every status change is a **conditional UPDATE on the current status** (only valid transitions are allowed). A message that is not valid in the current state affects **0 rows** → treat it as "arrived late", and no data is damaged.

```
 PENDING ──▶ RESERVED ──▶ PAID ──▶ CONFIRMED
    │           │           │
    └───────────┴───────────┴──▶ CANCELLED      (CONFIRMED and CANCELLED are final states)
```

```sql
-- 5a. May only CONFIRM when PAID
UPDATE orders SET status = 'CONFIRMED' WHERE id = :id AND status = 'PAID';
```

```java
// 5a: PaymentSucceeded arrives late
int n = orderRepo.markPaid(orderId);        // UPDATE ... SET status='PAID' WHERE status = 'RESERVED'
if (n == 0) {                                // order already CANCELLED → do not confirm
    commands.send(new RefundPayment(orderId));   // run compensation: refund
}
```

```sql
-- 5b. The Seat Service keeps one status row per saga
-- Cancel (even when it arrives before Reserve) writes CANCELLED:
INSERT INTO saga_state(saga_id, state) VALUES (:id, 'CANCELLED')
ON CONFLICT (saga_id) DO UPDATE SET state = 'CANCELLED';

-- Reserve only runs if the saga is NOT cancelled:
INSERT INTO saga_state(saga_id, state) VALUES (:id, 'RESERVING')
ON CONFLICT (saga_id) DO NOTHING;           -- 0 rows if present (CANCELLED) → skip Reserve
```

⚠️ **Note:** using **partition key = aggregate id** to keep order within **one topic** is a necessary base, but **not enough** (timeouts and multiple topics still reorder things). The status guard is the real protection.

---

#### Case 6: Business dirty read

**Situation:** Payment has committed a charge of 150,000 VND to An. The "charged" message to Order is **slow**, and the order is still `PENDING`. A **ticketing job** sees "seat assigned to An, money charged" → prints the ticket and sends the email. Then a later step fails → compensation: refund, release the seat. An holds an email saying "you have a ticket", but the seat has gone back to stock.

```
 t1              Payment commits: An's balance -150k, order still PENDING
 t2        The ticketing job reads "charged"  → prints ticket, sends email  ← an action that cannot be taken back
 t3  A later step fails → compensation: refund + release seat
 t4        An has a "ticket confirmed" email, but the seat was released
```

💡 This is a **dirty read at the business level**. **The database's isolation level cannot catch it**, because Payment really did commit.

✅ **Solution: a Semantic Lock.** The status `PENDING` / `RESERVED` acts as a **semantic lock**: it marks "this data belongs to an unfinished saga and may be compensated". The rule for **every reader and every job**: take **irreversible actions** (issuing tickets, sending the final email, shipping) only when the status is **`CONFIRMED`**.

```
 AVAILABLE ────reserve──▶ RESERVED(saga-An) ──charge OK──▶ CONFIRMED
                                │
                                └── fail / expire ──▶ AVAILABLE

 Ticketing job:  sees RESERVED  → does NOT print, does NOT email
                 sees CONFIRMED → prints the ticket
```

```sql
SELECT id FROM orders WHERE status = 'CONFIRMED' AND ticket_issued = false;   -- the job only looks at CONFIRMED
```

⚠️ **Notes:**

- The semantic lock must be **released**: when the saga ends (`CONFIRMED`, or compensation returns it to `AVAILABLE`), or when a job **expires** it. The expiry job uses the same owner condition as **Case 7**.
- Order the steps as in **15.4.2**: compensable → pivot → retriable. Emails and ticketing are **retriable**, so they come **after** `CONFIRMED`.

---

#### Case 7 — Late compensation

**Situation:** An holds A1. An's payment fails → `ReleaseSeat(A1)` is sent. The message sits in the queue for a long time. Meanwhile the **expiry job** releases A1, and **Binh** reserves A1 and pays. Then An's old `ReleaseSeat` arrives. If the handler says "set `AVAILABLE`, clear the holder" **without asking who holds the seat**, it **wipes out Binh's seat**.

```
 t1  An holds A1                            status=RESERVED  holder=An
 t2  An's payment fails, sends Release(A1)  (message sits in the queue)
 t3  Expiry job releases An's seat          status=AVAILABLE
 t4  Binh reserves A1 and pays              status=CONFIRMED holder=Binh
 t5  An's Release arrives and runs          status=AVAILABLE holder=NULL   ← wipes Binh's ticket
```

✅ **Solution: owner-conditioned compensation.** Compensation always carries the `sagaId` and only takes effect if the seat **still belongs to that saga**.

```sql
UPDATE seat
SET    status = 'AVAILABLE', holder = NULL
WHERE  id = 'A1' AND holder = :sagaId AND status = 'RESERVED';
-- At t5: the holder is Binh → 0 rows affected → harmless
```

```java
@Transactional
public void on(ReleaseSeat cmd) {
    if (!inbox.tryInsert(cmd.messageId())) return;              // Case 3
    seatRepo.releaseIfHeldBy(cmd.seatId(), cmd.sagaId());      // 0 rows = no-op, do NOT throw
}
```

⚠️ **Notes:**

- **0 rows affected is a normal result** for compensation (already released, or the seat belongs to someone else). The handler **must not throw**, because that causes endless retries.
- **The expiry job uses the same condition** `holder = :sagaId`.
- Compensation is therefore **idempotent and safe when it arrives late**.

---

#### Case 8: Concurrent commands on the same aggregate

**Situation:** An presses **Cancel order** just as the `PaymentSucceeded` event reaches the Order Service. Both handlers read the order (`RESERVED`, `version = 5`) and decide from what they saw: one writes `CANCELLED`, the other writes `PAID`. The later write **overwrites** the earlier one, leaving the order in the wrong state.

```
 t1  Handler Cancel  reads the order (RESERVED, v5)
 t2  The Payment handler reads the order (RESERVED, v5)
 t3  Handler Cancel  writes CANCELLED, v6
 t4  The Payment handler writes PAID         ← overwrites CANCELLED if there is no version check
```

✅ **Solution: Optimistic Locking** (`@Version`). Each write checks that the `version` has not changed since it was read. The loser gets **0 rows / `OptimisticLockException`**, **re-reads** the order and **re-evaluates** with the state machine from **Case 5**.

```java
@Entity
public class Order {
    @Id  private String id;
    private String status;
    @Version private long version;      // Hibernate generates: WHERE id=? AND version=?
}

@Retryable(retryFor = OptimisticLockingFailureException.class, maxAttempts = 3,
           backoff = @Backoff(delay = 50))
@Transactional
public void on(PaymentSucceeded e) {
    Order o = orderRepo.findById(e.orderId()).orElseThrow();
    if (o.getStatus().equals("CANCELLED")) {          // re-read after losing → sees CANCELLED
        commands.send(new RefundPayment(o.getId()));  // compensation
        return;
    }
    o.markPaid();
}   // UPDATE ... SET status='PAID', version=6 WHERE id=? AND version=5
```

⚠️ **Notes:**

- **How it differs from Case 2:** Case 2 is **one simple check on one column** (is the seat still free), so it fits in a `WHERE`. Case 8 is a **read-modify-write over several fields of an aggregate**, so it uses `version` to ask "has anyone changed anything since I read it".
- **Why Optimistic and not Pessimistic:** conflicts are rare, and the steps of a saga are **separate** transactions, so a lock cannot be held across messages.
- **Limit the number of retries** (2–3), then push to a **DLQ**.
- The retry must wrap **the outside** of the transaction (each attempt is a new transaction). The surest way is to put `@Retryable` on the calling bean and `@Transactional` on the bean being called. The `@Retryable` above is from Spring Retry; **Spring Framework 7** has its own `@Retryable` in the core, with `maxRetries` instead of `maxAttempts`.

---

#### Common interview questions

Answer in this order: **conclusion → the seat A1 example → how to stop it → the price**.

**Q: How does a Saga differ from two-phase commit (2PC)?**

🎤 A Saga splits the work into **local transactions**. Each step commits by itself. If a step fails, **compensating transactions** run. 2PC holds locks and waits for everyone to **vote** before committing together: it has Isolation, but it locks resources across services and copes badly when one side does not answer. A Saga chooses **availability** and gives up **end-to-end Isolation**: it has only ACD. Race conditions are the consequence of that choice, and we handle them with countermeasures such as semantic locks.

**Q: Each service already has transactions, so where is the race?**

🎤 A local transaction is only correct for **one service at one commit**. The saga commits the seat in Seat, the money in Payment, and only then `CONFIRMED` in Order. Between those commits, other sagas can read the status, jobs can read the charge, and messages can be repeated or reordered. The race lives in the **gaps between commits**.

**Q: Two people buy the same seat. How would you design it?**

🎤 Seat uses a **conditional UPDATE** `WHERE status = 'AVAILABLE'` that sets `holder = sagaId`. A saga that gets `0 rows` ends as `SOLD_OUT` and does not call Payment. The change and the event are written in one transaction through the **Transactional Outbox**. Consumers have an **Inbox**, so a repeated message does not hold a second seat. `ReleaseSeat` matches only when `holder = sagaId`, and the expiry job uses the same condition. Emails and ticketing run only when `CONFIRMED`.

**Q: Does idempotency stop two people from buying the same seat?**

🎤 No. Idempotency stops **the same message from being processed twice**. Two customers have two different `sagaId`s, and both messages are valid. Picking the winner is the job of the conditional UPDATE.

**Q: Is a dirty read in a saga a database isolation problem?**

🎤 No. Payment really did commit. It is the business process that is unfinished. The remedy is a **semantic lock**: the status `PENDING`/`RESERVED` says "inside a saga", and irreversible actions run only when `CONFIRMED`.

**Q: What if compensation arrives late?**

🎤 Compensation carries the `sagaId` and runs `UPDATE ... WHERE holder = :sagaId`. If the seat already belongs to another saga, it gets `0 rows`, a no-op. Compensation must be **idempotent** and must not throw on `0 rows`.

**Q: How do you make a change and a message go together?**

🎤 The **Transactional Outbox**: write the event to an outbox table in the same transaction as the data, and Debezium publishes it to Kafka. If the relay dies, events are delayed, not lost. Delivery is at-least-once, so consumers must be idempotent.

**Q: Is there such a thing as exactly-once?**

🎤 At the broker level it is **at-least-once**. At the business level we reach **effectively-once** with an Inbox: record the `messageId` and change the data in **one transaction**.

**Q: Payment replies after the saga has timed out and cancelled the order. What then?**

🎤 The handler uses a **state machine guard**: it moves to `PAID` only if the current status allows it. If the order is already `CANCELLED`, it gets `0 rows` and the handler runs the `RefundPayment` compensation.

**Q: Do race conditions differ between Orchestration and Choreography?**

🎤 The data races are **the same**, because both commit step by step. Orchestration puts the "next step or compensate" decision in one place, so the order is easier to control. Choreography adds the risk that events reach services at different times. Both need an **Inbox, an Outbox, state machine guards and owner-conditioned compensation**.

### 15.5 Resilience

**Put a timeout on every external call.** A sensible scale:

```
Redis: 50–100ms  <  DB fallback: 2–3s  <  Gateway: 10–15s
```

A long Redis timeout **loses the benefit of failing fast**.

**Retry:**

- Only for **transient** errors.
- **Exponential backoff + jitter** (1s, 2s, 4s… + random) → avoids a **retry storm / thundering herd**.
- Together with an **Idempotency-Key**.
- ⚠️ **Do not retry automatically** when calling a **payment gateway** if you **do not know whether it charged** → **verify before retry** (ask for the transaction status first).

**Circuit Breaker:**

```
CLOSED  → (errors pass the threshold) →  OPEN  (blocks, returns fallback at once)
OPEN              → (wait time is over) → HALF-OPEN (tries a few requests)
HALF-OPEN → success: CLOSED | failure: OPEN
```

Use **Resilience4j** (replaces Hystrix). 🧪 Fallback: "The payment system is temporarily unavailable, please try again later", while the booking stays `PENDING`.

**Bulkhead:** isolate a **thread pool / connection pool** per dependency (a separate LB/pool for each service) so one failing dependency does not drag everything down.

**Dead Letter Queue (DLQ):** move messages that fail processing to a separate queue, avoiding a **"poison pill"** (1 broken message blocking a whole partition).

**Graceful degradation:**

| When... is down | Fallback |
| --- | --- |
| Redis | **Pessimistic DB** |
| Elasticsearch | **Aurora Reader** |
| Payment | **Circuit Breaker** |
| Kafka publish | Call an **internal API** / wait for a **scheduled job** |
| Reader | The LB switches to another Reader (needs **≥2 Readers**) |

**Health check:** an endpoint that checks DB/Redis/Kafka is only for the **LB and `readinessProbe`**. Do **not** use it for `livenessProbe`: a slow DB would make K8s restart pods en masse (see 33.4).

**Redis down ≠ "just slower":**

1. There are **2 kinds of failure** to catch: **key miss** (the script returns `-1`) and a **connection exception**.
2. Under high load, **every request falls through to the DB** → the connection pool runs out → **a real loss of availability** (partial outage). **Correctness** is still preserved by the DB lock.
3. The **return path** (`INCR`/`SREM`) needs a fallback too.

### 15.6 Observability

**The 3 pillars:**

- **Logs:** Splunk, OpenSearch, Datadog, Loki…
- **Metrics:** follow **RED**: **R**ate (requests/s), **E**rrors (error rate), **D**uration (latency).
- **Traces:** the path of 1 request through many services.

**Distributed tracing:**

- The **Trace ID** is created at the gateway; each service creates a **Span** (Span ID + Parent Span ID) → together they form the call tree.
- **Propagate** it through **HTTP headers** (W3C `traceparent`) and **Kafka message headers**.
- ⚠️ **Consumers must read the header themselves** and put it in the **MDC**, because **a ThreadLocal does not cross a message queue boundary by itself**.
- Tools: Jaeger, Zipkin, Datadog APM, AppDynamics.

🧪 **Example:** a user reports an error → take the `traceId` from the response (RFC 9457) → search logs/traces → see the chain `Gateway → Booking → Payment` and learn that Payment took 8s.

### 15.7 Debezium / CDC

**Debezium** is a **Kafka Connect source connector**. It runs in a **Kafka Connect cluster** and is **not a service you write**.

- Needs Postgres with `wal_level=logical` + the `REPLICATION` privilege.
- Reads the DB's **WAL** → produces **straight to a Kafka topic**.
- Snapshots, replication slots, the `op = c/u/d/r` event format, and why a stuck slot fills the disk: **15.21**.

**You must write the part that consumes Kafka → indexes Elasticsearch yourself** (a Consumer/Indexer service): parse the event (`op = c/u/d` = create/update/delete), map the document, call ES. Place it in the **Backend boundary**, **separate from the Search Service**, for single responsibility & independent scaling; a small team can merge it in as a background module.

**3 ways to sync into ES:**

1. **Dual write** (the app writes DB + ES): risks **mismatched data**.
2. **CDC with Debezium**: **recommended**, near real time, reads from the **source of truth**.
3. **Batch `@Scheduled`** by `updated_at`: simple, **slower to catch up**, needs a cursor.

**ES mapping:**

- **`keyword`:** exact match / filter / sort / aggregate, **not split into words** (searching "vietnam" does **not** find "Vietnam Airlines").
- **`text`:** tokenized, **fuzzy/full-text** search, with scoring.
- Use **both for one field** (`airline` text + `airline.keyword`). `date` for range queries.

**ES vs a Read Replica:** ES is strong at complex search/filter/aggregation. Downsides: one more system to operate, a CDC pipeline, **not suited to joins/transactions**, **eventual consistency**.

### 15.8 📊 A typical microservice architecture

```
 Client (web/mobile)
        │ HTTPS
        ▼
 ┌───────────────┐  auth, rate limit, routing, TLS
 │  API Gateway  │───────────────┐
 └──────┬────────┘               │
        │                        │
   ┌────▼─────┐   ┌─────────┐   ┌▼────────┐        ┌───────────────────┐
   │ Booking  │──▶│ Payment │   │ Search  │        │ Service           │ ← each service:
   │ service  │   │ service │   │ service │        │ Discovery /       │   own code, own DB,
   └──┬───────┘   └────┬────┘   └────┬────┘        │ Config Server     │   deployed independently
      │own DB          │own DB       │ES           └───────────────────┘
   ┌──▼───┐        ┌───▼──┐       ┌──▼──┐
   │ DB 1 │        │ DB 2 │       │ ES  │            Communication:  ──▶ REST/gRPC (synchronous)
   └──────┘        └──────┘       └─────┘                            ══▶ Kafka (asynchronous)
```

### 15.9 📊 Anti-pattern: shared database

```
 ✖ WRONG                                         ✔ RIGHT
 Booking ──┐                                      Booking ──▶ [DB Booking]
 Payment ──┼──▶ [ 1 shared DB ]                      │ API/event
 Search  ──┘     (JOINs across tables, cross FKs)   Payment ──▶ [DB Payment]
 ⇒ a schema change involves everyone; 1 service hogs  Search  ──▶ [ES] (synced through CDC)
   connections and the others slow down                 ⇒ each service owns its own data
```

### 15.10 📊 Sequence: Saga Choreography (ticket booking)

```
 Client     Booking              Kafka                 Payment
   │ POST /bookings (Idempotency-Key)
   │──────────▶│ reserve seat (conditional UPDATE), status=PENDING + outbox
   │◀──────────│ 201 {bookingId}
   │ initiate-payment ───────────────────────▶│ create payment, call Gateway
   │                                          │
   │          (user pays at Gateway ─▶ webhook ─▶ Payment)
   │                                          │──▶ publish "PaymentSucceeded" (via outbox)
   │          Booking ◀── consume (inbox: skip if duplicate)    ───│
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

### 15.12 📊 Transactional Outbox: solving the dual write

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

Debezium's Outbox Event Router in detail, and why the key must be the aggregate id: **15.22**. For the pair **Outbox (producer) + Inbox (consumer)** see **15.4c Case 3 and Case 4**.

### 15.13 📊 Circuit Breaker: the state machine

```
            errors pass the threshold (e.g. 50% of 10 reqs)
   ┌────────┐ ───────────────────────────────────▶ ┌────────┐
   │ CLOSED │   (requests pass through normally)   │  OPEN  │ (blocks AT ONCE, returns fallback, no downstream call)
   └───▲────┘                                      └──┬──▲──┘
       │                       wait time over (30s)   │  │ trial still fails
       │                                              ▼  │
       │ all trial requests OK                    ┌──────┴─────┐
       └──────────────────────────────────────────│ HALF-OPEN  │ (lets a few trial requests through)
                                                  └────────────┘
```

### 15.14 📊 Retry with exponential backoff + jitter

```
 No jitter (1000 synchronised clients):      With jitter (spread at random):
 t=1s  ▇▇▇▇▇▇▇▇▇▇ (1000 reqs at once)         t=1s   ▃▂▃▂▃▂▃▂
 t=2s  ▇▇▇▇▇▇▇▇▇▇                              t=2s   ▂▃▂▃▂▃▂▃     ← load is spread out
 t=4s  ▇▇▇▇▇▇▇▇▇▇  ⇒ retry storm                t=4s   ▂▂▃▂▂▃▂▂
 Formula:    delay = min(cap, base × 2^n) + random(0..jitter)
```

### 15.15 📊 Bulkhead: isolating resources

```
 WITHOUT a bulkhead:                            WITH a bulkhead:
 ┌──────────── 1 thread pool ─────────────┐     ┌── email pool (10) ─────┐ ┌─ payment API pool (20) ─┐
 │ external API hangs → takes ALL threads │     │ keeps running normally │ │ hangs → only this pool  │
 │ → email and everything else stops      │     └────────────────────────┘ └─────────────────────────┘
 └────────────────────────────────────────┘     (like watertight compartments: one is holed, the ship still floats)
```

### 15.16 📊 Distributed tracing: Trace and Span

```
 Trace ID = abc123  (crosses every service)
 │
 ├─ Span 1: Gateway           [██████████████████████████████] 320ms
 │   └─ Span 2: Booking       [  ██████████████████████      ] 250ms              (parent = span 1)
 │       ├─ Span 3: Redis     [    █                          ] 8ms
 │       └─ Span 4: Payment   [        █████████████████      ] 200ms  ◀───────────── bottleneck
 │           └─ Span 5: Ext. gateway [     ███████████████    ] 180ms
 Passing the Trace ID: HTTP header `traceparent`; Kafka: message header (the consumer reads it → and puts it in the MDC).
```

### 15.17 📊 Pipeline CDC: Postgres → Debezium → Kafka → ES

```
 ┌────────────┐ WAL (wal_level=logical)              ┌──────────────────────────┐   ┌────────┐   ┌──────────────────┐   ┌────────────┐
 │ PostgreSQL │ ─────────────────────────────────▶   │ Debezium (Kafka Connect) │──▶│ Kafka  │──▶│ Indexer          │──▶│Elasticsearch│
 │ (Aurora)   │  every INSERT/UPDATE/DELETE           │ source connector         │   │ topic  │   │ (you write this) │   │ (search)    │
 └────────────┘                                       └──────────────────────────┘   └────────┘   └──────────────────┘   └────────────┘
 The application does NOT write to ES directly ⇒ no mismatch from dual writes; near real-time delay (eventual).
```

### 15.18 Going further: Service Discovery, Config, API Gateway, Service Mesh

| Component | Role | Example |
| --- | --- | --- |
| **Service Discovery** | Services find each other without hardcoded IPs | Eureka, Consul, **K8s Service/DNS** |
| **Config Server** | Central configuration | Spring Cloud Config, K8s ConfigMap/Secret |
| **API Gateway** | The single way in: auth, rate limits, routing | Spring Cloud Gateway, Kong, AWS API Gateway |
| **BFF** (Backend For Frontend) | A gateway for each kind of client (web/mobile) that combines data |  |
| **Service Mesh** | Sidecars handle mTLS, retries and tracing between services **with no code changes** | Istio, Linkerd |

### 15.19 Going further: SLI / SLO / SLA

- **SLI** (Indicator): an actual measurement (e.g. % of requests < 200ms).
- **SLO** (Objective): an internal target (e.g. 99.9% of requests < 200ms).
- **SLA** (Agreement): a promise to customers + consequences if broken.
- **Error budget** = 100% − SLO (e.g. 99.9% → 0.1% of failures is "allowed", ≈ 43 minutes/month). Budget spent → reliability comes before new features.

| Availability | Allowed downtime / year | / month |
| --- | --- | --- |
| 99% | 3.65 days | 7.3 hours |
| 99.9% | 8.76 hours | 43.8 minutes |
| 99.99% | 52.6 minutes | 4.4 minutes |

### 15.20 Going further: DDD in brief

```
 Bounded Context "Booking"                          Bounded Context "Payment"
 ┌──────────────────────────┐                        ┌──────────────────────────┐
 │ Aggregate: Booking (root)│                        │ Aggregate: Payment (root)│
 │   ├ Entity: BookingSeat  │   referenced by ID     │   ├ Entity: Refund        │
 │   └ Value Object: Money  │ ─────────────────────▶ │   └ Value Object: Money   │
 └──────────────────────────┘   (no object held)      └──────────────────────────┘
```

- **Entity:** has an identity (id) and changes over time. **Value Object:** defined by its value, immutable (`Money`). **Aggregate:** a cluster of objects that is always consistent together, accessed **only through the Aggregate Root**; **each transaction changes only 1 aggregate**.

### 15.21 Debezium in depth

**The problem.** The Search service must not read Booking's DB. A job running `SELECT * WHERE updated_at > ?` every minute misses rows changed twice within that minute (it sees only the last state) and does not see `DELETE`s without a soft-delete column. A DB trigger that pushes to Kafka puts the publishing logic in the database, lengthens transactions, and still drifts when the trigger fails. A dual write from the application (write the DB, then call ES) can lose one side.

**Why read the WAL.** Postgres already writes every commit to the WAL for its own recovery and to feed replicas. Logical decoding reads that log as row changes (insert, update, delete), in commit order, without adding a second write path to business code. Debezium is a Kafka Connect connector that plays the role of that replication client. The short outline is in **15.7**.

**What you get once it runs.**

- Every commit on the chosen tables becomes an event on Kafka, including deletes.
- If the connector dies and comes back, it continues from the confirmed LSN without rescanning the whole table.
- Search, audit and the warehouse follow one stream of events; Booking does not call each of them.

What you do not get: it is near real time, not the same transaction as someone reading ES. A lag of a few hundred ms to a few seconds in ES is normal. If the connector stays down for long, the WAL cannot be removed.

**How it works.**

Physical replication sends disk pages. Logical replication sends "row A1, remaining from 1 to 0". Logical needs `wal_level=logical`, because the default WAL does not carry enough information to rebuild each column. Changing this setting requires a Postgres restart.

| Component | Role |
| --- | --- |
| Publication | The set of tables `pgoutput` may publish. Tables outside it produce no events |
| Replication slot | Remembers the LSN the connector has confirmed. All WAL after that LSN is **retained** |
| Kafka Connect | Runs the connector and stores its own offsets in an internal topic (`connect-offsets`), separate from the slot |

```
 COMMIT on the primary
      │
      ▼
 WAL (one stream for the whole instance, not per table)
      │  pgoutput decodes only the tables in the publication
      ▼
 Slot "booking_seat" is at LSN 1000
      │  Debezium pulls changes, writes to Kafka, then confirms LSN 2500
      ▼
 Postgres can delete WAL with LSN < 2500 if no other replica still needs it
```

The slot is created **before** the snapshot, so WAL produced while tables are being scanned is not lost. The default snapshot, `initial`, reads tables in a repeatable read transaction, emits each row with `op = "r"`, then switches to streaming. An event in the snapshot may also appear at the start of the stream. CDC consumers must tolerate duplicates (upsert by primary key, no blind inserts).

🧪 **A seat update.**

```json
{
  "op": "u",
  "before": {"id": "A1", "remaining": 1, "holder": null},
  "after":  {"id": "A1", "remaining": 0, "holder": "saga-An"},
  "source": {"db": "booking", "schema": "public", "table": "seat", "lsn": 24781920}
}
```

The example above needs `REPLICA IDENTITY FULL`. With `DEFAULT`, a `u` event has a **null** `before` unless the primary key changed, and a `d` event carries only the primary key. To get every column in `before` (an audit asking "what was the old price"), set `REPLICA IDENTITY FULL` on that table. With no key and identity `NOTHING`, an update/delete does not carry enough to know which row changed.

| `op` | When |
| --- | --- |
| `c` | insert |
| `u` | update |
| `d` | delete. `after` is null. A tombstone (key, null value) may follow so that log compaction forgets the key |
| `r` | a row read during the snapshot |

The default topic is `{topic.prefix}.{schema}.{table}`. WAL order is the order on the primary. Kafka only keeps order within a partition, so the message key must be the row's key (`A1`). Two different seats in two partitions is still correct.

⚠️ **The slot and the disk.** The WAL is one shared stream. If the publication contains only the `outbox` table, the connector only receives `outbox` events, but the slot still prevents removal of the WAL of **every** table until its LSN is confirmed. If the outbox is quiet while the `seat` table is written constantly, the connector receives no events, the slot does not advance, and the disk fills up. `heartbeat.interval.ms` makes the connector confirm the LSN even when its tables have no changes; if the heavy writes are in **another database** on the same server, you also need `heartbeat.action.query` to create a real change. The safety catch on the Postgres side is `max_slot_wal_keep_size` (better to lose a slot than fill the disk). If a connector is retired, drop its slot. Two connectors cannot share a slot: when one confirms, the other loses its position.

⚠️ **Snapshots of large tables.** `initial` holds the slot for the whole scan. A scan of several hours keeps several hours of WAL on disk. An outbox has no need to replay history: `snapshot.mode=no_data` (called `schema_only` in older versions) takes only the schema and then streams from the current LSN.

**What to learn next.**

- WAL and LSN: a byte pointer in the log, and why replicas and Debezium both rely on it.
- Logical and physical replication: how pages and rows differ, and what `wal_level` changes.
- Kafka Connect: source connectors, converters, SMTs, and the three internal topics offsets / configs / status. Here Debezium runs inside Connect rather than on its own.
- `REPLICA IDENTITY`: the content of `before` depends on it.
- Heartbeats and monitoring `pg_replication_slots` (LSN lag, amount of WAL retained).

🎤 **Q: How is Debezium different from a job scanning `updated_at`?** A scanning job sees the state at the moment it runs, missing intermediate updates and hard deletes. Debezium emits every commit in the WAL and marks where to continue with an LSN. In exchange you must watch the slot, or the primary's disk fills up.

### 15.22 The Outbox in depth

**The problem.** A Postgres transaction does not include Kafka. Both direct approaches break:

```
 A. COMMIT the seat, then kafka.send   → dies between the steps: the seat is held, Payment never finds out
 B. kafka.send first, then COMMIT       → sent, then the seat is rolled back: Payment charges for a seat that does not exist
```

2PC (XA) can commit a DB and another resource together, but it holds locks across both systems, leaves heuristic outcomes when the coordinator dies, and is heavy to operate. A Saga needs one reliable event after the seat commits, not two resources locked at the same time. A short diagram is in **15.12**.

**Why add an outbox table.** The outbox row and the seat row commit in **one** local transaction. The event becomes data. A relay reads that table and publishes. The relay only needs at-least-once: if it sends again, the consumer's inbox skips it. The "committed but lost the event" window is gone, and so are ghost events for transactions that rolled back.

**What you gain.**

- The seat and the intention to "tell Payment" live or die together.
- If the relay dies, the row is still in the table (polling) or still after the LSN (Debezium). Start it again and it continues, without the customer clicking again.
- A `SELECT` on the outbox table shows events not yet sent, useful for alerting on stuck sagas.

What you do not get: the customer has no synchronous confirmation that Payment has charged. It is still eventual consistency. An event may still arrive twice. Exactly once at the business level is the inbox (**13.23**), not the outbox. Nor does the outbox solve two people racing for one seat (**15.4c**).

**How it works.**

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

If the `UPDATE` affects 0 rows, the application rolls back. The outbox has no row, and Payment never sees a seat that was not really held.

There are two kinds of relay, with different pointers.

**Polling.** The pointer is the `published` column, updated by the service itself.

```sql
SELECT id, aggregatetype, aggregateid, type, payload
FROM outbox
WHERE published = false
ORDER BY seq          -- a BIGINT GENERATED ALWAYS AS IDENTITY column, NOT a UUID id
FOR UPDATE SKIP LOCKED
LIMIT 100;
```

`SKIP LOCKED` keeps two instances from taking the same row. Set `published = true` only after the send to Kafka succeeds.

```
 T1  reads the row, sends to Kafka, broker has written it
 T2  the process dies before UPDATE published=true
 T3  a new process reads the row again and sends it twice
```

Consumers must have an inbox. Several `SKIP LOCKED` workers can also send seats A1 and B2 ahead of an older A1 event if they are not on the same worker. For per-seat order use one thread per aggregate, or drop polling.

**Debezium Outbox Event Router.** The pointer is the slot's LSN, not the `published` column. So **do not update** outbox rows after sending; an update is pointless and produces yet another CDC event. The connector watches only the `outbox` table. The SMT `io.debezium.transforms.outbox.EventRouter` strips the `before/after/op` envelope and emits the business event.

| Column | On Kafka |
| --- | --- |
| `aggregatetype` | The topic. `outbox.event.seat` by default; the configuration below changes it to `seat` |
| `aggregateid` | The key. Every event for seat A1 goes to one partition |
| `payload` | Value |
| `type` | The header `eventType=SeatReserved` (must be declared in `additional.placement`) to choose a handler before parsing the body |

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

Use `no_data` so that enabling the connector does not replay every row already in the table. Those rows were already published or belong to the old relay; they are not a snapshot of seat state. Delete rows to keep the table from growing: set `tombstones.on.delete=false`, because a delete is housekeeping, not "the seat is gone". The router ignores deletes. Writers may only insert. An update on the outbox is a bug.

```
 One transaction: seat + outbox
        │ WAL
        ▼
 Slot booking_outbox
        │ EventRouter
        ▼
 topic seat, key=A1, header SeatReserved
        │
        ▼
 Payment: INSERT inbox(saga-An:SeatReserved) + charge, in one transaction
```

🧪 **Why the key is `A1` and not the outbox row's UUID.** `SeatReserved` and then `SeatReleased` for the same seat must arrive in order. A UUID per row hashes to different partitions, so `Released` could arrive first. `aggregateid=A1` keeps them in one partition. Within one DB transaction, Debezium keeps the order of that transaction's outbox rows on the same partition.

| Relay | Choose it when | The price |
| --- | --- | --- |
| Polling | No Connect yet, a few dozen events/second, one service | You write the retries, order is easily broken, there is a sent-but-not-marked window |
| Debezium router | You already run Connect, have many event types, need order per aggregate | Slots, WAL, heartbeats when the outbox is quiet (**15.21**) |

**What to learn next.**

- Transactional outbox (Chris Richardson, microservices.io): the original article on the pattern, including why not to use 2PC for every event.
- Inbox and unique keys: the mandatory partner of at-least-once. **13.23**.
- `FOR UPDATE SKIP LOCKED`: lock rows without waiting for rows someone else has locked. You also meet it when taking jobs from a SQL queue.
- Partition keys per aggregate: connects to Kafka's ordering rule in **13.1**.
- Cleaning the outbox table: delete published rows, or the table grows forever and an accidental snapshot replays the entire history.
- Saga choreography (**15.10**): without an outbox, choreography loses events midway and has no compensating transaction to run.

🎤 **Q: With the outbox committed together with the DB, can events still be lost?** Not in the window between the DB and Kafka: the row is already in the table or in the WAL. They are lost if nobody runs the relay, or if the slot is dropped. Arriving twice at the consumer still happens. Once at the business level is the inbox's job.

Sources for 13.20–13.24 and 15.21–15.22: [Kafka design](https://kafka.apache.org/38/design/design/) (page cache, `sendfile`, idempotent producer), [KIP-98](https://cwiki.apache.org/confluence/display/KAFKA/KIP-98+-+Exactly+Once+Delivery+and+Transactional+Messaging), [Avro specification, Schema Resolution](https://avro.apache.org/docs/1.12.0/specification/), [Confluent Avro serializer](https://docs.confluent.io/platform/current/schema-registry/fundamentals/serdes-develop/serdes-avro.html) (magic byte + schema id), [Debezium PostgreSQL](https://debezium.io/documentation/reference/stable/connectors/postgresql.html), [Debezium Outbox Event Router](https://debezium.io/documentation/reference/stable/transformations/outbox-event-router.html).

### 15.23 Updates and further notes

**OpenTelemetry is the common standard** for traces, metrics and logs. Apps emit data over OTLP, and the backend (Jaeger, Tempo, Prometheus, Datadog…) can be swapped without code changes. `traceparent` is the W3C standard header that links traces across services.

**Retry is built into Spring Framework 7** (Spring Boot 4):

```java
@Retryable(includes = TransientDataAccessException.class,
           maxRetries = 3, delay = 200, multiplier = 2, jitter = 50)
public Seat reserve(long seatId) { … }      // at most 4 calls: 1 first attempt + 3 retries
```

Enable it with `@EnableResilientMethods`. Note that `maxRetries` counts the **retries**, while Spring Retry's `maxAttempts` counts the **total** calls.

**`Idempotency-Key` is still an IETF draft**, not an RFC. The draft recommends: missing key → `400`, same key with different content → `422`, first request still running → `409`.
