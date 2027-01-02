---
number: 14
title: Redis & Cache
core: "Cache thì nhanh, nhưng dữ liệu trong đó có thể đã cũ. Lưu vào thì dễ. Câu hỏi khó là: lúc nào nó sai, và ai chịu thiệt?"
ideas:
- "Hãy dùng **cache-aside**. Khi đọc: xem cache trước. Không có? Đọc DB rồi bỏ vào cache. Khi ghi: sửa DB, rồi **xoá** mục trong cache."
- "Luôn đặt hạn dùng (**TTL**), cộng thêm chút ngẫu nhiên, để các key không cùng hết hạn một lúc."
- "Ba tai nạn. **Stampede**: một key đông người dùng hết hạn. **Penetration**: người ta hỏi key không tồn tại. **Avalanche**: rất nhiều key hết hạn cùng lúc."
- "Một lệnh Redis không thể bị chen ngang (atomic). Muốn gộp nhiều bước, dùng **Lua**."
quiz:
- q: Cập nhật dữ liệu thì nên xoá cache hay ghi đè cache?
  a: "Thường là xoá. Hai lần ghi có thể tới cache theo thứ tự khác với DB, và thế là cache sai. Xoá đi thì người đọc sau sẽ nạp giá trị đúng."
- q: Key nóng hết hạn, 10.000 request cùng dồn xuống DB. Chữa thế nào?
  a: "Chỉ để một request nạp lại (bằng khoá ngắn), còn lại chờ hoặc nhận bản cũ. Hoặc nạp lại sớm, trước khi hết hạn."
- q: Vì sao nhả khoá Redis phải dùng Lua?
  a: "Trước hết kiểm tra khoá có phải của mình, rồi mới xoá. Không ai được chen vào giữa, không thì bạn xoá nhầm khoá của người khác."
- q: MULTI/EXEC có rollback không?
  a: "Không. Một lệnh lỗi thì các lệnh khác vẫn có tác dụng."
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

### 14.1 Bên trong Redis hoạt động thế nào

**Vì sao Redis nhanh?**

- **Nó làm việc trong RAM.** Mỗi lệnh chỉ mất vài micro-giây.
- **Một thread làm lần lượt từng lệnh.** Nên **không cần khoá**, và hai lệnh không bao giờ làm phiền nhau. (Từ Redis 6 có thêm thread phụ lo phần đọc ghi mạng.)
- **I/O multiplexing** (epoll/kqueue): **1 thread trông hàng nghìn kết nối**, và chỉ làm ở chỗ có dữ liệu tới.

**Cấu trúc dữ liệu nội bộ:**

- **String** = **SDS** (Simple Dynamic String).
- **Hash** nhỏ là một danh sách gọn (**listpack**, tên cũ **ziplist**) để tiết kiệm RAM. Lớn lên (`hash-max-listpack-entries`) thì nó đổi thành **hashtable** thật.
- **Sorted Set** = **Skip List + Hash Table**.

**Persistence: Redis lưu xuống đĩa thế nào:**

| | RDB | AOF |
| --- | --- | --- |
| Cách làm | Thỉnh thoảng **chụp ảnh** toàn bộ dữ liệu | Ghi lại **từng thay đổi** |
| Khởi động lại | **Nhanh** | Phải chạy lại mọi lệnh, nên **chậm** |
| Có thể mất gì | Mọi thứ từ **lần chụp cuối** | Tuỳ `fsync`: `always` / `everysec` (nhiều nhất khoảng 1s) / `no` |
| Khác | | Có **AOF rewrite** để thu gọn file |

✅ Dùng **cả hai**. Khởi động lại thì Redis đọc AOF, vì nó đầy đủ hơn. File RDB thì hợp để backup. (AOF **không** phải là chụp ảnh dày hơn.)

**Bản sao (replication):** master gửi thay đổi cho replica **trễ một chút** (bất đồng bộ). Nên replica có thể chậm hơn. ⚠️ Master chết trước khi kịp gửi thì thay đổi đó **mất**.

**Khi RAM đầy (`maxmemory-policy`)**, Redis bỏ bớt key. Bạn chọn bỏ key nào:

- `noeviction` (**mặc định**): không bỏ gì, và từ chối ghi mới.
- `allkeys-lru`: key lâu không ai dùng nhất.
- `volatile-lru`: như trên, nhưng chỉ xét key **có TTL**.
- `allkeys-lfu` / `volatile-lfu`: key **ít được dùng nhất** (từ 4.0). Hợp khi có vài key lúc nào cũng đông người dùng.
- `volatile-ttl`: key sắp hết hạn nhất.
- `allkeys-random` / `volatile-random`: key bất kỳ.
- `allkeys-lrm` / `volatile-lrm` (bản mới): key lâu không ai **sửa** nhất. Đọc thì không tính.
- Redis không xét hết mọi key. Nó lấy vài key rồi chọn trong đó, nên LRU chỉ **gần đúng**. Đặt giới hạn bằng `maxmemory 2gb`.

**TTL:** `SET k v EX 3600`, `EXPIRE k 60`, `TTL k`, `PERSIST k` (bỏ TTL).

### 14.2 Lệnh atomic & race condition

**"2 người mua món cuối cùng":** một lệnh Redis là **atomic**. Không ai chen vào giữa được.

✅ **Đúng: `DECR`. Trừ trước, rồi xem kết quả:**

```
remaining = DECR stock
if remaining >= 0 → thành công
if remaining <  0 → hết hàng → INCR stock (bù lại)   // vì DECR đã trừ xuống -1, phải đưa về 0
```

❌ **Sai: xem trước, rồi mới ghi (TOCTOU):**

```
v = GET stock          // cả 2 người cùng đọc: 1
if v > 0: SET stock v-1   // cả 2 cùng ghi 0 → bán 2 lần chỉ còn 1 hàng
```

**Công cụ khác:**

- **`SET key v NX EX 30`:** **khoá dùng chung cho nhiều server**, có hạn giờ. ❌ Đừng dùng `SETNX` rồi mới `EXPIRE`. App chết giữa hai lệnh là khoá kẹt mãi.
- **Lua script** (`EVAL`): app gửi một chương trình nhỏ, Redis chạy nó **như 1 lệnh duy nhất**. Dùng `EVALSHA` để khỏi gửi lại cả đoạn text mỗi lần.
- Nhiều key phải đổi cùng lúc? Dùng **Lua** hoặc `MULTI/EXEC`. ⚠️ `MULTI/EXEC` **không có rollback**: một lệnh lỗi thì các lệnh khác vẫn có tác dụng.

**Trả khoá an toàn:** ghi id của bạn (UUID, tức `lockValue`) vào khoá. Trước khi `DEL`, kiểm tra id có còn là của bạn không (**bằng Lua**, trong một bước). Có thể bạn đã hết giờ, và khoá **giờ là của người khác**:

```lua
if redis.call('GET', KEYS[1]) == ARGV[1] then return redis.call('DEL', KEYS[1]) else return 0 end
```

🧪 **Nếu không kiểm tra:** A lấy khoá trong 30s. A làm chậm, quá giờ. Khoá hết hạn, và B lấy nó. Giờ A xong và gọi `DEL`. **A vừa xoá mất khoá của B.**

### 14.3 Hash

`HSET user:1 name John age 30`: nhiều field nằm trong **1 key**.

- **Lợi:** tiết kiệm RAM. Đọc hết một lần (`HGETALL`), hoặc chỉ sửa **một field**. `HINCRBY` là **atomic**.
- **Hạn chế:** **TTL tính cho cả key** (TTL cho từng field, `HEXPIRE`, cần Redis 7.4+). Và `HGETALL` trên một Hash **quá to** làm Redis đứng lại lâu.
- 🧪 Hợp để lưu **session**: `userId`, `roles`, `issuedAt`.

### 14.4 Các kiểu dùng cache

| Mô hình | Cách hoạt động | Ghi chú |
| --- | --- | --- |
| **Cache-aside** (phổ biến nhất) | Đọc: cache không có? Hỏi DB rồi bỏ vào cache. Ghi: **sửa DB, rồi xoá mục trong cache** | ❌ Đừng ghi giá trị mới vào cache: hai người ghi có thể lộn thứ tự |
| **Write-through** | Ghi DB và cache cùng lúc | Dữ liệu luôn khớp, nhưng ghi chậm hơn |
| **Write-behind** | Ghi vào cache, còn DB thì **ghi sau** | Nhanh, nhưng có thể mất dữ liệu. Chỉ dùng cho **bộ đếm, thống kê** |
| **Read-through** | **Chính cache** tự nạp từ DB (ví dụ `LoadingCache` của Caffeine). `@Cacheable` trông giống vậy, nhưng thật ra là cache-aside do Spring làm giúp |  |

🧪 **Vì sao xoá, mà không ghi giá trị mới?** T1 ghi DB=1, rồi T2 ghi DB=2. Nhưng T2 tới cache trước, T1 tới sau. Giờ cache nói 1 còn DB nói 2. **Sai!** Nếu cả hai chỉ xoá, người đọc sau sẽ lấy đúng giá trị từ DB.

**Memcached hay Redis?** Memcached đơn giản: key và value dạng chuỗi, nhiều thread, **không lưu xuống đĩa**, **không có bản sao**. Redis có **nhiều kiểu dữ liệu**, lưu xuống đĩa, có replica, cluster, pub/sub và Lua. Vì vậy đa số chọn Redis.

### 14.5 Cache stampede (1 key đông người dùng, hoặc nhiều key, cùng hết hạn)

**Là gì:** một key đông người dùng **hết hạn**. Cùng lúc đó **hàng nghìn request** không thấy gì trong cache. **Tất cả chạy xuống DB**, và DB chịu không nổi.

**4 cách chặn:**

**1) TTL + jitter:** cộng một số ngẫu nhiên nhỏ vào TTL (`3600 + rand(0..300)`). Nhờ vậy **các key nạp cùng lúc không hết hạn cùng lúc**. ✅ **Luôn** làm điều này.

**2) Khoá:** khi key hết hạn, chỉ **1 request** lấy được khoá và đi hỏi DB. Các request khác **chờ rồi thử lại**.

```java
if (redis.setIfAbsent("lock:" + key, token, 10s)) {
    try { value = redis.get(key);               // ✅ double-check sau khi lấy lock
          if (value == null) { value = db.load(key); redis.set(key, value, ttl); } }
    finally { unlockIfOwner("lock:" + key, token); }   // so lockValue khi unlock
} else { sleep(50ms); retry }
```

**3) Hết hạn kiểu logic (stale-while-revalidate):** key **không bao giờ hết hạn thật**. Bạn ghi hạn giờ **vào trong value** (`logicalExpireTime`). Quá hạn thì mọi người **vẫn nhận ngay giá trị cũ**, còn **1 thread chạy nền** đi nạp cái mới. **Không ai phải chờ.** Cái giá: dữ liệu hơi cũ.

**4) Nạp lại sớm theo may rủi (XFetch):** gần hết hạn, mỗi request tung xúc xắc: "mình có nên nạp lại luôn không?" Càng sát giờ thì câu trả lời "có" càng dễ xảy ra. Nhờ vậy sẽ có người làm kịp.

**Chọn nhanh:**

- **Jitter: lúc nào cũng có.**
- Một key cực kỳ đông người dùng: **khoá**.
- Không ai được phải chờ: **hết hạn kiểu logic**.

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

⚠️ **Vì vậy cẩn thận:** một lệnh **chậm** làm **mọi người khác** phải dừng. Ví dụ: `KEYS *`, `HGETALL` trên hash khổng lồ, Lua script dài. Dùng `SCAN`, đừng dùng `KEYS`.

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

### 14.9 📊 Stampede, avalanche, penetration: ba căn bệnh khác nhau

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
| **Set** | `SADD/SISMEMBER/SREM` | Thứ không được trùng, ghế đã có người giữ |
| **Sorted Set** | `ZADD/ZRANGE/ZREMRANGEBYSCORE` | Bảng xếp hạng, rate limit |
| **Bitmap / HyperLogLog** | `SETBIT`, `PFADD` | Hôm nay ai có mặt, khoảng bao nhiêu khách khác nhau |
| **Stream** | `XADD/XREADGROUP` | Log sự kiện, như một Kafka nhỏ |
| **Pub/Sub** | `PUBLISH/SUBSCRIBE` | Báo tin ngay lúc này (**không giữ lại gì**) |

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

**Xoá mục trong cache đúng lúc nào?** Sau khi **commit**. Xoá sớm hơn thì có người đọc giá trị cũ từ DB rồi bỏ lại vào cache. Ngay cả sau commit vẫn còn khe rất nhỏ: một người đọc chậm đã đọc giá trị cũ trước khi bạn ghi, rồi bỏ vào cache sau khi bạn xoá. TTL ngắn sẽ tự sửa chuyện đó. Cần chặt hơn? Xoá cache qua CDC.

**Giấy phép, và Valkey.** Redis rời giấy phép tự do BSD từ bản 7.4. Từ **Redis 8**, bạn chọn một trong RSALv2, SSPLv1 và AGPLv3. **Valkey** là bản sao tự do (BSD) tách ra từ Redis 7.2, do Linux Foundation quản lý. Các lệnh cơ bản trong sách này chạy như nhau ở cả hai.

**Hash có TTL cho từng field.** Từ Redis 7.4 có `HEXPIRE`; trước đó TTL chỉ đặt được cho cả key.
