---
number: 22
title: Rate Limiter
part: E
core: "A rate limiter protects the system from overload and abuse; the hard part is counting correctly when many servers count together."
ideas:
- "**Token bucket** allows short bursts and is the default choice; the **sliding window counter** is approximate and cheap."
- "**Fixed window** is simple but lets twice the limit through at the boundary of two windows."
- "Count in Redis with **one Lua script** so nothing gets in between the read and the write."
- "Return **429** with `Retry-After` so clients know when to try again."
quiz:
- q: "Why does a fixed window let twice the limit through?"
  a: "Send 100 requests in the last second of one window and 100 in the first second of the next: 200 requests in 2 seconds with a limit of 100/minute."
- q: "How does a token bucket differ from a leaky bucket?"
  a: "A token bucket lets tokens accumulate, so it absorbs bursts. A leaky bucket drains evenly at a fixed rate."
- q: "What is the problem with limiting by IP?"
  a: "Many users share one IP (NAT, a company) and get blocked unfairly, while attackers change IPs. Prefer the user or API key, and use IPs only for endpoints without login."
sources:
- title: 'RFC 6585: 429 Too Many Requests'
  url: https://www.rfc-editor.org/rfc/rfc6585
- title: 'IETF draft: RateLimit header fields'
  url: https://datatracker.ietf.org/doc/draft-ietf-httpapi-ratelimit-headers/
---

### 22.1 Clarify

- Limit by **user / IP / API key**?
- **Strict**, or allow a **burst**?
- Place it at the **API Gateway**.
- The limiter itself must be **extremely fast** (every request passes through it).

### 22.2 Four algorithms

**1) Fixed Window Counter**

- `INCR count:{user}:{minute}` + `EXPIRE`.
- ✅ Simple. ❌ **Boundary problem:** 100 requests at the end of one minute + 100 at the start of the next = **200 in 2 seconds**, all "valid".

**2) Sliding Window Log**

- Store each request's timestamp in a **Sorted Set**: `ZADD ts`, `ZREMRANGEBYSCORE` (drop old ones), `ZCARD` (count).
- ✅ **Perfectly accurate.** ❌ **Uses a lot of RAM** (stores every request).

**3) Sliding Window Counter**

- Formula: `prev × (1 − elapsed_fraction) + cur`.
- 🧪 Limit 100/minute. Last minute 80 requests, this minute 30, 25% of the minute elapsed → `80 × 0.75 + 30 = 90` → 10 left.
- ✅ **Balanced**, often used in practice.

**4) Token Bucket**

- A bucket holds at most N tokens, **refills at a fixed rate** (e.g. 10 tokens/second), and **each request costs 1 token**; with no token left, requests are refused. **Allows bursts** (a full bucket can be spent at once).
- Implement it in **Lua**, because *read tokens → refill by time → deduct → write* **must be atomic**.

### 22.3 Running it distributed

- Place it at the **API Gateway**; with several Gateway instances → **a central Redis is required** (with **local** counters, a user who spreads requests over instances exceeds the limit).
- **Redis slow/down** → decide:
  - **Fail-open:** let everything through (favours **availability**).
  - **Fail-closed:** block everything (favours **safety**).
  - This is an **architectural decision** to discuss with the interviewer.

### 22.4 📊 The 4 algorithms (same limit of 5 requests/minute)

```
FIXED WINDOW: counts in fixed frames                       SLIDING WINDOW LOG: keeps each request's timestamp
 |  minute 1 |  minute 2 |                                  a 60s window counted BACK from "now"
 5 reqs at the end of m1 + 5 at the start of m2 = 10 reqs   ├──────────────── 60s ────────────────┤ now
 in 2 seconds ⚠️ (boundary problem)                         ZREMRANGEBYSCORE drops old ─▶ ZCARD counts ─▶ ZADD adds

SLIDING WINDOW COUNTER (approximate)                       TOKEN BUCKET
 estimate = prev × (1 − elapsed%) + cur                     ┌───────────┐ refills 1 token/12s
 E.g. prev=4, cur=2, 25% elapsed:                           │ ● ● ● ○ ○ │ each request takes 1 token
 4×0.75 + 2 = 5 ⇒ limit reached                             └───────────┘ bucket full ⇒ allows a BURST of up to 5; no tokens ⇒ 429
```

### 22.5 📊 A distributed rate limiter

```
 Client ─▶ [API Gateway 1] ─┐
 Client ─▶ [API Gateway 2] ─┼─▶ Redis (CENTRAL counters/tokens)  ◀─ atomic Lua: read ─▶ compute ─▶ write
 Client ─▶ [API Gateway 3] ─┘     │ Redis slow/down?
                                  ├─ FAIL-OPEN : let everything through  (favours availability)
                                  └─ FAIL-CLOSED: block everything       (favours safety)
 If each Gateway used a LOCAL counter: a user spreading requests over 3 Gateways ⇒ would get 3 times the limit.
```

### 22.6 Going further: a Token Bucket in Lua (atomic)

```lua
-- KEYS[1]=bucket key | ARGV: capacity, refill_per_sec, now_ms, cost
local d = redis.call('HMGET', KEYS[1], 'tokens', 'ts')
local tokens = tonumber(d[1]) or tonumber(ARGV[1])      -- new bucket: full
local ts     = tonumber(d[2]) or tonumber(ARGV[3])
tokens = math.min(tonumber(ARGV[1]), tokens + (tonumber(ARGV[3]) - ts) / 1000 * tonumber(ARGV[2]))  -- refill
if tokens >= tonumber(ARGV[4]) then
  tokens = tokens - tonumber(ARGV[4])
  redis.call('HSET', KEYS[1], 'tokens', tokens, 'ts', ARGV[3]); redis.call('EXPIRE', KEYS[1], 3600)
  return 1      -- allowed
end
return 0        -- refused (HTTP 429)
```

- ⚠️ `now_ms` is sent by each Gateway, so clock skew makes the refill wrong. It is safer to take Redis's own time inside the script: `redis.call('TIME')`.
- When refusing, return **HTTP 429 Too Many Requests** with a `Retry-After` header (and `X-RateLimit-Remaining`) so the client knows when to retry.

### 22.7 Updates and further notes

**API and estimates (missing from the original)**

- **Interface:** `allow(key, rule) → {allowed, remaining, retry_after}`. `key` is a user ID, API key or IP; `rule` holds the capacity and refill rate, kept in configuration so it can change without a deploy.
- **Estimate:** 10 million active users × about 100 bytes per bucket ≈ **1 GB** of Redis. Set a TTL so that idle buckets disappear.
- **Latency:** one extra Redis call, usually under 1–2 ms in the same region.

**What if Redis dies?** Decide in advance: **fail-open** (let through, fits ordinary APIs) or **fail-closed** (block, fits login and OTP sending). You can add a local limit on each server as a backup layer.

**Standard headers.** `Retry-After` is an HTTP standard. The `RateLimit-*` group is still an IETF draft; `X-RateLimit-*` is each vendor's own convention.
