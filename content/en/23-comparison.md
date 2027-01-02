---
number: 23
title: "Comparing the problems"
core: "All booking problems look alike. They differ in two things: what you sell, and whether you may sell too much."
ideas:
- "First question: **what do people fight for?** A seat, a room type for one night, or a piece of time?"
- "Second question: **may we sell too much?** The answer decides how your tables look."
- "Everything else you can use again: hold with a TTL, idempotency, outbox, reconciliation."
quiz:
- q: "What do people fight for in flight, hotel and parking?"
  a: "Flight: number of seats per (flight, class). Hotel: (room type, night). Parking: (spot, time range)."
sources: []
---

| | Flight | Hotel | Parking | URL Shortener | Payment |
| --- | --- | --- | --- | --- | --- |
| **Unit locked** | seat / cabin class | room × night | spot × continuous time range | – | account balance (ledger) |
| **Atomic multi-key** | multi-leg (different flights) | multi-night (same room) | multi-bucket / Exclusion | – | DEBIT/CREDIT pair |
| **Time** | discrete | discrete by day | continuous | – | – |
| **Preventing conflicts** | Redis Set/Counter + Optimistic | Redis per date + Optimistic + buffer % | Bucket+Redis or EXCLUDE | not needed | ACID + UNIQUE idempotency |
| **Search** | very complex → ES+CDC | depends on scale | geo (PostGIS) | – | – |
| **What is special** | multi-leg | overbooking + Walk | real cars entering/leaving | ID generation, stampede, 301/302 | ledger, reconciliation |
| **Saga** | yes | yes | yes | no | it is the source of events |

**How to read the table:** ask **"what do people fight for?"** When you know that, you know the tool: a counter in Redis, a Set for each date, an exclusion constraint, a ledger, or nothing.

- **Do not mix up two things.** In Redis you keep things for **a few minutes** (held seats, waiting payments). In the DB you keep **keys you have already seen**, for a long time (`processed_webhooks`, `processed_events`, the column `idempotency_key`).
- 🎤 They change the question? *"This is like the last problem. The difference is [what is special]."* Then talk only about the difference.

### 23.1 📊 A new problem: what is different?

```
 Is a "scarce resource" contended?
 ├── No (URL shortener)    ──────────────▶ focus: many reads, cache, ID generation
 └─ Yes ─▶ What is the contended unit?
            ├─ Quantity per class (tickets, seats)  ─▶ counter/Set + Optimistic/Pessimistic
            ├─ Room × date (discrete)               ─▶ Set per date + overbooking buffer
            ├─ Spot × time range (continuous)       ─▶ Exclusion constraint / bucket
            └─ Money                                ─▶ ACID + ledger + reconciliation
 Then always check: Saga (across services?) · Idempotency · Search (ES or PostGIS?) · Fault tolerance (what if Redis is down?)
```

### 23.2 A sentence for when they change the question

> *"This is like [the last problem]: the same [API, idempotency, Saga…]. The difference is **[what is special]**. So I replace **[the old tool]** with **[the new tool]**, because **[a number or a need]**."*
