---
number: 19
title: Parking Lot Booking
core: "Parking is a problem of overlapping time ranges: two ranges must not overlap on the same spot."
ideas:
- "Two ranges overlap when `start1 < end2 AND start2 < end1`."
- "PostgreSQL's **exclusion constraint** blocks overlaps in the DB itself; locking in code is only an extra layer."
- "The constraint must **ignore cancelled bookings**."
- "Finding the nearest car park needs a spatial index (**GiST**), and the index must match the exact expression in the query."
quiz:
- q: "Write the condition for two time ranges overlapping."
  a: "start1 < end2 AND start2 < end1, with half-open ranges [start, end)."
- q: "Why is \"SELECT to check it is free, then INSERT\" wrong?"
  a: "Two transactions both see it free and both insert. You need a DB constraint, or a lock on one shared row such as the row of the parking spot."
- q: "Why do you need btree_gist?"
  a: "By default GiST does not support equality on integers or uuids. This extension adds it, so spot_id can be combined with a time range."
sources:
- title: 'PostgreSQL: Exclusion Constraints'
  url: https://www.postgresql.org/docs/current/ddl-constraints.html#DDL-CONSTRAINTS-EXCLUSION
- title: 'PostGIS: ST_DWithin'
  url: https://postgis.net/docs/ST_DWithin.html
---

### 19.1 What is different

- **Continuous time** (customers pick any range, e.g. 13:20–15:45), not discrete days.
- **Search is mainly a geo-query** ("car parks near me"): PostgreSQL + **PostGIS** `ST_DWithin` is enough. **No ES needed.**
  - 🎤 Say this up front so nobody thinks you are **over-engineering**. The exception: when you add filters for amenities/ratings.
- There are **physical events** (cars entering/leaving: sensors/cameras/QR), and **walk-in customers** (pay-per-use) **share the same source of truth** about free spots with those who booked.
- **Small estimates** (≈ 3 QPS, peak ≈ 60) → **1 DB + a read replica** is enough.

### 19.2 The bucket model (an approximation)

Split time into **hourly buckets**: `slot_inventory(lot_id, date, hour_bucket, available_count)`; `hour_bucket` 0–23 (13 = 13:00–14:00).

**A booking touches several buckets:** `start = floor(s)`, `endExclusive = ceil(e)` → buckets `[start, endExclusive-1]`.
🧪 **Example:**

- 13.5 → 15.5: `floor(13.5)=13`, `ceil(15.5)=16` → bucket `[13,14,15]`.
- Ends exactly at 15.0: `ceil(15.0)=15` → buckets `[13,14]` (**bucket 15 is not locked needlessly**).
- **Multi-key Lua** as in Flight (check/deduct several buckets; `-1` → DB fallback).
- **Pessimistic in the DB:** 2 people book when `available_count=10` → **one waits, then deducts too** (no failure; it only fails at 0).

⚠️ **Limitation:** buckets are **an approximation**. 13:00–13:20 and 13:40–14:00 **do not overlap** but share bucket 13 → a customer may be **refused unfairly**. Solutions: **15-minute buckets** (more keys) or **no buckets at all**.

**Fallback DB check overlap:**

```sql
-- 2 ranges overlap  ⇔  NOT (the old one ends before the new one starts OR the old one starts after the new one ends)
NOT (end_time <= :new_start OR start_time >= :new_end)
```

### 19.3 Flexible time → Exclusion Constraint (PostgreSQL)

```sql
CREATE EXTENSION btree_gist;
CREATE TABLE bookings(id UUID PRIMARY KEY, spot_id BIGINT, duration TSTZRANGE, status VARCHAR,
  EXCLUDE USING GIST (spot_id WITH =, duration WITH &&)
    WHERE (status NOT IN ('CANCELLED','EXPIRED')));   -- cancelled bookings must not block later ones
```

- The DB **itself rejects** an `INSERT` with **the same `spot_id`** and an **overlapping time range** (`&&` = overlap). Like `UNIQUE`, but for **ranges**.
- **GiST index:** the kind of index specialised for ranges/overlaps.

🧪 **Example:** spot 7 already has a booking for `[13:00, 15:00)`. `INSERT` `[14:00, 16:00)` for spot 7 → **rejected**. `INSERT` `[15:00, 17:00)` → **accepted** (touches the edge, no overlap). `INSERT` `[14:00, 16:00)` for spot 8 → accepted.

**This is an Optimistic mechanism** (write freely, the DB reports conflicts), **not Pessimistic** (there is no existing row to lock when you `INSERT` a new one).

**Flow:**

1. **Find 1 spot** with no booking overlapping the time range … `LIMIT 1 FOR UPDATE SKIP LOCKED`.
2. **`INSERT`**; on a race you get `DataIntegrityViolationException` → **try another spot in a new transaction** (PostgreSQL aborts the whole transaction after an error, unless you use a savepoint).

- Step 1 is only a **best-effort hint**; step 2 (the constraint) is the **final protection**.

**`SKIP LOCKED`:** skips locked spots instead of waiting → N requests **spread over N different spots**, with fewer retries under high contention. Add it only when you have **measured** high contention (a small car park, rush hour).

- This model is right when **each row is 1 specific spot (capacity = 1)**; a car park with **N equivalent spots** needs an extra step to choose one.
- **Redis is now only a soft lock** on `lot_id` for a few seconds to reduce load; it **does not decide right or wrong**.
- **Trade-off:** exact to the minute with simple logic, but **every request hits the DB**, which is acceptable because Parking traffic is low.

### 19.4 📊 Hourly buckets: floor / ceil

```
 Time axis:        13:00    14:00    15:00    16:00
 bucket:           [  13  ][  14  ][  15  ]
 Booking 13:30 → 15:30:   ─────────────────          start=floor(13.5)=13, endExclusive=ceil(15.5)=16
                  takes buckets 13,14,15           ⇒ [13, 14, 15]
 Booking 13:30 → 15:00:   ─────────────           ceil(15.0)=15 ⇒ [13, 14]    (bucket 15 NOT locked needlessly)
 Limitation: 13:00–13:20 and 13:40–14:00 do not overlap but share bucket 13 ⇒ may be refused unfairly.
```

### 19.5 📊 The Exclusion Constraint (time ranges must not overlap)

```
 Spot 7 already has:  ├───────── 13:00 – 15:00 ──────┤
 Try to INSERT:
   14:00 – 16:00           ├─────────────────┤         ⇒ OVERLAP ✖ the DB rejects it (&&)
   15:00 – 17:00                             ├──────┤  ⇒ touches the edge, no overlap ✔ (half-open range [)
   11:00 – 13:00      ├────┤                            ⇒ touches the edge ✔
 Spot 8 (another spot): 14:00 – 16:00 ⇒ ✔ (the constraint is per spot_id)
```

### 19.6 📊 The booking flow with SKIP LOCKED

```
 Request ────────────▶ ① SELECT a spot free in this range ... LIMIT 1 FOR UPDATE SKIP LOCKED
                │ (spots locked by others       → SKIPPED, take the next)          ← a best-effort hint
                ▼
            ② INSERT booking(spot_id, duration)
                │ success    ─▶ done
                │ DataIntegrityViolation (a race, someone got in first) ────▶ back to ①, try another spot
 Step ② (the constraint) is the FINAL PROTECTION; step ① only reduces retries.
```

### 19.7 Going further: geo-queries with PostGIS

```sql
-- Find car parks within 1km of the coordinates (lng, lat), sorted by distance
SELECT id, name
FROM parking_lots
WHERE ST_DWithin(location::geography, ST_MakePoint(:lng, :lat)::geography, 1000)
ORDER BY ST_Distance(location::geography, ST_MakePoint(:lng, :lat)::geography)
LIMIT 20;
-- The index must match the query expression. Simplest: declare the column as geography(Point,4326) and drop every ::geography.
-- If the column is geometry:  CREATE INDEX ON parking_lots USING GIST ((location::geography));
```

```
 Centre = customer's position  ◯ 1km radius: only car parks inside the circle are returned (thanks to the GiST index, no full table scan)
```

### 19.8 Updates and further notes

**PostgreSQL 18 has a shorter syntax** for non-overlapping time constraints:

```sql
CREATE EXTENSION btree_gist;   -- needed for number/uuid types in a GiST index

CREATE TABLE parking_bookings (
  spot_id  bigint,
  duration tstzrange,
  PRIMARY KEY (spot_id, duration WITHOUT OVERLAPS)
);
```

This syntax does **not** accept a `WHERE` condition, so if cancelled bookings stay in the same table, keep using `EXCLUDE … WHERE (…)` as above.
