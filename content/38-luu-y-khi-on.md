---
number: 38
title: Các điểm dễ nhầm khi ôn
core: "Những chỗ trong sách dễ bị hiểu nhầm."
ideas: []
quiz: []
sources: []
---

Các điểm dưới đây trông như nói hai điều trái ngược. Đây là lý do cả hai đều đúng:

1. **Bài máy bay: optimistic hay pessimistic?**
   - Mục 10.3 nói optimistic, vì chuyến bay có hàng trăm ghế và hiếm khi hai người cùng muốn một ghế. Mục 17.7 dùng nó **cho từng ghế**.
   - Mục 17.12 đếm ghế theo hạng trên nhiều chuyến và chọn **pessimistic**, vì optimistic sẽ phải làm lại tất cả.
   - → Cả hai đều đúng. Từng ghế: optimistic. Bộ đếm trên nhiều chuyến: pessimistic, hoặc UPDATE có điều kiện. Khi phỏng vấn, **nói rõ bạn đang nói về cái nào**.
2. **Mục 15.4b** ở bản đầu bị đặt sai tên ("Distributed lock & trong biên"). Nội dung nói về Orchestration và Choreography, nên đã đổi tên.
3. **Mục 22 (Rate limiter)** ở bản đầu không có API và con số. Giờ đã có ở cuối mục 22.
4. **Khách sạn (18) và Bãi xe (19)** hay nói "như bài máy bay". Nên hãy đọc bài máy bay (17) trước.
5. **Partition và sharding** có ở 12.3 rồi lại có ở 20.3. Cùng một ý, trong hai câu chuyện khác nhau.
6. **Luôn nói kèm phiên bản.** KRaft dùng được cho production từ Kafka 3.3 và là cách **duy nhất** từ 4.0. ZGC dùng được từ Java 15, và từ Java 24 chỉ còn bản generational.
