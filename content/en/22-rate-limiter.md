---
number: 22
title: Rate Limiter
core: "A rate limiter stops too many requests. The hard part: many servers must count together."
ideas:
- "**Token bucket** allows a short rush, and is the usual choice. The **sliding window counter** is cheap and almost exact."
- "**Fixed window** is simple, but between two windows it lets twice as many through."
- "Count in Redis with **one Lua script**, so that nobody comes in between reading and writing."
- "Answer **429** with `Retry-After`, so the client knows when to come back."
quiz:
- q: "Why does a fixed window let twice the limit through?"
  a: "The limit is 100 a minute. Send 100 in the last second of one minute, and 100 in the first second of the next. That is 200 in 2 seconds."
- q: "How does a token bucket differ from a leaky bucket?"
  a: "In a token bucket you can save tokens and then send many requests at once. A leaky bucket always works at the same speed."
- q: "What is the problem with limiting by IP?"
  a: "A whole company can have one IP, and then all of them are blocked. And an attacker simply changes the IP. Better count by user or API key. Use the IP only where nobody is logged in."
sources:
- title: 'RFC 6585: 429 Too Many Requests'
  url: https://www.rfc-editor.org/rfc/rfc6585
- title: 'IETF draft: RateLimit header fields'
  url: https://datatracker.ietf.org/doc/draft-ietf-httpapi-ratelimit-headers/
---

### 22.1 Clarify

- Limit by **user / IP / API key**?
- Is the limit **strict**, or is a **short rush** allowed?
- It stands in the **API Gateway**.
- It must be **very fast**, because every request goes through it.

### 22.2 Four algorithms

**1) Fixed Window Counter**

- `INCR count:{user}:{minute}` + `EXPIRE`.
- ✅ Simple. ❌ **The problem at the edge:** 100 at the end of one minute and 100 at the start of the next are **200 in 2 seconds**, and both minutes say "fine".

**2) Sliding Window Log**

- Write down the time of every request in a **Sorted Set** (`ZADD ts`). Remove the old ones (`ZREMRANGEBYSCORE`) and count the rest (`ZCARD`).
- ✅ **Exact.** ❌ **Needs a lot of RAM**, because every request is stored.

**3) Sliding Window Counter**

- Formula: `prev × (1 − elapsed_fraction) + cur`.
- 🧪 The limit is 100 a minute. 80 requests in the last minute, 30 in this one, and 25% of this minute is over: `80 × 0.75 + 30 = 90`. So 10 are left.
- ✅ **A good middle way.** Many systems use it.

**4) Token Bucket**

- A bucket holds at most N tokens. New tokens **drop in at a fixed speed** (for example 10 a second). **Each request takes 1 token.** No token, no entry. If the bucket is full, you can use all tokens **at once**.
- Write it in **Lua**: *read the tokens, add new ones, take one, save* **must be one step**.

### 22.3 With many servers

- Several gateways **must count together in one Redis**. If each counts alone, a user can send requests to all of them and get more than allowed.
- **What if Redis is slow or down?** You must decide:
  - **Fail-open:** let everybody in. The service **keeps working**.
  - **Fail-closed:** let nobody in. This is **safer**.
  - Talk about this with the interviewer.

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

- ⚠️ `now_ms` comes from the gateways, and their clocks are never exactly the same. Better take the time from Redis, inside the script: `redis.call('TIME')`.
- If you refuse, answer **HTTP 429 Too Many Requests** with `Retry-After` (and `X-RateLimit-Remaining`).

### 22.7 Updates and further notes

**API and estimates (missing from the original)**

- **The function:** `allow(key, rule) → {allowed, remaining, retry_after}`. The `key` is a user, an API key or an IP. The `rule` says how big the bucket is and how fast it fills. Keep it in the configuration, so you can change it without a deploy.
- **How much RAM?** 10 million users × about 100 bytes ≈ **1 GB**. Set a TTL, so that buckets nobody uses disappear.
- **How slow?** One more call to Redis, usually less than 1–2 ms.

**Decide before Redis dies:** **fail-open** for normal APIs, **fail-closed** for login and for sending OTP codes. A small limit on each server can help in the meantime.

**Which headers are official?** `Retry-After` is an HTTP standard. `RateLimit-*` is still a draft (IETF). `X-RateLimit-*` is different in every company.
