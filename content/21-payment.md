---
number: 21
title: Payment System
part: E
core: 'Với thanh toán, đúng quan trọng hơn nhanh: mỗi đồng phải truy được nguồn, và mỗi lệnh chỉ có tác dụng một lần.'
ideas:
- '**Idempotency key** cho mọi lệnh tạo thanh toán, từ client tới tận gateway.'
- '**Sổ cái kép** chỉ thêm, không sửa: tổng nợ bằng tổng có; sai thì ghi bút toán đảo.'
- Timeout **không phải** thất bại. Giữ `PENDING` rồi hỏi lại.
- '**Đối soát** hằng ngày với gateway là lưới an toàn cuối, không phải tuỳ chọn.'
quiz:
- q: Vì sao không lưu tiền bằng double?
  a: 0,1 + 0,2 không bằng đúng 0,3 trong số dấu phẩy động nhị phân. Dùng BIGINT theo đơn vị nhỏ nhất hoặc DECIMAL.
- q: Hoàn tiền thì sửa bút toán cũ đúng không?
  a: Không. Thêm hai bút toán đảo chiều. Lịch sử phải giữ nguyên để kiểm toán.
- q: Ghi sổ cái lúc nào?
  a: Khi gateway xác nhận thành công, cùng transaction với việc đổi trạng thái payment.
- q: Dùng cổng thanh toán có token hoá thì hết trách nhiệm PCI-DSS chưa?
  a: Chưa. Phạm vi nhỏ lại nhiều nhưng vẫn phải tự đánh giá theo mẫu phù hợp.
sources:
- title: 'Stripe: Idempotent requests'
  url: https://docs.stripe.com/api/idempotent_requests
- title: 'Stripe: Webhooks'
  url: https://docs.stripe.com/webhooks
- title: PCI Security Standards Council
  url: https://www.pcisecuritystandards.org/
---

### 21.1 Non-functional khác biệt

- **Strong consistency tuyệt đối:** tiền không biến mất, không nhân đôi.
- **Hiệu ứng đúng một lần** (effectively-once): request có thể tới nhiều lần nhưng tiền chỉ chuyển một lần, nhờ idempotency.
- **Audit trail bất biến:** có thể truy vết mọi thay đổi.
- **Compliance:** **PCI-DSS** (chuẩn bảo mật thẻ), thường **thu hẹp phạm vi** bằng **tokenization** qua gateway (mình không bao giờ chạm số thẻ thật; vẫn phải tự đánh giá theo mẫu SAQ phù hợp).

### 21.2 Estimate & API

- **5M giao dịch/ngày ≈ 58 TPS**, peak ×10 ≈ **580 TPS**. Ghi nhiều, đọc ít → trọng tâm là **correctness**, không cần ES.
- **API:**
  - `POST /payments` — `Idempotency-Key` **bắt buộc**; body `{sourceAccountId, destAccountId, amount, currency}`
  - `GET /payments/{id}`
  - `POST /payments/{id}/refund` — key riêng

### 21.3 Bad → Good: Double-Entry Ledger

**❌ Bad:** `accounts(balance)` + 2 `UPDATE`. Không có audit trail, khó đối soát, sửa nhầm là mất dấu.

**✅ Good — Sổ cái kế toán kép:**

```sql
ledger_entries(id, transaction_id, account_id, entry_type DEBIT/CREDIT, amount, currency, created_at)
```

- Mỗi giao dịch **≥ 2 dòng** (DEBIT & CREDIT), **tổng = 0**.
- **Chỉ INSERT**, không UPDATE/DELETE (bất biến).
- **Số dư tài khoản khách = `SUM(CREDIT) − SUM(DEBIT)`** (với hệ thống, tiền của khách là **nợ phải trả** nên CREDIT làm tăng; tài khoản loại tài sản thì ngược lại) (có thể cache, nhưng **ledger là nguồn sự thật**).
- **Tổng DEBIT ≠ CREDIT = có bug.**

🧪 **Ví dụ An chuyển 100 cho Bình (transaction T1):**

| id | transaction_id | account | type | amount |
| --- | --- | --- | --- | --- |
| 1 | T1 | An | DEBIT | 100 |
| 2 | T1 | Bình | CREDIT | 100 |

Hoàn tiền = **thêm** 2 dòng đảo chiều (T2), **không sửa** dòng cũ.

- **Amount** kiểu **`BIGINT` theo đơn vị nhỏ nhất** của tiền tệ (USD: cent; **VND và JPY không có phần lẻ**, lưu thẳng số đồng), luôn đi kèm cột `currency`, ❌ không FLOAT/DOUBLE (sai số làm tròn). 🧪 `0.1 + 0.2 = 0.30000000000000004` trong double.

### 21.4 State machine, idempotency, kiến trúc

**State machine:**

```
PENDING → PROCESSING → SUCCEEDED | FAILED
SUCCEEDED → REFUND_PENDING → REFUNDED
```

Ghi `payment_status_history`; **không cho nhảy trạng thái** (VD không từ `FAILED` thẳng sang `REFUNDED`).

**Idempotency:** `idempotency_key UNIQUE` ở DB. ⚠️ **Check-rồi-insert vẫn race** (2 request cùng check "chưa có" rồi cùng insert) → dựa vào UNIQUE constraint để một bên fail.

**Kiến trúc:** Payment Service + **Ledger DB** (ACID cho mỗi cặp DEBIT/CREDIT) + bảng idempotency + publish `PaymentSucceeded` lên Kafka; Gateway ↔ **webhook HMAC**.

**Reconciliation (đối soát):** job **cuối ngày** đối chiếu ledger với **settlement report** của gateway.

- **Chỉ phát hiện & cảnh báo** (discrepancy report), ❌ **không tự sửa** (tiền thật, cần người duyệt).

### 21.5 📊 Sơ đồ sổ cái kép (double-entry ledger)

```
 An chuyển 100 cho Bình (transaction T1)           Hoàn tiền (transaction T2) — KHÔNG sửa dòng cũ
 ┌────┬─────┬─────────┬────────┬────────┐          ┌────┬─────┬─────────┬────────┬────────┐
 │ id │ txn │ account │ type   │ amount │          │ id │ txn │ account │ type   │ amount │
 ├────┼─────┼─────────┼────────┼────────┤          ├────┼─────┼─────────┼────────┼────────┤
 │ 1  │ T1  │ An      │ DEBIT  │ 100    │          │ 3  │ T2  │ Bình    │ DEBIT  │ 100    │
 │ 2  │ T1  │ Bình    │ CREDIT │ 100    │          │ 4  │ T2  │ An      │ CREDIT │ 100    │
 └────┴─────┴─────────┴────────┴────────┘          └────┴─────┴─────────┴────────┴────────┘
 Mỗi txn: tổng DEBIT = tổng CREDIT.  Số dư = Σ CREDIT − Σ DEBIT.  Chỉ INSERT, không UPDATE/DELETE.
```

### 21.6 📊 Máy trạng thái thanh toán

```
 PENDING ──▶ PROCESSING ──▶ SUCCEEDED ──▶ REFUND_PENDING ──▶ REFUNDED
                  │
                  └──────▶ FAILED
 Cấm nhảy trạng thái (VD FAILED → REFUNDED). Mỗi lần đổi trạng thái ghi 1 dòng vào payment_status_history.
```

### 21.7 📊 Sequence: thanh toán an toàn với idempotency

```
 Client      Payment API              DB (ledger + idempotency)           Gateway        Kafka
   │ POST /payments (Idempotency-Key=K) │                                   │             │
   │──────────▶│ INSERT idempotency(K) ─▶ trùng khoá? ─▶ trả KẾT QUẢ CŨ (không xử lý lại)
   │           │ BEGIN                                                      │             │
   │           │  INSERT payment(PENDING)                                   │             │
   │           │ COMMIT                 (chưa ghi ledger: tiền chưa chuyển) │             │
   │           │ ───────── gọi cổng thanh toán ─────────────────────────────▶│             │
   │           │ ◀──────── kết quả / webhook ───────────────────────────────│             │
   │           │ BEGIN  UPDATE SUCCEEDED + INSERT ledger DEBIT/CREDIT + outbox  COMMIT    │
   │           │ outbox ──▶ publish "PaymentSucceeded" ──────────────────────────────────▶│
   │◀──────────│ 200/202 + paymentId
```

### 21.8 📊 Sơ đồ đối soát (reconciliation) cuối ngày

```
   Ledger của mình ──┐
                     ├─▶ Job đối soát: so từng giao dịch theo id/amount/status
   Settlement report ┘                              │
   của Gateway                                       ├─ khớp ───────────────▶ OK
                                                     └─ lệch (thiếu/thừa/sai số) ─▶ BÁO CÁO + cảnh báo
 ❌ KHÔNG tự động sửa (tiền thật) — để người/quy trình phê duyệt xử lý.
```

### 21.9 Mở rộng: khái niệm thanh toán cần biết

- **Authorization vs Capture:** *authorize* = **giữ** số tiền trên thẻ; *capture* = **thu** tiền thật (khách sạn/hãng bay thường auth trước, capture sau).
- **Chargeback:** khách khiếu nại với ngân hàng phát hành thẻ → tiền bị rút lại; cần lưu **bằng chứng** (`price_locked`, log, webhook).
- **Tokenization:** gateway trả token thay cho số thẻ → hệ thống của bạn **không chạm dữ liệu thẻ** (giảm phạm vi PCI-DSS).
- **Double-spend:** cùng 1 khoản bị tiêu 2 lần do race → chống bằng `idempotency_key UNIQUE` + khoá/ràng buộc ở DB.

### 21.10 Cập nhật và mở rộng

**Kiểm tra webhook cho đúng**

1. Xác thực **chữ ký** trên **nội dung thô** của request, trước khi parse JSON.
2. Kiểm tra mốc thời gian để chặn phát lại.
3. Lưu event (khoá duy nhất là event ID) rồi trả `2xx` ngay; xử lý sau bằng hàng đợi.
4. Không dựa vào thứ tự tới. Stripe gửi lại trong tối đa **3 ngày** và không hứa thứ tự.

**Tiền và kiểu dữ liệu.** Không dùng `double`. Số lẻ tuỳ tiền tệ: USD 2 chữ số, VND và JPY 0, KWD 3. Khi chia tiền, phần dư phải được gán rõ cho một bên để tổng luôn khớp.
