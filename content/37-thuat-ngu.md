---
number: 37
title: Bảng thuật ngữ nhanh
core: Tra nhanh một thuật ngữ trước buổi phỏng vấn.
ideas: []
quiz: []
sources: []
---

| Thuật ngữ | Giải thích ngắn |
| --- | --- |
| **TOCTOU** | Time-Of-Check to Time-Of-Use: bạn xem rồi mới làm, và có người đã đổi nó ở giữa |
| **CAS** | Compare-And-Swap: một bước CPU nói "chỉ đổi nếu nó vẫn đúng như tôi nghĩ" |
| **MVCC** | Multi-Version Concurrency Control: DB giữ nhiều phiên bản của một dòng, nên người đọc và người ghi không chặn nhau |
| **WAL** | Write-Ahead Log: DB ghi vào nhật ký trước, rồi mới báo "đã lưu" |
| **ISR** | In-Sync Replicas (Kafka): các bản sao đang theo kịp |
| **HW** | High Watermark (Kafka): mức mà mọi bản trong ISR đã chép tới. Consumer chỉ đọc tới đó |
| **CDC** | Change Data Capture: đọc thay đổi từ log của DB (WAL) rồi chuyển đi |
| **Outbox** | Lưu sự kiện vào một bảng, trong cùng transaction với dữ liệu. Gửi đi sau |
| **Saga** | Nhiều transaction nhỏ, mỗi cái có một bước hoàn tác |
| **2PC** | Two-Phase Commit: trước hết ai cũng nói "sẵn sàng", rồi tất cả cùng commit (JTA/XA) |
| **DLQ** | Dead Letter Queue: chỗ để message lúc nào cũng lỗi |
| **Bulkhead** | Mỗi đối tác một pool riêng, để một chỗ hỏng không lan sang chỗ khác |
| **Backpressure** | "Chậm lại, tôi nhiều việc quá" |
| **Noisy neighbour** | Một service chiếm quá nhiều thứ dùng chung, làm các service khác chậm |
| **Fail-open / Fail-closed** | Người gác bị hỏng: cho mọi người vào (vẫn chạy), hoặc không cho ai vào (an toàn) |
| **Jitter** | Một chút ngẫu nhiên, để mọi thứ không xảy ra cùng một lúc |
| **Pinning** | Virtual thread bị kẹt trên thread thật (do code native; ở JDK 21–23 còn do `synchronized`) |
| **PECS** | Producer Extends, Consumer Super: `extends` để lấy ra, `super` để bỏ vào (generics) |
| **DDD / Bounded Context** | Xây phần mềm theo nghiệp vụ / phạm vi mà một từ chỉ có một nghĩa rõ ràng |
| **Idempotent** | Làm một lần hay mười lần: kết quả như nhau |
| **Eventual consistency** | Các bản chưa giống nhau ngay, nhưng sớm muộn sẽ giống |
| **Hot key** | Một key mà ai cũng cần |
| **Partition pruning** | DB bỏ qua những partition không thể có dòng bạn tìm |
| **SPOF** | Single Point of Failure: một chỗ này hỏng là tất cả dừng |
| **CTE** | Truy vấn con có tên (`WITH …`); dạng đệ quy dùng để đi theo cây |
| **Window function** | Tính trên các dòng lân cận mà vẫn giữ nguyên mọi dòng (`ROW_NUMBER`, `LAG`) |
| **Expand–contract** | Sửa bảng theo từng bước nhỏ, để app cũ và app mới cùng chạy được |
| **Quorum** | Đủ số bản sao đã đồng ý. Với `R + W > N`, lần đọc luôn gặp lần ghi mới nhất |
| **Inverted index** | Từ → danh sách document chứa nó (Elasticsearch, tìm kiếm toàn văn) |
| **Fan-out** | Một sự kiện kéo theo nhiều lượt ghi hoặc nhiều message |
| **Fencing token** | Con số tăng theo mỗi lần khoá, để người giữ khoá cũ bị từ chối |
| **Presigned URL** | Link có hạn ngắn, cho phép một thao tác trên một object |
| **p99** | 99% request nhanh từ mức này trở lên; 1% chậm hơn |
| **Cardinality** | Có bao nhiêu giá trị khác nhau. Quá nhiều trong nhãn metric thì nguy hiểm |
| **Burn rate** | Error budget đang bị tiêu nhanh gấp mấy lần mức cho phép |
| **RPO / RTO** | Được phép mất bao nhiêu dữ liệu / được phép dừng bao lâu |
| **IaC** | Infrastructure as Code: mô tả máy chủ và mạng bằng file |
| **Feature flag** | Công tắc bật tắt tính năng mà không cần deploy |
| **RLS** | Row-Level Security: chính database lọc những dòng một role được xem |
| **RAG** | Retrieval-Augmented Generation: tìm trước, rồi để mô hình trả lời |
| **Embedding** | Một dãy số thể hiện ý nghĩa của đoạn văn. Văn bản giống nhau thì dãy số giống nhau |
