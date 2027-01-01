---
number: 38
title: Các điểm dễ nhầm khi ôn
part: H
core: Những chỗ tài liệu gốc viết chưa rõ hoặc dễ gây nhầm.
ideas: []
quiz: []
sources: []
---

Khi tổng hợp, các chỗ **dễ gây hiểu nhầm** được ghi lại ở đây (không tự ý chọn 1 bên rồi giấu đi):

1. **Optimistic hay Pessimistic cho Flight?**
   - Mục 10.3 gợi ý Flight → Optimistic (hàng trăm ghế/chuyến, xung đột hiếm); mục 17.7 dùng Optimistic **theo từng ghế cụ thể**.
   - Mục 17.12 (multi-leg, đếm tồn kho theo tier) lại chọn **Pessimistic** vì Optimistic phải retry cả giao dịch.
   - → Không mâu thuẫn, chỉ khác **mức chi tiết**: ghế cụ thể → Optimistic; counter nhiều chặng → Pessimistic/UPDATE có điều kiện. Khi phỏng vấn **nói rõ đang ở mức nào**.
2. **Tên mục 15.4b** trong bản gốc ("Distributed lock & ở ranh giới") không khớp nội dung (Orchestration vs Choreography) → đã đổi tên.
3. **Mục 22 (Rate Limiter)** trong bản gốc chưa có API và ước lượng → đã bổ sung ở cuối mục 22.
4. **Mục 18 (Hotel) & 19 (Parking)** nhắc "giống Flight" ở nhiều chỗ: khi ôn nên đọc Flight (17) trước.
5. **Partition vs Sharding** được nhắc ở cả 12.3 và 20.3 (cùng 1 ý) — giữ cả hai chỗ vì ngữ cảnh khác nhau.
6. **Mức độ ổn định của KRaft / ZGC:** KRaft dùng được cho production từ Kafka 3.3 và là chế độ **duy nhất** từ 4.0; ZGC production từ Java 15, chỉ còn bản generational từ Java 24. Khi phỏng vấn nên nêu kèm phiên bản.
