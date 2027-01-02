---
number: 22
title: Rate Limiter
core: "Rate limiter chặn khi có quá nhiều request. Phần khó: nhiều server phải đếm chung."
ideas:
- "**Token bucket** cho phép dồn một lúc ngắn, và là lựa chọn thông thường. **Sliding window counter** thì rẻ và gần đúng."
- "**Fixed window** đơn giản, nhưng ở chỗ giáp hai cửa sổ nó cho lọt gấp đôi."
- "Đếm trong Redis bằng **một Lua script**, để không ai chen vào giữa lúc đọc và lúc ghi."
- "Trả **429** kèm `Retry-After`, để client biết khi nào quay lại."
quiz:
- q: Vì sao fixed window lọt gấp đôi?
  a: "Giới hạn 100 mỗi phút. Gửi 100 cái ở giây cuối của phút này, và 100 cái ở giây đầu của phút sau. Vậy là 200 cái trong 2 giây."
- q: Token bucket khác leaky bucket thế nào?
  a: "Token bucket cho bạn để dành token rồi gửi nhiều request một lúc. Leaky bucket luôn chạy một tốc độ."
- q: Giới hạn theo IP có vấn đề gì?
  a: "Cả một công ty có thể chung một IP, thế là tất cả bị chặn. Còn kẻ tấn công thì chỉ việc đổi IP. Tốt hơn là đếm theo user hoặc API key. Chỉ dùng IP ở chỗ chưa đăng nhập."
sources:
- title: 'RFC 6585: 429 Too Many Requests'
  url: https://www.rfc-editor.org/rfc/rfc6585
- title: 'IETF draft: RateLimit header fields'
  url: https://datatracker.ietf.org/doc/draft-ietf-httpapi-ratelimit-headers/
---

### 22.1 Clarify

- Limit theo **user / IP / API key**?
- Giới hạn **chặt**, hay cho phép **dồn một lúc**?
- Đặt ở **API Gateway**.
- Nó phải **cực nhanh**, vì request nào cũng đi qua.

### 22.2 Bốn thuật toán

**1) Fixed Window Counter**

- `INCR count:{user}:{minute}` + `EXPIRE`.
- ✅ Đơn giản. ❌ **Vấn đề ở chỗ giáp ranh:** 100 cái cuối phút này và 100 cái đầu phút sau là **200 cái trong 2 giây**, mà cả hai phút đều báo "ổn".

**2) Sliding Window Log**

- Ghi lại thời điểm của từng request trong **Sorted Set** (`ZADD ts`). Bỏ cái cũ (`ZREMRANGEBYSCORE`) rồi đếm phần còn lại (`ZCARD`).
- ✅ **Chính xác.** ❌ **Tốn nhiều RAM**, vì lưu từng request.

**3) Sliding Window Counter**

- Công thức: `prev × (1 − tỷ_lệ_đã_trôi) + cur`.
- 🧪 Giới hạn 100 mỗi phút. Phút trước 80 request, phút này 30, và đã trôi qua 25% của phút này: `80 × 0.75 + 30 = 90`. Vậy còn 10.
- ✅ **Cách trung dung tốt.** Nhiều hệ thống dùng nó.

**4) Token Bucket**

- Một cái xô chứa tối đa N token. Token mới **rơi vào với tốc độ cố định** (ví dụ 10 cái mỗi giây). **Mỗi request lấy 1 token.** Hết token thì không được vào. Xô đầy thì dùng hết **một lần** cũng được.
- Viết bằng **Lua**: *đọc token, thêm token mới, lấy một cái, lưu lại* **phải là một bước**.

### 22.3 Khi có nhiều server

- Nhiều gateway **phải đếm chung trong một Redis**. Cái nào cũng tự đếm thì người dùng rải request ra các gateway và vượt giới hạn.
- **Redis chậm hoặc sập thì sao?** Bạn phải quyết định:
  - **Fail-open:** cho mọi người vào. Dịch vụ **vẫn chạy**.
  - **Fail-closed:** không cho ai vào. Cách này **an toàn hơn**.
  - Hãy bàn điều này với người phỏng vấn.

### 22.4 📊 Sơ đồ 4 thuật toán (cùng giới hạn 5 request/phút)

```
FIXED WINDOW: đếm theo khung cố định            SLIDING WINDOW LOG: giữ timestamp từng request
 |  phút 1  |  phút 2  |                        cửa sổ trượt 60s tính LÙI từ "bây giờ"
 5 req cuối p1 + 5 req đầu p2 = 10 req          ├──────────────── 60s ────────────────┤ now
 trong 2 giây ⚠️ (boundary problem)              ZREMRANGEBYSCORE xoá cũ ─▶ ZCARD đếm ─▶ ZADD thêm

SLIDING WINDOW COUNTER (xấp xỉ)                 TOKEN BUCKET
 ước lượng = prev × (1 − đã_trôi%) + cur         ┌──────────┐ refill đều 1 token/12s
 VD prev=4, cur=2, đã trôi 25%:                   │ ● ● ● ○ ○│ mỗi request lấy 1 token
 4×0.75 + 2 = 5 ⇒ đã chạm giới hạn                └──────────┘ bucket đầy ⇒ cho phép BURST tới 5; hết token ⇒ 429
```

### 22.5 📊 Kiến trúc rate limiter phân tán

```
 Client ─▶ [API Gateway 1] ─┐
 Client ─▶ [API Gateway 2] ─┼─▶ Redis (counter/token TẬP TRUNG)  ◀─ Lua atomic: đọc ─▶ tính ─▶ ghi
 Client ─▶ [API Gateway 3] ─┘        │ Redis chậm/down?
                                      ├─ FAIL-OPEN : cho qua hết   (ưu tiên availability)
                                      └─ FAIL-CLOSED: chặn hết     (ưu tiên an toàn)
 Nếu mỗi Gateway dùng counter LOCAL: user rải request qua 3 Gateway ⇒ thực tế được gấp 3 lần giới hạn.
```

### 22.6 Mở rộng: Token Bucket bằng Lua (atomic)

```lua
-- KEYS[1]=bucket key | ARGV: capacity, refill_per_sec, now_ms, cost
local d = redis.call('HMGET', KEYS[1], 'tokens', 'ts')
local tokens = tonumber(d[1]) or tonumber(ARGV[1])      -- bucket mới: đầy
local ts     = tonumber(d[2]) or tonumber(ARGV[3])
tokens = math.min(tonumber(ARGV[1]), tokens + (tonumber(ARGV[3]) - ts) / 1000 * tonumber(ARGV[2]))  -- refill
if tokens >= tonumber(ARGV[4]) then
  tokens = tokens - tonumber(ARGV[4])
  redis.call('HSET', KEYS[1], 'tokens', tokens, 'ts', ARGV[3]); redis.call('EXPIRE', KEYS[1], 3600)
  return 1      -- cho phép
end
return 0        -- từ chối (HTTP 429)
```

- ⚠️ `now_ms` do các gateway gửi, mà đồng hồ của chúng không bao giờ giống hệt nhau. Tốt hơn là lấy giờ của Redis ngay trong script: `redis.call('TIME')`.
- Khi từ chối, trả **HTTP 429 Too Many Requests** kèm `Retry-After` (và `X-RateLimit-Remaining`).

### 22.7 Cập nhật và mở rộng

**API và ước lượng (phần bản gốc còn thiếu)**

- **Hàm:** `allow(key, rule) → {allowed, remaining, retry_after}`. `key` là user, API key hoặc IP. `rule` nói xô to bao nhiêu và đầy nhanh thế nào. Để trong cấu hình, để đổi được mà không cần deploy.
- **Tốn bao nhiêu RAM?** 10 triệu người dùng × khoảng 100 byte ≈ **1 GB**. Đặt TTL để xô không ai dùng tự biến mất.
- **Chậm thêm bao nhiêu?** Thêm một lời gọi Redis, thường dưới 1–2 ms.

**Quyết định trước khi Redis chết:** **fail-open** cho API thường, **fail-closed** cho đăng nhập và gửi OTP. Một giới hạn nhỏ trên từng server có thể đỡ tạm.

**Header nào là chuẩn?** `Retry-After` là chuẩn HTTP. `RateLimit-*` vẫn là bản nháp (IETF). `X-RateLimit-*` thì mỗi hãng một kiểu.
