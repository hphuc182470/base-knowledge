---
number: 13
title: Kafka
part: D
core: Kafka là nhật ký chỉ ghi thêm, chia thành partition; thứ tự chỉ có trong một partition, và consumer phải tự chịu được message trùng.
ideas:
- '**Key quyết định partition**, partition quyết định thứ tự. Cùng đơn hàng thì cùng key.'
- 'Không mất dữ liệu: `acks=all` + RF=3 + **`min.insync.replicas=2`**, và commit offset **sau khi** xử lý xong.'
- Mặc định là **at-least-once**, nên consumer phải **idempotent**.
- Số consumer trong group nhiều hơn số partition thì phần dư ngồi không.
quiz:
- q: Topic 6 partition, group 8 consumer thì sao?
  a: 6 consumer làm việc, 2 ngồi không (dự phòng). Với share group thì cả 8 đều có thể nhận việc.
- q: acks=all mà vẫn mất dữ liệu được không?
  a: Được, nếu ISR chỉ còn leader và min.insync.replicas=1. Leader chết là mất. Cần min.insync.replicas=2.
- q: Commit offset trước hay sau khi xử lý?
  a: Sau thì có thể xử lý trùng (at-least-once). Trước thì có thể mất (at-most-once). Thường chọn sau, kèm idempotency.
- q: High Watermark là gì?
  a: LEO nhỏ nhất trong ISR. Consumer chỉ đọc được offset nhỏ hơn HW.
- q: Lag tăng ở đúng một partition, log lặp mãi một offset. Bệnh gì?
  a: Poison pill. Dùng ErrorHandlingDeserializer và dead letter topic để đẩy message đó ra.
sources:
- title: 'Kafka 4.2: Design'
  url: https://kafka.apache.org/42/design/design/
- title: 'Kafka 4.2: Upgrade notes'
  url: https://kafka.apache.org/42/getting-started/upgrade/
- title: 'KIP-932: Queues for Kafka'
  url: https://cwiki.apache.org/confluence/display/KAFKA/KIP-932%3A+Queues+for+Kafka
- title: 'Spring Kafka: Handling Exceptions'
  url: https://docs.spring.io/spring-kafka/reference/kafka/annotation-error-handling.html
---

### 13.1 Mô hình

**Các khái niệm gốc:**

- **Broker** = 1 instance (1 server) Kafka. Nó **lưu các partition được assign** cho nó và phục vụ produce/fetch. **Ghi** luôn vào Leader; **đọc** mặc định cũng từ Leader, nhưng từ Kafka 2.4 (KIP-392) consumer có thể đọc từ **follower gần nhất** (cùng rack/AZ) nếu cấu hình `client.rack`.
  - Mỗi broker thường nắm **nhiều partition** (vừa là Leader của cái này, vừa là Follower của cái khác).
  - Broker **chỉ lưu data của partition được assign**, **không phải toàn bộ cluster**.
- **Topic:** "kênh" chứa message theo chủ đề, chia thành **N partition**.
- **Partition:** một **append-only log** (chỉ ghi nối đuôi), chia thành các **segment file**. Mỗi message trong partition có một **offset** tăng dần (0, 1, 2…).
- **Replica:** bản sao của partition (**Leader + Follower**, đặt trên **các broker khác nhau**).

⚠️ **Hai khái niệm hay bị nhầm:**

- **Partition là cách SHARD** (chia nhỏ): mỗi message vào **đúng 1 partition**; **không phải nhân bản**.
- **Replica mới là nhân bản** (để chịu lỗi).

**Producer chọn partition thế nào?**

- **Có key** → `murmur2(key) % numPartitions`. **Cùng key → cùng partition → đảm bảo thứ tự.**
- **Không key** → **sticky**: dồn vào 1 partition cho đầy batch rồi mới chuyển (từ 2.4; bản cũ là round-robin từng message).

🧪 **Ví dụ thứ tự:** topic `inventory` có 3 partition. Dùng `key = productId`:

- Mọi message của sản phẩm `P1` (`+5`, `-2`, `-1`) đều vào **cùng 1 partition** → consumer xử lý đúng thứ tự.
- Nếu không đặt key: `+5` vào partition 0, `-2` vào partition 1 → 2 consumer xử lý song song, có thể trừ trước khi cộng → **sai tồn kho**.

**Nguyên tắc:** thứ tự **chỉ được đảm bảo trong 1 partition**. Cần ordering theo entity (VD `productId`) → `key = productId`. Case "2 message cùng sản phẩm vào 2 partition khác nhau gây race" thực chất là **lỗi chọn key**.

**Số partition:**

- Nhiều partition → **song song hơn**, nhưng tốn file handle / RAM, **election lâu** hơn.
- **Chỉ tăng được, không giảm được.** Tăng cũng phải cân nhắc, vì sẽ phá việc hash key: `% N` đổi → cùng key vào partition khác → mất thứ tự.

**Replication factor (RF) < số broker:** 1 broker có thể **không giữ data** của một số partition — bình thường, để scale ngang.
🧪 **Ví dụ:** 5 broker, 5 partition, RF=3. Broker B1: là **Leader** của P0, **Follower** của P3 và P4, **không có** P1, P2.

### 13.2 Zero-copy & ghi tuần tự

Vì sao Kafka nhanh dù ghi ra đĩa?

- **Ghi tuần tự** (append vào cuối file) → nhanh hơn ghi ngẫu nhiên rất nhiều lần, và `write()` chỉ chạm page cache nên không phải đợi đĩa.
- **Đọc dùng `sendfile()` (zero-copy):** đưa data từ **page cache** của OS **thẳng ra card mạng (NIC)**, **bỏ bước copy** vào bộ nhớ ứng dụng (user space) → tiết kiệm CPU và băng thông bộ nhớ. ⚠️ Bật **TLS** thì mất zero-copy, vì broker phải mã hoá dữ liệu trong user space trước khi gửi. Page, page cache và vì sao heap JVM không nên nuốt hết RAM: **13.20**.

### 13.3 Replication

- **Follower pull** từ Leader bằng **Fetch request** (không phải Leader đẩy) → follower tự điều tiết tốc độ theo khả năng.
- **ISR (In-Sync Replicas):** tập replica **đồng bộ đủ** (không bị lag quá `replica.lag.time.max.ms`, mặc định 30s).
- **`acks=all`:** Producer chờ **toàn bộ ISR** đã ghi mới coi là thành công (bền nhất).
- **High Watermark (HW):** vị trí **cuối log (LEO) nhỏ nhất trong ISR**. **Consumer chỉ đọc các offset < HW** → message đọc được **đã nằm trên mọi replica trong ISR**, nên một Leader chết cũng không mất. (Nếu ISR chỉ còn 1 mình Leader thì "toàn bộ ISR" là 1 máy, vì vậy cần `min.insync.replicas=2`.)
- Follower **lag quá** → bị **loại khỏi ISR** → **không được bầu làm Leader**, trừ khi `unclean.leader.election.enable=true` (đổi lấy rủi ro **mất data**).

🧪 **Ví dụ HW:** Leader có offset 0–9; Follower A có 0–9; Follower B (lag) có 0–6. B có LEO = 7 (offset kế tiếp sẽ ghi). Nếu B còn trong ISR thì **HW = 7**, consumer đọc được offset **0 đến 6**.

### 13.4 Controller, ZooKeeper vs KRaft

**Controller:** trong cluster có **đúng 1 broker làm Controller** — quản lý metadata và ra quyết định (leader election từng partition…).

**Với ZooKeeper:**

- Broker nào **tạo được ephemeral znode `/controller`** (thao tác **atomic**) thì thắng — *race to create*. **ZooKeeper chỉ là trọng tài**, không ra quyết định.
- Controller chết → znode **biến mất** → các broker khác **đua lại**.
- Controller (không phải ZK) mới là bên **ra quyết định**, rồi **ghi kết quả lên ZK** như một "bảng thông báo".

**Leader election không random:** chọn từ **ISR**, ưu tiên **preferred replica** (replica đầu danh sách assignment). **Không còn ISR nào** → partition tạm **unavailable** (trừ khi bật unclean election).
**Replica assignment:** rải đều, **không đặt 2 replica của cùng partition trên 1 broker**, hỗ trợ **rack awareness** (không đặt các replica cùng 1 rack).

**KRaft** (sẵn sàng cho production từ Kafka 3.3; từ **4.0 là chế độ duy nhất**, ZooKeeper đã bị **gỡ hẳn**): **bỏ ZooKeeper**. Cụm còn chạy ZooKeeper phải chuyển sang KRaft ở bản 3.9 rồi mới lên 4.x được. Một **Controller quorum** (3 hoặc 5 node, chạy riêng hoặc chung với broker) chạy **Raft** (thuật toán đồng thuận); metadata lưu trong topic nội bộ **`__cluster_metadata`**.

| | ZooKeeper | KRaft |
| --- | --- | --- |
| Hạ tầng | 2 hệ thống (ZK + Kafka) | **1 hệ thống** |
| Độ trễ metadata | Cao (hop ra ngoài) | Thấp |
| Scale số partition | Giới hạn thực tế | Tốt hơn nhiều |
| Restart cluster lớn | Chậm | Nhanh |
| Trạng thái | Đã bị gỡ từ Kafka 4.0 | Chế độ duy nhất từ 4.0 |

### 13.5 Metadata

**Là "bản đồ" của cluster:** broker nào đang sống, danh sách topic/partition, **Leader/Follower/ISR** của từng partition, Controller hiện tại, config topic (retention, RF…).

**Client chỉ cần biết `bootstrap.servers`** (vài broker bất kỳ):

1. Gửi **Metadata Request** → biết ai là Leader của partition cần dùng.
2. **Cache** lại metadata.
3. Nối **thẳng broker Leader** để produce/fetch.
4. Nếu gặp lỗi `NOT_LEADER_OR_FOLLOWER` (tên cũ `NOT_LEADER_FOR_PARTITION`; Leader đã đổi) → **refresh metadata** rồi retry.

### 13.6 Consumer Group

**Quy tắc cốt lõi:** **mỗi partition chỉ được đọc bởi 1 consumer trong cùng group.** Assignment ổn định tới khi rebalance (không đọc ngẫu nhiên).

- **Số partition = trần mức song song.** 🧪 Topic 3 partition + 5 consumer → 2 consumer **ngồi chơi (idle)**.
- Hai group khác nhau đọc **độc lập** cùng 1 topic (mỗi group nhận đủ mọi message).

**Group Coordinator:** 1 broker (chọn bằng cách hash `group id` vào `__consumer_offsets`), lo **heartbeat**, **rebalance**, **lưu offset**.

**Rebalance** (chia lại partition khi có consumer vào/ra):

- **Eager:** **stop-the-world** — mọi consumer **revoke hết** partition, 1 consumer chạy **assignor** (Range / RoundRobin / Sticky) rồi chia lại. Có khoảng "đứng hình".
- **Cooperative** (`CooperativeStickyAssignor`, từ 2.4+): chỉ **chuyển những partition cần chuyển**, phần còn lại chạy tiếp.
- **Static membership** (`group.instance.id`): consumer **restart xong trước khi hết `session.timeout.ms`** (rolling deploy) **không trigger rebalance**.
- **Giao thức mới (KIP-848, GA từ Kafka 4.0):** việc chia partition chuyển từ client sang **broker**, rebalance từng phần, không còn điểm đứng chung cả group. Bật ở consumer bằng `group.protocol=consumer` (mặc định vẫn là `classic`).
- Tune: `session.timeout.ms`, `max.poll.interval.ms` (xử lý 1 batch quá lâu → bị coi là chết → rebalance).

**Offset commit** vào `__consumer_offsets`:

- **Auto-commit:** rủi ro **mất** hoặc **lặp** message.
- **Manual commit sau khi xử lý xong:** → **at-least-once**.

**Delivery semantics:**

- Mặc định **at-least-once** → có thể nhận **trùng** → code consumer **phải idempotent** (xem 17.10).
- **Exactly-once:** **transactional producer** + `enable.idempotence=true`, consumer `read_committed` (cho luồng *consume → transform → produce*).

🧪 **Ví dụ at-least-once:** consumer xử lý message offset 10 xong, **chưa kịp commit** thì crash → khởi động lại đọc lại offset 10 → xử lý **lần 2**. Nên cần check `processed_events` để bỏ qua nếu đã xử lý.

### 13.7 Security

- **Authentication:** SASL/PLAIN (kèm TLS), SASL/SCRAM (salted hash), SASL/GSSAPI (Kerberos), **mTLS** (certificate 2 chiều).
- **Encryption:** TLS giữa client–broker và inter-broker. ⚠️ **Chỉ bảo vệ đường truyền**; **at-rest** (dữ liệu trên đĩa) cần mã hoá đĩa/EBS hoặc mã hoá message ở app.
- **Authorization:** **ACL** (principal + operation + resource + pattern type), nguyên tắc **least privilege** (đặc quyền tối thiểu).
  - 🧪 `payment-service` chỉ được **WRITE** vào `payment-events`, không được đọc topic khác.

### 13.8 📊 Sơ đồ cluster Kafka: 5 broker, 5 partition, RF=3

```
 Topic "orders": P0..P4, mỗi partition có 1 Leader (L) + 2 Follower (f)

            Broker 1     Broker 2     Broker 3     Broker 4     Broker 5
   P0:        L            f            f            -            -
   P1:        -            L            f            f            -
   P2:        -            -            L            f            f
   P3:        f            -            -            L            f
   P4:        f            f            -            -            L

 Mỗi broker giữ 3 partition (1 L + 2 f hoặc tương tự), KHÔNG giữ đủ 5 → data rải đều, scale ngang.
 Producer ghi vào LEADER; consumer mặc định cũng đọc từ LEADER (có thể đọc follower gần nhất, KIP-392).
```

### 13.9 📊 Sơ đồ Producer → partition → offset

```
 Producer ──(key=product-1)──▶ hash(key) % 3 = 1 ──▶ Partition 1
 Producer ──(key=product-2)──▶ hash(key) % 3 = 0 ──▶ Partition 0
 Producer ──(key=product-1)──▶ hash(key) % 3 = 1 ──▶ Partition 1   (cùng key ⇒ cùng partition ⇒ đúng thứ tự)

 Partition 1 (log, chỉ ghi nối đuôi):
   offset: 0     1     2     3     4   ◀── message mới luôn vào cuối
         [m_a] [m_b] [m_c] [m_d] [m_e]
 (mỗi consumer group tự nhớ "đã đọc tới offset nào")
```

### 13.10 📊 Sơ đồ Consumer Group: partition được chia cho consumer

```
 Topic có 3 partition:
  Group "billing" với 2 consumer:        Group "billing" với 3 consumer:       Group "billing" với 5 consumer:
   P0 ─▶ C1                               P0 ─▶ C1                              P0 ─▶ C1
   P1 ─▶ C1                               P1 ─▶ C2                              P1 ─▶ C2
   P2 ─▶ C2                               P2 ─▶ C3                              P2 ─▶ C3     C4, C5: IDLE (thừa)
  Một partition chỉ thuộc 1 consumer / group. Thêm consumer vượt số partition là vô ích.
  Group "analytics" (khác group) đọc LẠI TOÀN BỘ topic độc lập với "billing".
```

### 13.11 📊 Timeline replication: ISR và High Watermark

```
 Leader   : [0][1][2][3][4][5][6][7][8][9]     ← LEO(log end) = 10
 Follower A: [0][1][2][3][4][5][6][7][8][9]     (đồng bộ)
 Follower B: [0][1][2][3][4][5][6]              (chậm hơn, vẫn trong ISR)
                              ▲
                              HW = 7 (LEO nhỏ nhất trong ISR; đọc được offset 0..6)
 Consumer chỉ được đọc tới trước HW → những gì đọc được CHẮC CHẮN đã replicate.
 Nếu B lag quá 30s ─▶ bị loại khỏi ISR ─▶ HW nhảy lên 10. Leader chết ─▶ bầu từ ISR (A).
```

### 13.12 📊 Sequence: rebalance (Eager vs Cooperative)

```
EAGER (stop-the-world)                          COOPERATIVE
 C3 vào group                                    C3 vào group
  │                                               │
  ▼                                               ▼
 TẤT CẢ consumer revoke HẾT partition           Vòng 1: chỉ "đòi lại" partition cần chuyển (VD P2 của C2)
 (cả nhóm đứng hình ⏸)                          Vòng 2: giao P2 cho C3
  ▼                                               C1 và phần còn lại của C2 VẪN chạy bình thường
 1 consumer chạy assignor chia lại
  ▼
 cả nhóm nhận assignment mới, chạy tiếp
```

### 13.13 📊 Sơ đồ ZooKeeper vs KRaft

```
ZOOKEEPER                                     KRAFT
 ┌───────────── ZK ensemble ────────┐          ┌──── Controller quorum (3/5 node, Raft) ────┐
 │  /controller (znode), metadata   │          │  Leader controller ─▶ metadata topic       │
 └───────▲──────────────▲───────────┘          │  __cluster_metadata (replicate bằng Raft)  │
         │ race tạo znode│ ghi kết quả         └───────────────▲────────────────────────────┘
   ┌─────┴─────┐   ┌─────┴─────┐                               │ broker fetch metadata
   │ Broker 1  │   │ Broker 2  │ ...                    ┌──────┴─────┐ ┌────────────┐
   │(Controller)│  │           │                         │ Broker 1   │ │ Broker 2   │ ...
 2 hệ thống phải vận hành                              1 hệ thống, metadata ngay trong Kafka
```

### 13.14 Mở rộng: Retention và Log Compaction

```
 DELETE (mặc định): xoá segment CŨ theo thời gian/dung lượng (retention.ms, retention.bytes)
   [seg0 cũ ✖][seg1 cũ ✖][seg2][seg3 (đang ghi)]

 COMPACT: giữ MỖI KEY ít nhất bản mới nhất  (cho "bảng trạng thái hiện tại")
   Trước: (A,1)(B,1)(A,2)(C,1)(A,3)(B,2)      Sau: (C,1)(A,3)(B,2)
```

- Compaction hợp với topic kiểu **changelog** (cấu hình, hồ sơ user): consumer mới đọc lại có được trạng thái cuối cùng mà không cần cả lịch sử.

### 13.15 Mở rộng: cấu hình Producer quan trọng

| Cấu hình | Tác dụng |
| --- | --- |
| `acks=0/1/all` | Không chờ / chờ Leader / chờ toàn bộ ISR (an toàn nhất) |
| `enable.idempotence=true` | Producer không ghi trùng khi retry (đúng thứ tự trong 1 partition) |
| `retries`, `delivery.timeout.ms` | Thử lại khi lỗi tạm |
| `linger.ms`, `batch.size` | Gom batch để tăng throughput (đổi lại trễ nhẹ) |
| `compression.type` | gzip/snappy/lz4/zstd — giảm băng thông |
| `min.insync.replicas` (broker/topic) | Số ISR tối thiểu để chấp nhận ghi khi `acks=all` |

✅ **Cấu hình "không mất data":** `acks=all` + `min.insync.replicas=2` + RF=3 + `enable.idempotence=true`.

- Từ **Kafka 3.0**, producer đã mặc định `acks=all` và `enable.idempotence=true`. Việc bạn cần tự đặt là **RF=3** và **`min.insync.replicas=2`** ở topic/broker (mặc định là 1).
- Từ **Kafka 4.0**, `linger.ms` mặc định là **5** thay vì 0.

### 13.16 📊 Pattern retry + DLQ cho consumer

```
 topic "orders" ──▶ Consumer ──xử lý OK──▶ commit offset
                       │ lỗi tạm thời
                       ▼
                 topic "orders.retry.5s"  (chờ 5s) ──▶ Consumer thử lại
                       │ vẫn lỗi sau N lần
                       ▼
                 topic "orders.DLQ"  ──▶ cảnh báo, người/tool xử lý tay
 Mục tiêu: 1 message hỏng ("poison pill") KHÔNG chặn cả partition.
 Vì sao một message hỏng chặn cả partition, message nào được retry, header trên DLT: 13.24.
```

### 13.17 📊 Exactly-once: consume → transform → produce

```
 [topic in] ─▶ Consumer ─▶ xử lý ─▶ Producer(transactional) ─▶ [topic out]
                    └───── commit offset ─────┘  (CÙNG MỘT transaction Kafka)
 Hoặc cả hai thành công, hoặc cả hai bị huỷ ⇒ không mất, không trùng (trong phạm vi Kafka).
 Ra ngoài Kafka (DB, API ngoài) vẫn cần idempotent consumer (processed_events).
```

### 13.18 Mở rộng: theo dõi consumer lag

- **Lag = (offset mới nhất của partition) − (offset consumer đã commit).** Lag tăng đều = consumer xử lý chậm hơn tốc độ ghi.
- Công cụ: `kafka-consumer-groups.sh --describe`, Burrow, metric `records-lag-max`. Đặt cảnh báo theo lag.
- Cách giảm lag: thêm consumer (tối đa = số partition), tối ưu xử lý, xử lý batch, tăng partition (cẩn thận ảnh hưởng thứ tự theo key).

### 13.19 Mở rộng: Kafka vs RabbitMQ vs SQS (tóm tắt)

| | Kafka | RabbitMQ | AWS SQS |
| --- | --- | --- | --- |
| Mô hình | **Log** phân tán, giữ lại message | **Broker** + queue, xoá khi đã ack | Queue managed |
| Đọc lại (replay) | **Có** (theo offset) | Không (trừ stream) | Không |
| Thứ tự | Trong partition | Trong 1 queue | FIFO queue tuỳ chọn |
| Throughput | Rất cao | Trung bình–cao | Cao (managed) |
| Routing phức tạp | Hạn chế | **Mạnh** (exchange, routing key) | Cơ bản |
| Hợp | Event streaming, CDC, log, nhiều consumer độc lập | Tác vụ/công việc, routing linh hoạt | Hàng đợi đơn giản, ít vận hành |

### 13.20 OS page và page cache

**Vấn đề.** Broker phải nhận hàng trăm MB/s, ghi ra đĩa, rồi phục vụ nhiều consumer cùng lúc. Nếu mỗi lần ghi đều đợi đĩa quay xong, và mỗi lần đọc đều copy message vào heap Java rồi mới đẩy ra card mạng, CPU và đĩa nghẽn trước khi mạng nghẽn. Tự xây một cache message trong JVM còn tệ hơn: dữ liệu nằm hai nơi (heap và cache của OS), GC phải quét bản trong heap, và mất đường `sendfile`.

**Vì sao dựa vào page cache.** Hệ điều hành đã có sẵn một cache file trong RAM, dùng chung cho mọi process. Kafka chỉ cần ghi log thành file append-only. OS cache file đó. Nhiều consumer đọc cùng một đoạn log thì kernel giữ **một bản**. Broker không deserialize message khi phục vụ fetch, nên bytes trên đĩa và bytes trên mạng là cùng một layout.

**Sau khi làm vậy được gì.**

- Consumer đang đuổi kịp producer thì broker gần như **không đọc đĩa**. Kafka design doc ghi nhận cụm ở trạng thái này không có disk read.
- Throughput tiến tới giới hạn của card mạng, không phải giới hạn của việc copy bộ nhớ.
- Heap JVM giữ nhỏ. RAM máy nhường cho kernel.

Cái không nhận được: page cache **không sống sót khi mất điện**. Một broker chết đột ngột có thể mất những message mới chưa được replica nào nhận. Độ bền của cụm vẫn là replication (`acks=all`, `min.insync.replicas`), không phải fsync từng record.

**Cách hoạt động.**

Linux quản lý RAM theo **page**, thường **4 KiB**. Mỗi page file có thể đang ở đĩa, đang ở RAM, hoặc cả hai. Page trong RAM mà nội dung mới hơn đĩa gọi là **dirty page**. Kernel ghi dirty page xuống đĩa sau (writeback), không phải ngay khi ứng dụng `write()`.

```
 Producer gửi 1 KB
      │
      ▼
 Broker append vào segment .log
      │  write() trả về khi bytes đã vào page cache
      ▼
 Page cache: page 4 KiB chứa message, đánh dấu dirty
      │                         │
      │ consumer fetch ngay     │ vài giây đến vài chục giây sau, kernel writeback
      ▼                         ▼
 sendfile: page cache → NIC    đĩa có bản persistent
```

Đường copy nếu tự đọc trong Java:

```
 đĩa → page cache → buffer JVM → socket buffer → NIC     (4 lần chạm dữ liệu)
 sendfile: page cache → NIC                              (bỏ hai bước giữa)
```

`sendfile` / `FileChannel.transferTo` bảo kernel chuyển page thẳng ra socket. Broker không kéo message lên user space, nên cũng không tốn young-gen GC cho từng fetch.

🧪 **Máy broker 64 GB.** Đặt heap 50 GB thì page cache còn khoảng hơn 10 GB sau khi trừ OS. Consumer đọc lại log cũ bị cache miss, thành disk read, latency tăng. Heap lớn còn làm GC lâu. Cách đặt: heap đủ cho broker chạy (thường vài GB đến hơn mười GB tùy số partition), **RAM còn lại là page cache**. Muốn biết cache có đang phục vụ không, nhìn disk read của broker khi consumer lag gần 0. Gần như không đọc đĩa là đúng.

⚠️ **`acks=all` chờ replica ghi vào page cache của follower, không chờ mọi máy đã fsync.** Mất điện đồng thời cả cụm ISR vẫn có thể mất batch cuối. Chấp nhận đánh đổi này để không fsync từng message. Ngân hàng cần bền hơn thì tăng tần suất flush và chấp nhận throughput thấp hơn, hoặc để tầng nghiệp vụ (ledger, outbox) chịu trách nhiệm đúng-một-lần. Xem **13.3** và **13.15**.

**Nên học tiếp.**

- Bộ nhớ ảo, page table, page fault: vì sao đọc một byte có thể kéo cả page 4 KiB từ đĩa.
- Dirty page và writeback: vì sao `write()` trả về trước khi đĩa có dữ liệu.
- I/O tuần tự và I/O ngẫu nhiên: vì sao append log nhanh, còn update giữa file thì không. Nối với segment ở **13.1**.
- Zero-copy và DMA: card mạng lấy dữ liệu từ RAM mà CPU không copy vòng.
- `fsync` so với replication: hai cách chống mất dữ liệu, giá khác nhau.

🎤 **Hỏi: Kafka ghi đĩa mà vẫn nhanh, dữ liệu nằm ở đâu?** Trong page cache. `write()` chỉ cần bytes vào RAM của kernel. Consumer đuổi kịp thì `sendfile` đẩy page đó ra mạng, broker không copy vào heap. Đĩa là bản giữ lâu. Một máy mất điện được cứu bởi replica đã nhận batch, không phải bởi fsync từng record.

### 13.21 Serialization: JSON, Avro, Protobuf

**Vấn đề.** Kafka chỉ chuyển bytes. Nó không biết `sagaId` là chuỗi hay số. Producer Java và consumer viết bằng ngôn ngữ khác phải thống nhất: field nào, kiểu gì, thứ tự nào, thiếu field thì làm gì. Không có hợp đồng thì mỗi team tự thêm field. Consumer đọc nhầm tên (`seatId` thành `seat_id`) nhận `null`, trừ sai ghế, và lỗi chỉ hiện ở production.

**Vì sao phải chọn một format, không phải "cứ JSON cho nhanh".** JSON tự mang tên field nên đọc bằng mắt được, hợp API công khai. Trên topic nội bộ, tên field lặp lại ở mọi message, không có luật nâng version, và một field đổi kiểu từ số sang chuỗi vẫn publish được. Avro và Protobuf đẩy hợp đồng ra schema. Payload chỉ còn giá trị. Đổi schema trái luật thì bị chặn lúc đăng ký schema, trước khi hàng triệu message hỏng nằm trên topic.

**Sau khi áp dụng một format có schema được gì.**

- Message ngắn hơn vì không lặp tên field. Nén (`lz4`, `zstd`) vẫn làm sau đó, không thay schema.
- Producer và consumer generate code từ cùng schema, lệch kiểu thì không biên dịch được, hoặc registry từ chối.
- Message cũ trên topic retention dài vẫn đọc được nếu schema mới tương thích (**13.22**).

Cái không nhận được: không đọc message Avro/Protobuf bằng `kafka-console-consumer` như đọc JSON, trừ khi có toolchain biết schema. Log debug khó hơn. Đó là lý do API public và topic nội bộ không bắt buộc cùng một format.

**Cách hoạt động.**

Serializer đi theo schema, ghi giá trị, không ghi tên. Deserializer chỉ dựng lại object khi có đúng schema lúc ghi (writer schema). Sai một byte, phần còn lại của record dịch chuyển và ném lỗi. Lỗi đó xảy ra **trước** business code. Nếu consumer không đưa nó sang dead letter, cả partition đứng (**13.24**).

| | JSON | Avro | Protobuf |
| --- | --- | --- | --- |
| Dạng | Text | Binary | Binary |
| Hợp đồng | Không bắt buộc | Schema JSON, field khớp theo tên | File `.proto`, field khớp theo **số** |
| Đổi tên field | Consumer cũ đọc ra null | **Phải khai báo `aliases`**: Avro khớp theo tên, đổi tên trơn là thành field khác | Được, miễn **không đổi số** |
| Đổi số / thứ tự | Không có số | Thứ tự ghi có thể đổi vì khớp tên | Đổi field number là đọc nhầm field khác |
| Thiếu schema lúc đọc | Vẫn parse được cây JSON | Không đọc được | Chỉ thấy số field và giá trị thô, không có tên/kiểu |
| Hợp với | REST public, log người xem | Topic Kafka nhiều version | gRPC và topic Kafka |

🧪 **Cùng sự kiện giữ ghế.**

```json
{"sagaId":"saga-An","seatId":"A1","price":150000}
```

Bản JSON khoảng 50 byte và sẽ dài thêm mỗi field mới, vì tên đi theo message. Bản Avro của cùng ba field chỉ là độ dài chuỗi + nội dung + số zigzag, cộng 5 byte id schema. Tên `sagaId` nằm ở registry, không nằm trên topic.

Đổi `price` từ số sang chuỗi trong JSON: producer mới gửi được, consumer cũ mới là bên ném lỗi parse (hoặc ép kiểu âm thầm, tuỳ thư viện). Cùng một đổi kiểu trong Avro bị registry từ chối nếu bật compatibility.

**Nên học tiếp.**

- Schema-first và code-first: schema là nguồn sự thật rồi generate class, hay class là nguồn rồi sinh schema. Trong Kafka nên schema-first để nhiều ngôn ngữ dùng chung.
- Key và value là hai serializer độc lập. Key thường là chuỗi id (`A1`) để chọn partition. Value là Avro.
- Compression nằm ở producer (`compression.type`), áp lên cả batch sau khi đã serialize. Xem **13.15**.
- Schema Registry, luật BACKWARD/FORWARD/FULL: **13.22**. Không có registry thì Avro trên Kafka phải tự nhét schema vào message, tốn chỗ và mất chỗ kiểm tra tương thích.

🎤 **Hỏi: Sao không dùng JSON cho mọi topic?** JSON hợp biên giới với người và với client ngoài. Topic nội bộ giữ hàng ngày, nhiều service deploy lệch version, cần schema và luật nâng version. JSON không chặn được một producer đổi kiểu field. Avro chặn lúc đăng ký schema.

### 13.22 Avro schema và Schema Registry

**Vấn đề.** Avro binary không chứa tên field. Ai cũng nhét full schema vào từng message thì schema dài hơn data, và không ai chặn một schema mới làm hỏng consumer đang chạy. Topic lại giữ message cũ nhiều ngày, thậm chí vĩnh viễn nếu bật log compaction. Consumer bản hôm nay phải đọc được message ghi tuần trước.

**Vì sao tách schema ra Schema Registry.** Registry (Confluent, hoặc bản tương thích như Apicurio) lưu mỗi schema một lần, cấp **schema id** tăng dần. Message chỉ mang id. Lúc producer đăng schema mới, registry đối chiếu mode tương thích với subject của topic. Không đạt thì producer không gửi được. Consumer tra id, cache schema, giải mã.

**Sau khi áp dụng được gì.**

- Producer và consumer deploy lệch nhau, trong phạm vi mode đã chọn.
- Message cũ trên topic compacted vẫn đọc được: id cũ vẫn còn trong registry, không bị ghi đè.
- Một schema dùng lại cho nhiều topic thì cùng id, cache một lần.

Cái không nhận được: registry trở thành phụ thuộc lúc **đăng ký schema mới** và lúc consumer **chưa từng thấy id đó**. Id đã cache thì registry chết vẫn produce/consume schema cũ. Lần đầu tiên một consumer gặp id lạ mà registry sập thì message đó chưa giải được. Registry cần chạy nhiều instance, schema lưu bền (Confluent dùng topic `_schemas`).

**Cách hoạt động.**

Schema record viết bằng JSON. Khi resolve, field khớp **theo tên**. Writer schema là schema đã dùng để ghi. Reader schema là schema trong code consumer đang chạy.

```json
{
  "type": "record",
  "name": "SeatReserved",
  "namespace": "booking",
  "fields": [
    {"name": "sagaId", "type": "string"},
    {"name": "seatId", "type": "string"},
    {"name": "price", "type": "long"},
    {"name": "currency", "type": "string", "default": "VND"}
  ]
}
```

Luật của đặc tả Avro (Schema Resolution):

- Writer có field reader không khai báo: reader bỏ field đó. Nhờ vậy consumer cũ nuốt được message mới có thêm field.
- Reader có field writer không ghi: dùng default. Không có default thì lỗi. Nhờ vậy consumer mới đọc được message cũ.
- `int` nâng lên `long`, `float`, `double` được. `string` sang `long` thì không.
- Enum thêm symbol: reader cần default, nếu không gặp symbol lạ là lỗi.

Wire format của serializer Confluent, không phải Avro container file (container file dành cho file chứa nhiều record, Kafka mỗi record một schema id nên header phải ngắn):

```
 byte 0      magic = 0x00          nhận ra đây là bản có registry
 byte 1..4   schema id, int32 big-endian
 byte 5..    Avro binary, không kèm schema
```

```
 Producer                              Registry                         Consumer
    │ POST subject seat-events-value                                     │
    │ schema v1 ─────────────────▶ lưu, id = 7                           │
    │◀──────────────────────────── id 7                                  │
    │ cache (schema → 7)                                                 │
    │ message [0x00][00 00 00 07][bytes] ─────────────────────────────▶ │
    │                                      lấy 5 byte đầu, id = 7        │
    │                                      cache miss thì GET /schemas/ids/7
    │                                      decode bằng writer schema id 7│
    │                                      map sang class reader đang chạy
```

Subject mặc định, `TopicNameStrategy`: value của topic `seat-events` là subject `seat-events-value`, key là `seat-events-key`. Đổi strategy giữa chừng làm producer tìm nhầm subject và bị từ chối hoặc ghi schema vào chỗ consumer không đọc.

**Compatibility** chạy lúc đăng ký, không phải lúc consume. Mặc định Schema Registry là **BACKWARD**.

| Mode | Đọc được | Việc được phép | Ai nâng trước |
| --- | --- | --- | --- |
| BACKWARD | Code mới đọc data schema cũ | Thêm field có default. Xóa field | Consumer, rồi mới producer |
| FORWARD | Code cũ đọc data schema mới | Thêm field. Xóa field chỉ khi field đó có default | Producer, rồi mới consumer |
| FULL | Cả hai chiều | Thêm field có default. Xóa field chỉ khi field đã có default | Lệch giờ cũng được |
| *_TRANSITIVE | So với mọi version của subject, không chỉ version liền trước | Cùng luật, chặt hơn | Như mode gốc |
| NONE | Registry không nhìn | Mọi sửa, kể cả đổi kiểu | Phải khóa deploy bằng tay |

🧪 **BACKWARD vỡ rồi sửa.** v1 không có `currency`. v2 thêm `currency` không default. Consumer mới đọc message tuần trước thì không có giá trị để điền. Registry trả lỗi, producer v2 không publish. Thêm `"default": "VND"` thì v2 là thay đổi FULL: message cũ thành `VND`, message mới ghi `USD` vẫn bị consumer cũ bỏ qua field lạ.

Thứ tự deploy khi mode là BACKWARD:

```
 1. Registry nhận schema v2 (có default)     ← nếu quên default, dừng ở đây, an toàn
 2. Nâng hết consumer lên code đọc được v2
 3. Nâng producer bắt đầu ghi v2
 Vì sao consumer phải nâng TRƯỚC khi mode là BACKWARD?
  - THÊM field: consumer cũ vẫn đọc được, vì reader Avro luôn bỏ qua field lạ.
  - XOÁ field không có default: BACKWARD cho phép, nhưng consumer cũ sẽ vỡ vì thiếu field đó.
 Vì BACKWARD không kiểm chiều thứ hai, nâng consumer trước mới an toàn cho mọi thay đổi.
```

⚠️ `NONE` rồi đổi kiểu `price` từ long sang string: mọi consumer deserialize lỗi. Đó là poison pill hàng loạt (**13.24**). Magic byte `0x00` cũng có nghĩa ngược: một producer lỡ ghi JSON thô vào topic Avro thì byte đầu không phải `0x00`, deserializer ném lỗi ngay record đầu.

**Nên học tiếp.**

- Đặc tả Avro, mục Schema Resolution: nguồn của bảng default và promotion.
- Protobuf: field number, `reserved` cho số đã bỏ, vì sao đổi số là đọc nhầm. Cùng bài toán với Avro nhưng khóa là số, không phải tên.
- Vòng đời registry: topic `_schemas`, vì sao xóa subject đang được id trên topic trỏ tới là làm message cũ không đọc được.
- Chiến lược subject khác `TopicNameStrategy` (theo record name): khi một topic chứa nhiều loại event. Cần hiểu trước khi dùng, vì consumer phải biết chọn schema.
- Log compaction (**13.14**): key còn mãi trên topic, schema của những message đó cũng phải còn mãi trong registry.

🎤 **Hỏi: Vì sao không nhét schema vào từng message?** Schema dài hơn payload. Registry lưu một lần. Message thêm 5 byte. Đăng ký schema mới còn bị kiểm tra tương thích, việc nhét schema vào payload không làm được.

🎤 **Hỏi: Thêm field thì nâng ai trước?** Nhìn mode đang bật trên subject. BACKWARD: consumer trước. FORWARD: producer trước. Topic giữ lâu và hai team deploy không cùng giờ: dùng FULL, field mới luôn có default.

### 13.23 Ba tầng idempotency

**Vấn đề.** Mạng không cho biết request đã tới chưa khi timeout. Bên gửi phải thử lại, nếu không thì mất việc. Thử lại mà bên nhận đã làm xong thì việc bị làm hai lần: trừ hai ghế, trừ hai lần tiền, gửi hai mail. Không có một công tắc "exactly-once" phủ từ nút bấm của khách tới database. Mỗi chặng có một kiểu trùng riêng.

**Vì sao chia ba tầng.** Trùng do producer Kafka retry, trùng do consumer đọc lại offset, và trùng do client HTTP bấm lại là ba cơ chế khác nhau. Bật `enable.idempotence=true` không chặn khách double-click. Unique trên `Idempotency-Key` không chặn Kafka giao lại message. Trả lời phỏng vấn gộp cả ba thành "mình làm idempotent" là chưa chỉ ra chỗ nào ghi khóa.

**Sau khi áp dụng đủ ba tầng được gì.**

- Cùng một ý định của khách chỉ tạo một đơn.
- Cùng một batch producer retry không thành hai record trên log.
- Cùng một event Kafka xử lý xong rồi đọc lại không trừ ghế lần hai.

Vẫn không được: hai khách khác nhau cùng mua một ghế. Đó là race của saga, chặn bằng `WHERE remaining > 0` (**15.4c**), không phải bằng idempotency.

**Cách hoạt động.**

| Tầng | Chặn | Không chặn |
| --- | --- | --- |
| `enable.idempotence=true` | Broker append trùng một batch trong cùng phiên producer | Process chết rồi gửi lại nghiệp vụ. Hai request HTTP |
| Inbox `processed_events` | Một message bị giao lần hai vì chưa commit offset | Hai `sagaId` khác nhau |
| `Idempotency-Key` | `POST` bị client hoặc gateway gửi lại | Message Kafka |

**Tầng producer, từ KIP-98 (Kafka 0.11).** Lúc khởi động, producer nhận **producer id**. Mỗi batch trên một partition kèm **số thứ tự** tăng liên tục. Leader nhớ số cuối của id đó.

```
 Producer (id=42)                    Leader partition seat-0
    │ batch seq=0  SeatReserved An ──▶ ghi offset 10, nhớ seq 0
    │ batch seq=1  SeatReserved Binh─▶ timeout, producer không thấy ack
    │ batch seq=1 gửi lại ───────────▶ seq 1 đã có → trả thành công, không append
    │ batch seq=3 trong khi 2 chưa tới ▶ từ chối (có lỗ hổng, batch 2 có thể mất)
```

Bảo đảm: **một phiên producer, một partition, không trùng và không đảo** các batch đã retry. Broker chỉ nhớ một cửa sổ ngắn (vài batch). Vì vậy client giữ tối đa 5 request đang bay trên một connection khi bật idempotence. `acks` phải là `all`.

`transactional.id` là tên ổn định do ứng dụng đặt, sống qua lần restart. Process mới của cùng tên nhận **epoch** cao hơn. Broker từ chối process cũ còn gửi (zombie). Không có `transactional.id` thì process chết là producer id mới, tầng này không nhận ra "nghiệp vụ gửi lại".

**Tầng consumer.** At-least-once là mặc định: xử lý xong, crash trước `commitSync`, message bị đọc lại. Inbox nằm cùng transaction với việc đổi dữ liệu.

```sql
BEGIN;
INSERT INTO processed_events(event_id) VALUES ('saga-An:reserve');
-- trùng khóa: rollback, coi như đã xử lý, không ném ra dead letter
UPDATE seat
SET remaining = remaining - 1, holder = 'saga-An'
WHERE id = 'A1' AND remaining > 0;
COMMIT;
```

Crash sau `COMMIT`, trước commit offset: lần hai `INSERT` đụng unique, transaction rollback, ghế không đổi. Crash trước `COMMIT`: database không thấy cả inbox lẫn ghế, lần hai chạy lại từ đầu là đúng.

⚠️ Business side effect bên ngoài transaction (gọi API trừ tiền, rồi mới ghi inbox) vẫn chạy hai lần. Thứ tự an toàn: ghi inbox + đổi DB trong một transaction, gọi ra ngoài với idempotency key của chính cuộc gọi đó.

**Tầng HTTP.** `POST /bookings` tạo tài nguyên mới mỗi lần gọi nếu không có khóa. Client sinh `Idempotency-Key` và giữ nguyên key khi retry. Server lưu key, hash của body, và response.

```
 Lần 1  key=8f2c  body= ghế A1     → chưa có key → giữ ghế → lưu 201 + body
 Lần 2  key=8f2c  body= ghế A1     → trả lại 201 đã lưu, không giữ ghế nữa
 Lần 3  key=8f2c  body= ghế B2     → 422, cùng key khác ý định
 Hai request song song cùng key    → một transaction thắng unique, request kia chờ hoặc đọc row đang xử lý
```

Check "chưa thấy key" rồi mới insert vẫn race. Unique constraint là chốt. Xem **21.4**.

🧪 **Một cú đặt vé, ba chỗ có thể trùng.**

1. App An timeout sau khi server đã tạo đơn. Retry cùng `Idempotency-Key`. Tầng HTTP trả đơn cũ.
2. Booking ghi outbox, producer timeout sau khi broker đã ghi batch. Retry cùng producer id và sequence. Log một record.
3. Consumer Booking xử lý `PaymentSucceeded`, commit DB, chết trước commit offset. Lần hai thấy `payment-123` trong inbox và bỏ qua.

**Nên học tiếp.**

- At-most-once, at-least-once, exactly-once: exactly-once của Kafka (transaction consume-transform-produce, **13.17**) chỉ phủ bên trong Kafka. Ra DB vẫn cần inbox.
- Bài hai vị tướng ở **30.1**: vì sao không chứng minh được "đã gửi đúng một lần" trên mạng mất gói, nên mới retry + idempotent.
- Producer epoch và zombie fencing: khi nào cần `transactional.id`, khi nào chỉ cần idempotence trong process.
- Cửa sổ dedup của broker là có hạn. Khi tắt idempotence, `max.in.flight.requests.per.connection` lớn hơn 1 thì gửi lại có thể vừa trùng vừa đảo thứ tự. Khi bật idempotence, phải giữ giá trị này ≤ 5 (mặc định là 5).

🎤 **Hỏi: Bật idempotence của producer rồi consumer còn chống trùng không?** Còn. Tầng producer chỉ khử retry của một phiên producer trên log. Consumer vẫn đọc lại message nếu chưa commit offset. Inbox vẫn là chỗ chặn lần giao thứ hai.

### 13.24 Poison message và Dead Letter

**Vấn đề.** Offset là con trỏ. Consumer không bước qua một record thì mọi record đứng sau trên cùng partition chờ theo. Kafka không có hàng đợi chết ở broker. Một message hỏng do schema, do null, do bug luôn ném với đúng bytes đó, sẽ bị kéo lại mãi. Thêm consumer không cứu: partition đó vẫn chỉ thuộc một consumer trong group (**13.6**).

**Vì sao phải có đường thoát.** Nuốt exception rồi commit thì mất việc và không còn bytes để điều tra. `sleep` rồi thử lại vô hạn trong listener thì thread không `poll`, quá `max.poll.interval.ms` thì bị coi là chết, group rebalance, message vừa xử lý được xử lý thêm lần nữa. Đường thoát là phân loại lỗi, thử lại có hạn lỗi tạm, đưa lỗi vĩnh viễn sang topic khác, rồi mới bước offset.

**Sau khi có dead letter được gì.**

- Partition sống. Lag không tăng vì một record.
- Bytes gốc còn trên `orders-dlt` (tên mặc định của Spring Kafka hiện nay là `<topic>-dlt`; bản cũ là `<topic>.DLT`), kèm offset và exception, sửa rồi phát lại được.
- Phát lại an toàn nếu consumer có inbox (**13.23**): lần xử lý đầu đã commit DB thì lần replay không trừ ghế nữa.

Cái không nhận được: DLT không tự sửa dữ liệu. Không có cảnh báo thì DLT là nơi message biến mất trong im lặng. Phải đo số record vào DLT như đo lỗi 5xx.

**Cách hoạt động.**

Poison pill là record **cùng bytes đó lần nào cũng lỗi**. Khác với timeout DB, lần sau có thể thành công.

```
 Partition 0
  offset 41  xử lý xong, được commit
  offset 42  Avro không khớp schema  ← deserializer lỗi, listener chưa chạy
  offset 43..45  không được giao cho đến khi 42 được bước qua
```

Deserialize lỗi **trước** hàm nghiệp vụ. Consumer mặc định cứ seek lại record đó. `ErrorHandlingDeserializer` của Spring bọc lỗi thành một record mà error handler nhìn thấy, để handler đẩy sang DLT thay vì kẹt trong vòng deserialize.

Trong listener, tách hai loại:

| Lỗi | Ví dụ | Xử lý |
| --- | --- | --- |
| Tạm | Hết connection DB, `NOT_LEADER` vừa lúc election | Exponential backoff + jitter (**15.14**), có trần |
| Vĩnh viễn | Sai schema, thiếu `seatId`, bug NPE trên payload này | Thử ít lần cho chắc, rồi DLT |

Spring Kafka `DefaultErrorHandler` + `DeadLetterPublishingRecoverer`:

```
 poll batch
   │ record lỗi
   ▼
 seek lại đúng offset đó (các record trước trong batch có thể commit)
   │ còn lượt retry và lỗi thuộc loại tạm
   ▼
 thử lại với backoff
   │ hết lượt, hoặc lỗi nằm trong danh sách không retry
   ▼
 publish sang orders-dlt  (thành công đã)
   ▼
 commit offset 42, poll tiếp 43
```

Retry nằm trong handler còn giữ consumer thread. Backoff dài vẫn có thể chạm `max.poll.interval.ms`. Lượng retry lớn thì dùng **retry topic**: publish sang `orders-retry-1000`, một consumer khác đọc sau 1 giây, consumer gốc bước qua ngay. Cùng ý với sơ đồ **13.16**, nhưng lý do của nó là không giữ vòng poll.

Header `DeadLetterPublishingRecoverer` gắn vào record DLT:

- `kafka_dlt-original-topic`, `kafka_dlt-original-partition`, `kafka_dlt-original-offset`
- `kafka_dlt-exception-fqcn`, `kafka_dlt-exception-message`

Replay: sửa payload, ghi lại topic gốc với **cùng key** (`seatId`) để thứ tự trên partition của ghế đó không đổi. Inbox trùng thì bỏ qua.

```
 orders ──▶ listener ── OK ──▶ commit
              │ lỗi vĩnh viễn
              ▼
          orders-dlt
              │ người sửa, hoặc producer phát lại
              ▼
          orders, key = A1
```

⚠️ DLT của chính DLT. Record không publish được sang DLT (Kafka hỏng) thì chưa được commit offset gốc, nếu không thì mất dấu. Lúc Kafka khỏe, xử lý lại.

**Nên học tiếp.**

- `max.poll.interval.ms` và `max.poll.records`: retry trong listener tương tác trực tiếp với hai cấu hình này.
- Head-of-line blocking: một phần tử đầu hàng chậm làm cả hàng chậm. Poison pill là bản của hiện tượng đó trên partition.
- Non-blocking retry (retry topic) khi thời gian chờ dài hơn một vòng poll.
- Idempotent replay (**13.23**): không có inbox thì phát lại từ DLT là trừ ghế lần hai.
- Khác với SQS: SQS có DLQ ở broker sau N lần receive. Kafka không có. DLQ là do ứng dụng tạo ra topic và tự publish.

🎤 **Hỏi: Poison pill khác message lỗi một lần?** Timeout thì lần sau hết, để ở retry. Poison pill là cùng offset, cùng bytes, log lặp mãi, lag một partition tăng trong khi partition khác bình thường. Cứu bằng DLT rồi commit, không phải bằng thêm consumer.

### 13.25 Cập nhật và mở rộng

**Kafka 4.x thay đổi những gì?**

| Chủ đề | Trước đây | Kafka 4.x |
| --- | --- | --- |
| Metadata | ZooKeeper hoặc KRaft | **Chỉ KRaft** |
| Rebalance | Client tự chia (classic) | Broker chia (**KIP-848**), bật bằng `group.protocol=consumer` |
| Hàng đợi | 1 partition chỉ cho 1 consumer trong group | **Share group** (KIP-932, production-ready ở **4.2**): nhiều consumer cùng đọc một partition, xác nhận từng message |
| `linger.ms` | 0 | 5 |
| Java | Broker 11+ | **Broker 17+**, client 11+ |

**Khi nào dùng share group?** Khi mỗi message là một việc độc lập, không cần thứ tự, và xử lý lâu. Cần thứ tự theo key thì vẫn dùng consumer group thường.

**"Exactly-once" của Kafka chỉ trong phạm vi Kafka** (đọc → xử lý → ghi lại Kafka). Khi có gọi DB hay API ngoài thì vẫn cần idempotency ở đó.

### 13.26 Kafka Streams tóm tắt

Đây là một **thư viện** nằm trong chính ứng dụng của bạn, không phải thêm một cụm máy. Nó đọc topic, tính toán, rồi ghi ra topic. Ví dụ đếm số booking của mỗi chuyến bay trong từng phút:

```java
StreamsBuilder builder = new StreamsBuilder();
builder.stream("bookings", Consumed.with(Serdes.String(), Serdes.String()))
       .groupByKey()                                                          // key = flightId
       .windowedBy(TimeWindows.ofSizeWithNoGrace(Duration.ofMinutes(1)))
       .count()
       .toStream((window, count) -> window.key() + "@" + window.window().startTime())
       .to("bookings-per-minute", Produced.with(Serdes.String(), Serdes.Long()));
```

| Thuật ngữ | Nghĩa |
| --- | --- |
| **KStream** | Mỗi record là một sự kiện mới |
| **KTable** | Chỉ giữ giá trị mới nhất của mỗi key, giống một bảng |
| **State store** | Bộ nhớ cục bộ để đếm và join, được sao lưu ra một **changelog topic** để instance khác dựng lại được |
| **Window** | Một lát thời gian. **Grace** = còn nhận sự kiện đến muộn trong bao lâu |

- Chỉ join được hai topic khi chúng có **cùng key và cùng số partition** (co-partitioned). Nếu không thì phải ghi lại dữ liệu theo key khác trước.
- `processing.guarantee=exactly_once_v2` gộp việc đọc, trạng thái và ghi vào một transaction, **bên trong Kafka** (13.17). Lời gọi API bên ngoài vẫn nằm ngoài nó.
- Việc đơn giản kiểu "đọc, sửa, lưu vào database" thì không cần Streams: consumer bình thường dễ hơn. Dùng Streams khi cần đếm, join và window. Lớn hơn hay phức tạp hơn nữa thì tới Apache Flink.

### 13.27 RabbitMQ tóm tắt

```
 producer ─▶ exchange ──(binding: order.paid)──▶ queue "email"   ─▶ consumer ─▶ ack → bị xoá
                     └──(binding: order.*)─────▶ queue "audit"   ─▶ consumer
 direct = đúng key · topic = theo mẫu · fanout = mọi queue
```

1. **Publisher confirm:** broker trả lời khi đã nhận message. Không bật thì bạn không biết. ⚠️ Message không khớp queue nào vẫn được confirm **rồi bị bỏ**, trừ khi gửi với cờ `mandatory`.
2. **Quorum queue:** có bản sao trên nhiều node (Raft). Dùng cho dữ liệu không được mất.
3. **Ack thủ công:** chỉ ack sau khi làm xong việc. Consumer chết trước đó thì message quay lại, nên handler phải idempotent.
4. **Prefetch:** một consumer được giữ bao nhiêu message chưa ack. Không giới hạn thì một consumer chậm có thể ôm hết.
5. **Dead letter exchange:** nơi message bị từ chối đi tới. Từ RabbitMQ 4.0, quorum queue mặc định bỏ cuộc sau 20 lần giao lỗi, và **xoá luôn** message nếu không đặt dead letter exchange.

🎤 **Kafka hay RabbitMQ?** "Một danh sách việc, mỗi việc làm một lần rồi quên: RabbitMQ hoặc SQS. Một lịch sử mà nhiều đội cùng đọc, mỗi đội theo tốc độ riêng, có khi tháng sau đọc lại: Kafka."
