---
number: 16
title: Khung trình bày System Design
core: "Phỏng vấn system design là xem bạn ra quyết định thế nào, không phải bạn vẽ bao nhiêu ô. Mỗi lựa chọn, hãy nói vì sao, và nói cái giá của nó."
ideas:
- "Đi theo thứ tự: **cần gì, bao nhiêu, API, dữ liệu, bức tranh lớn, phần khó**."
- "**Hỏi trước khi vẽ.** Con số chỉ cần áng chừng. Chúng chỉ cần cho biết có phải dùng cache hay shard không."
- "Tìm ra điều **không bao giờ được xảy ra** (bán một ghế hai lần, trừ tiền hai lần). Thiết kế mọi thứ quanh nó."
- "Bắt đầu bằng **cách đơn giản nhất chạy được**. Chỉ thêm thành phần khi có con số nói là cần."
quiz:
- q: 10 triệu request/ngày là bao nhiêu QPS?
  a: "10.000.000 / 86.400 ≈ 115 QPS trung bình. Giờ đông nhất thường gấp 3 đến 10 lần."
- q: Người phỏng vấn hỏi một điều bạn không biết. Làm gì?
  a: "Nói thật phần nào bạn không biết. Suy nghĩ thành tiếng, bắt đầu từ điều đã biết. Nói bạn sẽ kiểm chứng thế nào. Đừng bịa."
- q: Khi nào cần thêm cache vào thiết kế?
  a: "Khi DB không chịu nổi lượng đọc, hoặc trả lời quá chậm, và dữ liệu được phép hơi cũ."
sources:
- title: 'Google SRE Book: Service Level Objectives'
  url: https://sre.google/sre-book/service-level-objectives/
- title: AWS Builders' Library
  url: https://aws.amazon.com/builders-library/
---

### 16.1 Người phỏng vấn nhìn vào đâu

Không có một đáp án đúng duy nhất. Họ muốn thấy **bạn suy nghĩ thế nào**. Họ muốn thấy bạn biết:

- tìm ra cách **chạy được**;
- **cắt** bài toán lớn thành nhiều bài nhỏ, dễ hơn;
- gọi tên các **đối tượng** trong bài toán và chúng liên quan ra sao;
- biến bức tranh lớn thành **các thành phần và service**;
- đưa ra **nhiều hơn một cách**;
- **sửa thiết kế** khi họ chỉ ra chỗ yếu, không cãi cố.

Họ nhìn **cách bạn làm việc**: bắt đầu thế nào, nói chuyện ra sao, làm gì khi bất đồng. **Không nhất thiết phải làm xong hết.**
Nhiều công ty muốn nghe kỹ về **bức tranh lớn**, rồi **API cho từng chức năng**, rồi tới **các bảng mà API đó cần**.

### 16.2 Các bước (45–50 phút)

| # | Bước | Thời gian | Nội dung chi tiết |
| - | --- | --- | --- |
| 1 | **Hỏi** | 5–7' | Hệ thống phải làm gì? Nhanh, an toàn, lớn tới đâu? Rồi **nói lại bằng lời của bạn** |
| 2 | **Tính** | 3–5' | QPS, dung lượng, đọc so với ghi. **Các con số này quyết định thiết kế** |
| 3 | **Vấn đề là gì?** |  | Nhìn con số và nói chỗ nào sẽ đau. **Mỗi lựa chọn sau này phải giải một trong các vấn đề đó** |
| 4 | **API** | 8–10' | Liệt kê endpoint cho từng use case |
| 5 | **Bảng khớp với API** | 5–7' | ⚠️ API trước, bảng sau. Đừng làm ngược lại |
| 6 | **High-level diagram** | 3–5' | Box & arrow |
| 7 | **Dở rồi tới tốt** | 10–12' | Tự đưa ra một cách **dở**, nói nó hỏng ở đâu, rồi **sửa cho tốt hơn**. Vậy là bạn đã cho thấy nhiều cách mà không đợi ai nhắc |
| 8 | **Deep dive** 1–2 phần khó | 8–10' | Race condition, Redis… |

- Chỉ giải thích **từng bước nhỏ** ở phần khó, hoặc khi được hỏi. Nói tự nhiên, **đừng đọc bảng**. Có công cụ thì vẽ **sequence diagram**.
- ✅ **Nhìn đồng hồ.** Đừng dành hết thời gian cho server mà quên API và bảng. Tới giữa buổi, **hỏi họ** muốn xem kỹ phần nào.

🧪 **Từ con số tới quyết định (bước 2→3):** "10 triệu lượt tìm mỗi ngày là khoảng 115 QPS, giờ cao điểm ×10 là khoảng 1,2k. Đặt vé chỉ 1–2 lần ghi mỗi giây. Vậy người ta đọc nhiều hơn ghi **100 lần** (100:1). Vì thế tôi **tách Search khỏi Booking**, và Search dùng Elasticsearch (ES)."

### 16.3 Từ dở tới tốt (ví dụ)

1. **Dở:** mọi người đọc và ghi trên **một Postgres**. Họ **tranh nhau CPU, RAM, đĩa và connection**, và giờ cao điểm thì quá tải. (Họ không tranh khoá: ghi không chặn `SELECT` thường, nhờ MVCC.)
2. **Khá hơn: Aurora có writer và reader.** Việc đọc có máy riêng. Nhưng reader trễ hơn một chút (**replica lag**), vẫn có **ít connection**, và SQL không giỏi **tìm kiếm phức tạp**.
3. **Tốt: Debezium → Kafka → Consumer → Elasticsearch.** Tìm kiếm giờ tách hẳn, **nhanh và linh hoạt**. Cái giá: thêm một hệ thống, và kết quả **trễ một chút**.
4. **Hai người cùng muốn một ghế? Thêm Redis.**
   🎤 Nói thế này: *"Nếu mọi request đi thẳng vào DB thì cạn connection, dù khoá có tốt tới đâu. Redis đứng phía trước và quyết định nhanh. Khoá trong DB vẫn có tiếng nói cuối cùng."*
   → **Cần cả hai. Cái này không thay cái kia.**

### 16.4 Những câu bạn nên hỏi

Chỉ hỏi khi câu trả lời **làm thay đổi thiết kế**:

| Chủ đề | Cách hỏi | Dẫn tới quyết định |
| --- | --- | --- |
| **Quy mô** | Bao nhiêu người dùng? Có ngày nào cực đông không? | Cần Redis không, hay khoá trong DB là đủ? |
| **Đúng** | Tuyệt đối không được đặt trùng, hay được bán dư một chút? | Pessimistic, hay optimistic kèm vùng đệm |
| **Tốc độ** | *"Người dùng phải thấy kết quả ngay, hay vài giây sau cũng được?"* | Chờ trả lời hay không, cache |
| **Luôn chạy** | *"Sập 5–10' giờ cao điểm có mất doanh thu không?"* | Cần bao nhiêu máy dự phòng |
| **Lưu trữ** | Phải giữ dữ liệu bao lâu? | Khi nào xoá key cũ, sổ cái |

✅ Câu trả lời **không rõ**? **Nói rõ bạn giả định gì**, nói là sẽ sửa nếu sai, rồi **đi tiếp**. Đừng đứng yên.

### 16.5 📊 Sơ đồ phân bổ thời gian 45–50 phút

```
phút  0        7   10      18        28   33  38        50
      │ Clarify │Est│  API    │   DB    │Diag│ Bad→Good │ Deep dive │
      ├─────────┼───┼─────────┼─────────┼────┼──────────┼───────────┤
      │ 5–7'    │3–5'│ 8–10'  │ 5–7'    │3–5'│ 10–12'   │  8–10'    │
 Giữa chừng: chủ động hỏi "Anh/chị muốn em đi sâu phần nào?"
 Bẫy: mất 20 phút ở hạ tầng (Kafka/Redis) → không còn thời gian cho API + DB schema (phần được chấm nhiều nhất).
```

### 16.6 📊 Sơ đồ quy trình tư duy: từ yêu cầu → thành phần

```
 Yêu cầu (functional + non-functional)
        │
        ▼
 Con số (QPS, storage, read:write)  ──▶  "Đọc nhiều hơn ghi 100 lần"  ─▶ tách đường đọc, cache, ES
        │
        ▼
 API (use case)  ─▶ DB schema suy ra từ API  ─▶ Sơ đồ high-level
        │
        ▼
 Vấn đề khó nhất?  ┌ tranh chấp tài nguyên ─▶ lock / Redis atomic / constraint
                   ├ nhất quán xuyên service ─▶ Saga + Outbox
                   ├ chịu lỗi ───────────────▶ timeout/retry/circuit breaker/fallback
                   └ tải cực lệch ───────────▶ cache + sharding + CDN
```

### 16.7 Đào sâu: những con số nên thuộc

| Đại lượng | Giá trị |
| --- | --- |
| 1 ngày | ≈**86 400 s** (làm tròn ~10⁵) |
| 1 triệu request/ngày | ≈**12 QPS** |
| 100 triệu request/ngày | ≈**1 200 QPS** |
| Peak so với trung bình | thường ×2 – ×10 |
| 1 KB × 1 triệu | = 1 GB |
| 1 năm | ≈ 3×10⁷ s |

| Độ trễ điển hình | Thời gian |
| --- | --- |
| Truy cập RAM | ~100 ns |
| Redis (trong cùng datacenter) | ~0.1 – 1 ms |
| DB đọc qua index | ~1 – 10 ms |
| Round-trip trong cùng datacenter | ~0.5 ms |
| Round-trip khác châu lục | ~100 – 200 ms |
| Đọc 1 MB tuần tự từ SSD | ~1 ms |

🧪 **Ví dụ ước lượng nhanh:** 5M giao dịch/ngày → 5×10⁶ / 10⁵ ≈ 50 TPS (đúng với 58 tính chính xác) → peak ×10 ≈ 500 TPS.
**Storage:** 100k booking/ngày × 2KB × 365 ngày × 5 năm ≈ 365 GB.

### 16.8 📊 Cây quyết định: chọn cơ chế chống race

```
 Tài nguyên bị tranh chấp?
 ├─ KHÔNG (URL shortener) ─────────────▶ không cần khoá; tập trung cache + ID
 └─ CÓ
     ├─ Điều kiện gói gọn 1 câu SQL? ─────▶ UPDATE ... WHERE còn_hàng (đơn giản nhất, thử trước)
     ├─ Xung đột HIẾM, retry rẻ? ─────────▶ OPTIMISTIC (@Version / UPDATE ... WHERE version=?)
     ├─ Xung đột CAO / có side-effect ───▶ PESSIMISTIC (SELECT ... FOR UPDATE)
     ├─ Tải đọc/ghi rất lớn trước DB? ───▶ Redis atomic (DECR / Lua) PHÍA TRƯỚC + DB lock là nguồn sự thật
     ├─ Khoảng thời gian liên tục? ──────▶ Exclusion Constraint (GIST) + SKIP LOCKED
     └─ Tiền / sổ sách? ────────────────▶ ACID + ledger bất biến + UNIQUE idempotency
```

### 16.9 Mẫu khung trả lời nhanh cho một đề system design mới

1. **Nhắc lại đề bài** và hỏi 3–5 điều (lớn cỡ nào, đúng tới đâu, nhanh tới đâu, có phải luôn chạy không?).
2. **Tính** (QPS, dung lượng) và nói **các con số đó có nghĩa gì với thiết kế**.
3. **API** → **DB** (bảng, khoá chính, index, ràng buộc).
4. **Bức tranh lớn** (client → gateway → service → DB/cache/queue).
5. **Phần khó** (tranh chấp, quy mô, tính đúng). Trình bày **dở rồi tới tốt**.
6. **X sập thì sao?** Request tới hai lần thì sao (**idempotency**)? Làm sao **nhìn thấy** sự cố (logs, metrics, traces)?
7. **Nói thiết kế của bạn được gì và mất gì.** Rồi hỏi: *"Anh/chị muốn tôi đi sâu vào phần nào?"*

### 16.10 Cập nhật và mở rộng

**Bảng ước lượng nhanh cần nhớ**

| Quy đổi | Giá trị |
| --- | --- |
| 1 ngày | 86.400 giây, làm tròn **10⁵** |
| 1 triệu request/ngày | khoảng **12 QPS** |
| 1 tỷ request/ngày | khoảng **12.000 QPS** |
| 1 KB × 1 triệu row | **1 GB** |

**Mẫu câu lúc nào cũng dùng được:** "Tôi chọn X vì [điều đã thống nhất]. Cái giá là [điểm yếu]. Nếu [điều này thay đổi], tôi sẽ chuyển sang Y."
