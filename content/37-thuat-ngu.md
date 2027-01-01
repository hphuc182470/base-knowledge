---
number: 37
title: Bảng thuật ngữ nhanh
part: H
core: Tra nhanh một thuật ngữ trước buổi phỏng vấn.
ideas: []
quiz: []
sources: []
---

| Thuật ngữ | Giải thích ngắn |
| --- | --- |
| **TOCTOU** | Time-Of-Check to Time-Of-Use: giữa lúc kiểm tra và lúc dùng, thứ khác đã thay đổi (race condition kinh điển) |
| **CAS** | Compare-And-Swap: lệnh CPU atomic "nếu giá trị đúng như mong đợi thì đổi, không thì thất bại" |
| **MVCC** | Multi-Version Concurrency Control: DB giữ nhiều phiên bản row để đọc không chặn ghi |
| **WAL** | Write-Ahead Log: ghi log xuống đĩa trước khi báo commit (đảm bảo Durability) |
| **ISR** | In-Sync Replicas (Kafka): các replica đang theo kịp Leader |
| **HW** | High Watermark (Kafka): LEO nhỏ nhất trong ISR; consumer chỉ đọc offset nhỏ hơn HW |
| **CDC** | Change Data Capture: bắt thay đổi từ DB (qua WAL) để đẩy đi nơi khác |
| **Outbox** | Ghi event vào bảng cùng transaction nghiệp vụ, rồi publish sau → tránh dual write |
| **Saga** | Chuỗi local transaction + compensating transaction thay cho ACID xuyên service |
| **2PC** | Two-Phase Commit: Prepare rồi Commit/Rollback đồng loạt (JTA/XA) |
| **DLQ** | Dead Letter Queue: nơi chứa message xử lý lỗi |
| **Bulkhead** | Cô lập tài nguyên (pool) theo từng dependency để lỗi không lan |
| **Backpressure** | Cơ chế báo bên gửi chậm lại khi bên nhận quá tải |
| **Noisy neighbor** | 1 tenant/service chiếm tài nguyên chung làm service khác chậm |
| **Fail-open / Fail-closed** | Khi hệ thống kiểm soát hỏng: cho qua hết (ưu tiên availability) / chặn hết (ưu tiên safety) |
| **Jitter** | Độ ngẫu nhiên nhỏ thêm vào TTL/backoff để tránh mọi thứ xảy ra cùng lúc |
| **Pinning** | Virtual thread bị ghim vào carrier thread (do native frame; với JDK 21–23 còn do `synchronized`) |
| **PECS** | Producer Extends, Consumer Super (wildcard generics) |
| **DDD / Bounded Context** | Thiết kế hướng domain / ranh giới ngữ cảnh của 1 mô hình nghiệp vụ |
| **Idempotent** | Thực hiện nhiều lần cho kết quả như thực hiện 1 lần |
| **Eventual consistency** | Dữ liệu sẽ nhất quán sau một khoảng thời gian, không phải tức thì |
| **Hot key** | 1 key nhận lượng truy cập cực lớn so với phần còn lại |
| **Partition pruning** | DB bỏ qua các partition không liên quan khi query |
| **SPOF** | Single Point of Failure: điểm lỗi đơn — hỏng là cả hệ thống hỏng |
