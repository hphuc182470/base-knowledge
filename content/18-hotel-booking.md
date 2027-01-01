---
number: 18
title: Hotel Booking
part: E
core: Khác với vé máy bay, khách sạn bán theo từng đêm trong một khoảng ngày, nên một lần đặt phải thành công trên mọi đêm hoặc không đêm nào.
ideas:
- 'Khoảng ngày là **nửa mở** `[check_in, check_out)`: đêm trả phòng không tính.'
- Tồn kho theo **(loại phòng, ngày)** cho phép overbooking; theo từng phòng thì không.
- Giữ nhiều đêm trong **một transaction**, đếm số row cập nhật phải bằng số đêm.
- '**Overbooking là quyết định kinh doanh**: cần giới hạn phần trăm và quy trình khi khách tới mà hết phòng.'
quiz:
- q: Khách ở từ 10/6 tới 12/6 chiếm mấy đêm?
  a: 'Hai đêm: 10 và 11. Người khác nhận phòng ngày 12 được.'
- q: Vì sao tồn kho theo loại phòng tốt hơn theo số phòng?
  a: Ít row hơn nhiều, bán vượt có kiểm soát được, và lễ tân linh hoạt gán phòng lúc check-in.
- q: Giữ 3 đêm mà chỉ cập nhật được 2 row thì làm gì?
  a: Rollback cả giao dịch. Một đêm đã hết phòng nên không được giữ lẻ.
sources:
- title: 'PostgreSQL: Range Types'
  url: https://www.postgresql.org/docs/current/rangetypes.html
---

### 18.1 Khác Flight

**Đơn vị đặt = room-night** (phòng × nhiều đêm liên tiếp).

- Đặt 1 phòng 3 đêm = chiếm **3 "ô"** (phòng 101 đêm 10, 11, 12). → Cần **atomic multi-key theo ngày của cùng 1 phòng** (mỗi "leg" là một đêm).
- Khác Flight: Flight là nhiều **chuyến khác nhau**; Hotel là nhiều **ngày của cùng một phòng**.

**Overbooking chủ đích** (vì khách no-show/huỷ):

- Khách sạn bán **nhiều hơn** số phòng thật một chút, vì biết sẽ có người không đến.
- Buffer % phải **động**, theo: loại phòng, ngày, mùa, **kênh** (agent huỷ nhiều hơn direct), lịch sử no-show. Là **bảng cấu hình do Revenue Management chỉnh**.
- ❌ **Không dùng số cứng 110%**.
- **Cảnh báo sớm** khi tỷ lệ overbook gần ngưỡng (max − 5%).

**Giá thay đổi theo từng đêm** → `price_locked` là **tổng** của chuỗi đêm.
🧪 Đêm thứ Sáu 1.2tr, thứ Bảy 1.5tr, Chủ nhật 1.0tr → `price_locked = 3.7tr`.

### 18.2 Cache

| Key | Ý nghĩa |
| --- | --- |
| `unavailable_rooms:{hotelId}:{date}` | **Set** `room_id` đã giữ, theo từng ngày |
| `room_cache_initialized:{hotelId}:{date}` | Cờ phân biệt **"chưa ai đặt"** vs **"cache mất"** |
| `booking:pending:{id}` | TTL — giữ chỗ chờ thanh toán |
| `payment:pending:{id}` | TTL — chờ webhook |

**Lua atomic qua N ngày:** check cờ init → `SISMEMBER` từng ngày → nếu **đêm nào đã có** thì **fail toàn bộ** → `SADD` tất cả các đêm.
🧪 Khách đặt phòng 101 từ 10–12/11 (3 đêm): nếu đêm 11 đã có người → từ chối cả đơn, không giữ đêm 10 và 12.

**TTL không tự release phòng** → cần **scheduler**. Có **2 loại**:

- **(A) Expire cleanup** mỗi phút: DB → `EXPIRED`, release inventory, `SREM` cache, `DEL` pending.
- **(B) Reconcile** vài phút/lần: `SREM` idempotent các phòng DB đã `AVAILABLE`.
- Cả hai đều **một chiều DB → Redis**.

### 18.3 `room_inventory` — phải seed

**Hướng A (room-night):** `room_inventory(room_id, date, status, version)` — mỗi (phòng, ngày) là **1 row**.

- **Seed 365 ngày tới** lúc tạo phòng + **rolling horizon job** hằng ngày thêm ngày `today+366`.
- Quy mô: 500 khách sạn × 200 phòng × 365 ≈ **36.5M row** → khả thi với index `(hotel_id, room_id, date)` và **archive** ngày đã qua.
- ✅ Khớp Redis theo ngày, hợp khi khách chọn **đúng số phòng**.
- ⚠️ **Không biểu diễn được overbooking:** mỗi (phòng, đêm) chỉ có một row nên không thể bán quá 100%.

**Hướng A2 (theo loại phòng) — cách các hệ thống khách sạn thực tế dùng:**

```sql
room_type_inventory(hotel_id, room_type_id, date, total_inventory, total_reserved,
                    PRIMARY KEY (hotel_id, room_type_id, date))
-- giữ :n phòng cho mọi đêm [check_in, check_out); buffer 5% ⇒ :limit_pct = 105
UPDATE room_type_inventory SET total_reserved = total_reserved + :n
WHERE hotel_id=:h AND room_type_id=:t AND date >= :check_in AND date < :check_out
  AND (total_reserved + :n) * 100 <= total_inventory * :limit_pct;
-- số row phải = số đêm, thiếu thì rollback cả giao dịch
```

- Khách đặt **loại phòng** (Deluxe), lễ tân **gán số phòng lúc check-in**. Overbooking chỉ là một con số trong `WHERE`.
- Ít row hơn hẳn: 500 khách sạn × ~10 loại × 365 ≈ **1,8M row** thay vì 36,5M.

**Hướng B (interval):** `rooms` + `bookings(duration tstzrange, EXCLUDE ...)` — **không cần seed**.

- ❌ Query "còn bao nhiêu phòng" **chậm**, khó tính overbook.

→ **Hotel chọn A2** (vì cần overbooking; dùng thêm A nếu cho chọn đúng số phòng); **Parking chọn B** (xem 19).

### 18.4 Xử lý overbooking thật sự xảy ra (3 tầng)

1. **Phòng ngừa:** buffer động.
2. **Phát hiện sớm:** cảnh báo khi gần ngưỡng.
3. **Quy trình "Walk"** (một **Saga riêng**): khi thực sự không đủ phòng, phải chuyển một số khách đi nơi khác.
   - Tính **`walk_priority_score`** (loyalty, prepaid non-refundable, kênh, ngày đặt gần) để chọn khách bị walk.
   - Khách bị walk: `status = WALKED`; **nâng hạng miễn phí** hoặc **chuyển khách sạn liên kết** + **hoàn chênh lệch** + **credit**.
   - Publish `BookingWalked` để **Notification báo trước giờ check-in**.
   - Logic **cross-domain** → tách **Overbooking Resolution Service** (read model tổng hợp loyalty/payment/channel).

**Search:**

- Quy mô **nhỏ–vừa**: dùng **Postgres** (GIN full-text + B-Tree).
- Quy mô **lớn** (facet aggregation như "giá 0–50$ (120 kết quả)") → cần **ES**.
- 🎤 **Nêu ngưỡng rõ** khi nào chuyển sang ES.

### 18.5 📊 Sơ đồ lưới phòng × ngày (room-night)

```
              Đêm 10   Đêm 11   Đêm 12   Đêm 13
 Phòng 101 │   ■ A     ■ A      ■ A      ·        ■ = đã giữ (A đặt 101 từ đêm 10 → 12, 3 đêm)
 Phòng 102 │   ·       ■ B      ■ B      ■ B
 Phòng 103 │   ·       ·        ·        ·        · = trống
 Khách C muốn phòng 101 đêm 11→12  ─▶ đêm 11 và 12 đã có ─▶ TỪ CHỐI CẢ ĐƠN (all-or-nothing theo ngày)
 Redis: unavailable_rooms:{hotel}:{date} = Set room_id đã giữ;  Lua kiểm tra và SADD tất cả các đêm cùng lúc.
```

### 18.6 📊 Sơ đồ overbooking và quy trình "Walk"

```
 Phòng thật: 100.   Buffer động 5% ⇒ cho bán tối đa 105.
 Ngày check-in:  đến thật 103 người  ⇒ thiếu 3 phòng.
        │
        ▼
 Overbooking Resolution Service: tính walk_priority_score cho từng booking (loyalty, prepaid, kênh, ngày đặt)
        │  chọn 3 khách điểm THẤP nhất
        ▼
 Mỗi khách bị walk:  status = WALKED ─▶ nâng hạng miễn phí HOẶC chuyển khách sạn liên kết
                     + hoàn chênh lệch + credit ─▶ publish BookingWalked ─▶ Notification báo (trước giờ check-in)
 3 tầng: Phòng ngừa (buffer động) ▶ Phát hiện sớm (cảnh báo gần ngưỡng) ▶ Xử lý (Walk Saga)
```
