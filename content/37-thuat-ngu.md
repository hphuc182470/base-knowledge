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
| **CTE** | Truy vấn con có tên (`WITH …`); dạng đệ quy dùng để đi theo cây |
| **Window function** | Tính trên các dòng lân cận mà vẫn giữ nguyên mọi dòng (`ROW_NUMBER`, `LAG`) |
| **Expand–contract** | Đổi schema theo từng bước để bản cũ và bản mới của ứng dụng cùng chạy được |
| **Quorum** | Số bản sao đủ để quyết định; `R + W > N` thì nhóm đọc và nhóm ghi có phần chung |
| **Inverted index** | Từ → danh sách document chứa nó (Elasticsearch, tìm kiếm toàn văn) |
| **Fan-out** | Một sự kiện kéo theo nhiều lượt ghi hoặc nhiều message |
| **Fencing token** | Con số tăng theo mỗi lần khoá, để người giữ khoá cũ bị từ chối |
| **Presigned URL** | Link có hạn ngắn, cho phép một thao tác trên một object |
| **p99** | 99% request nhanh từ mức này trở lên; 1% chậm hơn |
| **Cardinality** | Số giá trị khác nhau; quá nhiều trong nhãn metric thì nguy hiểm |
| **Burn rate** | Error budget đang bị tiêu nhanh gấp mấy lần mức cho phép |
| **RPO / RTO** | Được phép mất bao nhiêu dữ liệu / được phép dừng bao lâu |
| **IaC** | Infrastructure as Code: mô tả máy chủ và mạng bằng file |
| **Feature flag** | Công tắc bật tắt tính năng mà không cần deploy |
| **RLS** | Row-Level Security: chính database lọc những dòng một role được xem |
| **RAG** | Retrieval-Augmented Generation: tìm trước, rồi để mô hình trả lời |
| **Embedding** | Dãy số biểu diễn ý nghĩa của văn bản, dùng để tìm văn bản giống nhau |
