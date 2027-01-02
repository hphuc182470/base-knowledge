---
number: 14
title: Redis & Cache
core: "A cache trades freshness for speed. The hard question is not \"how do I store it\" but \"when is this data wrong, and who pays for it\"."
ideas:
- "**Cache-aside** is the default pattern: read the cache, on a miss read the DB and fill the cache; write the DB, then **delete** the cache entry."
- "Always set a **TTL** and add a random part so keys do not expire together."
- "Three accidents: **stampede** (a hot key expires), **penetration** (asking for keys that do not exist), **avalanche** (masses of keys expire at once)."
- "A single Redis command is atomic; for several steps use **Lua**."
quiz:
- q: "When data changes, should you delete the cache entry or overwrite it?"
  a: "Usually delete it. Two concurrent writes may reach the cache in a different order from the DB, whereas after a delete the next read loads the correct version."
- q: "A hot key expires and 10,000 requests rush to the DB. What is the fix?"
  a: "Let one request reload it (a short lock or single-flight) while the others wait or get the old copy; or refresh it early, before it expires."
- q: "Why does releasing a Redis lock require Lua?"
  a: "You must compare the value and then delete, and those two steps must be atomic. Otherwise you may delete someone else's lock."
- q: "Does MULTI/EXEC roll back?"
  a: "No. If one command fails at run time, the others still take effect."
sources:
- title: 'Redis: Key eviction'
  url: https://redis.io/docs/latest/develop/reference/eviction/
- title: 'Redis: Distributed locks'
  url: https://redis.io/docs/latest/develop/clients/patterns/distributed-locks/
- title: 'Redis: Licenses'
  url: https://redis.io/legal/licenses/
- title: Valkey
  url: https://valkey.io/
---

### 14.1 How Redis works (behind the scenes)

**Why is Redis fast?**

- **In-memory:** each command takes microseconds.
- **A single-threaded event loop** executes commands (Redis 6+ adds I/O threads for reading/writing sockets) → **no locks, no races between commands**.
- **I/O multiplexing** (epoll/kqueue): **1 thread watches thousands of sockets**.

**Internal data structures:**

- **String** = **SDS** (Simple Dynamic String).
- A **Hash** uses a **listpack/ziplist** while small (`hash-max-listpack-entries`) to save RAM, then switches to a **hashtable** when large.
- **Sorted Set** = **Skip List + Hash Table**.

**Persistence (saving to disk):**

| | RDB | AOF |
| --- | --- | --- |
| How it works | Periodic **snapshots** | Logs **every write command** |
| Restore | **Fast** | Replays commands → large file, **slow** to load |
| Data loss | Loses data **between 2 snapshots** | Depends on `fsync`: `always` / `everysec` (loses ≤1s) / `no` |
| Other |  | **AOF rewrite** shrinks the file |

✅ Using **both** is recommended: a restart prefers the AOF (less data loss), and RDB is for backups/quick moves. (AOF is **not** a frequent snapshot.)

**Replication:** master–replica, **asynchronous** (full sync by RDB + a command stream through the backlog) → **eventual consistency**. ⚠️ If the master dies before replicating → **data is lost** on failover.

**Eviction (`maxmemory-policy`)**, when RAM is full:

- `noeviction` (**default**): refuses new writes.
- `allkeys-lru`: evicts the least recently used key (among all keys).
- `volatile-lru`: only among keys **with a TTL**.
- `allkeys-lfu` / `volatile-lfu`: evicts the **least frequently accessed** keys (since 4.0), good when some keys are always hot.
- `volatile-ttl`: evicts keys closest to expiry first.
- `allkeys-random` / `volatile-random`.
- `allkeys-lrm` / `volatile-lrm` (recent Redis versions): evicts the key that has gone longest **without being modified**; reads do not count.
- Redis's LRU is **approximate** (by sampling), not exact. The server-level setting: `maxmemory 2gb`.

**TTL:** `SET k v EX 3600`, `EXPIRE k 60`, `TTL k`, `PERSIST k` (removes the TTL).

### 14.2 Atomic & race condition

**"2 people buy the last item":** a single Redis command is **atomic**.

✅ **The right way, `DECR` ("subtract first, ask later"):**

```
remaining = DECR stock
if remaining >= 0 → success
if remaining <  0 → sold out → INCR stock (put it back)  // because DECR went down to -1, bring it back to 0
```

❌ **The wrong way (TOCTOU):**

```
v = GET stock          // both people read: 1
if v > 0: SET stock v-1   // both write 0    → sold twice with only 1 left
```

**Other tools:**

- **`SET key v NX EX 30`:** a **distributed lock** (atomic, with a TTL). ❌ Do not use `SETNX` and a separate `EXPIRE`: if the process dies between the two, the lock is stuck forever.
- **Lua scripts** through `EVAL`: the script is **sent by the app** and runs **inside the Redis process as 1 atomic command**; use `EVALSHA` to avoid resending the whole text.
- Several keys must change atomically together → **Lua** or `MULTI/EXEC`. ⚠️ `MULTI/EXEC` **does not roll back**: if one command fails at run time, the others still take effect.

**Unlocking safely:** compare `lockValue` (a UUID) before `DEL` (**in Lua**, so it is atomic), so that you **never delete someone else's lock** after your own TTL has expired:

```lua
if redis.call('GET', KEYS[1]) == ARGV[1] then return redis.call('DEL', KEYS[1]) else return 0 end
```

🧪 **What goes wrong if you do not compare the value:** A takes the lock (TTL 30s) → works for more than 30s → the lock expires → B takes the lock → A finishes and calls `DEL` → **deletes B's lock**.

### 14.3 Hash

`HSET user:1 name John age 30` groups several fields under **1 key**.

- **Benefits:** saves RAM (listpack); `HGETALL`; update/delete **a single field**; `HINCRBY` is **atomic**.
- **Limits:** **a TTL applies only to the whole key** (`HEXPIRE` per field arrived in Redis 7.4+); a **huge** Hash makes `HGETALL` block Redis for a long time.
- 🧪 Works well for **caching sessions**: `userId`, `roles`, `issuedAt`.

### 14.4 Cache strategy

| Pattern | How it works | Notes |
| --- | --- | --- |
| **Cache-aside** (common) | Read: miss → DB → write cache. Write: **update the DB, then delete the cache entry** | ❌ Do not update the cache, to avoid races |
| **Write-through** | Writes DB + cache together | Consistent, slower writes |
| **Write-behind** | Writes the cache first, **flushes to the DB asynchronously** | Fast, may lose data → only for **counters/analytics** |
| **Read-through** | The **cache** loads from the DB on a miss (e.g. Caffeine's `LoadingCache`). `@Cacheable` looks the same but is really cache-aside done for you by Spring |  |

🧪 **Why "write → delete the cache" and not "update the cache"?** Two concurrent writes: T1 writes DB=1, T2 writes DB=2, but T2 updates the cache first and T1 updates it afterwards → cache=1 while DB=2 (**mismatch**). If you delete instead, the next read reloads the right value from the DB.

**Memcached vs Redis:** Memcached only has string key-values, **no persistence**, is multi-threaded, and has **no built-in replication/clustering**; Redis has **many data structures**, persistence, replication, clustering, pub/sub and Lua → more popular.

### 14.5 Cache Stampede (1 hot key / many keys expiring together)

**What it is:** a hot key **expires** → **thousands of requests** miss at the same moment → **all hit the DB** → the DB is overloaded.

**4 techniques:**

**1) TTL + Jitter**: add a small random amount to the TTL (`3600 + rand(0..300)`). Prevents **many different keys expiring together** because they were seeded at once. ✅ Apply it **by default**.

**2) Distributed Lock**: on a hot key miss → only **1 request** takes the lock and queries the DB; the others **wait/retry**.

```java
if (redis.setIfAbsent("lock:" + key, token, 10s)) {
    try { value = redis.get(key);               // ✅ double-check after getting the lock
          if (value == null) { value = db.load(key); redis.set(key, value, ttl); } }
    finally { unlockIfOwner("lock:" + key, token); }   // compare lockValue when unlocking
} else { sleep(50ms); retry }
```

**3) Logical Expiration / stale-while-revalidate**: **set no real TTL**; store `logicalExpireTime` **inside the value**. Once logically expired → **return the old data at once** + **1 background thread** refreshes it (holding a lock). **Nobody waits**; the trade-off is slightly old data.

**4) Probabilistic early expiration (XFetch)**: refresh **early, with a probability** that grows as expiry approaches (each request decides for itself whether to refresh early).

**Quick pick:**

- **Always use jitter.**
- A "celebrity key" (1 extremely hot key) → **Lock**.
- Need **zero wait** → **Logical Expiration**.

### 14.6 📊 The architecture of a Redis node

```
 Client 1 ─┐
 Client 2 ─┼─▶ I/O multiplexing (epoll) ─▶ ┌─────────────────────────┐
 Client N ─┘   (1 thread, N sockets)       │ Event loop (1 thread)   │ ← runs commands ONE BY ONE
                                           │ GET/SET/DECR/EVAL ...   │   ⇒ no races between commands
                                           └────────────┬────────────┘
                              RAM (data)    ◀───────────┘
                                │ periodic / every write
                                ├─▶ RDB: snapshot
                                └─▶ AOF: log of write commands
```

⚠️ **Consequence:** one **slow** command (`KEYS *`, `HGETALL` on a huge hash, a long Lua script) **blocks every** other client. Use `SCAN` instead of `KEYS`.

### 14.7 📊 Timeline RDB vs AOF

```
 time        ──▶ ──────────────────────────────────────────────────────────▶
 writes: w1 w2 w3 w4 w5 w6 w7 w8 ✖ crash      (before snapshot #2 could run)
 RDB :                    ▲ snapshot #1        ← only up to w6 survives: LOSES w7..w8
 AOF :   w1 w2 w3 w4 w5 w6 w7 w8               ← everysec (fsync every second): loses about the last second
```

### 14.8 📊 Cache-aside (read and write)

```
READ:                                                WRITE:
 App ─▶ GET key ─▶ Redis                              App ─▶ UPDATE DB
         │ HIT ─▶ return                                    │ done
         │ MISS                                             ▼
         ▼                                             DEL key (delete cache)
 App ─▶ SELECT DB ─▶ SET key (with a TTL) ─▶ return    the next read will MISS and reload the right data
```

### 14.9 📊 Cache stampede, avalanche, penetration: telling the 3 apart

```
STAMPEDE (1 HOT key expires):               AVALANCHE (MANY keys expire together / Redis is down):
 1000 req ─▶ MISS at once  ─▶ DB ✖       all keys same TTL ─▶ expire together ─▶ DB is flooded
 Fix: lock / logical expire                  Fix: TTL + JITTER, several Redis nodes, a fallback

PENETRATION (asking for a key that DOES NOT EXIST):
 req id=-1 ─▶ Redis MISS ─▶ DB (not found) ─▶ not cached  ─────▶ the next time hits the DB again (an attack)
 Fix: cache empty results too (short TTL) | a Bloom filter blocks unknown ids | validate input
```

### 14.10 📊 Sequence: a safe distributed lock

```
 App A                                 Redis               App B
  │ SET lock v=uuidA NX EX 30 ──────────▶│                   │
  │◀── OK (A holds the lock) ────────────│                   │
  │                                      │◀── SET lock NX ───│ → nil (B cannot get it, waits/retries)
  │ ...working...                        │                   │
  │ Lua: if GET lock == uuidA then DEL ─▶│                   │ ← ONLY deletes YOUR OWN lock
  │◀── 1 ────────────────────────────────│                   │
  │                                      │◀── SET lock NX ───│ → OK (B gets it)

 If A takes longer than 30s: the lock expires, B takes it; A finishes and calls Lua: the uuid does not match
    → does NOT delete the wrong lock.
 ⚠️ You still need to handle "the lock expires while A is running": a watchdog that renews it (Redisson) only
    REDUCES the risk, because A may hit a GC pause or lose the network. For full correctness: a FENCING TOKEN
    (an increasing number; the DB rejects old tokens) or a DB lock.
```

### 14.11 Going further: Redis data structures and when to use them

| Structure | Typical commands | Used for |
| --- | --- | --- |
| **String** | `SET/GET/INCR/DECR` | Cache, counter, lock |
| **Hash** | `HSET/HGET/HINCRBY` | Object (user, session) |
| **List** | `LPUSH/RPOP/BRPOP` | Simple queues |
| **Set** | `SADD/SISMEMBER/SREM` | Unique sets, seats already held |
| **Sorted Set** | `ZADD/ZRANGE/ZREMRANGEBYSCORE` | Leaderboards, sliding-window rate limits |
| **Bitmap / HyperLogLog** | `SETBIT`, `PFADD` | Attendance, approximate unique counts |
| **Stream** | `XADD/XREADGROUP` | An event log with consumer groups |
| **Pub/Sub** | `PUBLISH/SUBSCRIBE` | Instant notifications (**no history kept**) |

### 14.12 📊 Scaling: Sentinel and Cluster

```
SENTINEL (1 master, automatic failover)
 ┌────────┐ replicate ┌────────┐
 │ Master │──────────▶│Replica │
 └───▲────┘           └────────┘
     │ monitors
 ┌───┴────┐  master dies ─▶ a Replica is promoted
 │Sentinel│ ×3
 └────────┘

CLUSTER (data sharded over 16384 hash slots)
 slot 0–5460     slot 5461–10922    slot 10923–16383
 ┌────────┐      ┌────────┐         ┌────────┐
 │Master A│      │Master B│         │Master C│
 │+Replica│      │+Replica│         │+Replica│
 └────────┘      └────────┘         └────────┘
 slot = CRC16(key) % 16384 ─▶ a key lives on the matching node
 ⚠️ multi-key commands need the same slot → use hash tags {user1}:cart, {user1}:profile
```

### 14.13 Updates and further notes

**When exactly should you delete the cache entry?** After the **commit**. If you delete it inside the transaction, another request can read the old data from the DB and refill the cache. Even when deleting after the commit there is a small gap: a request reads the DB before the write and fills the cache after the delete. A short TTL is the safety net; if you need something tighter, invalidate through CDC.

**Licences and forks.** Redis left the BSD licence in version 7.4. Since **Redis 8**, users choose one of three: RSALv2, SSPLv1 or AGPLv3. **Valkey** is an open source (BSD) fork managed by the Linux Foundation, split from Redis 7.2. For the basic commands in this handbook the two behave the same.

**Hashes with a TTL per field.** `HEXPIRE` exists since Redis 7.4; before that a TTL could only be set on the whole key.
