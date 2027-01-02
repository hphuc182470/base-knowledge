---
number: 14
title: Redis & Cache
core: "A cache is fast, but the data in it can be old. Storing it is easy. The hard question is: when is it wrong, and who suffers?"
ideas:
- "Use **cache-aside**. To read: look in the cache. Not there? Read the DB and put it in the cache. To write: change the DB, then **delete** the cache entry."
- "Always set how long a key lives (**TTL**), and add a random bit, so that not all keys expire together."
- "Three accidents. **Stampede**: one popular key expires. **Penetration**: people ask for keys that do not exist. **Avalanche**: very many keys expire together."
- "One Redis command cannot be interrupted (it is atomic). For several steps together, use **Lua**."
quiz:
- q: "When data changes, should you delete the cache entry or overwrite it?"
  a: "Usually delete it. Two writes can reach the cache in a different order than the DB, and then the cache is wrong. If you delete it, the next reader loads the right value."
- q: "A hot key expires and 10,000 requests rush to the DB. What is the fix?"
  a: "Let only one request load it again (with a short lock), and the others wait or get the old copy. Or load it again early, before it expires."
- q: "Why does releasing a Redis lock require Lua?"
  a: "First you check that the lock is yours, then you delete it. Nobody may come in between, or you delete the lock of somebody else."
- q: "Does MULTI/EXEC roll back?"
  a: "No. If one command fails, the others still count."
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

### 14.1 How Redis works inside

**Why is Redis fast?**

- **It works in RAM.** A command takes microseconds.
- **One thread does the commands, one after the other.** So it needs **no locks**, and two commands can never disturb each other. (Since Redis 6, more threads help with reading and writing the network.)
- **I/O multiplexing** (epoll/kqueue): **1 thread watches thousands of connections** and works only where something has arrived.

**Internal data structures:**

- **String** = **SDS** (Simple Dynamic String).
- A small **Hash** is a compact list (**listpack**, older name **ziplist**), which saves RAM. When it grows (`hash-max-listpack-entries`), it becomes a real **hashtable**.
- **Sorted Set** = **Skip List + Hash Table**.

**Persistence: how Redis saves to disk:**

| | RDB | AOF |
| --- | --- | --- |
| How it works | Takes a **photo** of all data from time to time | Writes down **every change** |
| Start again | **Fast** | It must do all commands again, so it is **slow** |
| What you can lose | Everything since **the last photo** | It depends on `fsync`: `always` / `everysec` (at most about 1s) / `no` |
| Other |  | **AOF rewrite** shrinks the file |

✅ Use **both**. After a restart Redis reads the AOF, because it is more complete. The RDB file is good for backups. (AOF is **not** a photo that is taken more often.)

**Copies (replication):** the master sends its changes to the replicas **a little later** (asynchronous). So a replica can be behind. ⚠️ If the master dies before it has sent a change, this change is **lost**.

**When RAM is full (`maxmemory-policy`)**, Redis throws keys out. You choose which:

- `noeviction` (**default**): throws nothing out, and refuses new writes.
- `allkeys-lru`: the key that nobody has used for the longest time.
- `volatile-lru`: the same, but only keys **with a TTL**.
- `allkeys-lfu` / `volatile-lfu`: the key that is **used least often** (since 4.0). Good when some keys are always popular.
- `volatile-ttl`: the key that expires soonest.
- `allkeys-random` / `volatile-random`: any key.
- `allkeys-lrm` / `volatile-lrm` (new versions): the key that nobody has **changed** for the longest time. Reading does not count.
- Redis does not look at all keys. It takes a few and chooses from them, so LRU is only **about right**. You set the limit with `maxmemory 2gb`.

**TTL:** `SET k v EX 3600`, `EXPIRE k 60`, `TTL k`, `PERSIST k` (removes the TTL).

### 14.2 Atomic commands & race conditions

**"2 people buy the last item":** one Redis command is **atomic**. Nobody can come in between.

✅ **Right: `DECR`. Take one first, then look at the result:**

```
remaining = DECR stock
if remaining >= 0 → success
if remaining <  0 → sold out → INCR stock (put it back)  // because DECR went down to -1, bring it back to 0
```

❌ **Wrong: look first, then write (TOCTOU):**

```
v = GET stock          // both people read: 1
if v > 0: SET stock v-1   // both write 0    → sold twice with only 1 left
```

**Other tools:**

- **`SET key v NX EX 30`:** a **lock for many servers**, with an end time. ❌ Do not use `SETNX` and then `EXPIRE`. If the app dies between the two, the lock stays for ever.
- **Lua script** (`EVAL`): your app sends a small program, and Redis runs it **as 1 single command**. With `EVALSHA` you do not have to send the text every time.
- Several keys must change together? Use **Lua** or `MULTI/EXEC`. ⚠️ `MULTI/EXEC` **has no rollback**: if one command fails, the others still count.

**Giving the lock back safely:** put your own id (a UUID, the `lockValue`) into the lock. Before you `DEL` it, check that the id is still yours (**in Lua**, as one step). Maybe your time was over, and the lock **now belongs to somebody else**:

```lua
if redis.call('GET', KEYS[1]) == ARGV[1] then return redis.call('DEL', KEYS[1]) else return 0 end
```

🧪 **Without this check:** A takes the lock for 30s. A is slow and needs longer. The lock expires, and B takes it. Now A is done and calls `DEL`. **A has just deleted the lock of B.**

### 14.3 Hash

`HSET user:1 name John age 30`: many fields under **1 key**.

- **Good:** saves RAM. You can read everything (`HGETALL`), or change **only one field**. `HINCRBY` is **atomic**.
- **Limits:** **the TTL is for the whole key** (a TTL for one field, `HEXPIRE`, needs Redis 7.4+). And `HGETALL` on a **huge** Hash stops Redis for a long time.
- 🧪 Good for a **session**: `userId`, `roles`, `issuedAt`.

### 14.4 Cache patterns

| Pattern | How it works | Notes |
| --- | --- | --- |
| **Cache-aside** (most used) | Read: not in the cache? Ask the DB and fill the cache. Write: **change the DB, then delete the cache entry** | ❌ Do not write the new value into the cache: two writers can mix up the order |
| **Write-through** | Write to the DB and the cache together | Always the same data, but writing is slower |
| **Write-behind** | Write to the cache, and to the DB **later** | Fast, but you can lose data. Only for **counters and statistics** |
| **Read-through** | **The cache itself** loads from the DB (for example `LoadingCache` of Caffeine). `@Cacheable` looks the same, but it is cache-aside that Spring does for you |  |

🧪 **Why delete, and not write the new value?** T1 writes DB=1, then T2 writes DB=2. But T2 reaches the cache first, and T1 comes after it. Now the cache says 1 and the DB says 2. **Wrong!** If both only delete, the next reader gets the right value from the DB.

**Memcached or Redis?** Memcached is simple: text keys and values, many threads, **nothing is saved to disk**, **no copies**. Redis has **many kinds of data**, saves to disk, and has replicas, a cluster, pub/sub and Lua. That is why most people take Redis.

### 14.5 Cache stampede (1 popular key, or many keys, expire together)

**What it is:** a popular key **expires**. At the same moment **thousands of requests** find nothing in the cache. **They all run to the DB**, and the DB cannot take it.

**4 ways to stop it:**

**1) TTL + jitter:** add a small random number to the TTL (`3600 + rand(0..300)`). Then **keys that were loaded together do not expire together**. ✅ Do this **always**.

**2) A lock:** when the key is gone, only **1 request** takes the lock and asks the DB. The others **wait and try again**.

```java
if (redis.setIfAbsent("lock:" + key, token, 10s)) {
    try { value = redis.get(key);               // ✅ double-check after getting the lock
          if (value == null) { value = db.load(key); redis.set(key, value, ttl); } }
    finally { unlockIfOwner("lock:" + key, token); }   // compare lockValue when unlocking
} else { sleep(50ms); retry }
```

**3) Logical expiration (stale-while-revalidate):** the key **never really expires**. You write the expiry time **into the value** (`logicalExpireTime`). When it is over, everybody **still gets the old value at once**, and **1 thread in the background** loads the new one. **Nobody waits.** The price: the data is a little old.

**4) Early refresh by chance (XFetch):** shortly before the end, each request throws a dice: "shall I load it again now?" The nearer the end, the more often the answer is yes. So somebody does it in time.

**Quick pick:**

- **Jitter: always.**
- One extremely popular key: **a lock**.
- Nobody may wait: **logical expiration**.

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

⚠️ **So be careful:** one **slow** command stops **everybody else**. Examples: `KEYS *`, `HGETALL` on a huge hash, a long Lua script. Use `SCAN`, not `KEYS`.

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

### 14.9 📊 Stampede, avalanche, penetration: three different illnesses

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
| **Set** | `SADD/SISMEMBER/SREM` | Things that must not repeat, seats that are taken |
| **Sorted Set** | `ZADD/ZRANGE/ZREMRANGEBYSCORE` | A list of the best players, rate limits |
| **Bitmap / HyperLogLog** | `SETBIT`, `PFADD` | Who was here today, about how many different visitors |
| **Stream** | `XADD/XREADGROUP` | A log of events, like a small Kafka |
| **Pub/Sub** | `PUBLISH/SUBSCRIBE` | A message right now (**nothing is kept**) |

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

**When exactly do you delete the cache entry?** After the **commit**. If you delete it earlier, somebody can read the old value from the DB and put it back. Even after the commit there is a tiny gap: a slow reader has read the old value before your write, and puts it into the cache after your delete. A short TTL repairs that. Need more? Delete the entry through CDC.

**Licence, and Valkey.** Redis left the free BSD licence in version 7.4. Since **Redis 8** you can choose between RSALv2, SSPLv1 and AGPLv3. **Valkey** is a free copy (BSD) that started from Redis 7.2, and the Linux Foundation takes care of it. The basic commands in this book work the same in both.

**Hashes with a TTL per field.** `HEXPIRE` exists since Redis 7.4; before that a TTL could only be set on the whole key.
