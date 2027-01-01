---
number: 22
title: Rate Limiter
part: E
core: Rate limiter bảo vệ hệ thống khỏi quá tải và lạm dụng; cái khó là đếm đúng khi có nhiều server cùng đếm.
ideas:
- '**Token bucket** cho phép bùng nổ ngắn và là lựa chọn mặc định; **sliding window counter** gần đúng và rẻ.'
- '**Fixed window** đơn giản nhưng lọt gấp đôi ở ranh giới hai cửa sổ.'
- Đếm trong Redis bằng **một script Lua** để đọc và ghi không bị chen ngang.
- Trả **429** kèm `Retry-After` để client biết lúc nào thử lại.
quiz:
- q: Vì sao fixed window lọt gấp đôi?
  a: 'Gửi 100 request ở giây cuối của cửa sổ này và 100 ở giây đầu của cửa sổ sau: 200 request trong 2 giây dù giới hạn là 100/phút.'
- q: Token bucket khác leaky bucket thế nào?
  a: Token bucket cho dồn token nên chịu được bùng nổ. Leaky bucket xả đều với tốc độ cố định.
- q: Giới hạn theo IP có vấn đề gì?
  a: Nhiều người dùng chung một IP (NAT, công ty) bị chặn oan, còn kẻ tấn công thì đổi IP. Ưu tiên theo user hoặc API key, IP chỉ cho endpoint chưa đăng nhập.
sources:
- title: 'RFC 6585: 429 Too Many Requests'
  url: https://www.rfc-editor.org/rfc/rfc6585
- title: 'IETF draft: RateLimit header fields'
  url: https://datatracker.ietf.org/doc/draft-ietf-httpapi-ratelimit-headers/
---

### 22.1 Clarify

- Limit theo **user / IP / API key**?
- **Cứng** hay cho phép **burst** (đột biến ngắn)?
- Đặt ở **API Gateway**.
- Bản thân limiter phải **cực nhanh** (nằm trên đường đi của mọi request).

### 22.2 Bốn thuật toán

**1) Fixed Window Counter**

- `INCR count:{user}:{minute}` + `EXPIRE`.
- ✅ Đơn giản. ❌ **Boundary problem:** 100 request ở cuối phút + 100 ở đầu phút kế = **200 trong 2 giây** mà vẫn "hợp lệ".

**2) Sliding Window Log**

- Lưu timestamp từng request trong **Sorted Set**: `ZADD ts`, `ZREMRANGEBYSCORE` (xoá cũ), `ZCARD` (đếm).
- ✅ **Chính xác tuyệt đối.** ❌ **Tốn RAM** (lưu từng request).

**3) Sliding Window Counter**

- Công thức: `prev × (1 − tỷ_lệ_đã_trôi) + cur`.
- 🧪 Limit 100/phút. Phút trước 80 request, phút này 30 request, đã trôi 25% phút → `80 × 0.75 + 30 = 90` → còn 10.
- ✅ **Cân bằng**, thực tế hay dùng.

**4) Token Bucket**

- Bucket chứa tối đa N token, **refill cố định** (VD 10 token/giây), **mỗi request tốn 1 token**; hết token thì từ chối. **Cho phép burst** (bucket đầy thì dùng dồn được).
- Implement bằng **Lua** — vì *đọc token → refill theo thời gian → trừ → ghi* **phải atomic**.

### 22.3 Triển khai phân tán

- Đặt ở **API Gateway**; nhiều Gateway instance → **bắt buộc Redis tập trung** (nếu counter **local** thì user rải request qua nhiều instance sẽ vượt limit).
- **Redis chậm/down** → quyết định:
  - **Fail-open:** cho qua hết (ưu tiên **availability**).
  - **Fail-closed:** chặn hết (ưu tiên **safety**).
  - Đây là **quyết định kiến trúc** cần trao đổi với interviewer.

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

- ⚠️ `now_ms` do từng Gateway gửi lên nên lệch đồng hồ sẽ làm refill sai. An toàn hơn là lấy giờ của Redis ngay trong script: `redis.call('TIME')`.
- Khi từ chối nên trả **HTTP 429 Too Many Requests** kèm header `Retry-After` (và `X-RateLimit-Remaining`) để client biết khi nào thử lại.

### 22.7 Cập nhật và mở rộng

**API và ước lượng (phần bản gốc còn thiếu)**

- **Giao diện:** `allow(key, rule) → {allowed, remaining, retry_after}`. `key` là user ID, API key hoặc IP; `rule` gồm dung lượng và tốc độ nạp, lưu trong cấu hình để đổi không cần deploy.
- **Ước lượng:** 10 triệu user hoạt động × khoảng 100 byte mỗi bucket ≈ **1 GB** Redis. Đặt TTL để bucket lâu không dùng tự mất.
- **Độ trễ:** thêm một lượt gọi Redis, thường dưới 1–2 ms trong cùng vùng.

**Redis chết thì sao?** Phải chọn trước: **fail-open** (cho qua, hợp với API thường) hay **fail-closed** (chặn, hợp với đăng nhập, gửi OTP). Có thể kèm giới hạn cục bộ trên từng server làm lớp dự phòng.

**Header chuẩn.** `Retry-After` là chuẩn HTTP. Nhóm `RateLimit-*` vẫn là bản nháp IETF; `X-RateLimit-*` là quy ước riêng của từng hãng.
