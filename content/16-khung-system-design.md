---
number: 16
title: Khung trình bày System Design
core: Buổi system design chấm cách bạn ra quyết định, không chấm số hộp trong hình. Mỗi lựa chọn phải đi kèm lý do và cái giá.
ideas:
- 'Đi theo thứ tự: **yêu cầu → ước lượng → API → dữ liệu → high-level → đào sâu**.'
- '**Chốt yêu cầu trước khi vẽ.** Ước lượng chỉ cần đúng bậc độ lớn để biết cần cache, shard hay không.'
- Tìm **invariant**, điều không bao giờ được sai (không bán trùng ghế, không trừ tiền hai lần), rồi thiết kế quanh nó.
- Bắt đầu bằng bản **đơn giản nhất chạy được**, chỉ thêm thành phần khi con số đòi hỏi.
quiz:
- q: 10 triệu request/ngày là bao nhiêu QPS?
  a: 10.000.000 / 86.400 ≈ 115 QPS trung bình. Peak thường nhân 3 tới 10.
- q: Người phỏng vấn hỏi một điều bạn không biết. Làm gì?
  a: Nói rõ phần nào chưa chắc, suy luận từ nguyên lý đã biết, và nêu cách kiểm chứng. Đừng bịa.
- q: Khi nào cần thêm cache vào thiết kế?
  a: Khi lượng đọc vượt khả năng DB hoặc độ trễ không đạt yêu cầu, và dữ liệu chấp nhận cũ một chút.
sources:
- title: 'Google SRE Book: Service Level Objectives'
  url: https://sre.google/sre-book/service-level-objectives/
- title: AWS Builders' Library
  url: https://aws.amazon.com/builders-library/
---

### 16.1 Tiêu chí đánh giá

Interviewer không chỉ chấm "đáp án đúng"; họ chấm **cách bạn suy nghĩ**. Cụ thể họ muốn thấy bạn:

- Thiết kế được giải pháp **chạy được**.
- **Chia nhỏ** vấn đề lớn thành phần dễ giải.
- **Model domain** (xác định thực thể, quan hệ).
- **Map high-level sang component/service**.
- Đề xuất **nhiều phương án** (không chỉ 1).
- **Sửa lỗi thiết kế** khi interviewer chỉ ra (thái độ cầu thị, không phòng thủ).

Họ đánh giá **quá trình** (cách tiếp cận, giao tiếp, brainstorm, xử lý conflict); **kết thúc mở vẫn được xét**.
Nhiều công ty muốn nghe **nhiều về high-level**, **API cho use case**, rồi **dựa trên API để thiết kế DB**.

### 16.2 Các bước (45–50 phút)

| # | Bước | Thời gian | Nội dung chi tiết |
| - | --- | --- | --- |
| 1 | **Clarify** | 5–7' | Hỏi functional + non-functional; **tóm tắt lại** để xác nhận hiểu đúng |
| 2 | **Estimate** | 3–5' | QPS, storage, tỷ lệ read:write → **quyết định kiến trúc** |
| 3 | **Phân tích vấn đề từ con số** | | Gộp "problem" + "traffic analysis": **mỗi giải pháp sau này phải xuất phát từ 1 con số/vấn đề đã nêu** |
| 4 | **API** | 8–10' | Liệt kê endpoint cho từng use case |
| 5 | **DB schema suy ra từ API** | 5–7' | ⚠️ Đừng đảo thứ tự 4 ↔ 5 |
| 6 | **High-level diagram** | 3–5' | Box & arrow |
| 7 | **Bad → Good** | 10–12' | Tự đưa giải pháp **tệ**, phân tích, rồi **sửa** (thể hiện "several options" + "fix flaws" mà không chờ bị chỉ ra) |
| 8 | **Deep dive** 1–2 phần khó | 8–10' | Race condition, Redis… |

- **Flow chi tiết từng bước** chỉ dùng ở bước deep dive hoặc khi được hỏi; nói tự nhiên, **không đọc bảng**; vẽ **sequence diagram** nếu có công cụ.
- ✅ **Canh thời gian:** đừng để phần infra nuốt hết thời gian của API/DB. Giữa chừng **chủ động hỏi** interviewer muốn đi sâu phần nào.

🧪 **Ví dụ bước 2→3 (từ con số tới quyết định):** "10M search/ngày ≈ 115 QPS trung bình, peak ×10 ≈ 1.2k QPS; booking chỉ ≈ 1–2 QPS ghi. Tỷ lệ đọc:ghi ~**100:1** → em **tách Search path khỏi Booking path**, và Search dùng ES."

### 16.3 Chuỗi bad → good (ví dụ)

1. **Bad:** Read & write **cùng 1 Postgres cluster** → đọc và ghi **giành nhau CPU, RAM, I/O và connection**, nghẽn lúc peak. (Không phải giành lock: nhờ MVCC, `SELECT` thường không bị ghi chặn.)
2. **Tách Aurora writer/reader:** đọc có CPU, RAM và connection riêng. Nhược: dữ liệu trên reader **trễ** một chút (replica lag); reader vẫn có **connection pool giới hạn**, SQL không mạnh cho **search phức tạp**.
3. **Debezium → Kafka → Consumer → Elasticsearch:** tách hẳn khỏi Postgres, query/filter **nhanh & linh hoạt**; đổi lại thêm 1 hệ thống, **near-real-time**.
4. **Race condition → thêm Redis.**
   🎤 Nói chính xác: *"Nếu mọi request chạm thẳng DB dù có lock thì tải lớn dồn lên connection pool/CPU. Redis là lớp đệm atomic phía trước, DB lock vẫn là nguồn sự thật cuối."*
   → Redis và DB lock **bổ trợ nhau, không thay thế nhau**.

### 16.4 Câu hỏi non-functional (hỏi có mục đích)

Mỗi câu hỏi nên dẫn tới **một quyết định thiết kế**:

| Chủ đề | Cách hỏi | Dẫn tới quyết định |
| --- | --- | --- |
| **Scale** | Bao nhiêu user? Có đột biến theo mùa không? | Cần Redis atomic hay Pessimistic DB là đủ? |
| **Consistency** | Bắt buộc không double-book, hay chấp nhận overbook có kiểm soát? | Pessimistic vs Optimistic + buffer |
| **Latency** | *"User cần thấy kết quả ngay hay vài giây?"* | Sync vs async, cache |
| **Availability** | *"Downtime 5–10' giờ cao điểm có mất doanh thu không?"* | Mức redundancy, failover |
| **Retention / compliance** | Lưu bao lâu? | Cleanup bảng idempotency, ledger |

✅ Nếu interviewer **trả lời mơ hồ**: **tự đưa giả định cụ thể** + nói sẽ điều chỉnh nếu sai, rồi **tiến lên** (đừng đứng im).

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

### 16.7 Mở rộng: bảng con số "back-of-envelope" cần thuộc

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

1. **Nhắc lại đề** + hỏi 3–5 câu clarify (scale, consistency, latency, availability).
2. **Ước lượng** (QPS, storage) → nêu **kết luận kiến trúc từ con số**.
3. **API** → **DB** (bảng, khoá chính, index, ràng buộc).
4. **Sơ đồ tổng quan** (client → gateway → service → DB/cache/queue).
5. **Điểm khó** (race, scale, consistency) → đưa **bad → good**.
6. **Chịu lỗi** (cái gì sập thì sao), **idempotency**, **quan sát** (log/metric/trace).
7. **Tổng kết trade-off** + hỏi: *"Anh/chị muốn em đi sâu phần nào?"*

### 16.10 Cập nhật và mở rộng

**Bảng ước lượng nhanh cần nhớ**

| Quy đổi | Giá trị |
| --- | --- |
| 1 ngày | 86.400 giây, làm tròn **10⁵** |
| 1 triệu request/ngày | khoảng **12 QPS** |
| 1 tỷ request/ngày | khoảng **12.000 QPS** |
| 1 KB × 1 triệu row | **1 GB** |

**Mẫu câu nói trade-off:** "Em chọn X vì [yêu cầu đã chốt]. Đổi lại là [nhược điểm]. Nếu [điều kiện thay đổi] thì em chuyển sang Y."
