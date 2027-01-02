---
number: 31
title: "Architecture & design patterns"
core: "Architecture means deciding where the walls go. Walls around a business area last for years. Walls around a technology break with every new feature."
ideas:
- "Start with **one app with clear walls inside** (a modular monolith). Take out a service only for a good reason: another team, another release time, much more load."
- "**Hexagonal / Clean**: your business rules are in the middle. They know nothing about Spring or the database."
- "**CQRS**: one model for writing, another one for reading. You do **not** need event sourcing for it."
- "**Strangler fig**: replace the old system piece by piece. Do not write everything new at once."
quiz:
- q: "When should you not use microservices yet?"
  a: "When the team is small, the business still changes a lot, and you have no good CI/CD and monitoring. One app with clear walls is cheaper, and you can split it later."
- q: "Does CQRS need two databases?"
  a: "No. In the simplest form you only have separate classes for reading and for writing, on the same DB."
- q: "What is an aggregate in DDD?"
  a: "A group of objects that belong together. You change them only through the main one, and in one transaction."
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

### 31.2 📊 CQRS: one way to write, one way to read

```
 Command (write)                                 Query (read)
 Client ─▶ POST /orders ─▶ Command Handler ─▶ [Write DB: normalised, ACID]
                                   │ publish event (Outbox/CDC)
                                   ▼
                              Kafka ──▶ Projector ──▶ [Read model: denormalized / ES / Redis]
 Client ─▶ GET /orders ──────────────────────────────▶ reads the Read model directly (fast, shaped for the UI)
 In exchange: the read model is SYNCED LATER (eventual). Fits when reads far outnumber writes (exactly Search + Booking).
```

### 31.3 📊 Event Sourcing: store what happened, not only how it is now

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

### 31.4 📊 Strangler Fig: from one big app to services, step by step

```
 Stage 1:      Client ─▶ [Proxy/Gateway] ────────▶ Monolith (does everything)
 Stage 2:      Client ─▶ [Proxy/Gateway] ─┬────────▶ New "Payment" service (path /payments)
                                          └────────▶ Monolith (the rest)
 Stage 3:      ...move functions out one by one ... ─▶ the monolith shrinks and is switched off.
 Rule: no "big bang" rewrite; every step runs and can be rolled back.
```

### 31.5 📊 Load balancers: who gets the next request?

```
 Client ─▶ [Load Balancer] ─┬─▶ Server 1 (health ✔)
                            ├─▶ Server 2 (health ✔)
                            └─▶ Server 3 (health ✖  ← taken out of rotation)
```

| Algorithm | How it chooses | Good when |
| --- | --- | --- |
| **Round-robin** | One after the other: 1,2,3,1,2,3… | All servers and all requests are about the same |
| **Weighted RR** | A strong server gets more | The servers are different |
| **Least connections** | The server with the least work now | Some requests take much longer than others |
| **IP hash / Consistent hash** | The same client always goes to the same server | This server remembers something about the client (a local cache, a session) |

- **L4** works with TCP: fast, but it does not look inside. **L7** understands HTTP: it can choose by path or header, and it can handle TLS.
- **Health checks** find sick servers and send them no more requests. Either it asks `/health` from time to time, or it notices that real requests fail.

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

**How to see that you split in the wrong place.** For one feature you must change and deploy several services together. Two services use the same tables. One request has to ask five services, one after the other. Then you have a "distributed monolith": the bad sides of both worlds.

**Let a test watch your walls.** With Spring Modulith or ArchUnit you write a test that fails when one module uses the inside of another.
