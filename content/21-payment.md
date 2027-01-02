---
number: 21
title: Payment System
core: "Với tiền bạc, đúng quan trọng hơn nhanh. Phải lần theo được từng đồng, và lệnh nào cũng chỉ được có tác dụng một lần."
ideas:
- "Lệnh nào chuyển tiền cũng mang theo **idempotency key**, suốt từ client tới cổng thanh toán."
- "Trong **sổ cái (ledger)**, bạn chỉ ghi thêm dòng. Tiền rời tài khoản này thì tới tài khoản kia. Ghi sai thì sửa bằng một dòng mới theo chiều ngược lại."
- "Không có trả lời **không** có nghĩa là \"thất bại\". Để `PENDING` rồi hỏi lại."
- "**Ngày nào cũng đối chiếu số liệu với cổng thanh toán.** Không được bỏ bước này."
quiz:
- q: Vì sao không lưu tiền bằng double?
  a: "Với double, 0.1 + 0.2 không đúng bằng 0.3. Dùng BIGINT với đơn vị nhỏ nhất (xu), hoặc DECIMAL."
- q: Hoàn tiền thì sửa bút toán cũ đúng không?
  a: "Không. Thêm hai dòng mới theo chiều ngược lại. Dòng cũ phải giữ nguyên, để lúc nào cũng kiểm tra được chuyện gì đã xảy ra."
- q: Ghi sổ cái lúc nào?
  a: "Khi cổng thanh toán báo \"đã trả tiền\", trong cùng transaction đổi trạng thái."
- q: Dùng cổng thanh toán có token hoá thì hết trách nhiệm PCI-DSS chưa?
  a: "Không. Việc phải làm ít đi nhiều, nhưng bạn vẫn phải làm bản tự đánh giá phù hợp."
sources:
- title: 'Stripe: Idempotent requests'
  url: https://docs.stripe.com/api/idempotent_requests
- title: 'Stripe: Webhooks'
  url: https://docs.stripe.com/webhooks
- title: PCI Security Standards Council
  url: https://www.pcisecuritystandards.org/
---

### 21.1 Ở đây điều gì quan trọng

- **Luôn đúng:** tiền không bao giờ biến mất và không bao giờ nhân đôi.
- **Tác dụng một lần:** request có thể tới nhiều lần, nhưng tiền chỉ chuyển một lần.
- **Lịch sử không ai sửa được.** Lần theo được từng bước.
- **Quy định về thẻ (PCI-DSS).** Để cổng thanh toán giữ số thẻ và đưa bạn một **token**. Nhờ vậy phải kiểm tra ít hơn nhiều. Nhưng vẫn phải làm bản tự đánh giá (SAQ).

### 21.2 Estimate & API

- **5 triệu giao dịch mỗi ngày ≈ 58 mỗi giây (TPS)**, giờ cao điểm ×10 ≈ **580**. Ghi nhiều, đọc ít. Nên trọng tâm là **đúng**. Không cần ES.
- **API:**
  - `POST /payments` — `Idempotency-Key` **bắt buộc**; body `{sourceAccountId, destAccountId, amount, currency}`
  - `GET /payments/{id}`
  - `POST /payments/{id}/refund` — key riêng

### 21.3 Bad → Good: Double-Entry Ledger

**❌ Dở:** bảng `accounts(balance)` và 2 câu `UPDATE`. Sau này không ai biết chuyện gì đã xảy ra, và sai thì không để lại dấu vết.

**✅ Tốt: sổ cái ghi hai dòng cho mỗi giao dịch (double-entry):**

```sql
ledger_entries(id, transaction_id, account_id, entry_type DEBIT/CREDIT, amount, currency, created_at)
```

- Mỗi giao dịch có **ít nhất 2 dòng** (≥ 2): một DEBIT và một CREDIT. **Cộng lại bằng 0.**
- **Chỉ INSERT.** Không bao giờ UPDATE hay DELETE.
- **Số dư của khách = `SUM(CREDIT) − SUM(DEBIT)`.** (Với bạn, tiền của khách là thứ bạn **đang nợ**, nên CREDIT làm nó tăng. Với tài sản của bạn thì ngược lại.) Có thể cache số dư, nhưng **sổ cái mới đúng**.
- **Tổng DEBIT khác tổng CREDIT? Vậy là có bug.**

🧪 **Ví dụ An chuyển 100 cho Bình (transaction T1):**

| id | transaction_id | account | type | amount |
| --- | --- | --- | --- | --- |
| 1 | T1 | An | DEBIT | 100 |
| 2 | T1 | Bình | CREDIT | 100 |

Muốn trả lại tiền, **thêm** 2 dòng mới theo chiều ngược lại (T2). **Đừng bao giờ sửa** dòng cũ.

- **Số tiền** là **`BIGINT` theo đơn vị nhỏ nhất** của loại tiền. Với USD là cent. **VND và JPY không có số lẻ**, nên lưu thẳng con số. Luôn có cột `currency`. ❌ Không bao giờ dùng FLOAT hay DOUBLE. 🧪 Với double, `0.1 + 0.2 = 0.30000000000000004`.

### 21.4 State machine, idempotency, kiến trúc

**Trạng thái nào được đi sau trạng thái nào:**

```
PENDING → PROCESSING → SUCCEEDED | FAILED
SUCCEEDED → REFUND_PENDING → REFUNDED
```

Ghi mọi lần đổi vào `payment_status_history`. **Không được nhảy cóc** (ví dụ từ `FAILED` sang `REFUNDED`).

**Chỉ một lần:** `idempotency_key UNIQUE` trong DB. ⚠️ **"Xem trước rồi chèn" không an toàn**: 2 request cùng thấy "chưa có" rồi cùng chèn. Có UNIQUE thì một cái bị lỗi, và đó đúng là điều bạn muốn.

**Các phần:** Payment Service, **Ledger DB** (cả hai dòng trong một transaction), bảng lưu key, và sự kiện `PaymentSucceeded` lên Kafka. Cổng thanh toán gọi ta bằng **webhook có chữ ký (HMAC)**.

**Đối soát (reconciliation):** mỗi đêm một job so sổ cái của ta với danh sách của cổng thanh toán (**settlement report**).

- Nó chỉ **tìm và báo** chỗ lệch. ❌ **Không bao giờ tự sửa.** Đây là tiền thật, nên phải có người quyết định.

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

### 21.9 Đào sâu: các từ nên biết

- **Authorize và capture:** *authorize* = tiền bị **giữ** trên thẻ. *Capture* = giờ mới **trừ** thật. Khách sạn, hãng bay hay giữ trước, trừ sau.
- **Chargeback:** khách khiếu nại với công ty thẻ, và tiền bị lấy lại từ bạn. Hãy giữ **bằng chứng** (`price_locked`, log, webhook).
- **Tokenization:** bạn nhận token, không phải số thẻ. Bạn **không bao giờ đụng dữ liệu thẻ**, nên ít quy định PCI-DSS hơn.
- **Double-spend:** cùng một khoản tiền tiêu hai lần, vì hai request chạy cùng lúc. `idempotency_key UNIQUE` và khoá hoặc ràng buộc trong DB sẽ chặn.

### 21.10 Cập nhật và mở rộng

**Kiểm tra webhook cho đúng**

1. Kiểm tra **chữ ký** trên **nguyên văn**, trước khi đọc JSON.
2. Kiểm tra thời gian, để không ai gửi lại cái cũ được.
3. Lưu sự kiện (id của nó là unique key) và trả `2xx` ngay. Việc xử lý làm sau, qua hàng đợi.
4. Đừng tin vào thứ tự. Stripe gửi lại tới **3 ngày** và không hứa đúng thứ tự.

**Lưu tiền thế nào.** Không bao giờ dùng `double`. Có bao nhiêu chữ số sau dấu phẩy? USD 2, VND và JPY 0, KWD 3. Khi chia tiền, quyết định ai nhận phần lẻ cuối, để tổng luôn đúng.
