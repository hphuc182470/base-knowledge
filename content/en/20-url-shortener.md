---
number: 20
title: URL Shortener
part: E
core: "URL shortening is a read-heavy problem: generate short codes that never clash, then redirect as fast as possible."
ideas:
- "7 base62 characters give about **3.5 trillion** codes."
- "**Counter + base62** never clashes but can be guessed; **random** codes are hard to guess but must be checked for clashes."
- "**301** lets browsers remember for a long time, which cuts load but loses statistics; **302** keeps the statistics."
- "Reads touch almost only the cache; click records go through a queue and never hold up the redirect."
quiz:
- q: "Why not hash with MD5 and cut it to 7 characters?"
  a: "Cutting raises the chance of a clash, so you still have to check the DB. It also gives two users the same code for the same URL."
- q: "301 or 302 if you need to count clicks?"
  a: "302, because every click comes back to the server. With 301 the browser may remember and never call again."
- q: "How do you make counter-based codes impossible to guess?"
  a: "Scramble the number with a keyed permutation before converting to base62, or use random codes."
sources:
- title: 'RFC 9110: Redirection 3xx'
  url: https://www.rfc-editor.org/rfc/rfc9110#name-redirection-3xx
---

### 20.1 How it differs from Booking

- **No scarce resource is contended** (anyone can shorten URLs freely) → **no need** for Redis atomic locks, Lua, Optimistic/Pessimistic, Saga or CDC/ES. Idempotency is light (against double submits).
- **The focus:** a **very lopsided read/write ratio**, **ID generation**, **cache stampedes**.
- The cache here **only speeds up reads** (it does not affect correctness); **eventual consistency** is acceptable.

### 20.2 Estimate & API

- 100M URLs/month ≈ **40 writes/s**; redirects are ~100 times that ≈ **4000 reads/s** → **a cache is a must**.
- 6 billion records × ~500B ≈ **3TB / 5 years** → consider **sharding**.

🧪 **The arithmetic:** 100M / (30 days × 86,400 s) ≈ 38.6 ≈ 40 writes/s. 100M × 12 months × 5 years = 6 billion. 6 billion × 500B = 3 TB.

```
POST /urls {longUrl, customAlias?, expiresAt?} → {shortUrl}
GET  /{shortCode} → 302 Redirect
urls(id, short_code, long_url, created_at, expires_at, user_id, click_count)
```

### 20.3 Generating codes

| Way | Pros / cons |
| --- | --- |
| **Hash + cut to N characters** | Prone to **collisions**, needs retries/checks |
| **Auto-increment ID + Base62** | **Never clashes**, no check needed. If you worry that the **order can be guessed** → XOR/permute the bits before encoding |

**Why Base62 (a-z A-Z 0-9)?**

- **Safe in URLs** (Base64 has `+ / =`, which need escaping; the URL-safe variant is still less simple).
- **Shorter** than Base10/Base16 (~5.95 bits/character): 1 billion → ~**6 characters**.
- **Easy to implement yourself** by taking remainders modulo 62.

🧪 **Base62 example (id = 125):**

```java
String ALPHABET = "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ";
StringBuilder sb = new StringBuilder();
for (long n = 125; n > 0; n /= 62) sb.append(ALPHABET.charAt((int)(n % 62)));
// 125 % 62 = 1 → '1' ; 125/62 = 2 → 2 % 62 = 2 → '2' → reverse → "21"
```

**Sharding & ID:**

- Each shard = **its own DB instance** → separate auto-increments would **clash across shards**.
- Solution: **ID Generator + range-based allocation:** each shard **requests a range of IDs in advance** (A: 1–1M, B: 1M+1–2M…), increments within it, and **asks for more only when it runs out**. The shard that generates an ID **stores it on that shard**.
- (**Which shard to read from or write to** is a separate **routing** problem: map the ID range to its shard, use `id % number_of_shards`, or **consistent hashing** if needed.)
- **Sharding is like hashing** in that you compute which shard to write to; it **differs from partitioning** in that it spans **several servers**.

### 20.4 Redirect & cache

```
GET /abc → Redis HIT → 302
         → MISS → DB → write Redis → 302
```

- **The 80/20 rule:** a few hot URLs take most of the traffic. Redis: `volatile-lru`/`allkeys-lru` + a TTL (from `expires_at` or fixed).
- A **viral URL = a hot key** → use the anti-stampede techniques (section 14.5).

**301 vs 302:**

| | 301 (Moved Permanently) | 302 (Found) |
| --- | --- | --- |
| Browser cache | **Yes** (lighter on the server) | No, always asks the server again |
| Analytics (click counts) | ❌ **Lost** | ✅ Yes |
| Changing the target later | ❌ Not possible | ✅ Possible |
| Server load | Low | Higher |

→ If you need analytics → **302 + a good cache** (add `Cache-Control: no-store` to make sure browsers do not keep it).

🎤 **When the question changes midway:** *"This differs from Booking because nothing is contended, so I do not use a Saga or atomic locks. The focus is handling the read load and generating IDs at scale."*

### 20.5 📊 URL Shortener architecture

```
 Client ─▶ LB ─▶ App servers (stateless) ──────────┬─▶ Redis (cache: shortCode → longUrl)   ◀─ 80% of requests stop here
                                                   │         │ MISS
                                                   │         ▼
                                                   └─▶ DB (shard 0 | shard 1 | shard 2 ...)    ◀─ source of truth
 ID Generator (hands a range of IDs to each shard)  ─▶ ID ─▶ Base62 ─▶ shortCode
```

### 20.6 📊 Allocating IDs by range (range-based allocation)

```
 The ID Generator keeps a record of "how far I have allocated":
   Shard A asks for a range ──────────▶ [1 .. 1 000 000]            A increments 1,2,3... within its range (asks nobody else)
   Shard B asks for a range ──────────▶ [1 000 001 .. 2 000 000]
   Shard A runs out                   ─▶ asks for the next range [2 000 001 .. 3 000 000]
 ⇒ Global IDs never clash, and a write does NOT need to call a central service each time.
```

### 20.7 📊 Converting ID → Base62

```
 id = 125,                            alphabet: 0-9 a-z A-Z (62 characters, positions 0..61)
   125 ÷ 62 = 2 remainder 1                 ─▶ char[1] = '1'
     2 ÷ 62 = 0 remainder 2                 ─▶ char[2] = '2'            (stop when the quotient = 0)
   Read the remainders from BOTTOM TO TOP:       "21"          ⇒ short URL: https://s.io/21
 Length: 62^6 ≈ 56.8 billion ⇒ 6 characters are enough for tens of billions of URLs;  62^7 ≈ 3.5 trillion.
```

### 20.8 📊 Sequence: 301 vs 302

```
 301 (cached permanently)                                302 (always asks again)
 Client ─GET /abc─▶ Server                                Client ─GET /abc─▶ Server ─(count click)─▶ returns 302 Location: long
 Client ◀─301 Location: long─                             Client ─GET long─▶ ...
 Next time: the browser goes STRAIGHT to long,            Next time: still asks the Server
          the server does NOT see the request ⇒ no analytics, the target cannot be changed
```

### 20.9 Going further: details often asked next

- **A custom alias is taken:** `INSERT` with `UNIQUE(short_code)` → on a clash return error 409.
- **Expiry (`expires_at`):** check it on redirect (return 410 Gone) + an asynchronous cleanup job.
- **Click analytics:** push a "click" event to Kafka and process it asynchronously; do **not** write to the DB in the redirect path (keep redirects fast).
- **Blocking lookups of codes that do not exist** (cache penetration): cache the empty result with a short TTL, or use a **Bloom filter**.
- **Preventing abuse:** rate limit by IP/API key (section 22).

### 20.10 Updates and further notes

**307 and 308** are stricter versions of 302 and 301: the browser must **keep the method** (a POST stays a POST). For short links opened with GET there is no difference.

**Safety is often forgotten.** Accept only `http`/`https`, check for malicious URLs, limit how often links can be created, and do not let links point back at the service itself (redirect loops).
