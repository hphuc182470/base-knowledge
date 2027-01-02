---
number: 20
title: URL Shortener
core: "Link ngắn tạo một lần và được bấm rất nhiều lần. Hãy tạo mã không bao giờ trùng, và chuyển người dùng đi thật nhanh."
ideas:
- "7 ký tự (a–z, A–Z, 0–9) cho khoảng **3,5 nghìn tỷ** mã."
- "**Đếm lên rồi viết số theo base62**: mã không bao giờ trùng, nhưng đoán được mã kế tiếp. **Mã ngẫu nhiên**: khó đoán, nhưng phải kiểm tra đã dùng chưa."
- "**301**: trình duyệt nhớ địa chỉ, nên bạn đỡ việc nhưng mất thống kê. **302**: lần bấm nào cũng tới bạn, nên đếm được."
- "Gần như lượt đọc nào cũng lấy từ cache. Việc đếm lượt bấm đưa vào hàng đợi, không bao giờ bắt người dùng chờ."
quiz:
- q: Vì sao không hash MD5 rồi cắt 7 ký tự?
  a: "Cắt ngắn thì hai link có thể trùng mã, nên đằng nào cũng phải kiểm tra DB. Và hai người dùng cùng một link sẽ chung một mã."
- q: 301 hay 302 nếu cần đếm click?
  a: "302, vì lần bấm nào cũng quay về server. Với 301, trình duyệt nhớ luôn và có thể không hỏi lại nữa."
- q: Làm sao để mã từ counter không đoán được?
  a: "Xáo trộn con số bằng một khoá bí mật trước khi viết sang base62. Hoặc dùng mã ngẫu nhiên."
sources:
- title: 'RFC 9110: Redirection 3xx'
  url: https://www.rfc-editor.org/rfc/rfc9110#name-redirection-3xx
---

### 20.1 Khác Booking

- **Ở đây không ai tranh giành gì.** Nên **không cần** khoá, Lua, Saga, hay CDC. Chỉ cần chống bấm đúp một chút.
- **Ba việc quan trọng:** **đọc nhiều hơn ghi rất nhiều**, **tạo mã thế nào**, và **cache stampede**.
- Cache chỉ giúp đọc **nhanh hơn**. Nó hơi cũ cũng không sao.

### 20.2 Estimate & API

- 100 triệu link mỗi tháng ≈ **40 lần ghi mỗi giây**. Lượt bấm nhiều hơn ~100 lần: ≈ **4000 lần đọc mỗi giây**. Vậy **phải có cache**.
- 6 tỷ link × ~500B ≈ **3TB trong 5 năm**. Hãy nghĩ tới **sharding**.

🧪 **Phép tính:** 100M / (30 ngày × 86 400 s) ≈ 38.6 ≈ 40 ghi/s. 100M × 12 tháng × 5 năm = 6 tỷ. 6 tỷ × 500B = 3 TB.

```
POST /urls {longUrl, customAlias?, expiresAt?} → {shortUrl}
GET  /{shortCode} → 302 Redirect
urls(id, short_code, long_url, created_at, expires_at, user_id, click_count)
```

### 20.3 Sinh mã

| Cách | Ưu / nhược |
| --- | --- |
| **Hash rồi cắt còn N ký tự** | Hai link có thể **trùng mã**. Phải kiểm tra và thử lại |
| **Đếm lên + base62** | **Không bao giờ trùng**, khỏi kiểm tra. Không muốn ai đoán mã kế tiếp thì xáo bit trước (XOR) |

**Vì sao Base62 (a-z A-Z 0-9)?**

- **Ký tự nào cũng dùng được trong URL.** Base64 có `+ / =`, hay gây rắc rối ở đó.
- **Ngắn:** 1 tỷ chỉ cần ~**6 ký tự** (Base10 và Base16 cần nhiều hơn).
- **Dễ viết:** chia cho 62 liên tục, và lấy số dư.

🧪 **Ví dụ Base62 (id = 125):**

```java
String ALPHABET = "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ";
StringBuilder sb = new StringBuilder();
for (long n = 125; n > 0; n /= 62) sb.append(ALPHABET.charAt((int)(n % 62)));
// 125 % 62 = 1 → '1' ; 125/62 = 2 → 2 % 62 = 2 → '2' → đảo → "21"
```

**Nhiều database (shard) và con số:**

- Mỗi shard là **một database riêng**. Cái nào cũng tự đếm thì **hai shard ra cùng một số**.
- Vì vậy mỗi shard **nhận một khối số** (A: 1–1M, B: 1M+1–2M…). Nó đếm trong khối của mình, và **dùng hết thì xin khối mới**.
- (**Link này nằm ở shard nào?** Đó là câu hỏi khác. Xem số thuộc khối nào, dùng `id % number_of_shards`, hoặc **consistent hashing**.)
- **Sharding** nghĩa là: dữ liệu nằm trên **nhiều server**. (Partitioning: nhiều bảng trên một server.)

### 20.4 Redirect & cache

```
GET /abc → Redis HIT → 302
         → MISS → DB → ghi Redis → 302
```

- **80/20:** vài link nhận phần lớn lượt bấm. Trong Redis dùng `volatile-lru` hoặc `allkeys-lru`, kèm TTL (theo `expires_at`, hoặc cố định).
- **Một link bỗng nổi tiếng?** Đó là một key cực đông người dùng. Bảo vệ như mục 14.5.

**301 vs 302:**

| | 301 (Moved Permanently) | 302 (Found) |
| --- | --- | --- |
| Browser cache | **Có** (nhẹ server) | Không — luôn hỏi lại server |
| Analytics (đếm click) | ❌**Mất** | ✅ Có |
| Đổi đích sau này | ❌ Không được | ✅ Được |
| Tải server | Thấp | Cao hơn |

→ Muốn đếm lượt bấm? **302 và cache tốt.** Thêm `Cache-Control: no-store` để trình duyệt không giữ lại.

🎤 **Nếu họ đổi đề:** *"Bài này khác đặt vé, vì không ai tranh giành gì. Nên tôi không cần Saga hay khoá. Việc chính là lượng đọc lớn, và cách tạo mã."*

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

- **Người dùng muốn tự đặt mã, mà mã đã có:** `UNIQUE(short_code)` từ chối. Trả 409.
- **Link có hạn dùng (`expires_at`):** kiểm tra mỗi lần bấm (trả 410 Gone). Một job xoá link cũ.
- **Đếm lượt bấm:** gửi sự kiện lên Kafka rồi đếm sau. **Đừng** ghi DB trong lúc người dùng chờ.
- **Có người hỏi mã không tồn tại** (cache penetration): nhớ "không có" trong thời gian ngắn, hoặc dùng **Bloom filter**.
- **Có người tạo cả triệu link:** rate limit theo IP hoặc API key (mục 22).

### 20.10 Cập nhật và mở rộng

**307 và 308** giống 302 và 301, nhưng trình duyệt phải **giữ nguyên method**: POST vẫn là POST. Với lần bấm bình thường (GET) thì không khác gì.

**Đừng quên an toàn.** Chỉ nhận `http` và `https`. Kiểm tra link có nguy hiểm không. Giới hạn số link một người tạo được. Và đừng cho link trỏ về chính service của bạn, không thì chạy vòng tròn.
