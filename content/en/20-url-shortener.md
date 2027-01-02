---
number: 20
title: URL Shortener
core: "A short link is made once and clicked very often. Make codes that are never the same, and send people on as fast as you can."
ideas:
- "7 characters (a–z, A–Z, 0–9) give about **3.5 trillion** codes."
- "**Count up and write the number in base62**: codes are never the same, but people can guess the next one. **Random codes**: hard to guess, but you must check if a code is already used."
- "**301**: the browser remembers the address, so you have less work but no statistics. **302**: every click comes to you, so you can count."
- "Almost every read comes from the cache. Counting a click goes into a queue and never makes the user wait."
quiz:
- q: "Why not hash with MD5 and cut it to 7 characters?"
  a: "If you cut it, two links can get the same code, so you must check the DB anyway. And two users with the same link would share one code."
- q: "301 or 302 if you need to count clicks?"
  a: "302, because every click comes back to your server. With 301, the browser remembers and may never ask again."
- q: "How do you make counter-based codes impossible to guess?"
  a: "Mix up the number with a secret key before you write it in base62. Or use random codes."
sources:
- title: 'RFC 9110: Redirection 3xx'
  url: https://www.rfc-editor.org/rfc/rfc9110#name-redirection-3xx
---

### 20.1 How it differs from Booking

- **Nobody fights for anything here.** So you **do not need** locks, Lua, a Saga, or CDC. Only a small protection against double clicks.
- **Three things matter:** **very many more reads than writes**, **how to make the codes**, and **cache stampedes**.
- The cache only makes reading **faster**. If it is a little old, nothing bad happens.

### 20.2 Estimate & API

- 100M links a month ≈ **40 writes a second**. Clicks are ~100 times more: ≈ **4000 reads a second**. So you **need a cache**.
- 6 billion links × ~500B ≈ **3TB in 5 years**. Think about **sharding**.

🧪 **The arithmetic:** 100M / (30 days × 86,400 s) ≈ 38.6 ≈ 40 writes/s. 100M × 12 months × 5 years = 6 billion. 6 billion × 500B = 3 TB.

```
POST /urls {longUrl, customAlias?, expiresAt?} → {shortUrl}
GET  /{shortCode} → 302 Redirect
urls(id, short_code, long_url, created_at, expires_at, user_id, click_count)
```

### 20.3 Generating codes

| Way | Pros / cons |
| --- | --- |
| **Hash, then cut to N characters** | Two links can get **the same code**. You must check and try again |
| **Count up + base62** | **Never the same**, nothing to check. If nobody may guess the next code, mix up the bits first (XOR) |

**Why Base62 (a-z A-Z 0-9)?**

- **Every sign is fine in a URL.** Base64 has `+ / =`, which make trouble there.
- **Short:** 1 billion needs only ~**6 characters** (Base10 and Base16 need more).
- **Easy to write:** divide by 62 again and again, and take the remainders.

🧪 **Base62 example (id = 125):**

```java
String ALPHABET = "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ";
StringBuilder sb = new StringBuilder();
for (long n = 125; n > 0; n /= 62) sb.append(ALPHABET.charAt((int)(n % 62)));
// 125 % 62 = 1 → '1' ; 125/62 = 2 → 2 % 62 = 2 → '2' → reverse → "21"
```

**Several databases (shards) and the numbers:**

- Each shard is **its own database**. If each one counts alone, **two shards give the same number**.
- So each shard **gets a block of numbers** (A: 1–1M, B: 1M+1–2M…). It counts inside its block, and **asks for a new block when this one is used up**.
- (**Which shard has this link?** That is another question. Look in which block the number is, use `id % number_of_shards`, or **consistent hashing**.)
- **Sharding** means: the data is on **several servers**. (Partitioning: several tables on one server.)

### 20.4 Redirect & cache

```
GET /abc → Redis HIT → 302
         → MISS → DB → write Redis → 302
```

- **80/20:** a few links get most of the clicks. In Redis use `volatile-lru` or `allkeys-lru`, and a TTL (from `expires_at`, or a fixed one).
- **A link goes viral?** That is one very popular key. Protect it as in section 14.5.

**301 vs 302:**

| | 301 (Moved Permanently) | 302 (Found) |
| --- | --- | --- |
| Browser cache | **Yes** (lighter on the server) | No, always asks the server again |
| Analytics (click counts) | ❌ **Lost** | ✅ Yes |
| Changing the target later | ❌ Not possible | ✅ Possible |
| Server load | Low | Higher |

→ Want to count clicks? **302 and a good cache.** Add `Cache-Control: no-store`, so that no browser keeps it.

🎤 **If they change the question:** *"This is different from booking, because nobody fights for anything. So I need no Saga and no locks. The work is in the many reads, and in making the codes."*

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

- **The user wants their own code, and it is taken:** `UNIQUE(short_code)` refuses it. Answer 409.
- **The link has an end date (`expires_at`):** check it at every click (answer 410 Gone). A job deletes old links.
- **Counting clicks:** send an event to Kafka and count later. **Do not** write to the DB while the user waits.
- **People ask for codes that do not exist** (cache penetration): remember "not there" for a short time, or use a **Bloom filter**.
- **Somebody creates millions of links:** a rate limit for each IP or API key (section 22).

### 20.10 Updates and further notes

**307 and 308** are like 302 and 301, but the browser must **keep the method**: a POST stays a POST. For a normal click (GET) there is no difference.

**Do not forget safety.** Accept only `http` and `https`. Check if a link is dangerous. Limit how many links one person can create. And do not allow a link to your own service, or people go round in circles.
