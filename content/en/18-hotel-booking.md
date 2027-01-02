---
number: 18
title: Hotel Booking
core: "A hotel sells nights. A booking for three nights must get all three, or none."
ideas:
- "The day you leave **does not count**: `[check_in, check_out)`. Somebody else can sleep there that night."
- "Count rooms by **(room type, date)**, and you can sell a few more than you have. Count each single room, and you cannot."
- "Hold all nights in **one transaction**. The number of changed rows must be the number of nights."
- "**Overbooking is a decision of the business.** You need a limit in percent, and a plan for guests who come and find no room."
quiz:
- q: "A guest stays from 10 June to 12 June. How many nights is that?"
  a: "Two nights: the 10th and the 11th. Someone else can check in on the 12th."
- q: "Why is inventory by room type better than by room number?"
  a: "There are far fewer rows, you can sell a few rooms too many on purpose, and the front desk can choose the room when the guest arrives."
- q: "You hold 3 nights but only 2 rows were updated. What do you do?"
  a: "Roll back everything. One night is full, and you must not hold only a part of the stay."
sources:
- title: 'PostgreSQL: Range Types'
  url: https://www.postgresql.org/docs/current/rangetypes.html
---

### 18.1 How it differs from Flight

**What you sell is a night in a room.**

- 1 room for 3 nights is **3 "cells"** (room 101 on the 10th, 11th and 12th). You must take **all 3 cells in one step**.
- In the flight problem, one booking had **several flights**. Here, one booking has **several nights of one room**.

**Selling too many rooms on purpose (overbooking):**

- Some guests never come. So hotels sell **a few more** rooms than they have.
- How many more? It **changes**: with the room type, the day, the season, and **where the guest booked** (guests from agents cancel more often). The hotel sets it **in a table** (Revenue Management).
- ❌ **Never write 110% into your code.**
- **Warn somebody early**, when you are close to the limit (max − 5%).

**Each night has its own price**, so `price_locked` is the **sum** of the nights.
🧪 Friday night 1.2M, Saturday 1.5M, Sunday 1.0M (VND) → `price_locked = 3.7M`.

### 18.2 Cache

| Key | Meaning |
| --- | --- |
| `unavailable_rooms:{hotelId}:{date}` | A **Set** of the rooms (`room_id`) that are taken on this day |
| `room_cache_initialized:{hotelId}:{date}` | A flag that tells **"nobody has booked"** from **"the cache was lost"** |
| `booking:pending:{id}` | TTL: a hold waiting for payment |
| `payment:pending:{id}` | TTL: waiting for the webhook |

**One Lua script for all nights:** is the cache filled? Look at each day (`SISMEMBER`). **One night is taken? Then the answer is no.** All free? Take them all (`SADD`).
🧪 A guest wants room 101 for the nights of 10, 11 and 12 November (3 nights). Night 11 is taken. So the whole booking is refused, and nights 10 and 12 are **not** held.

**When a key in Redis expires, the room is not free by itself.** You need **2 jobs**:

- **(A) Clean up, every minute:** find old bookings in the DB, set `EXPIRED`, free the rooms, and remove them from Redis (`SREM`, `DEL`).
- **(B) Repair, every few minutes:** the DB says `AVAILABLE` but Redis says "taken"? Remove it with `SREM`.
- Both copy only **from the DB to Redis**.

### 18.3 How to store the rooms (`room_inventory`)

**Way A (each room, each night):** `room_inventory(room_id, date, status, version)`, **1 row** for one room on one day.

- For a new room, **create the next 365 days**. Then a job adds one more day every night (`today+366`).
- 500 hotels × 200 rooms × 365 ≈ **36.5M rows**. That is fine with the primary key `(room_id, date)`, if you **move old days away**.
- ✅ Good when guests choose **one exact room**.
- ⚠️ **No overbooking:** there is only one row for each room and night, so you can never sell more than 100%.

**Way A2 (by room type). Real hotels do it like this:**

```sql
room_type_inventory(hotel_id, room_type_id, date, total_inventory, total_reserved,
                    PRIMARY KEY (hotel_id, room_type_id, date))
-- hold :n rooms for every night in [check_in, check_out); 5% buffer ⇒ :limit_pct = 105
UPDATE room_type_inventory SET total_reserved = total_reserved + :n
WHERE hotel_id=:h AND room_type_id=:t AND date >= :check_in AND date < :check_out
  AND (total_reserved + :n) * 100 <= total_inventory * :limit_pct;
-- rows must = number of nights; if fewer, roll back the whole transaction
```

- The guest books a **type** (Deluxe). The front desk **chooses the room when the guest arrives**. Overbooking is just a number in the `WHERE`.
- Far fewer rows: 500 hotels × ~10 types × 365 ≈ **1.8M rows** instead of 36.5M.

**Way B (from–to):** `rooms` + `bookings(duration tstzrange, EXCLUDE ...)`. **You do not create days in advance.**

- ❌ "How many rooms are left?" is **slow**, and overbooking is hard to count.

→ **For a hotel take A2**, because of the overbooking. Add A if guests can choose an exact room. **For parking take B** (see 19).

### 18.4 When there are really too many guests (3 layers)

1. **Avoid it:** the limit changes with the situation.
2. **See it early:** an alert when you are close.
3. **"Walk" a guest** (this is a **Saga** of its own): there is no room, so some guests must sleep in another hotel.
   - Who has to go? Give every guest a **`walk_priority_score`**: a loyal guest, a guest who has paid and cannot cancel, where they booked, and when.
   - This guest gets `status = WALKED`, and a **better room for free** or a **room in a partner hotel**, plus the **difference in money** and a **voucher**.
   - Send `BookingWalked`, so that **the guest hears it before the trip, not at the front desk**.
   - This needs data from many places, so make it its **own service** (Overbooking Resolution Service).

**Search:**

- **Small or medium:** search in **Postgres** (GIN full-text + B-Tree).
- **Big**, with filters that count, such as "price 0–$50 (120 results)": you need **Elasticsearch (ES)**.
- 🎤 **Say at which size** you would change to ES.

### 18.5 📊 The room × date grid (room-nights)

```
              Night 10  Night 11       Night 12  Night 13
 Room 101  │   ■ A      ■ A            ■ A       ·               ■ = held (A books 101 from night 10 → 12, 3 nights)
 Room 102  │   ·        ■ B            ■ B       ■ B
 Room 103  │   ·        ·              ·         ·               · = free
 Guest C wants room 101 on night 11→12    ──▶ nights 11 and 12 taken by A ───▶ REJECT THE WHOLE BOOKING (all-or-nothing by date)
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
