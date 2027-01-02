---
number: 15
title: Microservice, REST, Saga, Resilience, Observability, CDC
core: "When you split an app into services, a simple method call becomes a call over the network. It can be slow, get lost, or come twice. Almost every pattern in this chapter exists because of these three problems."
ideas:
- "Every call to another system needs a **timeout**, a retry that **waits longer each time (backoff + jitter)**, and a **circuit breaker**. Retry only what you may safely do twice."
- "A **Saga** replaces one big transaction with many small steps. Each step has an undo step. But a Saga **has no isolation**: others can see the half-finished work."
- "The **Outbox** saves the data and the event together. The **Inbox** throws away messages that come twice."
- "Three signals: **metrics** tell you something is wrong, **traces** tell you where, **logs** tell you why."
quiz:
- q: "Choreography or Orchestration?"
  a: "Choreography: a short flow with few services. Orchestration: many steps and branches, and you want to see the whole flow in one place."
- q: "Why an outbox instead of saving to the DB and then sending to Kafka?"
  a: "The database and Kafka do not share a transaction. If the app dies between the two, the event is lost, or there is an event for something that never happened. An outbox writes both in one DB transaction."
- q: "With an outbox, are duplicates gone?"
  a: "No. The relay can send the event, die before it writes \"sent\", and send it again. The consumer must still be idempotent."
- q: "Should a liveness probe check the DB?"
  a: "No. If the DB is slow, all pods would restart at the same time. Checking the DB belongs in readiness, and even there, think twice."
- q: "What does retrying without jitter cause?"
  a: "All clients failed at the same time, so they all try again at the same time. The service gets wave after wave and cannot recover."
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

- By **business area** (in DDD: a **Bounded Context**).
- What belongs together stays together (**high cohesion**). Services know little about each other (**low coupling**).
- **Each service has its own database.** Everybody else must **ask through its API**.

**Common mistakes:**

- Splitting **by technical job** (`UserService`, `ValidationService`…).
- Making the services **too small** (nano-services).
- **Two services secretly use the same database.** Then they are not really separate.

**What goes wrong when services share a DB or Redis:**

1. **One bad service slows down all the others** (noisy neighbour): it takes the connections and the locks.
2. To change a table, you must ask every team. So you can **no longer deploy alone**.
3. It is tempting to write **one ACID transaction over several services**. Later, when you want to split, this hurts, and only then do you learn that you need a Saga.
4. You cannot **make one service bigger alone**, or choose the best database for each one (**polyglot persistence**).
5. **Security:** everybody uses the same password. If it gets out, the table `payments` is open too.
6. Secret data and normal data get the **same backup and the same rules**.
7. **In a shared Redis, one service can push out the keys of another** when the memory is full.
8. **Tests get heavy:** you need the tables of other services too.
   → **With a shared DB you have built a monolith again, only in the database.**

**No foreign key between two databases.** `payments.booking_id` is only a number that you trust. To join the data, **call the API and put it together** in a BFF or a read model. The booking may be gone while the payment is still there (an **orphan**). Your code and your events must take care of that.

### 15.2 REST API

**A URL names a thing (a noun):**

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
| **URI** (`/v1/orders`) | Easy to see and to route. Banks often use it |
| **Header** | Clean URLs, but harder to test |
| **Query param** | People forget it easily |

**Idempotency:** you may call GET, PUT and DELETE many times, and the result is the same as calling once. **POST is different**: two calls make two things. **PATCH** can be different too (for example "add 1"). So the client sends an **`Idempotency-Key`** (a UUID). The server stores the key with the result. If the key comes again, it **returns the old result**. A `UNIQUE` rule in the DB is the last guard.

**Errors:**

- Use **the right HTTP status:** 400 (bad request), 401 (who are you?), 403 (you may not), 404 (not found), 409 (conflict), 422 (I understand, but the business says no), 500 (our mistake).
- ❌ **Never** return `200` with `success:false`.
- The body follows **RFC 9457** (Problem Details, which replaced RFC 7807 in 2023), `Content-Type: application/problem+json`:

```json
{"type":"/errors/out-of-stock","title":"Out of stock","status":409,"detail":"Seat 12A is already held","traceId":"abc123"}
```

**Pagination:**

| | Offset | Cursor |
| --- | --- | --- |
| Form | `?offset=100&limit=20` | `?cursor=<token>&limit=20` |
| Good | Simple | **Nothing jumps around**, and it stays fast with a lot of data |
| Bad | If rows are added or deleted, you see some twice or miss some. **Slow on far pages** | You cannot jump to page 50 |

- Always set a **default and a maximum** for `limit`.

### 15.3 Sync vs Async

- **Sync (REST):** when you need the answer **now**. But both sides must be up at the same time. And if one is slow, **the trouble spreads** to all who wait for it, unless you have a circuit breaker.
- **Async (Kafka):** the other side can be slow or even down. It reads the message later.
  - **Event Notification:** the event has **only an id**. The reader **calls you back** for the data. Small message, one more call.
  - **Event-Carried State Transfer:** the event **has all the data**. Fewer calls, but you must be careful when you **change its schema**.

### 15.4 Data consistency: Saga, Outbox, Eventual Consistency

#### 15.4.1 The problem: services cannot share one transaction

Every service has its **own database**. So you cannot put Order, Seat and Payment into one `BEGIN ... COMMIT`. There is a way to commit several databases together, two-phase commit (**2PC / XA**). But it holds locks in all of them, it is slow, and if one side does not answer, everybody waits. So people usually use a **Saga**.

> **Saga** = a chain of **small transactions**. Each step **commits** in its own service. If a later step fails, the Saga runs an **undo step (compensating transaction)** for every step that was already done.

💡 **A Saga has A, C and D, but no I.** Each small step is a real transaction. But there is **no Isolation for the whole chain**: as soon as one step commits, everybody can see it, although the Saga is not finished. All the problems in section **15.4c** come from this.

🧪 **Our example: booking a ticket** (we use it in the whole section):

| Step | What is saved | How to undo it if a later step fails |
| --- | --- | --- |
| 1. Order | Create the order as `PENDING` | `CancelOrder` |
| 2. Seat | `ReserveSeat` (seat `AVAILABLE` → `RESERVED`) | `ReleaseSeat` |
| 3. Payment | `ChargePayment` (charge 150,000 VND) | `RefundPayment` |
| 4. Order | `ConfirmOrder` (`CONFIRMED`) | No later step |

#### 15.4.2 Three kinds of steps (they decide the order)

| Kind | Meaning | Example |
| --- | --- | --- |
| **Compensable transaction** | You can undo it | `ReserveSeat`, `CreateOrder` |
| **Pivot transaction** | The point of no return. After it, the Saga must go on to the end | `ChargePayment` |
| **Retriable transaction** | Comes after the pivot. You **try it again until it works**. No undo needed | `ConfirmOrder`, sending the email, making the ticket |

✅ **The order:** steps you can undo come **first**. Then the pivot. Steps you cannot undo come **last**.

#### 15.4.3 Two styles of Saga: Choreography and Orchestration

**Choreography** works like dancers who know their steps. Each service **hears an event**, does its part, and **sends the next event** (through Kafka). Nobody is the boss.

- ✅ No single point that can stop everything (**SPOF**). Services know little about each other. Want to add Notification? Just **add one consumer**. Payment does not change.
- ❌ Nobody can see the **whole flow**, because it is spread over many services. It is hard to test and to debug. And topics can start to run in a **circle**.
- 💡 So add a small service that only **writes down what happened** (a saga log). It gives no orders.

**Orchestration** works like an orchestra with a conductor. The **orchestrator** calls each step and decides what comes next, or what to undo. It keeps the **state of the Saga** in **its own database** (a cache is not safe enough). It **writes down the state before each call**, so after a crash it knows where to go on.

- ✅ The logic is **in one place**. Easy to follow, easy to test.
- ❌ One more service to run. A new step means **changing the orchestrator**. And it must not learn all the business rules, or it becomes a **God object**. It should only lead. The rules stay in each service.

| | Choreography | Orchestration |
| --- | --- | --- |
| Who decides the next step | Each service itself | The orchestrator |
| Do they know each other? | Little (only events) | More (the orchestrator knows all services) |
| Seeing the whole flow | Hard | Easy |
| To add a step | Add a consumer. Nothing else changes | Change the orchestrator |
| Good for | **Simple flows with few services** (2–4 steps), or one event for many listeners | **Long flows with many steps and branches**, when you want to see everything in one place |

Maybe you already thought of this: "A sends to topic A. B reads it and sends to topic B. A reads that." This is exactly **Choreography**.

#### 15.4.4 The undo step (compensation)

- Undo in the **opposite order**: the last step first (LIFO).
- It is a **new business action** (give the money back, cancel the order, free the seat). It is **not a database rollback**.
- **The undo can fail too.** Try again, and wait longer each time. Still not working? Put it in a **Dead Letter Queue (DLQ)** and call a person. You need a **screen that shows Sagas that are stuck**.
- It must be **idempotent**: doing it twice gives the same result as doing it once.
- **Every step needs a timeout.** But be careful: you undo a step because it was slow, and then it finishes after all. See **Case 5** (15.4c).

#### 15.4.5 Outbox, delivery semantics, eventual consistency

- **Dual write problem:** you save to the database, then you call `kafka.send()`. These are **two separate things**. The app dies in between, and **the event is lost**. The answer is the **Transactional Outbox** (**Case 4**, picture in **15.12**).
- **How often does a message come?** Kafka promises only **at least once**, so sometimes twice. We make the work **idempotent** (**Case 3**), and then it has the effect of once (**effectively-once**). A real "exactly once" between services does not exist.
- **Eventual consistency:** the services do not agree at every moment, but **after a short time** they do. So the screen needs a word for the time in between, such as **"Processing…"**.
- **The Saga when you book:** hold the seat, start the payment. It worked? Confirm. It failed? Free the seat. With Choreography there is **no box called "Saga"** in your picture. The logic is inside the two consumers.

### 15.4b Orchestration or Choreography: what to say in the interview

🎤 "This flow is short, Booking and Payment, so I choose **Choreography**. The services stay separate. If there were many steps and branches, I would choose **Orchestration**, to see the whole flow in one place." **The reason is more important than the choice.**

*(Note: in the original this section was titled "Distributed lock & at the boundary", but its content is about Orchestration vs Choreography; the title has been corrected.)*

### 15.4c Race conditions in a Saga (8 common cases, one good solution for each)

**In one sentence:** the result is right or wrong depending on **who comes first**. Each step of a Saga is saved at once. The next step runs only when a message arrives. In between, everybody can already see the data, although nothing is final.

💡 You know this from Java: two threads do `count++`, and one comes in between the **read** and the **write** of the other. In a Saga, the "threads" are **two Sagas** (or a Saga and a job, or one message that comes twice). The "variable" is a seat, some money, or the status of an order. And the gap is **much longer**, because a message has to travel.

✅ **In this section each case has only one solution:** the one that **most people use**. So you do not have to choose.

#### Our story

There is **exactly 1 seat left: A1**. It costs **150,000 VND**. Two customers, **An** and **Binh**, both press "Book". A seat can be `AVAILABLE`, then `RESERVED(holder=sagaId)`, then `CONFIRMED`.

```
 Order          Seat            Payment          Order
 PENDING   →   RESERVED   →    CHARGED     →    CONFIRMED
   │              │               │                │
   └─ commit      └─ commit       └─ commit        └─ commit
        ▲               ▲               ▲
        └─ between commits: anyone can read the committed data,
           yet the saga may still fail and run compensation
```

#### All 8 cases at a glance

| # | Race condition | The one solution | Where it is stopped |
| - | --- | --- | --- |
| 1 | **The client sends the request twice** (double click, retry), and you get 2 Sagas | **Idempotency-Key** + `UNIQUE` | The API of the first service |
| 2 | **One seat is sold twice** (2 Sagas both read "1 left") | **Conditional UPDATE** (`WHERE status = 'AVAILABLE'`) | The database of Seat |
| 3 | **A message comes twice** (at-least-once) | **Idempotent Consumer** with an **Inbox table** | The consumer |
| 4 | **Saved in the DB, but the message is lost** (dual write) | **Transactional Outbox** + **Debezium** | The producer |
| 5 | **Messages come in the wrong order, or too late** (Cancel before Reserve, "paid" after the timeout) | **State machine guard** (UPDATE only if the status allows it) | Every handler |
| 6 | **Somebody uses data of a Saga that is not finished** | **Semantic Lock** (act only when `CONFIRMED`, not when `PENDING`/`RESERVED`) | Every reader and job |
| 7 | **The undo comes too late** (`Release` arrives when the seat already belongs to somebody else) | **Check the owner** (`WHERE holder = :sagaId`) | The undo handler |
| 8 | **Two commands for one order at the same time** (the user cancels while the payment arrives) | **Optimistic Locking** (`@Version`) | The Order |

---

#### Case 1: The client sends the request twice

**What happens:** An presses "Book" twice. Or the app gets no answer and **tries again**. Two identical `POST /bookings` arrive. Without protection you get **two orders and two Sagas**, and An pays twice.

```
 t1  POST /bookings (1st)   ──▶ creates order #1, starts saga #1
 t2  POST /bookings (2nd, retry)   ──▶ creates order #2, starts saga #2  ← 2 sagas for 1 intention
```

✅ **Solution: an Idempotency-Key.** For each booking, the client creates a UUID and sends it in the header `Idempotency-Key`. The server saves the key in a table with a **`PRIMARY KEY`/`UNIQUE`** rule, **in the same transaction** as the order. The second request tries to save the same key and changes 0 rows. So it gets **the saved answer**.

```java
@Transactional
public BookingResponse create(String idempotencyKey, CreateBooking req) {
    // INSERT ... ON CONFLICT (key) DO NOTHING  → returns the number of rows written
    if (idempotencyRepo.insertIfAbsent(idempotencyKey, hash(req)) == 0) {
        return idempotencyRepo.findResponse(idempotencyKey, hash(req)); // return the old result, start no new saga
    }
    Order order = orderRepo.save(Order.pending(req));
    outbox.add(new StartSaga(order.getId()));                // see Case 4
    idempotencyRepo.saveResponse(idempotencyKey, response(order));
    return response(order);
}
```

⚠️ **Notes:**

- **Why a `UNIQUE` rule, and not "look first, then insert", or Redis `SETNX`?** Two requests can come **at the same moment**, and both see "not there". `UNIQUE` is one single step, and it is **in the same transaction** as the order.
- Same `Idempotency-Key`, **different content**: answer `422`. The first request is **still running**: answer `409`, or `202` with "in progress".
- Delete old keys after some time (for example 24–48 hours).

---

#### Case 2: One seat is sold twice

**What happens:** the Seat Service **reads the seat, decides in Java, and then writes**:

```java
// ❌ read-then-write: TOCTOU
Seat seat = repo.findById("A1").orElseThrow();   // status = AVAILABLE
if (seat.getStatus() != AVAILABLE) throw new SoldOutException();
seat.setStatus(RESERVED);
seat.setHolder(sagaId);
repo.save(seat);
```

`findById` and `save` are in one transaction. But **two transactions can still run at the same time**. With `READ COMMITTED`, An and Binh both read `AVAILABLE` before one of them has written.

```
 t1  An      reads A1 = AVAILABLE
 t2     Binh reads A1 = AVAILABLE
 t3  An   writes  RESERVED, holder=An
 t4  Binh writes  RESERVED, holder=Binh     ← overwrites An
 t5     Payment charges An; t6 Payment charges Binh     → 1 seat, 2 charges
```

✅ **Solution: a conditional UPDATE.** Ask and write in **one SQL statement**. Nobody can come in between.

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

💡 **Why it works:** two `UPDATE`s want the same row, so **the second one waits**. When the first has committed, the database **checks the `WHERE` again**. The `status` is not `AVAILABLE` any more, so **0 rows** change. The losing Saga gets `0` and stops with `SOLD_OUT`, **before** anybody pays. (This is `READ COMMITTED`. At `REPEATABLE READ`, PostgreSQL gives error `40001` instead, and you must try again.)

⚠️ **Always look at how many rows changed.** Several seats in one booking? Put all `UPDATE`s in **one transaction**. If one of them returns `0`, roll back everything.

---

#### Case 3: A message comes twice

**What happens:** the consumer finishes `ReserveSeat` and dies **before it commits the offset** (or there is a rebalance). Kafka sends the message again. If the consumer does not notice, it does the work again: a second payment, a second email.

✅ **Solution: an Inbox table.** Save the `messageId` in the table **inbox** (`PRIMARY KEY`), **in the same transaction** as the real work. When the message comes again, the id is already there. Skip it.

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

- The inbox and the real work **must be in one transaction**. If not, a crash in between breaks it.
- **The inbox does not choose between two customers.** An and Binh have different `sagaId`s, and both messages are fine. That is **Case 2**.
- Delete old rows after some time (for example 7 days).
- **The message comes at least once + the consumer skips doubles = the effect of exactly once.**

---

#### Case 4: Saved in the DB, but the message is lost

**What happens:** the Seat Service saves `RESERVED`. Then it calls `kafka.send(SeatReserved)`. The app dies **between the two**. The seat is `RESERVED`, but **Payment never hears about it**. The Saga hangs, and nobody can buy the seat. The other way round is bad too: you send first, and then the commit fails. Now there is a message about something that **never happened**.

```
 WRONG (dual write): BEGIN; UPDATE seat ...; COMMIT;   then  kafka.send(event)   ← dies in between = event lost
```

✅ **Solution: Transactional Outbox + Debezium (CDC).** Save the event in a table called **outbox**, **in the same transaction** as the seat. Debezium reads the log of the database (**WAL**) and sends the event to Kafka (with the **Outbox Event Router**).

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

- Message **key = aggregate id** (for example `sagaId` or `orderId`). Then all events of one order are in **one partition**, in the right order.
- Debezium can send an event twice. So the consumer needs an **inbox** (Case 3). These two always go together.
- The outbox table needs regular cleanup.
- More about Debezium and the Event Router: **15.21 and 15.22**. The picture: **15.12**.

---

#### Case 5: Messages come in the wrong order, or too late

In a Saga, messages **do not always arrive in the order** in which things happened. Two common cases:

**5a. The answer comes after the timeout.** Payment needs more than 30 seconds. The Saga **gives up**, the order is `CANCELLED`, the seat is free again. Then `PaymentSucceeded` arrives. If your code just sets the order to `CONFIRMED`, the customer **has paid for a cancelled ticket**.

**5b. The undo comes before the action.** `CancelSaga` reaches Seat **before** `ReserveSeat`. There is nothing to free, so nothing happens. Then `ReserveSeat` arrives and **holds a seat for a Saga that is already cancelled**. Nobody will ever free it.

✅ **Solution: a state machine guard.** Write down which changes are allowed (for example `PENDING` to `PAID`). Every change is an UPDATE **that also checks the old status**. A message that does not fit changes **0 rows**. Then you know: it came too late. Nothing is broken.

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

⚠️ Using the **aggregate id as the key** keeps the order inside **one topic**. You need that, but it is **not enough**: there are timeouts, and there are several topics. Checking the status is the real protection.

---

#### Case 6: Somebody uses data of an unfinished Saga

**What happens:** Payment took 150,000 VND from An. The message to Order is **slow**, so the order is still `PENDING`. A **ticket job** looks at the data: the seat belongs to An, the money is paid. It prints the ticket and sends the email. Then a later step fails, and everything is undone: money back, seat free. Now An has an email that says "you have a ticket", but the seat is on sale again.

```
 t1              Payment commits: An's balance -150k, order still PENDING
 t2        The ticketing job reads "charged"  → prints ticket, sends email  ← an action that cannot be taken back
 t3  A later step fails → compensation: refund + release seat
 t4        An has a "ticket confirmed" email, but the seat was released
```

💡 This is a dirty read, but **in the business, not in the database**. **No isolation level can stop it**, because Payment really did commit.

✅ **Solution: a Semantic Lock.** The status itself is the lock. `PENDING` or `RESERVED` means: "careful, this is not finished and can still be undone". The rule for **every reader and every job**: do things you **cannot take back** (make the ticket, send the last email, ship the goods) only when the status is **`CONFIRMED`**.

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

- This lock must **end** some time. Either the Saga finishes (`CONFIRMED`, or back to `AVAILABLE`), or a job **frees it after a while**. That job must check the owner too, as in **Case 7**.
- Remember the order from **15.4.2**. The email and the ticket cannot be undone, so they come **after** `CONFIRMED`.

---

#### Case 7: The undo comes too late

**What happens:** An holds A1, but An's payment fails. `ReleaseSeat(A1)` is sent, and it waits in the queue for a long time. Meanwhile the **expiry job** frees A1. **Binh** takes the seat and pays. Now An's old `ReleaseSeat` arrives. If the code says "free the seat" **and does not ask whose seat it is**, **Binh loses the seat**.

```
 t1  An holds A1                            status=RESERVED  holder=An
 t2  An's payment fails, sends Release(A1)  (message sits in the queue)
 t3  Expiry job releases An's seat          status=AVAILABLE
 t4  Binh reserves A1 and pays              status=CONFIRMED holder=Binh
 t5  An's Release arrives and runs          status=AVAILABLE holder=NULL   ← wipes Binh's ticket
```

✅ **Solution: check the owner.** The undo message always carries its `sagaId`. It works only if the seat **still belongs to this Saga**.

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

- **0 rows is normal here.** The seat is already free, or it belongs to somebody else. **Do not throw an error**, or the message comes back for ever.
- **The expiry job checks** `holder = :sagaId` too.
- Now the undo is safe, even when it comes late or twice.

---

#### Case 8: Two commands for one order at the same time

**What happens:** An presses **Cancel**, and at the same moment `PaymentSucceeded` arrives. Both handlers read the order (`RESERVED`, `version = 5`). One writes `CANCELLED`, the other writes `PAID`. The second write **covers** the first. The order is now wrong.

```
 t1  Handler Cancel  reads the order (RESERVED, v5)
 t2  The Payment handler reads the order (RESERVED, v5)
 t3  Handler Cancel  writes CANCELLED, v6
 t4  The Payment handler writes PAID         ← overwrites CANCELLED if there is no version check
```

✅ **Solution: Optimistic Locking** (`@Version`). Each write checks: is the `version` still the same as when I read it? The loser gets **0 rows / `OptimisticLockException`**. It **reads the order again** and **decides again**, with the rules of **Case 5**.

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

- **What is the difference to Case 2?** There you check **one simple thing** (is the seat free?), so it fits in a `WHERE`. Here you read several fields, think, and write. So you ask with `version`: "did anybody change anything since I read it?"
- **Why not a pessimistic lock?** This rarely happens. And the steps of a Saga are **separate** transactions, so you cannot hold a lock from one message to the next.
- **Try again only 2–3 times.** Then send it to a **DLQ**.
- The retry must be **outside** the transaction, because each try needs a new one. Safest: `@Retryable` on the bean that calls, and `@Transactional` on the bean that is called. The `@Retryable` above is from Spring Retry. **Spring Framework 7** has its own, with `maxRetries` instead of `maxAttempts`.

---

#### Questions you will hear in the interview

Answer in this order: **the short answer, the example with seat A1, how to stop it, what it costs**.

**Q: How does a Saga differ from two-phase commit (2PC)?**

🎤 "A Saga is a chain of **small transactions**. Each one commits alone. If one fails, I run the **undo steps**. In 2PC, everybody holds locks and **votes**, and then all commit together. That gives Isolation. But if one side does not answer, everybody waits. A Saga keeps the system **running**, and the price is that it has **no Isolation**. So I have to handle the race conditions myself, for example with a semantic lock."

**Q: Each service already has transactions. So where is the race?**

🎤 "A transaction is right only **inside one service**. Seat commits, then Payment commits, and only then the order becomes `CONFIRMED`. **Between these commits** other Sagas can read the seat, jobs can see the payment, and messages can come twice or in the wrong order. That is where the race is."

**Q: Two people buy the same seat. How would you design it?**

🎤 "I use one **conditional UPDATE**: `WHERE status = 'AVAILABLE'`, and it sets `holder = sagaId`. Whoever gets `0 rows` stops with `SOLD_OUT` and never pays. I save the seat and the event together with the **Transactional Outbox**. The consumer has an **Inbox**, so a message that comes twice does nothing. `ReleaseSeat` works only when `holder = sagaId`, and the expiry job checks the same. And I send the ticket only when the order is `CONFIRMED`."

**Q: Does idempotency stop two people from buying the same seat?**

🎤 "No. Idempotency stops **the same message from working twice**. Two customers have two different `sagaId`s, and both messages are fine. The conditional UPDATE chooses who wins."

**Q: Is a dirty read in a saga a database isolation problem?**

🎤 "No. Payment really did commit. It is the business that is not finished. So I use a **semantic lock**: `PENDING` or `RESERVED` means 'not finished', and I do things that cannot be undone only when the status is `CONFIRMED`."

**Q: What if the undo comes too late?**

🎤 "The undo carries its `sagaId`: `UPDATE ... WHERE holder = :sagaId`. If the seat already belongs to somebody else, it changes `0 rows`, and nothing happens. I do not throw an error for `0 rows`. And doing it twice must be safe."

**Q: How do you make sure the data and the message go together?**

🎤 "With the **Transactional Outbox**. I save the event in an outbox table, in the same transaction as the data. Debezium sends it to Kafka. If Debezium is down, the event comes later, but it is not lost. It can come twice, so the consumer must be idempotent."

**Q: Is there such a thing as exactly-once?**

🎤 "Kafka promises **at least once**. I get the **effect of once** with an Inbox: I save the `messageId` and change the data in **one transaction**."

**Q: The Saga gave up and cancelled the order. Then Payment says "paid". What now?**

🎤 "My UPDATE to `PAID` works only if the old status allows it. The order is already `CANCELLED`, so `0 rows` change. Then I know: give the money back with `RefundPayment`."

**Q: Are the races different in Orchestration and Choreography?**

🎤 "The races in the data are **the same**, because both commit step by step. With Orchestration, one place decides what comes next, so the order is easier to control. With Choreography, events can reach the services at different times. Both need an **Inbox, an Outbox, a check of the status, and a check of the owner**."

### 15.5 Resilience

**Every call to the outside needs a timeout.** Good numbers:

```
Redis: 50–100ms  <  DB fallback: 2–3s  <  Gateway: 10–15s
```

If you wait long for Redis, a cache **makes no sense** any more.

**Retry:**

- Only when the problem **can go away by itself**.
- **Wait longer each time, plus a random bit** (1s, 2s, 4s… + random). If not, all clients come back at the same moment (**retry storm / thundering herd**).
- Send an **Idempotency-Key** with it.
- ⚠️ **A payment gateway did not answer? Do not just send the payment again.** Maybe it **already took the money**. First **ask for the status** of the payment (verify before retry).

**Circuit Breaker:**

```
CLOSED  → (errors pass the threshold) →  OPEN  (blocks, returns fallback at once)
OPEN              → (wait time is over) → HALF-OPEN (tries a few requests)
HALF-OPEN → success: CLOSED | failure: OPEN
```

Use **Resilience4j** (Hystrix is old). 🧪 What the user sees: "The payment system is not available at the moment, please try again later." The booking stays `PENDING`.

**Bulkhead:** give each partner system its **own thread pool or connection pool**. If one of them hangs, it cannot use up everything.

**Dead Letter Queue (DLQ):** put messages that always fail into a separate queue. If not, one broken message (**"poison pill"**) stops the whole partition.

**Graceful degradation: do less, but keep working:**

| What is down | What to do instead |
| --- | --- |
| Redis | Lock in the **DB** (pessimistic) |
| Elasticsearch | **Aurora Reader** |
| Payment | The **Circuit Breaker** opens |
| Kafka publish | Call an **internal API** / wait for a **scheduled job** |
| Reader | The load balancer uses another Reader (you need **≥2 Readers**) |

**Health check:** a check that asks DB, Redis and Kafka is only for the **load balancer and `readinessProbe`**. Do **not** use it for `livenessProbe`. If the DB is slow, Kubernetes would restart all your pods (see 33.4).

**Redis is down. That is more than "a bit slower":**

1. There are **2 different failures**: the **key is not there** (the script returns `-1`), and **Redis does not answer** (an exception). Handle both.
2. With many users, **every request now goes to the DB**. Its connections run out, and some users get errors. Nothing is sold twice, because the DB lock still protects you. But the system is **partly down**.
3. **Giving a seat back** (`INCR`/`SREM`) needs a second way too.

### 15.6 Observability

**Three signals:**

- **Logs:** Splunk, OpenSearch, Datadog, Loki…
- **Metrics:** remember **RED**. **R**ate (requests per second), **E**rrors (how many fail), **D**uration (how long they take).
- **Traces:** the way of 1 request through many services.

**How tracing works:**

- The gateway gives the request a **Trace ID**. Each service adds its own **Span** (with its own id, and the id of the one before). Together they show who called whom.
- The id travels in the **HTTP header** (`traceparent`, a W3C standard) and in the **header of the Kafka message**.
- ⚠️ **The consumer must read the header itself** and put the id into the log context (**MDC**). **A ThreadLocal does not travel through a message queue.**
- Tools: Jaeger, Zipkin, Datadog APM, AppDynamics.

🧪 **Example:** a user reports an error. You take the `traceId` from the answer (RFC 9457) and search for it. You see `Gateway → Booking → Payment`, and Payment took 8s. Found it.

### 15.7 Debezium / CDC

**Debezium** reads the changes in your database and sends them to Kafka. It is a ready-made **Kafka Connect connector**. It runs in a **Kafka Connect cluster**. **You do not write it.**

- Needs Postgres with `wal_level=logical` + the `REPLICATION` privilege.
- Reads the DB's **WAL** → produces **straight to a Kafka topic**.
- How it starts (snapshot), how it remembers its place (slot), what an event looks like (`op = c/u/d/r`), and why a stuck slot fills the disk: **15.21**.

**You must write the next part yourself:** a small service that reads Kafka and writes to Elasticsearch. It looks at the event (`op = c/u/d` = create/update/delete), makes a document, and calls Elasticsearch. Keep it **separate from the Search Service**, so that each does one job. In a small team it can be a background part of another service.

**3 ways to keep Elasticsearch up to date:**

1. **Your app writes to both** (dual write): sooner or later they are **different**.
2. **CDC with Debezium**: **the best choice**. Almost at once, and it reads the **real data**.
3. **A job (`@Scheduled`)** that looks at `updated_at`: simple, but **later**, and it must remember where it stopped.

**Two kinds of text in Elasticsearch:**

- **`keyword`:** the whole text, exactly. For filters, sorting and counting. It is **not cut into words**: search "vietnam" and you do **not** find "Vietnam Airlines".
- **`text`:** cut into words. For searching like in Google, with a score, also with typing mistakes.
- Use **both for one field** (`airline` and `airline.keyword`). Use `date` for dates.

**Elasticsearch or a read replica?** Elasticsearch is very good at searching, filtering and counting. But it is one more system to run, it needs a CDC pipeline, it is **bad at joins and has no transactions**, and it is always a little behind.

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

More about the Event Router, and why the key must be the aggregate id: **15.22**. The pair **Outbox (sender) + Inbox (reader)**: **15.4c Case 3 and Case 4**.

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
| **Service Discovery** | Services find each other by name, not by IP | Eureka, Consul, **K8s Service/DNS** |
| **Config Server** | All settings in one place | Spring Cloud Config, K8s ConfigMap/Secret |
| **API Gateway** | The front door: login, rate limit, routing | Spring Cloud Gateway, Kong, AWS API Gateway |
| **BFF** (Backend For Frontend) | Its own small backend for the website, another one for the app. It puts data together |  |
| **Service Mesh** | A helper next to each service does mTLS, retries and tracing, **without changing your code** | Istio, Linkerd |

### 15.19 Going further: SLI / SLO / SLA

- **SLI** (Indicator): **what you measure**. For example: % of requests faster than 200ms.
- **SLO** (Objective): **your own goal**. For example: 99.9% of requests faster than 200ms.
- **SLA** (Agreement): **a promise to the customer**. If you break it, you pay.
- **Error budget** = 100% − SLO. With 99.9% you may fail 0.1% of the time, about 43 minutes a month. Is it used up? Then stop new features and make the system stable first.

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

- **Entity:** has an id, and can change. An order stays the same order even if its status changes. **Value Object:** has no id and never changes. 100 VND is 100 VND (`Money`). **Aggregate:** a group of objects that belong together, such as an order and its items. You change them **only through the main one (the Aggregate Root)**, and **one transaction changes only 1 aggregate**.

### 15.21 Debezium in depth

**The problem.** The Search service needs the data of Booking, but it must not read Booking's database. What can we do? A job that runs `SELECT * WHERE updated_at > ?` every minute misses things: a row that changed twice in one minute shows only the last state, and a `DELETE` is not seen at all. A trigger in the database makes every transaction longer. And if the app writes to both places, one of them can fail.

**The idea: read the database's own diary.** Postgres writes every change into a log, the **WAL**. It needs it to recover after a crash, and to feed its replicas. Debezium reads the same log, like a replica does. It sees every insert, update and delete, in the right order. Your business code does not change. (Short version: **15.7**.)

**What you get.**

- Every change in the tables you choose becomes an event in Kafka, also deletes.
- If the connector stops and starts again, it goes on from where it was (it remembers a position, the LSN).
- Search, audit and the data warehouse all read the same events. Booking does not have to call them.

It is not the same transaction: Elasticsearch is a few hundred ms or a few seconds behind. That is normal. But if the connector is down for a long time, Postgres cannot delete its old log.

**How it works.**

There are two ways to copy a Postgres database. **Physical**: send the disk pages. **Logical**: send sentences like "row A1, remaining from 1 to 0". Debezium needs the logical way, so set `wal_level=logical` and restart Postgres.

| Component | Role |
| --- | --- |
| Publication | The list of tables that Debezium may see. Other tables make no events |
| Replication slot | A bookmark: how far has the connector read? Postgres **keeps** all log after it |
| Kafka Connect | Runs the connector. It keeps its own bookmark too, in the topic `connect-offsets` |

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

First Debezium puts its bookmark (the slot). Then it reads all rows that exist already (the **snapshot**, mode `initial`) and sends each one with `op = "r"`. After that it follows the log. So nothing is lost in between. But a row can come twice at the change from one to the other. So write with **upsert** (by primary key), not with a plain insert.

🧪 **A seat changes:**

```json
{
  "op": "u",
  "before": {"id": "A1", "remaining": 1, "holder": null},
  "after":  {"id": "A1", "remaining": 0, "holder": "saga-An"},
  "source": {"db": "booking", "schema": "public", "table": "seat", "lsn": 24781920}
}
```

Do you want to see the old values (`before`) too? Then the table needs `REPLICA IDENTITY FULL`, as in this example. With the normal setting (`DEFAULT`), `before` is **null** in an update (`u`), unless the primary key changed. And a delete (`d`) carries only the primary key. With `NOTHING` and no key, you cannot even tell which row it was.

| `op` | When |
| --- | --- |
| `c` | insert |
| `u` | update |
| `d` | delete. `after` is null. Then often comes a second message with the key and null (a **tombstone**), so that log compaction can forget the key |
| `r` | a row read during the snapshot |

The topic is called `{topic.prefix}.{schema}.{table}`. The log has the right order. But Kafka keeps the order only inside one partition. So the key of the message must be the key of the row (`A1`).

⚠️ **The disk can fill up.** Postgres keeps all its log until Debezium says "I have read this". The log is shared by **all tables**. Say Debezium watches only the table `outbox`, and nothing happens there. But the table `seat` changes all the time. Debezium gets no events, its bookmark does not move, and the log grows and grows. **How to avoid it:** `heartbeat.interval.ms` lets the bookmark move even when nothing happens. Is the busy table in **another database** on the same server? Then you also need `heartbeat.action.query`, which makes a small real change. As a last guard, set `max_slot_wal_keep_size`: better to lose the slot than to fill the disk. If you no longer use a connector, delete its slot. And two connectors must never share one slot.

⚠️ **Big tables.** With `initial`, Debezium first reads the whole table. If that takes hours, Postgres keeps hours of log. For an outbox you do not need the old rows. Use `snapshot.mode=no_data` (older name: `schema_only`), and it starts from now.

**What to learn next.**

- WAL and LSN: the log and the position in it. Replicas and Debezium both use them.
- Logical and physical replication, and what `wal_level` changes.
- Kafka Connect: source connectors, converters, SMTs (small changes to each message), and its three own topics.
- `REPLICA IDENTITY`: it decides what you see in `before`.
- Watching `pg_replication_slots`: how far behind is the slot, and how much log is kept?

🎤 **Q: Why Debezium, and not a job that looks at `updated_at`?** "The job sees only how things are when it runs. It misses changes in between, and it never sees a real delete. Debezium reads every change from the log of the database, and it remembers its place. But I have to watch the slot, or the disk fills up."

### 15.22 The Outbox in depth

**The problem.** A Postgres transaction cannot include Kafka. So both simple ways go wrong:

```
 A. COMMIT the seat, then kafka.send   → dies between the steps: the seat is held, Payment never finds out
 B. kafka.send first, then COMMIT       → sent, then the seat is rolled back: Payment charges for a seat that does not exist
```

2PC (XA) could commit both together. But it holds locks in both systems, it is hard to run, and when the coordinator dies, nobody knows what is true. A Saga does not need that. It only needs **one event that surely comes** after the seat is saved. A short picture: **15.12**.

**The idea: write the event into a table.** The row in `outbox` and the row of the seat are saved in **one** transaction. Both or none. Then a helper (the **relay**) reads the table and sends the events to Kafka. It may send one twice. That is fine, because the consumer's inbox skips it. No event gets lost, and there is no event for something that was rolled back.

**What you get.**

- The seat and the message "tell Payment" are saved together, or not at all.
- If the relay dies, the event is still there. Start it again, and it goes on.
- A `SELECT` on the outbox shows which events are still waiting. Good for an alert.

What you do not get: the customer does not know at once if the payment worked. An event can still come twice, and the **inbox** handles that (**13.23**). And two people who want the same seat are a different problem (**15.4c**).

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

Did the `UPDATE` change 0 rows? Then roll back. The outbox stays empty, and Payment never hears of a seat that nobody got.

There are two kinds of relay. They remember their place in different ways.

**Polling:** a job looks into the table again and again. It marks each row with `published`.

```sql
SELECT id, aggregatetype, aggregateid, type, payload
FROM outbox
WHERE published = false
ORDER BY seq          -- a BIGINT GENERATED ALWAYS AS IDENTITY column, NOT a UUID id
FOR UPDATE SKIP LOCKED
LIMIT 100;
```

`SKIP LOCKED`: two instances never take the same row. Set `published = true` only after Kafka has said "OK".

```
 T1  reads the row, sends to Kafka, broker has written it
 T2  the process dies before UPDATE published=true
 T3  a new process reads the row again and sends it twice
```

The consumer needs an inbox. And be careful with several workers: a newer event of seat A1 can overtake an older one. To keep the order for each seat, use one thread for each aggregate, or do not use polling.

**Debezium Outbox Event Router:** it reads the log, so it needs no `published` column. **Never change a row in the outbox.** It would only make one more event. Debezium watches only the table `outbox`. A small plug-in (`io.debezium.transforms.outbox.EventRouter`) takes away the technical part (`before/after/op`) and sends only your event.

| Column | On Kafka |
| --- | --- |
| `aggregatetype` | The topic. Normally `outbox.event.seat`. The settings below make it `seat` |
| `aggregateid` | The key. All events of seat A1 go to one partition |
| `payload` | Value |
| `type` | A header, `eventType=SeatReserved`. So the consumer knows what it is before it reads the content. (You must add it in `additional.placement`) |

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

Use `no_data`, or Debezium sends all old rows again when you turn it on. Delete old rows, so that the table stays small, and set `tombstones.on.delete=false`: this delete is only cleaning up. The router ignores deletes. So your app only **inserts** into the outbox. An update there is a bug.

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

🧪 **Why is the key `A1`, and not the id of the outbox row?** `SeatReserved` must come before `SeatReleased`. With a random id as the key, they go to different partitions, and `Released` may come first. With `aggregateid=A1`, both are in one partition, in the right order.

| Relay | Choose it when | The price |
| --- | --- | --- |
| Polling | You have no Kafka Connect, only a few dozen events per second, one service | You write the retries yourself. The order breaks easily. A row can be sent but not marked |
| Debezium router | You already run Connect, have many kinds of events, and need the order | You must look after the slot, the WAL, and the heartbeat (**15.21**) |

**What to learn next.**

- "Transactional outbox" by Chris Richardson (microservices.io): the first article about this pattern.
- The inbox with a unique key. The outbox always needs it: **13.23**.
- `FOR UPDATE SKIP LOCKED`: take rows that nobody has locked, and do not wait for the others. Also good for a job table.
- The partition key for each aggregate. See the rule about order in **13.1**.
- Cleaning the outbox. If you never do it, the table grows for ever, and one wrong snapshot sends everything again.
- Choreography (**15.10**). Without an outbox, one lost event stops the whole Saga, and nobody starts the undo.

🎤 **Q: With an outbox, can an event still be lost?** "Not between the database and Kafka: the event is already in the table. It is lost only if nobody runs the relay, or if somebody deletes the slot. But it can come twice. The inbox takes care of that."

Sources for 13.20–13.24 and 15.21–15.22: [Kafka design](https://kafka.apache.org/38/design/design/) (page cache, `sendfile`, idempotent producer), [KIP-98](https://cwiki.apache.org/confluence/display/KAFKA/KIP-98+-+Exactly+Once+Delivery+and+Transactional+Messaging), [Avro specification, Schema Resolution](https://avro.apache.org/docs/1.12.0/specification/), [Confluent Avro serializer](https://docs.confluent.io/platform/current/schema-registry/fundamentals/serdes-develop/serdes-avro.html) (magic byte + schema id), [Debezium PostgreSQL](https://debezium.io/documentation/reference/stable/connectors/postgresql.html), [Debezium Outbox Event Router](https://debezium.io/documentation/reference/stable/transformations/outbox-event-router.html).

### 15.23 Updates and further notes

**OpenTelemetry is now the common language** for traces, metrics and logs. Your app sends them in one format (OTLP). You can change the tool behind it (Jaeger, Tempo, Prometheus, Datadog…) without changing your code. The header `traceparent` (W3C) connects the services.

**Retry is built into Spring Framework 7** (Spring Boot 4):

```java
@Retryable(includes = TransientDataAccessException.class,
           maxRetries = 3, delay = 200, multiplier = 2, jitter = 50)
public Seat reserve(long seatId) { … }      // at most 4 calls: 1 first attempt + 3 retries
```

Turn it on with `@EnableResilientMethods`. Careful with the numbers: `maxRetries` counts only the **extra tries**. The old `maxAttempts` of Spring Retry counts **all calls**, also the first one.

**`Idempotency-Key` is still only a draft** of the IETF, not an official RFC. The draft says: no key, answer `400`. Same key, other content: `422`. The first request still runs: `409`.
