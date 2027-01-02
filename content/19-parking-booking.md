---
number: 19
title: Parking Lot Booking
core: "Bãi xe bán một khoảng thời gian. Hai khoảng trên cùng một chỗ không được chồng lên nhau."
ideas:
- Hai khoảng chồng nhau khi `start1 < end2 AND start2 < end1`.
- "Trong PostgreSQL, chính database chặn được việc chồng giờ (**exclusion constraint**). Khoá trong code chỉ là phần thêm."
- "Ràng buộc phải **bỏ qua booking đã huỷ**."
- "Muốn tìm bãi gần nhất, cần index cho vị trí (**GiST**). Nó phải khớp đúng biểu thức trong câu query."
quiz:
- q: Viết điều kiện hai khoảng thời gian chồng nhau.
  a: start1 < end2 AND start2 < end1, với khoảng nửa mở [start, end).
- q: Vì sao SELECT kiểm tra trống rồi INSERT là sai?
  a: "Hai người cùng thấy \"trống\" rồi cùng chèn. Cần ràng buộc trong DB, hoặc khoá một dòng mà cả hai đều phải lấy, ví dụ dòng của chỗ đỗ."
- q: Vì sao cần btree_gist?
  a: "Bản thân index GiST không so sánh \"=\" được trên số nguyên hay uuid. Extension này thêm vào, để gộp spot_id và thời gian trong một ràng buộc."
sources:
- title: 'PostgreSQL: Exclusion Constraints'
  url: https://www.postgresql.org/docs/current/ddl-constraints.html#DDL-CONSTRAINTS-EXCLUSION
- title: 'PostGIS: ST_DWithin'
  url: https://postgis.net/docs/ST_DWithin.html
---

### 19.1 Khác biệt

- **Thời gian không chia nấc.** Khách chọn giờ bất kỳ, ví dụ 13:20–15:45, không phải nguyên ngày.
- **Tìm kiếm nghĩa là: "bãi xe gần tôi".** PostgreSQL với **PostGIS** (`ST_DWithin`) là đủ. **Không cần Elasticsearch (ES).**
  - 🎤 Nói điều này sớm, để không ai nghĩ bạn làm quá tay. Chỉ cần tới nó khi có bộ lọc tiện ích, đánh giá.
- **Có xe thật ra vào** (cảm biến, camera, QR). Có người cứ thế lái vào **không đặt trước**. Họ phải dùng **chung số chỗ trống** với người đã đặt.
- **Con số nhỏ** (≈ 3 QPS, cao nhất ≈ 60). **1 database và một read replica** là đủ.

### 19.2 Cách 1: cắt thời gian theo giờ (không chính xác)

Mỗi **giờ là một ô**: `slot_inventory(lot_id, date, hour_bucket, available_count)`. `hour_bucket` từ 0 tới 23, và 13 nghĩa là 13:00–14:00.

**Một lần đặt có thể cần nhiều ô:** `start = floor(s)`, `endExclusive = ceil(e)`, vậy các ô là `[start, endExclusive-1]`.
🧪 **Ví dụ:**

- Từ 13.5 tới 15.5: `floor(13.5)=13`, `ceil(15.5)=16`, vậy là các ô `[13,14,15]`.
- Kết thúc đúng 15.0: `ceil(15.0)=15`, vậy chỉ `[13,14]`. **Ô 15 vẫn trống.**
- Một **Lua script** lấy hết các ô hoặc không lấy ô nào, như bài máy bay. `-1` nghĩa là: hỏi DB.
- **Dùng khoá trong DB:** 2 người đặt khi `available_count=10`. **Một người chờ chút rồi cũng được chỗ.** Chỉ khi về 0 mới báo hết.

⚠️ **Điểm yếu:** các ô **không chính xác**. 13:00–13:20 và 13:40–14:00 **không chồng nhau**, nhưng cùng cần ô 13. Nên khách có thể **bị từ chối dù còn chỗ**. Dùng **ô 15 phút** (nhiều key hơn), hoặc **không chia ô**.

**Không có Redis thì hỏi DB xem có chồng giờ không:**

```sql
-- 2 khoảng giao nhau  ⇔  NOT (khoảng cũ kết thúc trước khoảng mới bắt đầu OR khoảng cũ bắt đầu sau khi khoảng mới kết thúc)
NOT (end_time <= :new_start OR start_time >= :new_end)
```

### 19.3 Cách 2: giờ chính xác với exclusion constraint (PostgreSQL)

```sql
CREATE EXTENSION btree_gist;
CREATE TABLE bookings(id UUID PRIMARY KEY, spot_id BIGINT, duration TSTZRANGE, status VARCHAR,
  EXCLUDE USING GIST (spot_id WITH =, duration WITH &&)
    WHERE (status NOT IN ('CANCELLED','EXPIRED')));   -- booking đã huỷ không được chặn người sau
```

- **Database từ chối** dòng mới nếu **cùng `spot_id`** và **chồng giờ** (`&&` nghĩa là "chồng nhau"). Giống `UNIQUE`, nhưng dành cho **khoảng từ–đến**.
- **Index GiST:** loại index hiểu được khoảng từ–đến và việc chồng nhau.

🧪 **Ví dụ:** chỗ 7 đã đặt `[13:00, 15:00)`. `INSERT` `[14:00, 16:00)` cho chỗ 7: **từ chối**. `INSERT` `[15:00, 17:00)`: **được**, chỉ chạm nhau. `INSERT` `[14:00, 16:00)` cho chỗ 8: được.

**Đây là kiểu optimistic:** cứ ghi, có vấn đề thì DB báo. Bạn **không thể khoá** một dòng chưa tồn tại.

**Các bước:**

1. **Tìm 1 chỗ** trống trong giờ đó: … `LIMIT 1 FOR UPDATE SKIP LOCKED`.
2. **`INSERT`.** Có người nhanh hơn? Bạn gặp `DataIntegrityViolationException`. **Thử chỗ khác trong transaction mới.** (Sau khi lỗi, PostgreSQL bỏ cả transaction, trừ khi dùng savepoint.)

- Bước 1 chỉ là **đoán cho nhanh**. Bước 2 mới là **bảo vệ thật**.

**`SKIP LOCKED`:** đừng chờ chỗ mà người khác đang xem. Lấy chỗ kế tiếp. Nhờ vậy N người nhận **N chỗ khác nhau** và ít khi phải thử lại. Chỉ thêm khi bạn đã **đo** thấy đông người tranh ít chỗ.

- Cách này hợp khi **mỗi dòng là 1 chỗ thật**. Nếu chỗ nào cũng như nhau thì cần thêm bước chọn một chỗ.
- **Redis giờ chỉ giúp thêm chút:** khoá `lot_id` vài giây để ít người tới DB hơn. Nó **không quyết định**.
- **Cái giá:** giờ chính xác, logic đơn giản, nhưng **request nào cũng tới DB**. Với bãi xe thì không sao.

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

**PostgreSQL 18 có cách viết ngắn hơn** cho ràng buộc này:

```sql
CREATE EXTENSION btree_gist;   -- cần cho kiểu số/uuid trong index GiST

CREATE TABLE parking_bookings (
  spot_id  bigint,
  duration tstzrange,
  PRIMARY KEY (spot_id, duration WITHOUT OVERLAPS)
);
```

Nhưng nó **không** cho viết `WHERE`. Nếu booking đã huỷ vẫn nằm chung bảng, hãy giữ `EXCLUDE … WHERE (…)` như trên.
