---
number: 19
title: Parking Lot Booking
core: 'Bãi đỗ xe là bài toán trùng khoảng thời gian: hai khoảng không được chồng nhau trên cùng một chỗ.'
ideas:
- Hai khoảng chồng nhau khi `start1 < end2 AND start2 < end1`.
- '**Exclusion constraint** của PostgreSQL chặn chồng lấn ngay ở DB; khoá bằng code chỉ là lớp phụ.'
- Ràng buộc phải **bỏ qua booking đã huỷ**.
- Tìm bãi gần nhất cần index không gian (**GiST**), và index phải khớp đúng biểu thức trong query.
quiz:
- q: Viết điều kiện hai khoảng thời gian chồng nhau.
  a: start1 < end2 AND start2 < end1, với khoảng nửa mở [start, end).
- q: Vì sao SELECT kiểm tra trống rồi INSERT là sai?
  a: Hai giao dịch cùng thấy trống rồi cùng chèn. Phải có ràng buộc ở DB hoặc khoá một row chung, ví dụ row của chỗ đỗ.
- q: Vì sao cần btree_gist?
  a: GiST mặc định không hỗ trợ so sánh bằng cho số nguyên hay uuid. Extension này thêm vào để kết hợp spot_id với khoảng thời gian.
sources:
- title: 'PostgreSQL: Exclusion Constraints'
  url: https://www.postgresql.org/docs/current/ddl-constraints.html#DDL-CONSTRAINTS-EXCLUSION
- title: 'PostGIS: ST_DWithin'
  url: https://postgis.net/docs/ST_DWithin.html
---

### 19.1 Khác biệt

- **Thời gian liên tục** (khách chọn khung giờ bất kỳ, VD 13:20–15:45), không rời rạc theo ngày.
- **Search chủ yếu là geo-query** ("bãi đỗ gần tôi"): PostgreSQL + **PostGIS** `ST_DWithin` là đủ. **Không cần ES.**
  - 🎤 Nói chủ động để tránh bị cho là **over-engineering**. Ngoại lệ: khi thêm filter tiện ích/rating.
- Có **sự kiện vật lý** (xe vào/ra: cảm biến/camera/QR) và **khách vãng lai** (pay-per-use) **chia sẻ chung nguồn sự thật** về chỗ trống với khách đặt trước.
- **Estimate nhỏ** (≈ 3 QPS, peak ≈ 60) → **1 DB + read replica** là đủ.

### 19.2 Mô hình bucket (xấp xỉ)

Chia thời gian thành các **bucket giờ**: `slot_inventory(lot_id, date, hour_bucket, available_count)`; `hour_bucket` 0–23 (13 = 13:00–14:00).

**Booking chạm nhiều bucket:** `start = floor(s)`, `endExclusive = ceil(e)` → các bucket `[start, endExclusive-1]`.
🧪 **Ví dụ:**

- 13.5 → 15.5: `floor(13.5)=13`, `ceil(15.5)=16` → bucket `[13,14,15]`.
- Kết thúc đúng 15.0: `ceil(15.0)=15` → bucket `[13,14]` (**không khoá thừa** bucket 15).
- **Lua multi-key** như Flight (check/trừ nhiều bucket; `-1` → fallback DB).
- **Pessimistic ở DB:** 2 người cùng đặt khi `available_count=10` → **1 người chờ rồi trừ tiếp** (không fail, chỉ fail khi về 0).

⚠️ **Hạn chế:** bucket là **xấp xỉ**. 13:00–13:20 và 13:40–14:00 **không giao nhau** nhưng cùng bucket 13 → có thể **từ chối oan**. Giải pháp: **bucket 15 phút** (nhiều key hơn) hoặc **bỏ bucket**.

**Fallback DB check overlap:**

```sql
-- 2 khoảng giao nhau  ⇔  NOT (khoảng cũ kết thúc trước khoảng mới bắt đầu OR khoảng cũ bắt đầu sau khi khoảng mới kết thúc)
NOT (end_time <= :new_start OR start_time >= :new_end)
```

### 19.3 Flexible time → Exclusion Constraint (PostgreSQL)

```sql
CREATE EXTENSION btree_gist;
CREATE TABLE bookings(id UUID PRIMARY KEY, spot_id BIGINT, duration TSTZRANGE, status VARCHAR,
  EXCLUDE USING GIST (spot_id WITH =, duration WITH &&)
    WHERE (status NOT IN ('CANCELLED','EXPIRED')));   -- booking đã huỷ không được chặn người sau
```

- DB **tự từ chối** `INSERT` nếu **cùng `spot_id`** và **khoảng thời gian giao nhau** (`&&` = overlap). Giống `UNIQUE` nhưng dành cho **khoảng**.
- **GIST index:** loại index chuyên cho range/overlap.

🧪 **Ví dụ:** spot 7 đã có booking `[13:00, 15:00)`. `INSERT` `[14:00, 16:00)` cho spot 7 → **bị từ chối**. `INSERT` `[15:00, 17:00)` → **được** (chạm biên nhưng không giao). `INSERT` `[14:00, 16:00)` cho spot 8 → được.

**Đây là cơ chế Optimistic** (cho ghi tự do, DB báo lỗi nếu xung đột), **không phải Pessimistic** (vì không có row sẵn để khoá khi `INSERT` row mới).

**Flow:**

1. **Tìm 1 spot** chưa có booking giao khung giờ … `LIMIT 1 FOR UPDATE SKIP LOCKED`.
2. **`INSERT`**; nếu race thì `DataIntegrityViolationException` → **thử spot khác trong transaction mới** (PostgreSQL huỷ cả transaction sau một lỗi, trừ khi dùng savepoint).

- Bước 1 chỉ là **gợi ý best-effort**; bước 2 (constraint) là **bảo vệ cuối**.

**`SKIP LOCKED`:** bỏ qua spot đang bị lock thay vì chờ → N request **tự rải ra N spot khác nhau**, giảm retry khi contention cao. Chỉ thêm khi **đo được** contention cao (bãi nhỏ, giờ cao điểm).

- Mô hình này đúng khi **mỗi row là 1 chỗ cụ thể (capacity = 1)**; bãi có **N chỗ tương đương** cần thêm bước chọn spot.
- **Redis lúc này chỉ là soft lock** theo `lot_id` vài giây để giảm tải, **không quyết định đúng/sai**.
- **Trade-off:** chính xác tuyệt đối theo phút, logic đơn giản; nhưng **mọi request chạm DB** — chấp nhận được vì traffic Parking thấp.

### 19.4 📊 Sơ đồ bucket giờ: floor / ceil

```
 Trục thời gian:   13:00    14:00    15:00    16:00
 bucket:           [  13  ][  14  ][  15  ]
 Booking 13:30 → 15:30:   ─────────────────        start=floor(13.5)=13, endExclusive=ceil(15.5)=16
                  chiếm bucket 13,14,15            ⇒ [13, 14, 15]
 Booking 13:30 → 15:00:   ─────────────           ceil(15.0)=15 ⇒ [13, 14]  (KHÔNG khoá thừa bucket 15)
 Hạn chế: 13:00–13:20 và 13:40–14:00 không giao nhau nhưng cùng bucket 13 ⇒ có thể từ chối oan.
```

### 19.5 📊 Sơ đồ Exclusion Constraint (khoảng thời gian không được chồng nhau)

```
 Spot 7 đã có:        ├────── 13:00 – 15:00 ──────┤
 Thử INSERT:
   14:00 – 16:00           ├──────────────┤         ⇒ CHỒNG (overlap) ✖ DB từ chối (&&)
   15:00 – 17:00                          ├──────┤  ⇒ chạm biên, không chồng ✔ (khoảng nửa mở [)
   11:00 – 13:00      ├────┤                         ⇒ chạm biên ✔
 Spot 8 (spot khác): 14:00 – 16:00 ⇒ ✔ (ràng buộc theo từng spot_id)
```

### 19.6 📊 Flow đặt chỗ với SKIP LOCKED

```
 Request ─▶ ① SELECT spot rảnh khung giờ này ... LIMIT 1 FOR UPDATE SKIP LOCKED
                │ (spot đang bị người khác khoá → BỎ QUA, lấy spot kế)  ← gợi ý best-effort
                ▼
            ② INSERT booking(spot_id, duration)
                │ thành công ─▶ xong
                │ DataIntegrityViolation (race, ai đó chen vào) ─▶ quay lại ① thử spot khác
 Bước ② (constraint) là BẢO VỆ CUỐI CÙNG; bước ① chỉ giảm số lần thử lại.
```

### 19.7 Mở rộng: truy vấn địa lý (geo-query) với PostGIS

```sql
-- Tìm bãi đỗ trong bán kính 1km quanh toạ độ (lng, lat), sắp theo khoảng cách
SELECT id, name
FROM parking_lots
WHERE ST_DWithin(location::geography, ST_MakePoint(:lng, :lat)::geography, 1000)
ORDER BY ST_Distance(location::geography, ST_MakePoint(:lng, :lat)::geography)
LIMIT 20;
-- Index phải khớp biểu thức trong query. Cách gọn nhất: khai báo cột là geography(Point,4326) rồi bỏ hết ::geography.
-- Nếu cột là geometry:  CREATE INDEX ON parking_lots USING GIST ((location::geography));
```

```
 Tâm = vị trí khách       ◯ bán kính 1km: chỉ các bãi bên trong vòng tròn được trả về (nhờ GIST index, không quét hết bảng)
```

### 19.8 Cập nhật và mở rộng

**PostgreSQL 18 có cách viết gọn hơn** cho ràng buộc không chồng thời gian:

```sql
CREATE EXTENSION btree_gist;   -- cần cho kiểu số/uuid trong index GiST

CREATE TABLE parking_bookings (
  spot_id  bigint,
  duration tstzrange,
  PRIMARY KEY (spot_id, duration WITHOUT OVERLAPS)
);
```

Cú pháp này **không** nhận điều kiện `WHERE`, nên nếu giữ booking đã huỷ trong cùng bảng thì vẫn dùng `EXCLUDE … WHERE (…)` như mục trên.
