---
number: 20
title: URL Shortener
part: E
core: 'Rút gọn link là bài toán đọc nhiều: sinh mã ngắn không trùng, rồi chuyển hướng thật nhanh.'
ideas:
- 7 ký tự base62 cho khoảng **3,5 nghìn tỷ** mã.
- '**Counter + base62** không bao giờ trùng nhưng đoán được; **ngẫu nhiên** khó đoán nhưng phải kiểm tra trùng.'
- '**301** cho trình duyệt nhớ lâu, giảm tải nhưng mất thống kê; **302** giữ được thống kê.'
- Đọc gần như chỉ chạm cache; ghi click đẩy qua hàng đợi, không chặn việc chuyển hướng.
quiz:
- q: Vì sao không hash MD5 rồi cắt 7 ký tự?
  a: Cắt ngắn làm tăng xác suất trùng, vẫn phải kiểm tra DB. Nó cũng khiến cùng URL của hai người dùng chung một mã.
- q: 301 hay 302 nếu cần đếm click?
  a: 302, vì mỗi lần bấm đều quay lại server. Với 301, trình duyệt có thể nhớ và không gọi lại.
- q: Làm sao để mã từ counter không đoán được?
  a: Xáo trộn số trước khi đổi base62 bằng một hoán vị có khoá, hoặc dùng mã ngẫu nhiên.
sources:
- title: 'RFC 9110: Redirection 3xx'
  url: https://www.rfc-editor.org/rfc/rfc9110#name-redirection-3xx
---

### 20.1 Khác Booking

- **Không có tài nguyên hẹp bị tranh chấp** (ai cũng rút gọn URL thoải mái) → **không cần** Redis atomic lock, Lua, Optimistic/Pessimistic, Saga, CDC/ES. Idempotency chỉ nhẹ (chống double-submit).
- **Trọng tâm:** tỷ lệ **đọc/ghi cực lệch**, **sinh ID**, **cache stampede**.
- Cache ở đây **thuần tăng tốc đọc** (không liên quan đúng/sai); **eventual consistency** chấp nhận được.

### 20.2 Estimate & API

- 100M URL/tháng ≈ **40 ghi/s**; redirect gấp ~100 lần ≈ **4000 đọc/s** → **cache bắt buộc**.
- 6 tỷ record × ~500B ≈ **3TB / 5 năm** → cân nhắc **sharding**.

🧪 **Phép tính:** 100M / (30 ngày × 86 400 s) ≈ 38.6 ≈ 40 ghi/s. 100M × 12 tháng × 5 năm = 6 tỷ. 6 tỷ × 500B = 3 TB.

```
POST /urls {longUrl, customAlias?, expiresAt?} → {shortUrl}
GET  /{shortCode} → 302 Redirect
urls(id, short_code, long_url, created_at, expires_at, user_id, click_count)
```

### 20.3 Sinh mã

| Cách | Ưu / nhược |
| --- | --- |
| **Hash + cắt N ký tự** | Dễ **collision** (trùng), cần retry/check |
| **Auto-increment ID + Base62** | **Không bao giờ trùng**, không cần check. Nếu lo bị **đoán được thứ tự** → XOR/hoán vị bit trước khi encode |

**Vì sao Base62 (a-z A-Z 0-9)?**

- **An toàn trong URL** (Base64 có `+ / =` phải escape; biến thể URL-safe vẫn kém đơn giản).
- **Ngắn hơn** Base10/Base16 (~5.95 bit/ký tự): 1 tỷ → ~**6 ký tự**.
- **Tự cài** được bằng phép chia dư với 62.

🧪 **Ví dụ Base62 (id = 125):**

```java
String ALPHABET = "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ";
StringBuilder sb = new StringBuilder();
for (long n = 125; n > 0; n /= 62) sb.append(ALPHABET.charAt((int)(n % 62)));
// 125 % 62 = 1 → '1' ; 125/62 = 2 → 2 % 62 = 2 → '2' → đảo → "21"
```

**Sharding & ID:**

- Mỗi shard = **1 DB instance riêng** → auto-increment riêng sẽ **trùng giữa các shard**.
- Giải pháp: **ID Generator + range-based allocation:** mỗi shard **xin trước một dải ID** (A: 1–1M, B: 1M+1–2M…), tự tăng trong dải, **hết dải mới xin thêm**. Shard nào sinh ID thì **lưu tại shard đó**.
- ("**Đọc hay ghi ở shard nào**" là bài toán **routing** riêng: tra dải ID thuộc shard nào, dùng `id % số_shard`, hoặc **consistent hashing** nếu cần.)
- **Sharding giống hash** ở chỗ tính toán xem ghi vào shard nào; **khác partition** ở chỗ nằm ở **nhiều server**.

### 20.4 Redirect & cache

```
GET /abc → Redis HIT → 302
         → MISS → DB → ghi Redis → 302
```

- **Quy tắc 80/20:** ít URL hot chiếm phần lớn traffic. Redis: `volatile-lru`/`allkeys-lru` + TTL (theo `expires_at` hoặc cố định).
- URL **viral = hot key** → dùng các kỹ thuật chống stampede (mục 14.5).

**301 vs 302:**

| | 301 (Moved Permanently) | 302 (Found) |
| --- | --- | --- |
| Browser cache | **Có** (nhẹ server) | Không — luôn hỏi lại server |
| Analytics (đếm click) | ❌**Mất** | ✅ Có |
| Đổi đích sau này | ❌ Không được | ✅ Được |
| Tải server | Thấp | Cao hơn |

→ Cần analytics → **302 + cache tốt** (thêm `Cache-Control: no-store` để chắc chắn browser không giữ lại).

🎤 **Khi bị đổi đề giữa buổi:** *"Bài này khác Booking vì không có tranh chấp nên em không dùng Saga/atomic lock — trọng tâm là chịu tải đọc và sinh ID khi scale."*

### 20.5 📊 Kiến trúc URL Shortener

```
 Client ─▶ LB ─▶ App servers (stateless) ─┬─▶ Redis (cache: shortCode → longUrl)   ◀─ 80% request dừng ở đây
                                          │         │ MISS
                                          │         ▼
                                          └─▶ DB (shard 0 | shard 1 | shard 2 ...)    ◀─ nguồn sự thật
 ID Generator (cấp dải ID cho từng shard)  ─▶ ID ─▶ Base62 ─▶ shortCode
```

### 20.6 📊 Sơ đồ cấp phát ID theo dải (range-based allocation)

```
 ID Generator giữ bảng "đã cấp tới đâu":
   Shard A xin dải ─▶ [1 .. 1 000 000]            A tự tăng 1,2,3... trong dải (không cần hỏi ai nữa)
   Shard B xin dải ─▶ [1 000 001 .. 2 000 000]
   Shard A hết dải  ─▶ xin dải kế tiếp [2 000 001 .. 3 000 000]
 ⇒ ID toàn cục không bao giờ trùng, và mỗi lần ghi KHÔNG cần gọi dịch vụ trung tâm.
```

### 20.7 📊 Sơ đồ chuyển ID → Base62

```
 id = 125,  bảng ký tự: 0-9 a-z A-Z (62 ký tự, vị trí 0..61)
   125 ÷ 62 = 2 dư 1   ─▶ ký tự[1] = '1'
     2 ÷ 62 = 0 dư 2   ─▶ ký tự[2] = '2'      (dừng khi thương = 0)
   Đọc các dư từ DƯỚI LÊN:  "21"     ⇒ short URL: https://s.io/21
 Độ dài: 62^6 ≈ 56,8 tỷ ⇒ 6 ký tự đủ cho hàng chục tỷ URL;  62^7 ≈ 3,5 nghìn tỷ.
```

### 20.8 📊 Sequence: 301 vs 302

```
 301 (cache vĩnh viễn)                         302 (luôn hỏi lại)
 Client ─GET /abc─▶ Server                      Client ─GET /abc─▶ Server ─(đếm click)─▶ trả 302 Location: long
 Client ◀─301 Location: long─                   Client ─GET long─▶ ...
 Lần sau: browser TỰ đi thẳng tới long,         Lần sau: vẫn hỏi Server
          server KHÔNG thấy request ⇒ mất analytics, không đổi được đích
```

### 20.9 Mở rộng: những chi tiết hay bị hỏi thêm

- **Custom alias trùng:** `INSERT` với `UNIQUE(short_code)` → trùng thì báo lỗi 409.
- **Hết hạn (`expires_at`):** kiểm tra lúc redirect (trả 410 Gone) + job dọn dẹp bất đồng bộ.
- **Click analytics:** đẩy event "click" vào Kafka rồi xử lý bất đồng bộ — **không** ghi DB trong đường redirect (giữ redirect nhanh).
- **Chặn truy vấn mã không tồn tại** (cache penetration): cache kết quả rỗng TTL ngắn hoặc **Bloom filter**.
- **Chống lạm dụng:** rate limit theo IP/API key (mục 22).

### 20.10 Cập nhật và mở rộng

**307 và 308** là bản chặt hơn của 302 và 301: trình duyệt phải **giữ nguyên method** (POST vẫn là POST). Với link rút gọn mở bằng GET thì không khác biệt.

**An toàn thường bị quên.** Chỉ nhận `http`/`https`, kiểm tra URL độc hại, giới hạn tần suất tạo link, và không cho link trỏ về chính dịch vụ (vòng lặp chuyển hướng).
