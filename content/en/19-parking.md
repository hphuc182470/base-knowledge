---
number: 19
title: Parking Lot Booking
core: "Parking sells a piece of time. Two pieces on the same spot must not overlap."
ideas:
- "Two ranges overlap when `start1 < end2 AND start2 < end1`."
- "In PostgreSQL the database itself can stop overlaps (an **exclusion constraint**). A lock in your code is only extra help."
- "The rule must **ignore cancelled bookings**."
- "To find the nearest car park you need an index for places (**GiST**). It must fit exactly the expression in your query."
quiz:
- q: "Write the condition for two time ranges overlapping."
  a: "start1 < end2 AND start2 < end1, with half-open ranges [start, end)."
- q: "Why is \"SELECT to check it is free, then INSERT\" wrong?"
  a: "Two people both see \"free\" and both insert. You need a rule in the DB, or a lock on one row that both must take, such as the row of the spot."
- q: "Why do you need btree_gist?"
  a: "A GiST index alone cannot compare whole numbers or uuids with \"=\". This extension adds it, so you can put spot_id and the time into one rule."
sources:
- title: 'PostgreSQL: Exclusion Constraints'
  url: https://www.postgresql.org/docs/current/ddl-constraints.html#DDL-CONSTRAINTS-EXCLUSION
- title: 'PostGIS: ST_DWithin'
  url: https://postgis.net/docs/ST_DWithin.html
---

### 19.1 What is different

- **Time has no steps.** People choose any time, for example 13:20–15:45, not whole days.
- **Search means: "car parks near me".** PostgreSQL with **PostGIS** (`ST_DWithin`) is enough. **You do not need Elasticsearch (ES).**
  - 🎤 Say this early, so that nobody thinks you build too much. You need it only when there are filters for ratings and so on.
- **Real cars come and go** (sensors, cameras, QR codes). Some people just drive in **without a booking**. They must see **the same free spots** as the people who booked.
- **Small numbers** (≈ 3 QPS, at most ≈ 60). **1 database and a read replica** are enough.

### 19.2 Way 1: cut time into hours (not exact)

Make **one box for each hour**: `slot_inventory(lot_id, date, hour_bucket, available_count)`. `hour_bucket` goes from 0 to 23, and 13 means 13:00–14:00.

**One booking can need several boxes:** `start = floor(s)`, `endExclusive = ceil(e)`, so the boxes are `[start, endExclusive-1]`.
🧪 **Example:**

- 13.5 to 15.5: `floor(13.5)=13`, `ceil(15.5)=16`, so the boxes `[13,14,15]`.
- It ends exactly at 15.0: `ceil(15.0)=15`, so only `[13,14]`. **Box 15 stays free.**
- One **Lua script** takes all the boxes or none, as in the flight problem. `-1` means: ask the DB.
- **With a lock in the DB:** 2 people book when `available_count=10`. **One waits a moment, and then gets a place too.** Only at 0 does it fail.

⚠️ **The weak point:** the boxes are **not exact**. 13:00–13:20 and 13:40–14:00 **do not overlap**, but both need box 13. So a customer can be **refused although there is space**. Use **15-minute boxes** (more keys), or **no boxes at all**.

**Without Redis, ask the DB if the times overlap:**

```sql
-- 2 ranges overlap  ⇔  NOT (the old one ends before the new one starts OR the old one starts after the new one ends)
NOT (end_time <= :new_start OR start_time >= :new_end)
```

### 19.3 Way 2: exact times with an exclusion constraint (PostgreSQL)

```sql
CREATE EXTENSION btree_gist;
CREATE TABLE bookings(id UUID PRIMARY KEY, spot_id BIGINT, duration TSTZRANGE, status VARCHAR,
  EXCLUDE USING GIST (spot_id WITH =, duration WITH &&)
    WHERE (status NOT IN ('CANCELLED','EXPIRED')));   -- cancelled bookings must not block later ones
```

- The **database refuses** a new row if it has **the same `spot_id`** and the **times overlap** (`&&` means "overlap"). It is like `UNIQUE`, but for **from–to**.
- **GiST index:** the kind of index that understands from–to and overlaps.

🧪 **Example:** spot 7 is booked for `[13:00, 15:00)`. `INSERT` `[14:00, 16:00)` for spot 7: **refused**. `INSERT` `[15:00, 17:00)`: **fine**, they only touch. `INSERT` `[14:00, 16:00)` for spot 8: fine.

**This is optimistic:** you write, and the DB tells you if there is a problem. You **cannot lock** a row that does not exist yet.

**The steps:**

1. **Find 1 spot** that is free at this time: … `LIMIT 1 FOR UPDATE SKIP LOCKED`.
2. **`INSERT`.** Somebody was faster? You get `DataIntegrityViolationException`. **Try another spot in a new transaction.** (After an error PostgreSQL ends the whole transaction, unless you use a savepoint.)

- Step 1 is only a **good guess**. Step 2 is the **real protection**.

**`SKIP LOCKED`:** do not wait for a spot that somebody is looking at. Take the next one. So N people get **N different spots** and rarely have to try again. Add it only when you have **measured** that many people fight for few spots.

- This fits when **each row is 1 real spot**. If all spots are the same, you need one more step to choose one.
- **Redis now only helps a little:** it locks the `lot_id` for a few seconds, so that fewer people reach the DB. It **does not decide**.
- **The price:** the times are exact and the logic is simple, but **every request goes to the DB**. For parking that is fine.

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

**PostgreSQL 18 has a shorter way** to write this rule:

```sql
CREATE EXTENSION btree_gist;   -- needed for number/uuid types in a GiST index

CREATE TABLE parking_bookings (
  spot_id  bigint,
  duration tstzrange,
  PRIMARY KEY (spot_id, duration WITHOUT OVERLAPS)
);
```

But it does **not** allow a `WHERE`. If cancelled bookings stay in the same table, keep `EXCLUDE … WHERE (…)` from above.
