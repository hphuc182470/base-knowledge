---
number: 14
title: Redis & Cache
core: Cache đổi tính tươi mới lấy tốc độ. Câu khó không phải "lưu thế nào" mà là "khi nào dữ liệu này sai và ai chịu hậu quả".
ideas:
- '**Cache-aside** là mẫu mặc định: đọc cache, miss thì đọc DB rồi nạp lại; ghi DB rồi **xoá** cache.'
- Luôn đặt **TTL** và cộng thêm phần ngẫu nhiên để key không hết hạn cùng lúc.
- 'Ba tai nạn: **stampede** (key nóng hết hạn), **penetration** (hỏi key không tồn tại), **avalanche** (hàng loạt key hết hạn).'
- Lệnh đơn của Redis là nguyên tử; nhiều bước thì dùng **Lua**.
quiz:
- q: Cập nhật dữ liệu thì nên xoá cache hay ghi đè cache?
  a: Thường là xoá. Hai lần ghi đồng thời có thể ghi cache ngược thứ tự so với DB, còn xoá thì lần đọc sau tự nạp bản đúng.
- q: Key nóng hết hạn, 10.000 request cùng dồn xuống DB. Chữa thế nào?
  a: Cho một request nạp lại (khoá ngắn hoặc single-flight), các request khác chờ hoặc nhận bản cũ; hoặc làm mới sớm trước khi hết hạn.
- q: Vì sao nhả khoá Redis phải dùng Lua?
  a: Phải so giá trị rồi mới xoá, hai bước đó cần nguyên tử. Nếu không có thể xoá nhầm khoá của người khác.
- q: MULTI/EXEC có rollback không?
  a: Không. Một lệnh lỗi lúc chạy thì các lệnh còn lại vẫn có hiệu lực.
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

### 14.1 Redis hoạt động ra sao (behind the scenes)

**Vì sao Redis nhanh?**

- **In-memory:** mỗi lệnh chỉ tốn micro-giây.
- **Single-threaded event loop** để thực thi lệnh (Redis 6+ có thêm I/O thread cho phần đọc/ghi socket) → **không lock, không race giữa các lệnh**.
- **I/O multiplexing** (epoll/kqueue): **1 thread theo dõi hàng nghìn socket**.

**Cấu trúc dữ liệu nội bộ:**

- **String** = **SDS** (Simple Dynamic String).
- **Hash** dùng **listpack/ziplist** khi nhỏ (`hash-max-listpack-entries`) cho tiết kiệm RAM, rồi chuyển sang **hashtable** khi lớn.
- **Sorted Set** = **Skip List + Hash Table**.

**Persistence (lưu xuống đĩa):**

| | RDB | AOF |
| --- | --- | --- |
| Cách làm | **Snapshot** định kỳ | Ghi **từng lệnh ghi** |
| Restore | **Nhanh** | Replay lại lệnh → file to, load **chậm** |
| Mất dữ liệu | Mất data **giữa 2 snapshot** | Tuỳ `fsync`: `always` / `everysec` (mất ≤1s) / `no` |
| Khác | | Có **AOF rewrite** để thu gọn file |

✅ Dùng **cả hai** là khuyến nghị: restart ưu tiên AOF (ít mất data), RDB dùng để backup/di chuyển nhanh. (AOF **không** phải snapshot thường xuyên.)

**Replication:** master–replica **async** (full sync bằng RDB + stream lệnh qua backlog) → **eventual consistency**. ⚠️ Master chết trước khi kịp replicate → **mất data** khi failover.

**Eviction (`maxmemory-policy`)** — khi đầy RAM:

- `noeviction` (**mặc định**): từ chối ghi mới.
- `allkeys-lru`: đẩy key ít dùng gần đây nhất (trong mọi key).
- `volatile-lru`: chỉ trong các key **có TTL**.
- `allkeys-lfu` / `volatile-lfu`: đẩy key **ít được truy cập nhất** (từ 4.0), hợp khi có nhóm key luôn hot.
- `volatile-ttl`: đẩy key sắp hết hạn trước.
- `allkeys-random` / `volatile-random`.
- `allkeys-lrm` / `volatile-lrm` (bản Redis mới): đẩy key **lâu không được sửa** nhất; đọc không tính.
- LRU của Redis là **xấp xỉ** (lấy mẫu), không chính xác tuyệt đối. Cấu hình mức server: `maxmemory 2gb`.

**TTL:** `SET k v EX 3600`, `EXPIRE k 60`, `TTL k`, `PERSIST k` (bỏ TTL).

### 14.2 Atomic & race condition

**Bài toán "2 người mua item cuối":** lệnh đơn của Redis là **atomic**.

✅ **Cách đúng — `DECR` ("trừ trước, hỏi sau"):**

```
remaining = DECR stock
if remaining >= 0 → thành công
if remaining <  0 → hết hàng → INCR stock (bù lại)   // vì DECR đã trừ xuống -1, phải đưa về 0
```

❌ **Cách sai (TOCTOU):**

```
v = GET stock          // cả 2 người cùng đọc: 1
if v > 0: SET stock v-1   // cả 2 cùng ghi 0 → bán 2 lần chỉ còn 1 hàng
```

**Công cụ khác:**

- **`SET key v NX EX 30`:** **distributed lock** (atomic kèm TTL). ❌ Đừng dùng `SETNX` rồi `EXPIRE` riêng: chết giữa hai lệnh là khoá kẹt vĩnh viễn.
- **Lua script** qua `EVAL`: script được **gửi từ app**, chạy **trong tiến trình Redis như 1 lệnh atomic**; dùng `EVALSHA` để khỏi gửi lại cả đoạn text.
- Nhiều key phải atomic cùng lúc → **Lua** hoặc `MULTI/EXEC`. ⚠️ `MULTI/EXEC` **không rollback**: một lệnh lỗi lúc chạy thì các lệnh khác vẫn có hiệu lực.

**Unlock an toàn:** phải so `lockValue` (UUID) trước khi `DEL` (**bằng Lua** để atomic), để **không xoá nhầm lock của người khác** khi TTL của mình đã hết:

```lua
if redis.call('GET', KEYS[1]) == ARGV[1] then return redis.call('DEL', KEYS[1]) else return 0 end
```

🧪 **Tình huống lỗi nếu không so value:** A lấy lock (TTL 30s) → xử lý quá 30s → lock tự hết hạn → B lấy lock → A xong, gọi `DEL` → **xoá nhầm lock của B**.

### 14.3 Hash

`HSET user:1 name John age 30` — nhóm nhiều field vào **1 key**.

- **Lợi:** tiết kiệm RAM (listpack); `HGETALL`; cập nhật/xoá **riêng 1 field**; `HINCRBY` **atomic**.
- **Hạn chế:** **TTL chỉ đặt được cho cả key** (Redis 7.4+ mới có `HEXPIRE` cho từng field); Hash **quá to** khiến `HGETALL` chặn Redis lâu.
- 🧪 Dùng tốt cho **cache session**: `userId`, `roles`, `issuedAt`.

### 14.4 Cache strategy

| Mô hình | Cách hoạt động | Ghi chú |
| --- | --- | --- |
| **Cache-aside** (phổ biến) | Đọc: miss → DB → ghi cache. Ghi: **update DB rồi xoá cache** | ❌ Không update cache để tránh race |
| **Write-through** | Ghi DB + cache đồng thời | Nhất quán, ghi chậm hơn |
| **Write-behind** | Ghi cache trước, **flush DB bất đồng bộ** | Nhanh, rủi ro mất data → chỉ dùng cho **counter/analytics** |
| **Read-through** | **Cache** tự load từ DB khi miss (vd `LoadingCache` của Caffeine). `@Cacheable` trông giống vậy, nhưng thật ra là cache-aside do Spring làm hộ | |

🧪 **Vì sao "ghi → xoá cache" chứ không "update cache"?** Hai ghi đồng thời: T1 ghi DB=1, T2 ghi DB=2, nhưng T2 update cache trước rồi T1 mới update cache → cache=1 còn DB=2 (**lệch**). Xoá cache thì lần đọc sau sẽ nạp lại từ DB đúng.

**Memcached vs Redis:** Memcached chỉ key-value string, **không persistence**, multi-thread, **không replication/cluster sẵn**; Redis có **nhiều cấu trúc**, persistence, replication, cluster, pub/sub, Lua → phổ biến hơn.

### 14.5 Cache Stampede (1 key hot / nhiều key hết hạn cùng lúc)

**Là gì:** key hot **hết hạn** → cùng lúc **hàng nghìn request** cùng miss → **cùng đổ xuống DB** → DB quá tải.

**4 kỹ thuật:**

**1) TTL + Jitter** — cộng một lượng ngẫu nhiên nhỏ vào TTL (`3600 + rand(0..300)`). Chống **nhiều key khác nhau cùng hết hạn** do bị seed đồng loạt. ✅ Nên áp dụng **mặc định**.

**2) Distributed Lock** — key hot miss → chỉ **1 request** lấy lock đi query DB; request khác **chờ/retry**.

```java
if (redis.setIfAbsent("lock:" + key, token, 10s)) {
    try { value = redis.get(key);               // ✅ double-check sau khi lấy lock
          if (value == null) { value = db.load(key); redis.set(key, value, ttl); } }
    finally { unlockIfOwner("lock:" + key, token); }   // so lockValue khi unlock
} else { sleep(50ms); retry }
```

**3) Logical Expiration / stale-while-revalidate** — **không đặt TTL thật**; lưu `logicalExpireTime` **trong value**. Hết hạn logic → **trả data cũ ngay** + **1 thread nền** refresh (lấy lock). **Không ai phải chờ**; đánh đổi: data hơi cũ.

**4) Probabilistic early expiration (XFetch)** — refresh **sớm theo xác suất** tăng dần khi gần hết hạn (mỗi request tự quyết định có nên refresh sớm không).

**Chọn nhanh:**

- **Jitter luôn có.**
- "Celebrity key" (1 key cực hot) → **Lock**.
- Cần **zero-wait** → **Logical Expiration**.

### 14.6 📊 Sơ đồ kiến trúc một Redis node

```
 Client 1 ─┐
 Client 2 ─┼─▶ I/O multiplexing (epoll) ─▶ ┌─────────────────────────┐
 Client N ─┘   (1 thread nghe N socket)    │ Event loop (1 thread)   │ ← chạy LẦN LƯỢT từng lệnh
                                           │ GET/SET/DECR/EVAL ...   │   ⇒ không race giữa các lệnh
                                           └────────────┬────────────┘
                              RAM (dữ liệu) ◀───────────┘
                                │ định kỳ / mỗi lệnh ghi
                                ├─▶ RDB: snapshot
                                └─▶ AOF: log lệnh ghi
```

⚠️ **Hệ quả:** một lệnh **chậm** (`KEYS *`, `HGETALL` trên hash khổng lồ, Lua dài) **chặn toàn bộ** mọi client khác. Dùng `SCAN` thay `KEYS`.

### 14.7 📊 Timeline RDB vs AOF

```
 thời gian ──▶ ──────────────────────────────────────────────────────────▶
 ghi:   w1 w2 w3 w4 w5 w6 w7 w8 ✖ crash      (snapshot #2 chưa kịp chạy)
 RDB :                   ▲ snapshot #1        ← chỉ còn tới w6: MẤT w7..w8
 AOF :  w1 w2 w3 w4 w5 w6 w7 w8               ← everysec (fsync mỗi giây): mất khoảng 1 giây cuối
```

### 14.8 📊 Sơ đồ cache-aside (đọc và ghi)

```
ĐỌC:                                              GHI:
 App ─▶ GET key ─▶ Redis                           App ─▶ UPDATE DB
         │ HIT ─▶ trả về                                 │ xong
         │ MISS                                          ▼
         ▼                                          DEL key (xoá cache)
 App ─▶ SELECT DB ─▶ SET key (kèm TTL) ─▶ trả về    lần đọc kế tiếp sẽ MISS và nạp lại dữ liệu đúng
```

### 14.9 📊 Cache stampede, avalanche, penetration — phân biệt 3 bệnh

```
STAMPEDE (1 key HOT hết hạn):          AVALANCHE (NHIỀU key hết hạn cùng lúc / Redis sập):
 1000 req ─▶ MISS cùng lúc ─▶ DB ✖      mọi key cùng TTL ─▶ cùng hết hạn ─▶ DB bị dội cả loạt
 Fix: lock / logical expire             Fix: TTL + JITTER, nhiều node Redis, fallback

PENETRATION (hỏi key KHÔNG TỒN TẠI):
 req id=-1 ─▶ Redis MISS ─▶ DB (không có) ─▶ không cache ─▶ lần sau lại xuống DB (bị tấn công)
 Fix: cache cả kết quả rỗng (TTL ngắn) | Bloom filter chặn id không có | validate input
```

### 14.10 📊 Sequence: distributed lock an toàn

```
 App A                Redis                   App B
  │ SET lock v=uuidA NX EX 30 ▶│                 │
  │◀── OK (A giữ khoá) ────────│                 │
  │                            │◀ SET lock NX ───│ → nil (B không lấy được, chờ/retry)
  │ ...làm việc...             │                 │
  │ Lua: nếu GET lock == uuidA thì DEL ▶│        │   ← CHỈ xoá khoá của CHÍNH MÌNH
  │◀── 1 ──────────────────────│                 │
  │                            │◀ SET lock NX ───│ → OK (B lấy được)
 Nếu A xử lý quá 30s: khoá tự hết hạn, B lấy khoá; A xong gọi Lua: uuid không khớp → KHÔNG xoá nhầm.
 ⚠️ Vẫn cần xử lý "khoá hết hạn khi A còn đang chạy": watchdog gia hạn (Redisson) chỉ GIẢM rủi ro, vì A có thể
    bị GC pause hoặc đứt mạng. Muốn đúng tuyệt đối: FENCING TOKEN (số tăng dần, DB từ chối token cũ) hoặc khoá ở DB.
```

### 14.11 Mở rộng: cấu trúc dữ liệu Redis và khi nào dùng

| Cấu trúc | Lệnh tiêu biểu | Dùng cho |
| --- | --- | --- |
| **String** | `SET/GET/INCR/DECR` | Cache, counter, lock |
| **Hash** | `HSET/HGET/HINCRBY` | Object (user, session) |
| **List** | `LPUSH/RPOP/BRPOP` | Queue đơn giản |
| **Set** | `SADD/SISMEMBER/SREM` | Tập duy nhất, ghế đã giữ |
| **Sorted Set** | `ZADD/ZRANGE/ZREMRANGEBYSCORE` | Bảng xếp hạng, sliding window rate limit |
| **Bitmap / HyperLogLog** | `SETBIT`, `PFADD` | Điểm danh, đếm unique xấp xỉ |
| **Stream** | `XADD/XREADGROUP` | Log sự kiện có consumer group |
| **Pub/Sub** | `PUBLISH/SUBSCRIBE` | Thông báo tức thời (**không lưu lịch sử**) |

### 14.12 📊 Sơ đồ mở rộng: Sentinel và Cluster

```
SENTINEL (1 master, chịu lỗi tự động)           CLUSTER (shard dữ liệu qua 16384 hash slot)
 ┌────────┐ replicate ┌────────┐                  slot 0–5460      slot 5461–10922    slot 10923–16383
 │ Master │──────────▶│Replica │                  ┌────────┐        ┌────────┐         ┌────────┐
 └───▲────┘           └────────┘                  │Master A│        │Master B│         │Master C│
     │ giám sát                                    │+Replica│        │+Replica│         │+Replica│
 ┌───┴────┐ master chết ─▶ bầu Replica lên         └────────┘        └────────┘         └────────┘
 │Sentinel│×3                                      slot = CRC16(key) % 16384  ─▶ key nằm ở node tương ứng
 └────────┘                                        ⚠️ lệnh nhiều key phải cùng slot → dùng hash tag {user1}:cart, {user1}:profile
```

### 14.13 Cập nhật và mở rộng

**Xoá cache lúc nào cho đúng?** Sau khi **commit**. Xoá trong transaction thì request khác kịp đọc dữ liệu cũ từ DB và nạp lại cache. Ngay cả khi xoá sau commit vẫn còn một khe nhỏ: một request đọc DB trước lúc ghi rồi nạp cache sau lúc xoá. TTL ngắn là lưới an toàn; cần chặt hơn thì xoá theo CDC.

**Giấy phép và các nhánh.** Redis rời giấy phép BSD từ bản 7.4. Từ **Redis 8**, người dùng chọn một trong ba: RSALv2, SSPLv1 hoặc AGPLv3. **Valkey** là nhánh mã nguồn mở (BSD) do Linux Foundation quản lý, tách từ Redis 7.2. Với các lệnh cơ bản trong sổ tay này, hai bên dùng như nhau.

**Hash có TTL cho từng field.** Từ Redis 7.4 có `HEXPIRE`; trước đó TTL chỉ đặt được cho cả key.
