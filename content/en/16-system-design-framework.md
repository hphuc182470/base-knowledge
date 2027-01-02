---
number: 16
title: "A framework for system design interviews"
core: "In a system design interview, people look at how you decide, not at how many boxes you draw. For every choice, say why, and say what it costs."
ideas:
- "Go in this order: **what is needed, how much, the API, the data, the big picture, the hard part**."
- "**Ask before you draw.** Your numbers can be rough. They only have to tell you if you need a cache or shards."
- "Find the one thing that **must never happen** (a seat sold twice, a card charged twice). Build everything around it."
- "Start with the **simplest thing that works**. Add a part only when a number says you need it."
quiz:
- q: "How many QPS is 10 million requests a day?"
  a: "10,000,000 / 86,400 ≈ 115 QPS on average. At the busiest hour it is usually 3 to 10 times more."
- q: "The interviewer asks something you do not know. What do you do?"
  a: "Say honestly which part you do not know. Think aloud, starting from what you do know. Say how you would check it. Never make something up."
- q: "When should you add a cache to the design?"
  a: "When the DB cannot handle all the reads, or it answers too slowly, and the data may be a little old."
sources:
- title: 'Google SRE Book: Service Level Objectives'
  url: https://sre.google/sre-book/service-level-objectives/
- title: AWS Builders' Library
  url: https://aws.amazon.com/builders-library/
---

### 16.1 What they look at

There is no single right answer. They want to see **how you think**. They want to see that you can:

- find a solution that **works**;
- **cut** a big problem into small, easy ones;
- name the **things** in the problem and how they belong together;
- turn the big picture into **parts and services**;
- show **more than one way**;
- **repair your design** when they find a weak point, without getting defensive.

They look at the **way you work**: how you start, how you talk, what you do when you disagree. **You do not have to finish everything.**
Many companies want to hear a lot about the **big picture**, then the **API for each use case**, and then the **tables that this API needs**.

### 16.2 The steps (45–50 minutes)

| # | Step | Time | What to do |
| - | --- | --- | --- |
| 1 | **Ask** | 5–7' | What must it do? How fast, how safe, how big? Then **say it back in your own words** |
| 2 | **Count** | 3–5' | QPS, storage, reads compared with writes. **These numbers decide the design** |
| 3 | **What is the problem?** |  | Look at your numbers and say what will hurt. **Every later choice must answer one of these problems** |
| 4 | **API** | 8–10' | List the endpoints for each use case |
| 5 | **Tables that fit the API** | 5–7' | ⚠️ First the API, then the tables. Not the other way round |
| 6 | **High-level diagram** | 3–5' | Box & arrow |
| 7 | **Bad, then good** | 10–12' | Show a **weak** solution yourself, say what is wrong with it, and **make it better**. This shows several ways without being asked |
| 8 | **Deep dive** into 1–2 hard parts | 8–10' | Race conditions, Redis… |

- Explain **every small step** only in the hard part, or when they ask. Talk normally, **do not read a table aloud**. If you have a tool, draw a **sequence diagram**.
- ✅ **Watch the clock.** Do not spend all your time on servers and forget the API and the tables. In the middle, **ask them** which part they want to see in detail.

🧪 **From numbers to a decision (steps 2→3):** "10M searches a day is about 115 QPS, and at the busiest hour ×10, about 1.2k. Bookings are only 1–2 writes a second. So people read **100 times** more than they write. So I **separate Search from Booking**, and Search gets Elasticsearch (ES)."

### 16.3 From bad to good (an example)

1. **Bad:** everybody reads and writes on **one Postgres**. They **fight for CPU, RAM, disk and connections**, and at the busiest hour it is too much. (They do not fight for locks: a write does not stop a normal `SELECT`, thanks to MVCC.)
2. **Better: Aurora with a writer and readers.** Reading gets its own machine. But a reader is a little behind (**replica lag**), it still has **few connections**, and SQL is not good at **difficult searches**.
3. **Good: Debezium → Kafka → Consumer → Elasticsearch.** Search is now fully separate, **fast and flexible**. The price: one more system, and the results are **a moment late**.
4. **Two people want the same seat? Add Redis.**
   🎤 Say it like this: *"If all requests go straight to the DB, its connections run out, even with good locks. Redis stands in front and decides quickly. The lock in the DB still has the last word."*
   → **You need both. One does not replace the other.**

### 16.4 Questions you should ask

Ask only if the answer **changes your design**:

| Topic | How to ask | The decision it leads to |
| --- | --- | --- |
| **Size** | How many users? Are there very busy days? | Do I need Redis, or is a lock in the DB enough? |
| **Correct** | Must a double booking never happen, or may we sell a little too much? | Pessimistic, or optimistic with a buffer |
| **Speed** | *"Must the user see the result at once, or after a few seconds?"* | Wait for the answer or not, cache |
| **Always on** | *"If it is down for 5–10' at rush hour, do we lose money?"* | How many spare machines |
| **Keeping data** | How long must we keep it? | When to delete old keys, the ledger |

✅ The answer is **not clear**? **Say what you will assume**, say that you can change it, and **go on**. Do not get stuck.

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

### 16.7 Going further: numbers to know by heart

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

1. **Say the question again** and ask 3–5 things (how big, how correct, how fast, always on?).
2. **Count** (QPS, storage) and say **what these numbers mean for the design**.
3. **API** → **DB** (tables, primary keys, indexes, constraints).
4. **The big picture** (client → gateway → service → DB/cache/queue).
5. **The hard part** (races, size, correctness). Show **bad, then good**.
6. **What if X is down?** What if a request comes twice (**idempotency**)? How do you **see** problems (logs, metrics, traces)?
7. **Say what your design is good at and what it costs.** Then ask: *"Which part would you like to see in more detail?"*

### 16.10 Updates and further notes

**Quick estimates to remember**

| Conversion | Value |
| --- | --- |
| 1 day | 86,400 seconds, rounded to **10⁵** |
| 1 million requests/day | about **12 QPS** |
| 1 billion requests/day | about **12,000 QPS** |
| 1 KB × 1 million rows | **1 GB** |

**A sentence you can always use:** "I choose X because [what we agreed]. The price is [the weak point]. If [this changes], I would take Y."
