---
number: 16
title: "A framework for system design interviews"
core: "A system design interview grades how you make decisions, not how many boxes you draw. Every choice needs its reason and its price."
ideas:
- "Follow the order: **requirements → estimates → API → data → high level → deep dive**."
- "**Settle the requirements before drawing.** Estimates only need the right order of magnitude to tell whether you need a cache or shards."
- "Find the **invariant**, the thing that must never go wrong (no seat sold twice, no double charge), and design around it."
- "Start with the **simplest version that works**, and add components only when the numbers demand it."
quiz:
- q: "How many QPS is 10 million requests a day?"
  a: "10,000,000 / 86,400 ≈ 115 QPS on average. Peak is usually 3 to 10 times that."
- q: "The interviewer asks something you do not know. What do you do?"
  a: "Say which part you are unsure of, reason from principles you do know, and explain how you would verify it. Do not make things up."
- q: "When should you add a cache to the design?"
  a: "When reads exceed what the DB can handle or latency misses the requirement, and the data may be slightly old."
sources:
- title: 'Google SRE Book: Service Level Objectives'
  url: https://sre.google/sre-book/service-level-objectives/
- title: AWS Builders' Library
  url: https://aws.amazon.com/builders-library/
---

### 16.1 What is being assessed

Interviewers do not only grade "the right answer"; they grade **how you think**. Specifically, they want to see you:

- Design a solution that **works**.
- **Break** a big problem into smaller ones that are easy to solve.
- **Model the domain** (identify entities and relationships).
- **Map the high level onto components/services**.
- Propose **several options** (not just 1).
- **Fix design flaws** when the interviewer points them out (open to feedback, not defensive).

They assess the **process** (approach, communication, brainstorming, handling disagreement); **an open ending still counts**.
Many companies want to hear **plenty about the high level**, the **API for each use case**, and then a **DB designed from the API**.

### 16.2 The steps (45–50 minutes)

| # | Step | Time | What to do |
| - | --- | --- | --- |
| 1 | **Clarify** | 5–7' | Ask about functional + non-functional needs; **summarise** to confirm you understood |
| 2 | **Estimate** | 3–5' | QPS, storage, read:write ratio → **these decide the architecture** |
| 3 | **Derive problems from the numbers** |  | Combine "problem" + "traffic analysis": **every later solution must come from a number/problem already stated** |
| 4 | **API** | 8–10' | List the endpoints for each use case |
| 5 | **DB schema derived from the API** | 5–7' | ⚠️ Do not swap 4 ↔ 5 |
| 6 | **High-level diagram** | 3–5' | Box & arrow |
| 7 | **Bad → Good** | 10–12' | Present a **bad** solution yourself, analyse it, then **fix it** (shows "several options" + "fix flaws" without waiting to be told) |
| 8 | **Deep dive** into 1–2 hard parts | 8–10' | Race conditions, Redis… |

- A **detailed step-by-step flow** belongs only in the deep dive or when asked for; speak naturally, **do not read out a table**; draw a **sequence diagram** if you have a tool.
- ✅ **Watch the clock:** do not let infrastructure eat the time for API/DB. Midway, **actively ask** the interviewer which part to go deeper into.

🧪 **Example of steps 2→3 (from numbers to decisions):** "10M searches/day ≈ 115 QPS on average, peak ×10 ≈ 1.2k QPS; bookings are only ≈ 1–2 write QPS. The read:write ratio is ~**100:1** → so I **separate the Search path from the Booking path**, and Search uses ES."

### 16.3 A bad → good chain (example)

1. **Bad:** reads & writes on **the same Postgres cluster** → they **compete for CPU, RAM, I/O and connections** and choke at peak. (Not for locks: thanks to MVCC, writes do not block a plain `SELECT`.)
2. **Split into Aurora writer/reader:** reads get their own CPU, RAM and connections. Downsides: the reader lags slightly behind (**replica lag**); the reader still has a **limited connection pool**, and SQL is not strong at **complex search**.
3. **Debezium → Kafka → Consumer → Elasticsearch:** fully separate from Postgres, with **fast, flexible** queries/filters; in exchange you run one more system and results are **near real time**.
4. **Race conditions → add Redis.**
   🎤 Say it precisely: *"If every request went straight to the DB, even with locks, heavy load would pile up on the connection pool/CPU. Redis is an atomic buffer in front; the DB lock remains the final source of truth."*
   → Redis and the DB lock **complement each other; neither replaces the other**.

### 16.4 Non-functional questions (ask with a purpose)

Each question should lead to **a design decision**:

| Topic | How to ask | The decision it leads to |
| --- | --- | --- |
| **Scale** | How many users? Any seasonal spikes? | Do we need Redis atomics, or is a pessimistic DB lock enough? |
| **Consistency** | Must we never double-book, or is controlled overbooking acceptable? | Pessimistic vs Optimistic + buffer |
| **Latency** | *"Do users need the result immediately, or within a few seconds?"* | Sync vs async, cache |
| **Availability** | *"Would 5–10' of downtime at rush hour cost revenue?"* | Level of redundancy, failover |
| **Retention / compliance** | How long must it be kept? | Cleaning up the idempotency table, the ledger |

✅ If the interviewer's **answer is vague**: **state a concrete assumption yourself** + say you will adjust if it is wrong, then **move on** (do not stand still).

### 16.5 📊 How to spend 45–50 minutes

```
min   0         7       10        18        28       33         38          50
      │ Clarify │ Est.  │  API    │   DB    │ Diag. │ Bad→Good │ Deep dive │
      ├─────────┼───────┼─────────┼─────────┼───────┼──────────┼───────────┤
      │ 5–7'    │ 3–5'  │ 8–10'   │ 5–7'    │ 3–5'  │ 10–12'   │  8–10'    │
 Midway: actively ask "Which part would you like me to go deeper into?"
 Trap: 20 minutes spent on infrastructure (Kafka/Redis) → no time left for API + DB schema (the part that scores the most).
```

### 16.6 📊 The line of thought: from requirements → components

```
 Requirements (functional + non-functional)
        │
        ▼
 Numbers (QPS, storage, read:write)                 ──▶                "100 times more reads than writes"  ─▶ separate read path, cache, ES
        │
        ▼
 API (use case)  ────────────────▶ DB schema derived from the API          ─▶ High-level diagram
        │
        ▼
 The hardest problem?  ┌ contention for a resource ──────────────────────────────▶ lock / Redis atomic / constraint
                       ├ consistency across services ───────────────────────▶ Saga + Outbox
                       ├ fault tolerance ─────────────────────────────────────────▶ timeout/retry/circuit breaker/fallback
                       └ very uneven load ────────────────────────────────────────▶ cache + sharding + CDN
```

### 16.7 Going further: "back-of-envelope" numbers to memorise

| Quantity | Value |
| --- | --- |
| 1 day | ≈**86,400 s** (round to ~10⁵) |
| 1 million requests/day | ≈**12 QPS** |
| 100 million requests/day | ≈**1,200 QPS** |
| Peak versus average | usually ×2 – ×10 |
| 1 KB × 1 million | = 1 GB |
| 1 year | ≈ 3×10⁷ s |

| Typical latency | Time |
| --- | --- |
| RAM access | ~100 ns |
| Redis (same datacenter) | ~0.1 – 1 ms |
| DB read through an index | ~1 – 10 ms |
| Round trip within a datacenter | ~0.5 ms |
| Round trip between continents | ~100 – 200 ms |
| Reading 1 MB sequentially from SSD | ~1 ms |

🧪 **A quick estimate:** 5M transactions/day → 5×10⁶ / 10⁵ ≈ 50 TPS (close to the exact 58) → peak ×10 ≈ 500 TPS.
**Storage:** 100k bookings/day × 2KB × 365 days × 5 years ≈ 365 GB.

### 16.8 📊 Decision tree: choosing a mechanism against races

```
 Is a resource contended?
 ├─ NO (URL shortener)     ──────────────────────────────────────────────────────▶ no lock needed; focus on cache + IDs
 └─ YES
     ├── Does the condition fit in 1 SQL statement? ────────────────────────────────▶ UPDATE ... WHERE in_stock (simplest, try this first)
     ├─ Conflicts RARE, retries cheap? ─────────────────────────────────────────────▶ OPTIMISTIC (@Version / UPDATE ... WHERE version=?)
     ├── Conflicts FREQUENT / side effects ────────────────────────────────────────▶ PESSIMISTIC (SELECT ... FOR UPDATE)
     ├── Very heavy read/write load in front of the DB? ───────────────────────────▶ Redis atomic (DECR / Lua) IN FRONT + DB lock as the source of truth
     ├─ A continuous time range?    ───────────────────────────────────────────────▶ Exclusion Constraint (GIST) + SKIP LOCKED
     └─ Money / ledgers? ─────────────────────────────────────────────────────────▶ ACID + immutable ledger + UNIQUE idempotency
```

### 16.9 A quick answer template for a new system design question

1. **Repeat the question** + ask 3–5 clarifying ones (scale, consistency, latency, availability).
2. **Estimate** (QPS, storage) → state the **architectural conclusion from the numbers**.
3. **API** → **DB** (tables, primary keys, indexes, constraints).
4. **Overview diagram** (client → gateway → service → DB/cache/queue).
5. **The hard part** (races, scale, consistency) → present **bad → good**.
6. **Fault tolerance** (what happens when X is down), **idempotency**, **observability** (logs/metrics/traces).
7. **Summarise the trade-offs** + ask: *"Which part would you like me to go deeper into?"*

### 16.10 Updates and further notes

**Quick estimates to remember**

| Conversion | Value |
| --- | --- |
| 1 day | 86,400 seconds, rounded to **10⁵** |
| 1 million requests/day | about **12 QPS** |
| 1 billion requests/day | about **12,000 QPS** |
| 1 KB × 1 million rows | **1 GB** |

**A sentence pattern for trade-offs:** "I choose X because [the agreed requirement]. In exchange we accept [the downside]. If [the condition changes], I would switch to Y."
