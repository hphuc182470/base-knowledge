---
number: 23
title: "Comparing the problems"
part: E
core: "The booking problems share a skeleton; they differ in the unit of inventory and how much overselling is acceptable."
ideas:
- "Ask first: **what is the contended unit?** A seat, a (room type, night), or a time range."
- "Ask second: **is overselling allowed?** The answer decides the data model."
- "The rest is reusable: holds with a TTL, idempotency, outbox, reconciliation."
quiz:
- q: "What is the contended unit in flight, hotel and parking?"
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

**How to read the table:** the problems differ in **"what is contended"**. Once you know that, you can pick the tool (Redis counter / Redis Set per date / Exclusion constraint / nothing / ledger).

- **Two kinds of "cache" with different natures:** Redis with a **short TTL** (seat lock / unavailable set / booking pending / payment pending) **≠** **long-lived idempotency tables in the DB** (`processed_webhooks`, `processed_events`, the `idempotency_key` column).
- 🎤 When the interviewer changes the question: *"The structure is like the previous problem; the difference is [what is special]"*, then go deep into the difference.

### 23.1 📊 Decision tree: how does this new problem differ from the old one?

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

### 23.2 A sentence for switching when the interviewer changes the question

> *"Structurally this is like [the previous problem] in [the API, idempotency, the Saga…]. The difference is **[what is special]**, so I replace **[mechanism]** with **[new mechanism]** because **[a reason from the numbers/requirements]**."*
