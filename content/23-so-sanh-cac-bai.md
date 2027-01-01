---
number: 23
title: Bảng so sánh các bài
part: E
core: Các bài booking giống nhau ở bộ xương; khác nhau ở đơn vị tồn kho và mức chấp nhận bán vượt.
ideas:
- 'Hỏi đầu tiên: **đơn vị bị tranh chấp là gì?** Một ghế, một (loại phòng, đêm), hay một khoảng thời gian.'
- 'Hỏi thứ hai: **bán vượt có được không?** Câu trả lời quyết định mô hình dữ liệu.'
- 'Phần còn lại dùng lại được: giữ chỗ có TTL, idempotency, outbox, đối soát.'
quiz:
- q: Đơn vị tranh chấp của flight, hotel, parking là gì?
  a: 'Flight: số chỗ theo (chuyến, hạng). Hotel: (loại phòng, đêm). Parking: (chỗ đỗ, khoảng thời gian).'
sources: []
---

| | Flight | Hotel | Parking | URL Shortener | Payment |
| --- | --- | --- | --- | --- | --- |
| **Đơn vị khoá** | ghế / hạng vé | phòng × đêm | spot × khung giờ liên tục | – | số dư tài khoản (ledger) |
| **Atomic multi-key** | multi-leg (flight khác nhau) | multi-đêm (cùng phòng) | multi-bucket / Exclusion | – | cặp DEBIT/CREDIT |
| **Thời gian** | rời rạc | rời rạc theo ngày | liên tục | – | – |
| **Chặn conflict** | Redis Set/Counter + Optimistic | Redis theo ngày + Optimistic + buffer % | Bucket+Redis hoặc EXCLUDE | không cần | ACID + UNIQUE idempotency |
| **Search** | rất phức tạp → ES+CDC | tuỳ quy mô | geo (PostGIS) | – | – |
| **Đặc thù** | multi-leg | overbooking + Walk | xe vào/ra thực tế | ID gen, stampede, 301/302 | ledger, reconciliation |
| **Saga** | có | có | có | không | là nguồn event |

**Cách đọc bảng:** mỗi bài khác nhau ở **"cái gì bị tranh chấp"**. Xác định được điều đó là chọn được công cụ (Redis counter / Redis Set theo ngày / Exclusion constraint / không cần gì / ledger).

- **Hai loại "cache" khác bản chất:** Redis **TTL ngắn** (seat lock / unavailable set / booking pending / payment pending) **≠** bảng **DB idempotency lâu dài** (`processed_webhooks`, `processed_events`, cột `idempotency_key`).
- 🎤 Khi interviewer đổi đề: *"Về cấu trúc giống bài trước, khác ở [đặc thù]"* rồi đi sâu phần khác.

### 23.1 📊 Cây quyết định: bài mới này khác bài cũ ở điểm nào?

```
 Có "tài nguyên hẹp" bị tranh chấp không?
 ├─ Không (URL shortener) ───────▶ trọng tâm: đọc nhiều, cache, sinh ID
 └─ Có ─▶ Đơn vị bị tranh chấp là gì?
           ├─ Số lượng theo hạng (vé, ghế)  ─▶ counter/Set + Optimistic/Pessimistic
           ├─ Phòng × ngày (rời rạc)        ─▶ Set theo ngày + overbooking buffer
           ├─ Chỗ × khung giờ (liên tục)    ─▶ Exclusion constraint / bucket
           └─ Tiền                          ─▶ ACID + ledger + reconciliation
 Sau đó luôn kiểm: Saga (xuyên service?) · Idempotency · Search (ES hay PostGIS?) · Chịu lỗi (Redis sập thì sao?)
```

### 23.2 Mẫu câu "chuyển bài" khi interviewer đổi đề

> *"Về cấu trúc bài này giống bài [trước] ở các phần [API, idempotency, Saga…]. Điểm khác là **[đặc thù]**, nên em đổi **[cơ chế]** thành **[cơ chế mới]** vì **[lý do từ con số/yêu cầu]**."*
