---
number: 30
title: Nền tảng hệ phân tán
part: G
core: Khi mạng đứt, hệ phân tán phải chọn giữa trả lời ngay và trả lời đúng. Mọi pattern ở đây là cách sống với lựa chọn đó.
ideas:
- '**CAP** chỉ nói về lúc mạng đứt; **PACELC** thêm: lúc bình thường vẫn phải chọn giữa độ trễ và nhất quán.'
- '**Đồng thuận** (Raft) cần **đa số**: 3 node chịu mất 1, 5 node chịu mất 2.'
- '**Consistent hashing** để khi thêm bớt node chỉ phải dời khoảng `1/N` dữ liệu.'
- Đồng hồ các máy **không khớp nhau**. Đừng dùng giờ hệ thống để quyết định thứ tự sự kiện.
quiz:
- q: Cụm Raft 5 node, mất 2 node còn ghi được không?
  a: Được. Còn 3 trên 5 là đa số. Mất node thứ ba thì ngừng ghi.
- q: R + W > N nghĩa là gì?
  a: Tập đọc và tập ghi chắc chắn giao nhau ít nhất một node, nên lần đọc chạm được bản ghi mới nhất.
- q: PACELC bổ sung gì cho CAP?
  a: Khi không đứt mạng (Else), hệ vẫn phải chọn giữa Latency và Consistency.
- q: Eventual consistency có phải là "có thể sai" không?
  a: Là các bản sao sẽ khớp nhau nếu ngừng ghi. Trong lúc chưa khớp thì người đọc có thể thấy bản cũ.
sources:
- title: Raft
  url: https://raft.github.io/
- title: 'RFC 9562: UUID'
  url: https://www.rfc-editor.org/rfc/rfc9562
- title: 'Martin Kleppmann: Please stop calling databases CP or AP'
  url: https://martin.kleppmann.com/2015/05/11/please-stop-calling-databases-cp-or-ap.html
---

### 30.1 Vì sao hệ phân tán khó?

```
 Một máy:   gọi hàm ─▶ chắc chắn có kết quả hoặc exception
 Nhiều máy: gọi qua mạng ─▶ có thể: ① request mất  ② server xử lý xong nhưng reply mất
                                    ③ server chậm (không biết chết hay chậm)  ④ đồng hồ các máy lệch nhau
```

- **8 ngộ nhận kinh điển:** mạng luôn tin cậy; độ trễ = 0; băng thông vô hạn; mạng an toàn; topology không đổi; chỉ có 1 admin; chi phí vận chuyển = 0; mạng đồng nhất.
- Hệ quả thiết kế: luôn có **timeout**, **retry có idempotency**, và chấp nhận **eventual consistency**.

🧪 **Bài toán "Hai vị tướng" (Two Generals):** gửi lệnh qua kênh có thể mất tin → **không thể** chắc chắn 100% cả hai đã nhận. Đó là lý do ta dùng **idempotent + ack + retry** thay vì mong "đúng đúng 1 lần" tuyệt đối.

### 30.2 📊 CAP theorem

```
                 Consistency (C)
                 mọi node thấy cùng dữ liệu mới nhất
                       ▲
                      ╱ ╲
              CA ◀───╱   ╲───▶ CP
  (chỉ có khi mạng  ╱     ╲   (mạng đứt: từ chối bớt request
   KHÔNG đứt)      ╱       ╲   để giữ dữ liệu đúng)
                 ╱         ╲
   Availability (A) ◀──────▶ Partition tolerance (P)
   luôn trả lời             hệ vẫn chạy khi mạng đứt giữa các node
                       AP  (mạng đứt: vẫn trả lời, dữ liệu có thể cũ)
```

- Khi **mạng bị đứt (P là bắt buộc trong thực tế)**, bạn **chọn**: giữ **C** (từ chối một số request → mất A) hay giữ **A** (trả dữ liệu có thể cũ → mất C).
- **CP:** ZooKeeper, etcd, HBase, Kafka (khi `min.insync.replicas` không đạt thì từ chối ghi). **AP:** Cassandra, DynamoDB (mặc định), DNS.
- **PACELC:** *nếu có Partition thì chọn A hay C; **Else** (bình thường) chọn **Latency** hay **Consistency***. Nghĩa là ngay cả khi mạng ổn, đồng bộ mạnh hơn → **chậm hơn**.

🧪 **Áp vào bài Booking:** giữ ghế cần **C** (không bán trùng) → khi Redis/DB không chắc chắn, **từ chối hoặc fallback chậm** thay vì "cứ cho đặt". Ngược lại **Search** chấp nhận **A** (ES hơi cũ vài giây vẫn ổn).

### 30.3 Các mức nhất quán (consistency models)

| Mức | Ý nghĩa | Ví dụ |
| --- | --- | --- |
| **Strong / Linearizable** | Mọi đọc thấy ghi mới nhất, như chỉ có 1 bản | Ledger, giữ ghế |
| **Read-your-writes** | Bạn luôn thấy cái **mình vừa ghi** | Đọc từ Writer sau khi ghi |
| **Monotonic reads** | Không "đi lùi" thời gian (đã thấy v2 thì không thấy lại v1) | Sticky session tới 1 replica |
| **Eventual** | Rồi sẽ nhất quán, không hẹn thời điểm | Search index, cache, replica |

### 30.4 📊 Consistent Hashing (chia dữ liệu mà thêm/bớt node ít xáo trộn)

```
 Hash ring (0 .. 2^32−1, nối vòng tròn):

                 N1 ●
              ╱         ╲
      k3 ·  ╱             ╲  · k1          Key đi theo chiều kim đồng hồ tới node đầu tiên gặp:
          ●N4              ● N2              k1 → N2,  k2 → N3,  k3 → N1,  k4 → N4
            ╲             ╱
             ╲   · k2   ╱
                 ● N3

 Thêm node N5 giữa N2 và N3: chỉ các key trong đoạn (N2, N5] chuyển sang N5 — phần còn lại KHÔNG đổi.
 (hash(key) % N thông thường: đổi N ⇒ gần như MỌI key đổi chỗ ⇒ cache miss hàng loạt)
 Virtual nodes: mỗi node vật lý xuất hiện nhiều điểm trên vòng ⇒ phân bố tải đều hơn.
```

**Dùng ở:** Cassandra, DynamoDB, memcached client, load balancer (hash theo key), sharding cache.

### 30.5 📊 Raft (đồng thuận) — bầu Leader

```
 Ban đầu: tất cả là FOLLOWER, mỗi node có "đồng hồ bầu cử" ngẫu nhiên.
  F1 ─── hết giờ trước ───▶ thành CANDIDATE (term+1), gửi "xin phiếu" cho các node khác
  F2, F3 ◀── nhận ── bỏ phiếu cho F1 (mỗi term mỗi node bỏ 1 phiếu)
  F1 được ĐA SỐ phiếu ──▶ LEADER ──heartbeat định kỳ──▶ F2, F3  (giữ vị trí)
  Ghi dữ liệu: Client ─▶ Leader ─▶ chép log sang Follower ─▶ khi ĐA SỐ đã ghi ⇒ COMMIT ⇒ trả lời client
  Leader chết ─▶ Follower không còn nhận heartbeat ─▶ hết giờ ─▶ lại bầu cử.
```

- Cần **đa số (quorum)**: 3 node chịu mất 1; 5 node chịu mất 2. Vì thế cluster thường có số node **lẻ** (3, 5).
- **Dùng ở:** etcd (K8s), KRaft (Kafka), Consul. Paxos là "họ hàng" khó hiểu hơn.

### 30.6 📊 Sinh ID phân tán: Snowflake

```
 64 bit:  | 1 bit | 41 bit timestamp (ms) | 10 bit machine id | 12 bit sequence |
            dấu     tăng dần theo thời gian   mỗi máy 1 id        0..4095 trong cùng 1 ms
 ⇒ mỗi máy tự sinh ID, KHÔNG cần gọi trung tâm; ID gần như tăng dần theo thời gian (tốt cho index B-Tree);
   1 máy tạo tối đa 4096 ID/ms.   ⚠️ phụ thuộc đồng hồ: đồng hồ lùi lại ⇒ có thể trùng ⇒ cần xử lý.
```

| Cách sinh ID | Ưu | Nhược |
| --- | --- | --- |
| Auto-increment DB | Đơn giản | Trùng giữa shard, lộ tốc độ tăng |
| **UUID v4** | Không cần phối hợp | 128 bit, ngẫu nhiên ⇒ index phân mảnh, không sắp xếp theo thời gian |
| **UUID v7 / ULID** | Có phần thời gian ⇒ sắp xếp được. UUID v7 đã là chuẩn (RFC 9562, 2024), PostgreSQL 18 có sẵn `uuidv7()` | Lộ thời điểm tạo |
| **Snowflake** | Tăng dần, tự sinh, gọn (64 bit) | Phụ thuộc đồng hồ, cần gán machine id |
| Range allocation | (xem mục 20.3) | Cần dịch vụ cấp dải |

### 30.7 📊 Bloom Filter (kiểm tra "có thể có / chắc chắn không có")

```
 Mảng bit (m bit, ban đầu toàn 0) + k hàm hash

 add("abc"):   h1→2, h2→5, h3→9    đặt bit 2,5,9 = 1
 add("xyz"):   h1→5, h2→7, h3→11   đặt bit 5,7,11 = 1
 bit:  idx  0 1 2 3 4 5 6 7 8 9 10 11
            0 0 1 0 0 1 0 1 0 1  0  1

 contains("abc") → bit 2,5,9 đều 1  ⇒ "CÓ THỂ có"     (có thể sai: dương tính giả)
 contains("hello")→ h→(3,…): bit 3 = 0 ⇒ "CHẮC CHẮN KHÔNG có"   (không bao giờ âm tính giả)
```

- Rất ít RAM, rất nhanh. **Không xoá được** (trừ biến thể counting). Dùng để: chặn **cache penetration** (id không tồn tại), kiểm tra URL đã crawl, kiểm tra username đã dùng.

### 30.8 Các thuật ngữ hay gặp

| Thuật ngữ | Nghĩa ngắn |
| --- | --- |
| **Quorum** | Đa số node cần đồng ý (N/2 + 1) |
| **Leader–Follower** | 1 node ghi, các node khác sao chép |
| **Gossip protocol** | Node "buôn chuyện" trạng thái với vài node ngẫu nhiên → lan khắp cluster (Cassandra) |
| **Split-brain** | Mạng đứt khiến 2 nhóm cùng tự nhận mình là Leader → hỏng dữ liệu; quorum ngăn điều này |
| **Heartbeat** | Tín hiệu "tôi còn sống" gửi định kỳ |
| **Idempotent** | Làm nhiều lần = 1 lần |
| **Backpressure** | Bên nhận quá tải → báo bên gửi chậm lại |

### 30.9 Cập nhật và mở rộng

**CA không phải lựa chọn thật.** Mạng luôn có thể đứt, nên một hệ phân tán chỉ chọn CP hoặc AP **trong lúc đứt mạng**. Cơ sở dữ liệu một node không phải "CA", nó chỉ không phân tán.

**Số lẻ node.** 4 node cần đa số 3, vẫn chỉ chịu mất 1 như 3 node. Thêm node chẵn tốn tiền mà không bền hơn.

**UUID v7 hay v4 làm khoá chính?** v7 tăng theo thời gian nên chèn vào cuối index, ít phân mảnh. v4 ngẫu nhiên nên rải khắp index. Đổi lại v7 để lộ thời điểm tạo, không dùng làm mã bí mật.
