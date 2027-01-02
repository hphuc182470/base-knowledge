---
number: 30
title: Nền tảng hệ phân tán
core: "Khi mạng đứt, bạn phải chọn: trả lời ngay, hay trả lời đúng. Cả chương này nói về cách sống chung với lựa chọn đó."
ideas:
- "**CAP** chỉ nói về lúc mạng bị đứt. **PACELC** thêm: ngày bình thường bạn cũng phải chọn, giữa nhanh và luôn đúng."
- "Trong **Raft**, các máy bỏ phiếu, và **đa số** quyết định. 3 node chịu được mất 1. 5 node chịu được mất 2."
- "Với **consistent hashing**, thêm một node chỉ phải chuyển khoảng `1/N` dữ liệu."
- "Đồng hồ của hai máy **không bao giờ giống nhau**. Đừng dùng giờ để quyết định việc nào xảy ra trước."
quiz:
- q: Cụm Raft 5 node, mất 2 node còn ghi được không?
  a: "Được. 3 trên 5 vẫn là đa số. Mất thêm một cái nữa thì không ghi được."
- q: R + W > N nghĩa là gì?
  a: "Nhóm node bạn đọc và nhóm node bạn ghi có chung ít nhất một node. Nên lần đọc nào cũng gặp được lần ghi mới nhất."
- q: PACELC bổ sung gì cho CAP?
  a: "Kể cả khi mạng vẫn chạy (Else), bạn vẫn phải chọn: Latency (nhanh) hay Consistency (luôn đúng)."
- q: Eventual consistency có phải là "có thể sai" không?
  a: "Nghĩa là: khi không ai ghi nữa, mọi bản sao sẽ sớm giống nhau. Trước lúc đó, bạn có thể đọc phải giá trị cũ."
sources:
- title: Raft
  url: https://raft.github.io/
- title: 'RFC 9562: UUID'
  url: https://www.rfc-editor.org/rfc/rfc9562
- title: 'Martin Kleppmann: Please stop calling databases CP or AP'
  url: https://martin.kleppmann.com/2015/05/11/please-stop-calling-databases-cp-or-ap.html
---

### 30.1 Vì sao nhiều máy thì khó?

```
 Một máy:   gọi hàm ─▶ chắc chắn có kết quả hoặc exception
 Nhiều máy: gọi qua mạng ─▶ có thể: ① request mất  ② server xử lý xong nhưng reply mất
                                    ③ server chậm (không biết chết hay chậm)  ④ đồng hồ các máy lệch nhau
```

- **8 điều người ta hay tin nhầm:** mạng không bao giờ hỏng. Gửi đi không mất thời gian. Chở bao nhiêu cũng được. Mạng an toàn. Mạng không bao giờ thay đổi. Chỉ một người quản lý. Gửi không tốn gì. Mọi thiết bị đều giống nhau.
- Vì vậy luôn có **timeout**, làm sao để **thử lại vẫn an toàn**, và chấp nhận dữ liệu đôi khi **trễ một chút**.

🧪 **Hai vị tướng:** hai đạo quân muốn cùng tấn công. Họ gửi người đưa tin, nhưng người đó có thể bị bắt. Có khi nào họ chắc 100% là cả hai đều biết giờ? **Không.** Mạng cũng vậy. Nên ta không trông chờ "đúng một lần". Ta **báo "nhận rồi", gửi lại khi cần, và làm hai lần vẫn an toàn**.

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

- Mạng **rồi sẽ có lúc đứt (P)**. Lúc đó bạn **phải chọn**. Giữ **C** (luôn đúng): phải từ chối vài request. Hoặc giữ **A** (luôn trả lời): câu trả lời có thể đã cũ.
- **CP (ưu tiên đúng):** ZooKeeper, etcd, HBase, Kafka (từ chối ghi khi chưa đủ `min.insync.replicas`). **AP (ưu tiên trả lời):** Cassandra, DynamoDB (mặc định), DNS.
- **PACELC:** *có Partition thì chọn A hoặc C. **Else** thì chọn **Latency** hoặc **Consistency**.* Nói đơn giản: ngày đẹp trời thì "luôn đúng" vẫn **chậm hơn**.

🧪 **Trong bài đặt vé:** giữ ghế cần **C**. Khi Redis hoặc DB không chắc, hãy nói **không**, hoặc đi đường chậm. Đừng bao giờ "cứ cho đặt đi". Còn **Search** chọn **A** được: cũ vài giây cũng không hại ai.

### 30.3 Thứ tôi đọc mới tới đâu?

| Mức | Ý nghĩa | Ví dụ |
| --- | --- | --- |
| **Strong / Linearizable** | Luôn đọc được giá trị mới nhất, như thể chỉ có 1 bản | Tiền bạc, giữ ghế |
| **Read-your-writes** | Luôn thấy thay đổi cuối **của chính mình** | Ghi xong thì đọc từ Writer |
| **Monotonic reads** | Không bao giờ đi lùi thời gian (đã thấy v2 thì không thấy lại v1) | Luôn đọc từ cùng một replica |
| **Eventual** | Rồi mọi bản sẽ giống nhau, nhưng không ai hứa lúc nào | Tìm kiếm, cache, replica |

### 30.4 📊 Consistent hashing: thêm node mà chỉ chuyển ít dữ liệu

```
 Hash ring (0 .. 2^32−1, nối vòng tròn):

                 N1 ●
              ╱         ╲
      k3 ·  ╱             ╲  · k1          Key đi theo chiều kim đồng hồ tới node đầu tiên gặp:
          ●N4              ● N2              k1 → N2,  k2 → N3,  k3 → N1,  k4 → N4
       k4 · ╲             ╱
             ╲   · k2   ╱
                 ● N3

 Thêm node N5 giữa N2 và N3: chỉ các key trong đoạn (N2, N5] chuyển sang N5 — phần còn lại KHÔNG đổi.
 (hash(key) % N thông thường: đổi N ⇒ gần như MỌI key đổi chỗ ⇒ cache miss hàng loạt)
 Virtual nodes: mỗi node vật lý xuất hiện nhiều điểm trên vòng ⇒ phân bố tải đều hơn.
```

**Ai dùng:** Cassandra, DynamoDB, client memcached, load balancer, cache trên nhiều máy.

### 30.5 📊 Raft: các máy chọn leader thế nào

```
 Ban đầu: tất cả là FOLLOWER, mỗi node có "đồng hồ bầu cử" ngẫu nhiên.
  F1 ─── hết giờ trước ───▶ thành CANDIDATE (term+1), gửi "xin phiếu" cho các node khác
  F2, F3 ◀── nhận ── bỏ phiếu cho F1 (mỗi term mỗi node bỏ 1 phiếu)
  F1 được ĐA SỐ phiếu ──▶ LEADER ──heartbeat định kỳ──▶ F2, F3  (giữ vị trí)
  Ghi dữ liệu: Client ─▶ Leader ─▶ chép log sang Follower ─▶ khi ĐA SỐ đã ghi ⇒ COMMIT ⇒ trả lời client
  Leader chết ─▶ Follower không còn nhận heartbeat ─▶ hết giờ ─▶ lại bầu cử.
```

- Cần **đa số (quorum)**: 3 node mất được 1, 5 node mất được 2. Vì vậy người ta chọn số **lẻ** (3, 5).
- **Ai dùng:** etcd (Kubernetes), KRaft (Kafka), Consul. Paxos làm cùng việc nhưng khó hiểu hơn.

### 30.6 📊 Tạo id trên nhiều máy: Snowflake

```
 64 bit:  | 1 bit | 41 bit timestamp (ms) | 10 bit machine id | 12 bit sequence |
            dấu     tăng dần theo thời gian   mỗi máy 1 id        0..4095 trong cùng 1 ms
 ⇒ mỗi máy tự sinh ID, KHÔNG cần gọi trung tâm; ID gần như tăng dần theo thời gian (tốt cho index B-Tree);
   1 máy tạo tối đa 4096 ID/ms.   ⚠️ phụ thuộc đồng hồ: đồng hồ lùi lại ⇒ có thể trùng ⇒ cần xử lý.
```

| Cách sinh ID | Ưu | Nhược |
| --- | --- | --- |
| DB tự tăng | Đơn giản | Hai shard ra cùng một số. Người ngoài thấy bạn lớn nhanh cỡ nào |
| **UUID v4** | Máy nào cũng tự tạo được | 128 bit và ngẫu nhiên, nên index lộn xộn. Không sắp xếp theo thời gian được |
| **UUID v7 / ULID** | Bắt đầu bằng thời gian, nên sắp xếp được. UUID v7 là chuẩn (RFC 9562, 2024), và PostgreSQL 18 có `uuidv7()` | Ai cũng thấy nó được tạo lúc nào |
| **Snowflake** | Tăng dần, gọn (64 bit), máy nào tự tạo máy nấy | Cần đồng hồ chuẩn, và mỗi máy một số riêng |
| Cấp theo khối số | (xem mục 20.3) | Cần một service phát khối số |

### 30.7 📊 Bloom filter: "chắc chắn không có" hoặc "có thể có"

```
 Mảng bit (m bit, ban đầu toàn 0) + k hàm hash

 add("abc"):   h1→2, h2→5, h3→9    đặt bit 2,5,9 = 1
 add("xyz"):   h1→5, h2→7, h3→11   đặt bit 5,7,11 = 1
 bit:  idx  0 1 2 3 4 5 6 7 8 9 10 11
            0 0 1 0 0 1 0 1 0 1  0  1

 contains("abc") → bit 2,5,9 đều 1  ⇒ "CÓ THỂ có"     (có thể sai: dương tính giả)
 contains("hello")→ h→(3,…): bit 3 = 0 ⇒ "CHẮC CHẮN KHÔNG có"   (không bao giờ âm tính giả)
```

- Tốn rất ít RAM và rất nhanh. **Không xoá được** (trừ loại có đếm). Dùng cho: id không tồn tại (**cache penetration**), trang đã ghé qua, tên người dùng đã có người lấy.

### 30.8 Các từ hay gặp

| Thuật ngữ | Nghĩa ngắn |
| --- | --- |
| **Quorum** | Số node phải đồng ý: đa số (N/2 + 1) |
| **Leader–Follower** | 1 node ghi, các node khác chép theo |
| **Gossip protocol** | Mỗi node kể tin cho vài node khác, và chẳng mấy chốc ai cũng biết (Cassandra) |
| **Split-brain** | Mạng đứt, và 2 nhóm cùng nghĩ "tôi là leader". Dữ liệu bị hỏng. Quorum chặn được chuyện này |
| **Heartbeat** | "Tôi còn sống", gửi đều đặn |
| **Idempotent** | Làm một lần hay mười lần: kết quả như nhau |
| **Backpressure** | "Chậm lại, tôi nhiều việc quá" |

### 30.9 Cập nhật và mở rộng

**Không thể chọn "CA".** Mạng lúc nào cũng có thể đứt. Nên bạn chọn CP hoặc AP **cho lúc nó đứt**. Một database đơn lẻ không phải "CA". Nó chỉ đơn giản là không phân tán.

**Vì sao số lẻ?** 4 node cần 3 phiếu, nên chỉ mất được 1. Y như 3 node. Cái thứ tư tốn tiền mà không được gì.

**Khoá chính dùng UUID v7 hay v4?** v7 tăng theo thời gian, nên dòng mới nằm ở cuối index. v4 ngẫu nhiên, nên nằm rải khắp nơi, và chậm. Nhưng v7 để lộ lúc tạo. Đừng dùng nó làm mã bí mật.
