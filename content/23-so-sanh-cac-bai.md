---
number: 23
title: Bảng so sánh các bài
core: "Mọi bài đặt chỗ đều giống nhau. Chúng khác ở hai điểm: bạn bán cái gì, và có được bán dư không."
ideas:
- "Câu hỏi đầu: **mọi người tranh nhau cái gì?** Một ghế, một loại phòng trong một đêm, hay một khoảng thời gian?"
- "Câu hỏi thứ hai: **có được bán dư không?** Câu trả lời quyết định bảng dữ liệu trông ra sao."
- "Phần còn lại dùng lại được hết: giữ chỗ có TTL, idempotency, outbox, đối soát."
quiz:
- q: "Người ta tranh nhau cái gì trong bài máy bay, khách sạn và bãi xe?"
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

**Cách đọc bảng:** hỏi **"mọi người tranh nhau cái gì?"** Biết điều đó là biết công cụ: bộ đếm trong Redis, Set theo ngày, exclusion constraint, sổ cái, hoặc không cần gì.

- **Đừng nhầm hai thứ.** Trong Redis bạn giữ đồ trong **vài phút** (ghế đang giữ, thanh toán đang chờ). Trong DB bạn giữ **các key đã gặp**, rất lâu (`processed_webhooks`, `processed_events`, cột `idempotency_key`).
- 🎤 Họ đổi đề? *"Bài này giống bài trước. Khác ở chỗ [điểm đặc biệt]."* Rồi chỉ nói sâu về điểm khác.

### 23.1 📊 Bài mới: khác ở chỗ nào?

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

### 23.2 Câu nói dùng khi họ đổi đề

> *"Bài này giống [bài trước]: cùng [API, idempotency, Saga…]. Khác ở **[điểm đặc biệt]**. Nên tôi thay **[công cụ cũ]** bằng **[công cụ mới]**, vì **[một con số hoặc yêu cầu]**."*
