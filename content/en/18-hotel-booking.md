---
number: 18
title: Hotel Booking
part: E
core: "Unlike flights, hotels sell each night in a date range, so one booking must succeed on every night or on none."
ideas:
- "The date range is **half-open**, `[check_in, check_out)`: the checkout night does not count."
- "Inventory by **(room type, date)** allows overbooking; inventory by individual room does not."
- "Hold several nights in **one transaction**; the number of rows updated must equal the number of nights."
- "**Overbooking is a business decision**: it needs a percentage limit and a procedure for guests who arrive when there is no room."
quiz:
- q: "A guest stays from 10 June to 12 June. How many nights is that?"
  a: "Two nights: the 10th and the 11th. Someone else can check in on the 12th."
- q: "Why is inventory by room type better than by room number?"
  a: "Far fewer rows, controlled overselling becomes possible, and the front desk can assign rooms flexibly at check-in."
- q: "You hold 3 nights but only 2 rows were updated. What do you do?"
  a: "Roll back the whole transaction. One night is sold out, so you must not hold part of the stay."
sources:
- title: 'PostgreSQL: Range Types'
  url: https://www.postgresql.org/docs/current/rangetypes.html
---

### 18.1 How it differs from Flight

**The unit of booking = a room-night** (a room × several consecutive nights).

- Booking 1 room for 3 nights takes **3 "cells"** (room 101 on nights 10, 11, 12). → You need an **atomic multi-key operation over the dates of one room** (each "leg" is a night).
- Unlike Flight: a Flight booking covers **different flights**; a Hotel booking covers **several dates of the same room**.

**Deliberate overbooking** (because of no-shows/cancellations):

- Hotels sell **slightly more** rooms than they have, knowing some guests will not come.
- The buffer % must be **dynamic**, by room type, date, season, **channel** (agents cancel more than direct guests) and no-show history. It is a **configuration table adjusted by Revenue Management**.
- ❌ **Do not hardcode 110%**.
- **Early warning** when the overbooking rate nears the limit (max − 5%).

**Prices differ per night** → `price_locked` is the **total** over the nights.
🧪 Friday night 1.2M, Saturday 1.5M, Sunday 1.0M (VND) → `price_locked = 3.7M`.

### 18.2 Cache

| Key | Meaning |
| --- | --- |
| `unavailable_rooms:{hotelId}:{date}` | A **Set** of held `room_id`s, per date |
| `room_cache_initialized:{hotelId}:{date}` | A flag that tells **"nobody has booked"** from **"the cache was lost"** |
| `booking:pending:{id}` | TTL: a hold waiting for payment |
| `payment:pending:{id}` | TTL: waiting for the webhook |

**Atomic Lua over N dates:** check the init flag → `SISMEMBER` for each date → if **any night is taken**, **fail everything** → `SADD` all the nights.
🧪 A guest books room 101 for the nights of 10–12 November (3 nights): if night 11 is taken → reject the whole booking and do not hold nights 10 and 12.

**A TTL does not release a room by itself** → you need a **scheduler**. There are **2 kinds**:

- **(A) Expiry cleanup** every minute: DB → `EXPIRED`, release inventory, `SREM` the cache, `DEL` pending.
- **(B) Reconcile** every few minutes: idempotent `SREM` of rooms the DB already marks `AVAILABLE`.
- Both go **one way, DB → Redis**.

### 18.3 `room_inventory` must be seeded

**Option A (room-night):** `room_inventory(room_id, date, status, version)`, with **1 row** per (room, date).

- **Seed the next 365 days** when a room is created + a daily **rolling horizon job** that adds the day `today+366`.
- Scale: 500 hotels × 200 rooms × 365 ≈ **36.5M rows** → feasible with an index on `(hotel_id, room_id, date)` and **archiving** of past dates.
- ✅ Matches Redis per date; fits when guests choose **an exact room number**.
- ⚠️ **Cannot express overbooking:** each (room, night) has only one row, so you can never sell more than 100%.

**Option A2 (by room type), how real hotel systems do it:**

```sql
room_type_inventory(hotel_id, room_type_id, date, total_inventory, total_reserved,
                    PRIMARY KEY (hotel_id, room_type_id, date))
-- hold :n rooms for every night in [check_in, check_out); 5% buffer ⇒ :limit_pct = 105
UPDATE room_type_inventory SET total_reserved = total_reserved + :n
WHERE hotel_id=:h AND room_type_id=:t AND date >= :check_in AND date < :check_out
  AND (total_reserved + :n) * 100 <= total_inventory * :limit_pct;
-- rows must = number of nights; if fewer, roll back the whole transaction
```

- Guests book a **room type** (Deluxe), and the front desk **assigns the room number at check-in**. Overbooking is just a number in the `WHERE`.
- Far fewer rows: 500 hotels × ~10 types × 365 ≈ **1.8M rows** instead of 36.5M.

**Option B (interval):** `rooms` + `bookings(duration tstzrange, EXCLUDE ...)`, **no seeding needed**.

- ❌ The query "how many rooms are left" is **slow**, and overbooking is hard to compute.

→ **Hotel chooses A2** (because it needs overbooking; add A if guests can choose an exact room); **Parking chooses B** (see 19).

### 18.4 When overbooking really happens (3 layers)

1. **Prevention:** a dynamic buffer.
2. **Early detection:** alerts near the limit.
3. **The "Walk" procedure** (its own **Saga**): when there really are not enough rooms, some guests must be moved elsewhere.
   - Compute a **`walk_priority_score`** (loyalty, prepaid non-refundable, channel, recent booking date) to choose who is walked.
   - A walked guest: `status = WALKED`; a **free upgrade** or a **move to a partner hotel** + **refund of the difference** + **credit**.
   - Publish `BookingWalked` so that **Notification can tell the guest before check-in time**.
   - The logic is **cross-domain** → a separate **Overbooking Resolution Service** (a read model combining loyalty/payment/channel).

**Search:**

- **Small–medium** scale: use **Postgres** (GIN full-text + B-Tree).
- **Large** scale (facet aggregation such as "price 0–$50 (120 results)") → needs **ES**.
- 🎤 **State the threshold clearly** for moving to ES.

### 18.5 📊 The room × date grid (room-nights)

```
              Night 10  Night 11       Night 12  Night 13
 Room 101  │   ■ A      ■ A            ■ A       ·               ■ = held (A books 101 from night 10 → 12, 3 nights)
 Room 102  │   ·        ■ B            ■ B       ■ B
 Room 103  │   ·        ·              ·         ·               · = free
 Guest C wants room 101 on night 11→12    ──▶ nights 11 and 12 taken by ─────▶ REJECT THE WHOLE BOOKING (all-or-nothing by date)
 Redis: unavailable_rooms:{hotel}:{date} = Set of held room_ids;                   Lua checks and SADDs all the nights at once.
```

### 18.6 📊 Overbooking and the "Walk" procedure

```
 Real rooms: 100.                 Dynamic buffer 5% ⇒ sell at most 105.
 Check-in day:   103 guests arrive                    ⇒ 3 rooms short.
        │
        ▼
 Overbooking Resolution Service: compute walk_priority_score for each booking (loyalty, prepaid, channel, date)
        │                   choose the 3 guests with the LOWEST score
        ▼
 Each walked guest:  status = WALKED ──────────────────────▶ free upgrade OR moved to a partner hotel
                     + refund of the difference + credit ─────────────▶ publish BookingWalked ─▶ Notification (before check-in time)
 3 layers: Prevention (dynamic buffer) ▶ Early detection (alerts near the limit) ▶ Resolution (Walk Saga)
```
