---
number: 31
title: "Architecture & design patterns"
part: G
core: "Architecture is choosing where to put boundaries. Boundaries drawn around the business last long; those drawn around technology keep forcing cross-cutting changes."
ideas:
- "Start with a **modular monolith**, and split out services when there is a clear reason: a different team, a different deploy rhythm, a different load."
- "**Hexagonal / Clean**: the business sits in the middle and knows nothing of the framework or DB."
- "**CQRS** separates the read and write models; it does **not** require event sourcing."
- "**Strangler fig** replaces an old system piece by piece instead of rewriting it from scratch."
quiz:
- q: "When should you not use microservices yet?"
  a: "With a small team, an unsettled business, and no solid CI/CD and monitoring. A modular monolith is cheaper and can be split later."
- q: "Does CQRS need two databases?"
  a: "No. The simplest form just separates read classes and write classes on the same DB."
- q: "What is an aggregate in DDD?"
  a: "A group of objects that must always be consistent together, changed through a single root and in one transaction."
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
LAYERED (traditional)
 Controller
     ▼
 Service ──▶ depends downwards
     ▼
 Repository ─▶ DB
 Business logic tends to stick to JPA/Spring

HEXAGONAL (business in the middle, independent of infrastructure)
 ┌───────────────── Adapters (outside) ───────────────────────┐
 │    REST Controller   Kafka Listener       CLI              │
 │        │ calls           │ calls           │               │
 │   ┌────▼─────────────────▼─────────────────▼──────────┐    │
 │   │   Inbound ports (use case interface)              │    │
 │   │   ┌────────── DOMAIN (plain Java) ────────────┐   │    │
 │   │   │ entities, value objects, rules            │   │    │
 │   │   └───────────────────────────────────────────┘   │    │
 │   │   Outbound ports (OrderRepository, PaymentPort)   │    │
 │   └────▲─────────────────▲─────────────────▲──────────┘    │
 │    JPA Adapter    HTTP Client Adapter   Kafka Producer     │
 └────────────────────────────────────────────────────────────┘
 Benefit: test the business without a DB/Spring; changing the DB/gateway only changes an adapter (this is Dependency Inversion).
```

### 31.2 📊 CQRS (separating the Write path and the Read path)

```
 Command (write)                                 Query (read)
 Client ─▶ POST /orders ─▶ Command Handler ─▶ [Write DB: normalised, ACID]
                                   │ publish event (Outbox/CDC)
                                   ▼
                              Kafka ──▶ Projector ──▶ [Read model: denormalized / ES / Redis]
 Client ─▶ GET /orders ──────────────────────────────▶ reads the Read model directly (fast, shaped for the UI)
 In exchange: the read model is SYNCED LATER (eventual). Fits when reads far outnumber writes (exactly Search + Booking).
```

### 31.3 📊 Event Sourcing (store EVENTS instead of state)

```
 Traditional: table account(balance=70)  (only the final result)
 Event Sourcing: event store (append-only, immutable):
   1. AccountOpened(0)   2. Deposited(100)   3. Withdrawn(30)
   Current state = REPLAY: 0 +100 −30 = 70
   Periodic snapshots (e.g. every 100 events) make replay fast.
 + A complete audit trail, "time travel", easy to build new read models.
 − Complex, state queries go through projections, changing event schemas is hard. Often paired with CQRS.
 (The double-entry ledger in section 21 has the same spirit: INSERT only, no UPDATE.)
```

### 31.4 📊 Strangler Fig (moving a monolith to microservices step by step)

```
 Stage 1:      Client ─▶ [Proxy/Gateway] ────────▶ Monolith (does everything)
 Stage 2:      Client ─▶ [Proxy/Gateway] ─┬────────▶ New "Payment" service (path /payments)
                                          └────────▶ Monolith (the rest)
 Stage 3:      ...move functions out one by one ... ─▶ the monolith shrinks and is switched off.
 Rule: no "big bang" rewrite; every step runs and can be rolled back.
```

### 31.5 📊 Load Balancers and their algorithms

```
 Client ─▶ [Load Balancer] ─┬─▶ Server 1 (health ✔)
                            ├─▶ Server 2 (health ✔)
                            └─▶ Server 3 (health ✖  ← taken out of rotation)
```

| Algorithm | How it chooses | Good when |
| --- | --- | --- |
| **Round-robin** | In turn 1,2,3,1,2,3… | Equal servers, equal requests |
| **Weighted RR** | Stronger servers get more | Unequal servers |
| **Least connections** | The server with the fewest connections | Requests with uneven processing times |
| **IP hash / Consistent hash** | Same client/key → same server | You need **stickiness** (local cache, sessions) |

- **L4** (TCP, fast, does not read the content) vs **L7** (HTTP, routes by path/header, TLS termination).
- Active **health checks** (`/health`) and passive ones (based on real errors) take broken servers out.

### 31.6 📊 Caching at several levels

```
 Browser cache ─▶ CDN (images/JS/CSS near the user) ─▶ API Gateway cache ───────▶ App (Caffeine, in-process, ~ns)
      ─▶ Redis (shared, ~ms)     ─────────▶ DB buffer pool (the DB's own cache) ─▶ disk
 The closer to the user, the faster, but the harder to invalidate. Rule: cache data that is read often and changes rarely; set a TTL; have an eviction strategy.
```

### 31.7 📊 Reverse proxy / API Gateway / BFF

```
 Mobile ─▶ [BFF mobile] ─┐                       Reverse proxy (Nginx): TLS, compression, static cache, forwarding
 Web    ─▶ [BFF web   ] ─┼─▶ [API Gateway] ─▶ services    API Gateway: auth, rate limits, routing, aggregation
                          │                                BFF: combines/reshapes data for each kind of client
```

### 31.8 Updates and further notes

**Signs that services were split in the wrong place:** one feature requires changing and deploying several services together, two services share tables, or one request makes synchronous calls through five services. Then you have a "distributed monolith": the drawbacks of both worlds.

**Checking module boundaries automatically.** Spring Modulith and ArchUnit let you write tests so that one module does not call into the internals of another.
