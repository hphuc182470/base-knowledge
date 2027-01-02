---
number: 18
title: Hotel Booking
core: "Khách sạn bán từng đêm. Đặt ba đêm thì phải được cả ba, hoặc không đêm nào."
ideas:
- "Ngày trả phòng **không tính**: `[check_in, check_out)`. Đêm đó người khác ngủ được."
- "Đếm theo **(loại phòng, ngày)** thì bán dư được một chút. Đếm theo từng phòng thì không."
- "Giữ mọi đêm trong **một transaction**. Số dòng đã đổi phải bằng số đêm."
- "**Overbooking là quyết định của bên kinh doanh.** Cần có giới hạn phần trăm, và kế hoạch cho khách tới nơi mà hết phòng."
quiz:
- q: Khách ở từ 10/6 tới 12/6 chiếm mấy đêm?
  a: 'Hai đêm: 10 và 11. Người khác nhận phòng ngày 12 được.'
- q: Vì sao tồn kho theo loại phòng tốt hơn theo số phòng?
  a: "Ít dòng hơn nhiều, có thể cố ý bán dư vài phòng, và lễ tân chọn phòng khi khách tới."
- q: Giữ 3 đêm mà chỉ cập nhật được 2 row thì làm gì?
  a: "Rollback tất cả. Có một đêm đã hết, và bạn không được giữ một phần kỳ nghỉ."
sources:
- title: 'PostgreSQL: Range Types'
  url: https://www.postgresql.org/docs/current/rangetypes.html
---

### 18.1 Khác Flight

**Thứ bạn bán là một đêm trong một phòng.**

- 1 phòng 3 đêm là **3 "ô"** (phòng 101 các đêm 10, 11, 12). Phải lấy **cả 3 ô trong một bước**.
- Ở bài máy bay, một lần đặt có **nhiều chuyến**. Ở đây, một lần đặt có **nhiều đêm của cùng một phòng**.

**Cố ý bán dư phòng (overbooking):**

- Luôn có khách đặt mà không tới. Nên khách sạn bán **dư vài phòng** so với số thật có.
- Dư bao nhiêu? Con số này **thay đổi**: theo loại phòng, ngày, mùa, và **khách đặt qua đâu** (khách từ đại lý hay huỷ hơn). Khách sạn chỉnh nó **trong một bảng** (bộ phận Revenue Management).
- ❌ **Đừng viết cứng 110% vào code.**
- **Cảnh báo sớm** khi gần chạm giới hạn (max − 5%).

**Mỗi đêm một giá**, nên `price_locked` là **tổng** các đêm.
🧪 Đêm thứ Sáu 1.2tr, thứ Bảy 1.5tr, Chủ nhật 1.0tr → `price_locked = 3.7tr`.

### 18.2 Cache

| Key | Ý nghĩa |
| --- | --- |
| `unavailable_rooms:{hotelId}:{date}` | **Set** các phòng (`room_id`) đã có người trong ngày đó |
| `room_cache_initialized:{hotelId}:{date}` | Cờ phân biệt **"chưa ai đặt"** vs **"cache mất"** |
| `booking:pending:{id}` | TTL — giữ chỗ chờ thanh toán |
| `payment:pending:{id}` | TTL — chờ webhook |

**Một Lua script cho mọi đêm:** cache đã nạp chưa? Xem từng ngày (`SISMEMBER`). **Có một đêm đã bị lấy? Trả lời là không.** Trống hết? Lấy hết (`SADD`).
🧪 Khách muốn phòng 101 các đêm 10, 11, 12 tháng 11 (3 đêm). Đêm 11 đã có người. Vậy từ chối cả lần đặt, và **không** giữ đêm 10 và 12.

**Key trong Redis hết hạn thì phòng không tự trống.** Bạn cần **2 job**:

- **(A) Dọn dẹp, mỗi phút:** tìm booking quá hạn trong DB, đặt `EXPIRED`, nhả phòng, và bỏ khỏi Redis (`SREM`, `DEL`).
- **(B) Sửa lỗi, vài phút một lần:** DB nói `AVAILABLE` mà Redis nói "đã có người"? Bỏ ra bằng `SREM`.
- Cả hai chỉ chép **từ DB sang Redis**.

### 18.3 Lưu phòng thế nào (`room_inventory`)

**Cách A (từng phòng, từng đêm):** `room_inventory(room_id, date, status, version)`, **1 dòng** cho một phòng trong một ngày.

- Phòng mới thì **tạo sẵn 365 ngày tới**. Sau đó mỗi đêm một job thêm một ngày nữa (`today+366`).
- 500 khách sạn × 200 phòng × 365 ≈ **36,5 triệu dòng**. Vẫn ổn với khoá chính `(room_id, date)`, nếu bạn **chuyển ngày cũ đi chỗ khác**.
- ✅ Hợp khi khách chọn **đúng một phòng cụ thể**.
- ⚠️ **Không bán dư được:** mỗi phòng mỗi đêm chỉ có một dòng, nên không bao giờ bán quá 100%.

**Cách A2 (theo loại phòng). Khách sạn thật làm thế này:**

```sql
room_type_inventory(hotel_id, room_type_id, date, total_inventory, total_reserved,
                    PRIMARY KEY (hotel_id, room_type_id, date))
-- giữ :n phòng cho mọi đêm [check_in, check_out); buffer 5% ⇒ :limit_pct = 105
UPDATE room_type_inventory SET total_reserved = total_reserved + :n
WHERE hotel_id=:h AND room_type_id=:t AND date >= :check_in AND date < :check_out
  AND (total_reserved + :n) * 100 <= total_inventory * :limit_pct;
-- số row phải = số đêm, thiếu thì rollback cả giao dịch
```

- Khách đặt một **loại phòng** (Deluxe). Lễ tân **chọn phòng khi khách tới**. Overbooking chỉ là một con số trong `WHERE`.
- Ít row hơn hẳn: 500 khách sạn × ~10 loại × 365 ≈ **1,8M row** thay vì 36,5M.

**Cách B (từ–đến):** `rooms` + `bookings(duration tstzrange, EXCLUDE ...)`. **Không phải tạo ngày trước.**

- ❌ Câu hỏi "còn bao nhiêu phòng?" thì **chậm**, và khó tính bán dư.

→ **Khách sạn chọn A2**, vì cần bán dư. Thêm A nếu khách được chọn đúng phòng. **Bãi xe chọn B** (xem 19).

### 18.4 Khi khách thật sự tới đông hơn số phòng (3 lớp)

1. **Tránh:** giới hạn thay đổi theo tình hình.
2. **Thấy sớm:** cảnh báo khi gần chạm.
3. **"Walk" khách** (đây là một **Saga** riêng): hết phòng, nên vài khách phải sang khách sạn khác.
   - Ai phải đi? Chấm điểm từng khách bằng **`walk_priority_score`**: khách quen, khách đã trả tiền và không huỷ được, đặt qua đâu, đặt lúc nào.
   - Khách đó có `status = WALKED`, và được **nâng hạng miễn phí** hoặc **chuyển sang khách sạn đối tác**, cộng **tiền chênh lệch** và **phiếu bù đắp**.
   - Phát `BookingWalked`, để **khách biết trước giờ nhận phòng, không phải tới quầy mới biết**.
   - Việc này cần dữ liệu từ nhiều nơi, nên làm thành **service riêng** (Overbooking Resolution Service).

**Search:**

- **Nhỏ hoặc vừa:** tìm trong **Postgres** (GIN full-text + B-Tree).
- **Lớn**, có bộ lọc kèm số đếm như "giá 0–50$ (120 kết quả)": cần **Elasticsearch (ES)**.
- 🎤 **Nói rõ tới quy mô nào** thì bạn chuyển sang ES.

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
