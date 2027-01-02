---
number: 13
title: Kafka
core: "Kafka là một cuốn sổ dài. Bạn chỉ ghi vào cuối. Nó được chia thành nhiều partition, và thứ tự chỉ đúng trong một partition. Một message có thể tới hai lần, nên consumer phải chịu được điều đó."
ideas:
- "**Key chọn partition**, và partition giữ thứ tự. Vì vậy mọi message của một đơn hàng phải dùng chung một key."
- "Để không mất gì: `acks=all`, RF=3, **`min.insync.replicas=2`**, và commit offset **sau khi** làm xong việc."
- "Mặc định message tới **ít nhất một lần**, nên có khi hai lần. Consumer phải **idempotent**: làm lại cũng không đổi gì."
- "Group có nhiều consumer hơn số partition? Những cái dư ngồi không."
quiz:
- q: Topic 6 partition, group 8 consumer thì sao?
  a: "6 cái làm việc, 2 cái ngồi dự bị. Với share group thì cả 8 đều có việc."
- q: acks=all mà vẫn mất dữ liệu được không?
  a: "Có. Nếu ISR chỉ còn leader và min.insync.replicas=1 thì \"all\" chỉ là một máy. Máy đó chết là mất dữ liệu. Hãy đặt min.insync.replicas=2."
- q: Commit offset trước hay sau khi xử lý?
  a: "Sau: có thể làm việc hai lần (at-least-once). Trước: có thể mất message (at-most-once). Thường chọn sau, và làm cho việc đó idempotent."
- q: High Watermark là gì?
  a: "Mức mà mọi replica trong ISR đều đã chép tới (LEO nhỏ nhất). Consumer chỉ đọc được phần trước mức đó."
- q: Lag tăng ở đúng một partition, log lặp mãi một offset. Bệnh gì?
  a: "Poison pill: một message lần nào cũng lỗi. Dùng ErrorHandlingDeserializer và chuyển nó sang dead letter topic."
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

- **Broker** = một server Kafka. Nó **giữ một số partition** và trả lời yêu cầu ghi, đọc. **Ghi** luôn vào Leader. **Đọc** cũng từ Leader, trừ khi bạn đặt `client.rack`: lúc đó consumer được đọc từ **follower gần nhất** (từ Kafka 2.4, KIP-392).
  - Một broker thường giữ **nhiều partition**. Nó là Leader của cái này, Follower của cái khác.
  - Nó **chỉ giữ partition của mình**, **không giữ tất cả**.
- **Topic:** các message về một chủ đề. Nó được chia thành **N partition**.
- **Partition:** một cuốn log **chỉ ghi thêm vào cuối**. Trên đĩa nó là nhiều **file segment**. Mỗi message có một số tăng dần, gọi là **offset** (0, 1, 2…).
- **Replica:** bản sao của partition (**một Leader và vài Follower**, mỗi cái ở một **broker khác nhau**).

⚠️ **Hai thứ này hay bị nhầm:**

- **Partition là chia nhỏ dữ liệu.** Mỗi message nằm ở **đúng 1 partition**. Chúng **không phải bản sao**.
- **Replica mới là bản sao**, phòng khi server chết.

**Message vào partition nào?**

- **Có key:** `murmur2(key) % numPartitions`. **Cùng key, cùng partition, đúng thứ tự.**
- **Không có key:** producer gom đầy một lô cho một partition, rồi chuyển sang partition khác (**sticky**, từ 2.4). Bản cũ thì mỗi message đổi một partition.

🧪 **Vì sao thứ tự quan trọng:** topic `inventory` có 3 partition. Với `key = productId`:

- Mọi message về sản phẩm `P1` (`+5`, `-2`, `-1`) nằm **cùng một partition**. Consumer đọc đúng thứ tự.
- Không có key: `+5` vào partition 0, `-2` vào partition 1. Hai consumer làm cùng lúc. Một cái có thể trừ trước khi cái kia cộng. **Tồn kho bị sai.**

**Quy tắc:** thứ tự chỉ đúng **trong 1 partition**. Muốn đúng thứ tự theo từng sản phẩm? Dùng `key = productId`. Hai message của cùng sản phẩm mà chạy đua với nhau thì lỗi thật nằm ở **chọn sai key**.

**Bao nhiêu partition?**

- Nhiều partition hơn: **nhiều consumer làm cùng lúc hơn**. Nhưng cũng nhiều file mở hơn, tốn RAM hơn, và **chờ lâu hơn khi phải bầu leader mới**.
- **Chỉ thêm được partition, không bớt được.** Và thêm thì `% N` đổi: cùng một key giờ sang partition khác, thứ tự bị hỏng.

**Số bản sao (RF) ít hơn số broker.** Nên có broker **không giữ gì** của vài partition. Chuyện này bình thường. Kafka lớn lên bằng cách đó.
🧪 **Ví dụ:** 5 broker, 5 partition, RF=3. Broker B1 là **Leader** của P0 và **Follower** của P3, P4. Nó **không giữ gì** của P1 và P2.

### 13.2 Zero-copy & ghi tuần tự

Kafka ghi xuống đĩa. Sao nó vẫn nhanh?

- **Nó chỉ ghi vào cuối file.** Nhanh hơn nhiều lần so với nhảy lung tung trên đĩa. Và `write()` chỉ đưa dữ liệu vào page cache (RAM), nên không ai phải chờ đĩa.
- **Nó đọc bằng `sendfile()` (zero-copy).** Dữ liệu đi từ **page cache** **thẳng ra card mạng**. Nó **không bị chép** vào bộ nhớ của Kafka trước. Đỡ tốn CPU và RAM. ⚠️ Bật **TLS** thì mất lợi thế này, vì broker phải mã hoá dữ liệu trước. Nói thêm về page cache: **13.20**.

### 13.3 Replication

- **Follower tự đi lấy** dữ liệu từ Leader. Leader không đẩy. Nhờ vậy mỗi follower chạy theo tốc độ của mình.
- **ISR (In-Sync Replicas):** các bản sao **theo kịp**. Bản nào tụt lại lâu hơn `replica.lag.time.max.ms` (mặc định 30s) thì không được tính.
- **`acks=all`:** producer chờ tới khi **mọi bản trong ISR** đều có message. Đây là cách an toàn nhất.
- **High Watermark (HW):** mức mà **mọi bản trong ISR đều đã chép tới**. **Consumer chỉ đọc phần trước HW.** Nên message nào bạn đọc được thì **đã có trên mọi bản trong ISR**. Leader chết thì message vẫn còn. (Nếu ISR chỉ còn mỗi Leader thì "mọi bản" là một máy. Vì vậy mới cần `min.insync.replicas=2`.)
- Follower **tụt lại quá xa** thì bị **đưa ra khỏi ISR**. Khi đó nó **không được làm Leader**. Bạn có thể cho phép bằng `unclean.leader.election.enable=true`, nhưng có thể **mất dữ liệu**.

🧪 **Ví dụ:** Leader có message 0–9. Follower A có 0–9. Follower B chậm hơn, mới có 0–6, nên cái tiếp theo là 7. Nếu B còn trong ISR thì **HW = 7**, và consumer đọc được message **0 tới 6**.

### 13.4 Controller, ZooKeeper vs KRaft

**Controller:** **đúng 1 broker** làm "sếp" của cluster. Nó biết mọi thứ nằm ở đâu, và chọn Leader cho từng partition.

**Ngày trước, với ZooKeeper:**

- Mọi broker cùng cố tạo một mục, **`/controller`**. Chỉ một cái thành công, và nó làm sếp. **ZooKeeper chỉ là trọng tài.** Nó không quyết định gì.
- Controller chết thì mục đó **biến mất**, và các broker còn lại **chạy đua lần nữa**.
- Controller (không phải ZooKeeper) **quyết định**, rồi **ghi kết quả vào ZooKeeper**, như dán lên bảng thông báo.

**Leader mới không chọn bừa.** Nó phải nằm trong **ISR**, và ưu tiên cái đứng đầu danh sách (**preferred replica**). **Không còn ai trong ISR?** Partition **tạm ngừng**, trừ khi bạn cho phép unclean election.
**Bản sao đặt ở đâu?** Chia đều, và **không bao giờ có 2 bản của một partition trên cùng 1 broker**. Kafka còn có thể đặt chúng ở các rack khác nhau (**rack awareness**).

**KRaft** là cách mới: **không cần ZooKeeper**. Dùng được cho production từ Kafka 3.3, và là **cách duy nhất từ 4.0**, khi ZooKeeper **bị bỏ hẳn**. Vài node (3 hoặc 5) làm **controller**. Chúng thống nhất với nhau bằng bỏ phiếu (**Raft**), và lưu thông tin ngay trong Kafka, ở topic **`__cluster_metadata`**. Cluster còn dùng ZooKeeper phải chuyển sang KRaft ở bản 3.9 trước, rồi mới lên 4.x.

| | ZooKeeper | KRaft |
| --- | --- | --- |
| Hạ tầng | 2 hệ thống (ZK + Kafka) | **1 hệ thống** |
| Độ trễ metadata | Cao (hop ra ngoài) | Thấp |
| Scale số partition | Giới hạn thực tế | Tốt hơn nhiều |
| Restart cluster lớn | Chậm | Nhanh |
| Trạng thái | Đã bị gỡ từ Kafka 4.0 | Chế độ duy nhất từ 4.0 |

### 13.5 Metadata

**Tấm bản đồ của cluster:** broker nào còn sống, có topic và partition nào, ai là **Leader, Follower, ai trong ISR**, ai là Controller, và cấu hình của từng topic.

**App chỉ cần `bootstrap.servers`**, địa chỉ của vài broker:

1. Nó hỏi bản đồ: ai là Leader của partition tôi cần? (**Metadata Request**)
2. Nó **nhớ** bản đồ đó.
3. Nó nói chuyện **trực tiếp với Leader đó**.
4. Gặp `NOT_LEADER_OR_FOLLOWER` (tên cũ: `NOT_LEADER_FOR_PARTITION`)? Nghĩa là Leader đã đổi. Nó **xin bản đồ mới** rồi thử lại.

### 13.6 Consumer Group

**Quy tắc chính:** trong một group, **mỗi partition chỉ do 1 consumer đọc**. Việc này giữ nguyên tới lần rebalance sau.

- **Vì vậy số consumer có việc không vượt quá số partition.** 🧪 3 partition và 5 consumer: 2 consumer **ngồi không**.
- Hai group không liên quan tới nhau. **Group nào cũng nhận đủ mọi message.**

**Group Coordinator:** một broker trông coi group. Nó nhận **heartbeat** ("tôi còn sống"), điều khiển **rebalance**, và **giữ offset**. Kafka chọn nó bằng hash của `group id` trên `__consumer_offsets`.

**Rebalance:** khi có consumer vào hoặc ra, partition được chia lại.

- **Eager:** **tất cả dừng lại**. Mọi consumer trả lại **toàn bộ** partition, một cái tính cách chia mới (Range / RoundRobin / Sticky), rồi chạy lại. Trong một lúc không ai đọc gì.
- **Cooperative** (`CooperativeStickyAssignor`, 2.4+): **chỉ chuyển partition nào cần chuyển**. Phần còn lại vẫn chạy.
- **Static membership** (`group.instance.id`): consumer khởi động lại nhanh, **trước `session.timeout.ms`**, thì nhận lại partition cũ. **Không rebalance.** Hợp với rolling deploy.
- **Cách mới (KIP-848, chính thức từ Kafka 4.0):** **broker** chia partition, không phải consumer. Nó chuyển từng chút một, và cả group không bao giờ dừng cùng lúc. Bật bằng `group.protocol=consumer` (mặc định vẫn là `classic`).
- Hai cấu hình cần biết: `session.timeout.ms` (quá lâu không có heartbeat) và `max.poll.interval.ms` (xử lý một lô quá lâu). Cả hai trường hợp Kafka coi consumer đã chết và bắt đầu rebalance.

**Offset được lưu trong `__consumer_offsets`:**

- **Auto-commit:** có thể **mất** message hoặc nhận **hai lần**.
- **Tự commit sau khi làm xong:** **at-least-once**.

**Một message tới mấy lần?**

- Mặc định **ít nhất một lần**, nên có thể nhận **hai lần**. Code của bạn **phải idempotent** (xem 17.10).
- **Đúng một lần** làm được khi bạn đọc từ Kafka, biến đổi, rồi ghi lại vào Kafka. Cần **transactional producer**, `enable.idempotence=true`, và consumer đặt `read_committed`.

🧪 **Vì sao message tới hai lần:** consumer làm xong message 10 rồi chết **trước khi commit**. Nó khởi động lại và đọc message 10 **lần thứ hai**. Vì vậy hãy xem bảng `processed_events` trước. Làm rồi thì bỏ qua.

### 13.7 Security

- **Bạn là ai? (authentication):** SASL/PLAIN (chỉ dùng kèm TLS), SASL/SCRAM (mật khẩu không bao giờ bị gửi đi, server chỉ giữ hash có salt), SASL/GSSAPI (Kerberos), hoặc **mTLS** (hai bên cùng đưa chứng chỉ).
- **Mã hoá:** TLS giữa client và broker, và giữa các broker. ⚠️ **TLS chỉ bảo vệ dữ liệu trên đường đi.** Dữ liệu trên đĩa thì phải mã hoá đĩa (EBS), hoặc mã hoá message trong app.
- **Bạn được làm gì? (authorization):** **ACL** nói ai được làm gì trên topic nào. Chỉ cấp **vừa đủ** (least privilege).
  - 🧪 `payment-service` chỉ được **WRITE** vào `payment-events`. Nó không đọc được topic khác.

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

- Compaction chỉ giữ giá trị cuối của mỗi key. Hợp với cấu hình hoặc hồ sơ người dùng: consumer mới đọc topic một lượt là biết hiện trạng. Không cần đọc cả lịch sử.

### 13.15 Mở rộng: cấu hình Producer quan trọng

| Cấu hình | Tác dụng |
| --- | --- |
| `acks=0/1/all` | Không chờ ai / chờ Leader / chờ cả ISR (an toàn nhất) |
| `enable.idempotence=true` | Gửi lại không ghi trùng message (và thứ tự trong 1 partition vẫn đúng) |
| `retries`, `delivery.timeout.ms` | Gửi lại khi gặp trục trặc tạm thời |
| `linger.ms`, `batch.size` | Chờ một chút rồi gửi nhiều message cùng lúc: nhanh hơn nhiều, trễ hơn một chút |
| `compression.type` | gzip/snappy/lz4/zstd: bớt dữ liệu trên mạng |
| `min.insync.replicas` (broker/topic) | Với `acks=all`: cần ít nhất bao nhiêu bản sao, thiếu thì từ chối ghi |

✅ **Để không mất gì:** `acks=all` + `min.insync.replicas=2` + RF=3 + `enable.idempotence=true`.

- Từ **Kafka 3.0**, `acks=all` và `enable.idempotence=true` đã là mặc định. Bạn vẫn phải tự đặt **RF=3** và **`min.insync.replicas=2`** (mặc định là 1).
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

- **Lag = (offset mới nhất) − (offset consumer đã commit).** Nó cho biết bạn đang chậm bao nhiêu. Lag cứ tăng nghĩa là consumer chậm hơn producer.
- Cách xem: `kafka-consumer-groups.sh --describe`, Burrow, metric `records-lag-max`. Hãy đặt cảnh báo cho nó.
- Cách đuổi kịp: thêm consumer (không quá số partition), làm việc nhanh hơn, xử lý nhiều message một lúc, hoặc thêm partition (cẩn thận: thứ tự theo key thay đổi).

### 13.19 Mở rộng: Kafka vs RabbitMQ vs SQS (tóm tắt)

| | Kafka | RabbitMQ | AWS SQS |
| --- | --- | --- | --- |
| Là gì | **Log** giữ lại message | Các hàng đợi. Ack xong thì message bị xoá | Hàng đợi do AWS vận hành |
| Đọc lại message cũ | **Có** (theo offset) | Không (trừ stream) | Không |
| Thứ tự | Trong partition | Trong 1 queue | FIFO queue tuỳ chọn |
| Throughput | Rất cao | Trung bình–cao | Cao (managed) |
| Routing phức tạp | Hạn chế | **Mạnh** (exchange, routing key) | Cơ bản |
| Hợp với | Sự kiện, CDC, log, nhiều nhóm cùng đọc một dữ liệu | Việc cần làm, gửi từng message tới đúng nơi | Hàng đợi đơn giản, không phải trông coi |

### 13.20 Page của hệ điều hành và page cache

**Vấn đề.** Mỗi giây broker nhận hàng trăm MB, ghi xuống đĩa, rồi gửi cho nhiều consumer. Nếu lần ghi nào cũng chờ đĩa thì quá chậm. Nếu lần đọc nào cũng chép message vào heap Java trước thì CPU chỉ lo chép. Hay Kafka tự làm cache trong heap? Còn tệ hơn. Cùng một dữ liệu nằm trong RAM hai lần, và GC phải rà hết đống đó. `sendfile` cũng không dùng được nữa.

**Ý tưởng.** Hệ điều hành vốn đã giữ file trong RAM, ở **page cache**, và mọi chương trình dùng chung. Vậy Kafka chỉ việc ghi file đơn giản, còn hệ điều hành lo cache. Nhiều consumer đọc cùng một đoạn thì trong RAM vẫn chỉ có **một bản**. Byte trên đĩa giống hệt byte trên mạng, nên broker không cần mở message ra.

**Bạn được gì.**

- Khi consumer theo kịp, broker **hầu như không đọc đĩa**. Dữ liệu vẫn còn trong RAM.
- Giới hạn là tốc độ card mạng, không phải tốc độ chép dữ liệu.
- Heap của JVM nhỏ thôi, phần RAM còn lại dành cho page cache.

Điều bạn không có: page cache **mất khi mất điện**. Broker chết đột ngột có thể mất vài message mới nhất, nếu chưa broker nào khác có chúng. Vì vậy sự an toàn tới từ **bản sao trên broker khác** (`acks=all`, `min.insync.replicas`), không phải từ việc ghi từng message xuống đĩa ngay (fsync).

**Hoạt động ra sao.**

Linux chia RAM thành từng miếng nhỏ gọi là **page**, thường **4 KiB**. Một đoạn file có thể nằm trên đĩa, trong RAM, hoặc cả hai. Khi page trong RAM mới hơn trên đĩa, nó gọi là **dirty page**. `write()` chỉ sửa page trong RAM. Linux ghi dirty page xuống đĩa sau đó một chút (writeback).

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

Nếu bạn tự đọc file trong Java, dữ liệu bị chép nhiều lần:

```
 đĩa → page cache → buffer JVM → socket buffer → NIC     (4 lần chạm dữ liệu)
 sendfile: page cache → NIC                              (bỏ hai bước giữa)
```

Với `sendfile` (trong Java là `FileChannel.transferTo`), hệ điều hành gửi thẳng page ra mạng. Message không hề đi vào Java, nên GC không phải làm gì.

🧪 **Broker có 64 GB RAM.** Cho heap 50 GB thì chỉ còn hơn 10 GB cho page cache. Consumer đọc message cũ sẽ phải chờ đĩa. Heap lớn còn làm GC chậm. Cách tốt hơn: cho heap vừa đủ (vài GB, tới hơn mười GB), và **để phần còn lại cho page cache**. Cách kiểm tra: khi consumer lag gần 0, broker gần như không đọc đĩa.

⚠️ **`acks=all` nghĩa là "đã vào RAM của mọi bản sao", không phải "đã xuống đĩa của mọi bản sao".** Nếu tất cả các máy đó mất điện cùng lúc, vài message cuối sẽ mất. Kafka chấp nhận điều này, vì chờ đĩa mỗi lần thì rất chậm. Ngân hàng có thể ghi đĩa thường xuyên hơn và chịu chậm, hoặc giữ sổ chính xác ở nơi khác (ledger, outbox). Xem **13.3** và **13.15**.

**Học tiếp gì.**

- Virtual memory và page fault: vì sao đọc một byte lại kéo cả page 4 KiB từ đĩa lên.
- Dirty page: vì sao `write()` xong rồi mà đĩa chưa có dữ liệu.
- Vì sao ghi thêm vào cuối file thì nhanh, sửa ở giữa thì chậm. Xem segment ở **13.1**.
- Zero-copy và DMA: card mạng tự lấy dữ liệu từ RAM, không cần CPU chép.
- `fsync` hay bản sao trên máy khác: hai cách để không mất dữ liệu, với hai cái giá khác nhau.

🎤 **Hỏi: Kafka ghi xuống đĩa mà vẫn nhanh. Vì sao?** "Nó ghi vào page cache, tức là RAM, và chỉ ghi vào cuối file. Khi consumer theo kịp, `sendfile` gửi thẳng các page đó ra mạng, không chép qua heap. Đĩa nhận dữ liệu sau đó một chút. Một máy mất điện thì bản sao trên các broker khác cứu mình."

### 13.21 Serialization: JSON, Avro, Protobuf

**Vấn đề.** Kafka chỉ chuyển byte. Nó không biết `sagaId` là chữ hay số. Producer và consumer phải thống nhất: có field nào, kiểu gì, thiếu field thì làm sao. Không có thoả thuận thì mỗi team sửa theo ý mình. Một ngày `seatId` thành `seat_id`. Consumer không tìm thấy, đọc ra `null`, và trừ nhầm ghế. Lỗi chỉ lộ ra trên production.

**Sao không dùng JSON cho nhanh?** Người đọc được JSON, vì message nào cũng mang theo tên field. Tốt cho API public. Còn trong nội bộ thì phí: lặp đi lặp lại cùng những cái tên. Và không ai chặn producer đổi số thành chữ. Avro và Protobuf đưa thoả thuận vào **schema**. Message chỉ còn giá trị. Thay đổi sai luật bị chặn **ngay lúc đăng ký schema**, trước khi có cả triệu message hỏng trên topic.

**Schema cho bạn gì.**

- Message ngắn hơn, vì không mang tên field. Nén (`lz4`, `zstd`) vẫn có ích thêm sau đó.
- Hai bên sinh class từ cùng một schema. Sai kiểu thì không biên dịch được, hoặc registry từ chối.
- Vẫn đọc được message cũ, nếu schema mới hợp với schema cũ (**13.22**).

Bạn mất gì: không thể mở message ra đọc ngay bằng `kafka-console-consumer`. Công cụ phải biết schema, nên debug khó hơn. Vì vậy nhiều team dùng JSON ở ngoài và Avro ở trong.

**Cách hoạt động.**

Bên ghi theo schema, ghi các giá trị nối tiếp nhau, không có tên. Bên đọc cần **đúng schema đã dùng để ghi** (writer schema). Sai một byte là mọi thứ phía sau sai theo, và bạn gặp lỗi. Lỗi xảy ra **trước khi** code của bạn chạy. Nếu không chuyển message đó sang dead letter topic, cả partition đứng yên (**13.24**).

| | JSON | Avro | Protobuf |
| --- | --- | --- | --- |
| Dạng | Text | Binary | Binary |
| Hợp đồng | Không bắt buộc | Schema JSON, field khớp theo tên | File `.proto`, field khớp theo **số** |
| Đổi tên field | Consumer cũ đọc ra null | **Phải thêm `aliases`**. Avro khớp theo tên, nên tên mới là field mới | Không sao, miễn là **số không đổi** |
| Đổi số hoặc thứ tự | Không có số | Thứ tự đổi được, vì khớp theo tên | Đổi số là đọc nhầm field |
| Đọc khi không có schema | Vẫn đọc được JSON | Không đọc được | Thấy số và giá trị thô, không có tên và kiểu |
| Hợp với | REST public, log người xem | Topic Kafka nhiều version | gRPC và topic Kafka |

🧪 **Cùng sự kiện giữ ghế.**

```json
{"sagaId":"saga-An","seatId":"A1","price":150000}
```

Message JSON khoảng 50 byte, và thêm field nào là dài thêm, vì tên đi kèm. Message Avro chỉ có ba giá trị, cộng 5 byte cho số hiệu schema. Cái tên `sagaId` nằm trong registry, không nằm trên topic.

Giờ đổi `price` từ số sang chữ. Với JSON, producer vẫn gửi được, và **consumer cũ** mới là bên hỏng (hoặc lặng lẽ tự đổi kiểu, tuỳ thư viện). Với Avro, registry nói không, và không có gì được gửi đi.

**Nên học tiếp.**

- Schema-first hay code-first: viết schema rồi sinh class, hay ngược lại? Với Kafka hãy chọn schema-first, để nhiều ngôn ngữ dùng chung được.
- Key và value được ghi riêng. Key thường là chuỗi ngắn (`A1`) để chọn partition. Value là Avro.
- Nén (`compression.type`) diễn ra ở producer, trên cả lô. Xem **13.15**.
- Schema Registry và luật BACKWARD/FORWARD/FULL: **13.22**. Không có registry thì phải nhét schema vào từng message, và không ai kiểm tra.

🎤 **Hỏi: Sao không dùng JSON cho mọi topic?** "JSON tốt ở chỗ có người hoặc công ty khác đọc. Còn topic nội bộ giữ message nhiều ngày, và các service deploy lúc khác nhau. Chỗ đó tôi muốn có schema. JSON không chặn được producer đổi kiểu một field. Avro chặn ngay lúc đăng ký schema."

### 13.22 Avro schema và Schema Registry

**Vấn đề.** Message Avro không có tên field, nên phải có schema mới đọc được. Nhét schema vào từng message thì nó dài hơn cả dữ liệu. Và không ai chặn một schema mới làm hỏng consumer. Trong khi đó message cũ nằm trên topic nhiều ngày, có khi mãi mãi. Consumer hôm nay vẫn phải đọc được message tuần trước.

**Ý tưởng: Schema Registry.** Đó là một service nhỏ (của Confluent, hoặc ví dụ Apicurio). Nó giữ mỗi schema một lần và cho một con số, gọi là **schema id**. Message chỉ mang con số này. Khi producer đưa schema mới, registry kiểm tra có hợp với schema cũ không. Không hợp thì producer không gửi được. Consumer tra con số, nhớ lại schema, rồi đọc message.

**Sau khi áp dụng được gì.**

- Deploy producer và consumer vào lúc khác nhau được.
- Message cũ vẫn đọc được, vì số cũ không bao giờ đổi nghĩa.
- Hai topic cùng schema thì dùng chung một số.

Cái giá: giờ bạn phụ thuộc vào registry, nhưng chỉ ở hai lúc. Khi có người **đăng ký schema mới**, và khi consumer **gặp một số lần đầu**. Với số đã biết, mọi thứ vẫn chạy dù registry sập. Vì vậy hãy chạy vài server registry, và giữ schema cẩn thận (Confluent giữ trong topic `_schemas`).

**Cách hoạt động.**

Schema viết bằng JSON. Khi đọc, có hai schema cùng làm việc: **writer schema** (lúc ghi dùng gì) và **reader schema** (code của bạn mong gì). Avro khớp các field của chúng **theo tên**.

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

Các luật (trong tài liệu Avro gọi là Schema Resolution):

- Message có field mà code bạn không biết: bỏ qua. Nhờ vậy consumer cũ đọc được message mới.
- Code bạn cần field mà message không có: dùng giá trị mặc định. Không có mặc định? Báo lỗi. Consumer mới đọc message cũ bằng cách này.
- `int` đọc thành `long`, `float` hoặc `double` được. `string` không đọc thành `long` được.
- Enum có thêm giá trị mới: bên đọc cần giá trị mặc định, không thì giá trị lạ là lỗi.

Trên topic, mỗi message bắt đầu bằng phần đầu rất ngắn do serializer của Confluent ghi. (Avro còn có định dạng file chứa nhiều bản ghi. Kafka không dùng nó, vì ở đây mỗi message cần số schema riêng.)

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

Trong registry, mỗi topic có một cái tên cho schema của nó, gọi là **subject**. Với topic `seat-events`, value dùng `seat-events-value` và key dùng `seat-events-key` (quy tắc này tên là `TopicNameStrategy`). Đừng đổi quy tắc giữa chừng. Producer sẽ tìm nhầm chỗ, hoặc consumer không thấy schema.

**Việc kiểm tra** diễn ra lúc đăng ký schema, không phải lúc đọc message. Luật mặc định là **BACKWARD**.

| Mode | Đọc được | Việc được phép | Ai nâng trước |
| --- | --- | --- | --- |
| BACKWARD | Code mới đọc dữ liệu cũ | Thêm field có mặc định. Xoá field | Consumer trước, producer sau |
| FORWARD | Code cũ đọc dữ liệu mới | Thêm field. Chỉ xoá field có mặc định | Producer trước, consumer sau |
| FULL | Cả hai chiều | Thêm field có default. Xóa field chỉ khi field đã có default | Lệch giờ cũng được |
| *_TRANSITIVE | So với mọi phiên bản cũ, không chỉ bản gần nhất | Cùng luật, chặt hơn | Như luật gốc |
| NONE | Không ai kiểm tra | Mọi thứ, kể cả đổi kiểu | Bạn phải tự sắp xếp từng lần deploy |

🧪 **Ví dụ.** v1 chưa có `currency`. v2 thêm `currency` nhưng quên giá trị mặc định. Consumer mới đọc message tuần trước. Đơn vị tiền là gì? Nó không biết. Vì vậy registry từ chối v2. Giờ thêm `"default": "VND"`. Message cũ được đọc là `VND`. Còn consumer cũ thì bỏ qua field mới. Vậy là chạy được cả hai chiều (FULL).

Với BACKWARD, deploy theo thứ tự:

```
 1. Registry nhận schema v2 (có default)     ← nếu quên default, dừng ở đây, an toàn
 2. Nâng hết consumer lên code đọc được v2
 3. Nâng producer bắt đầu ghi v2
 Vì sao consumer phải nâng TRƯỚC khi mode là BACKWARD?
  - THÊM field: consumer cũ vẫn đọc được, vì reader Avro luôn bỏ qua field lạ.
  - XOÁ field không có default: BACKWARD cho phép, nhưng consumer cũ sẽ vỡ vì thiếu field đó.
 Vì BACKWARD không kiểm chiều thứ hai, nâng consumer trước mới an toàn cho mọi thay đổi.
```

⚠️ Với `NONE`, ai đó đổi `price` từ long sang string là **mọi consumer hỏng cùng lúc** (**13.24**). Byte đầu tiên cũng giúp bạn: trong message Avro nó luôn là `0x00`. Producer lỡ gửi JSON thường thì consumer thấy byte khác và báo lỗi ngay từ message đầu.

**Nên học tiếp.**

- Phần "Schema Resolution" trong tài liệu Avro: mọi luật về giá trị mặc định và kiểu.
- Protobuf: mỗi field có một con số. Số cũ thì đánh dấu `reserved`, và đừng bao giờ dùng lại.
- Topic `_schemas`, và vì sao không được xoá schema khi message cũ vẫn còn dùng số của nó.
- Các quy tắc đặt tên khác ngoài `TopicNameStrategy`, cho topic chở nhiều loại sự kiện.
- Log compaction (**13.14**): message ở lại mãi thì schema của nó cũng phải ở lại mãi.

🎤 **Hỏi: Sao không nhét schema vào từng message?** "Nó sẽ dài hơn cả dữ liệu. Registry giữ một lần, mỗi message chỉ tốn thêm 5 byte. Và registry kiểm tra từng schema mới. Nhét vào message thì không ai kiểm tra được."

🎤 **Hỏi: Thêm một field thì deploy bên nào trước?** "Tuỳ luật. BACKWARD: consumer trước. FORWARD: producer trước. Nếu message ở lại lâu và hai team deploy riêng, tôi dùng FULL, và field mới nào cũng có giá trị mặc định."

### 13.23 Ba tầng idempotency

**Vấn đề.** Bạn gửi request và không thấy trả lời. Nó có tới nơi không? Không biết được. Không gửi lại thì việc có thể mất. Gửi lại thì có thể làm hai lần: trừ hai ghế, thu tiền hai lần, gửi hai email. Và không có một công tắc "đúng một lần" nào đi từ nút bấm của khách tới database. Mỗi đoạn đường có kiểu trùng riêng của nó.

**Vì sao ba lớp?** Có ba cách bị trùng. Producer Kafka gửi lại một lô. Consumer đọc lại một message. Khách bấm lần nữa. `enable.idempotence=true` không chặn được cú bấm thứ hai. `Idempotency-Key` không giúp gì khi Kafka đưa message tới hai lần. Vì vậy khi phỏng vấn, đừng chỉ nói "nó idempotent". Hãy nói bạn **ghi key ở đâu**.

**Có đủ ba lớp thì:**

- Một khách, bấm một hay năm lần, vẫn một đơn.
- Lô gửi lại không bị ghi hai lần.
- Sự kiện đọc lại không trừ ghế thứ hai.

Thứ nó không giải quyết: hai khách **khác nhau** cùng muốn một ghế. Cái đó cần `WHERE remaining > 0` (**15.4c**).

**Cách hoạt động.**

| Tầng | Chặn | Không chặn |
| --- | --- | --- |
| `enable.idempotence=true` | Producer gửi lại một lô và broker ghi hai lần | App chết rồi làm lại việc đó. Hai HTTP request |
| Inbox `processed_events` | Message tới lại, vì offset chưa commit | Hai `sagaId` khác nhau |
| `Idempotency-Key` | Client hoặc gateway gửi lại `POST` | Message từ Kafka |

**Lớp 1, producer** (KIP-98, từ Kafka 0.11). Lúc khởi động, producer nhận một con số, gọi là **producer id**. Nó cũng đánh số từng lô (**sequence number**). Leader nhớ số cuối cùng. Số đó tới lần nữa thì là bản trùng.

```
 Producer (id=42)                    Leader partition seat-0
    │ batch seq=0  SeatReserved An ──▶ ghi offset 10, nhớ seq 0
    │ batch seq=1  SeatReserved Binh─▶ timeout, producer không thấy ack
    │ batch seq=1 gửi lại ───────────▶ seq 1 đã có → trả thành công, không append
    │ batch seq=3 trong khi 2 chưa tới ▶ từ chối (có lỗ hổng, batch 2 có thể mất)
```

Điều này hứa: **với một producer đang chạy và một partition, không trùng và đúng thứ tự**. Broker chỉ nhớ vài lô gần nhất. Vì vậy client chỉ gửi tối đa 5 request cùng lúc trên một kết nối, và `acks` phải là `all`.

`transactional.id` là cái tên cố định do bạn đặt. Khởi động lại nó vẫn vậy. Khi process mới tới với tên này, nó nhận số cao hơn (**epoch**), và broker không nghe process cũ nữa (gọi là **zombie**). Không có `transactional.id` thì producer khởi động lại nhận producer id mới. Broker không thể biết đó là cùng một việc làm lại.

**Lớp 2, consumer.** Bạn làm xong việc rồi chết trước `commitSync`. Message tới lại. Vì vậy hãy ghi id của nó vào **bảng inbox, trong cùng transaction** với thay đổi thật.

```sql
BEGIN;
INSERT INTO processed_events(event_id) VALUES ('saga-An:reserve');
-- trùng khóa: rollback, coi như đã xử lý, không ném ra dead letter
UPDATE seat
SET remaining = remaining - 1, holder = 'saga-An'
WHERE id = 'A1' AND remaining > 0;
COMMIT;
```

Chết sau `COMMIT`: lần `INSERT` thứ hai gặp id đã có, báo lỗi và rollback. Số ghế không đổi. Chết trước `COMMIT`: chưa lưu gì cả, id cũng không mà ghế cũng không. Nên làm lại là đúng.

⚠️ Lời gọi ra ngoài (API thanh toán) không nằm trong transaction của bạn. Gọi xong mà chết trước khi ghi inbox thì nó bị gọi hai lần. Thứ tự an toàn: trước hết lưu inbox và dữ liệu trong một transaction. Rồi mới gọi ra ngoài, kèm idempotency key riêng.

**Lớp 3, HTTP.** Mỗi `POST /bookings` tạo một booking mới. Vì vậy client tạo một `Idempotency-Key` và gửi **đúng key đó** khi thử lại. Server lưu key, hash của request, và câu trả lời.

```
 Lần 1  key=8f2c  body= ghế A1     → chưa có key → giữ ghế → lưu 201 + body
 Lần 2  key=8f2c  body= ghế A1     → trả lại 201 đã lưu, không giữ ghế nữa
 Lần 3  key=8f2c  body= ghế B2     → 422, cùng key khác ý định
 Hai request song song cùng key    → một transaction thắng unique, request kia chờ hoặc đọc row đang xử lý
```

"Xem có key chưa, rồi mới chèn" vẫn là hai bước, và hai request có thể làm cùng lúc. Chỉ **unique constraint** mới thật sự quyết định. Xem **21.4**.

🧪 **Một vé, ba chỗ có thể trùng.**

1. Server đã tạo đơn của An, nhưng app không nhận được trả lời. Nó gửi lại cùng `Idempotency-Key`. Server trả về đơn đã có.
2. Producer gửi một lô, broker đã ghi, nhưng câu trả lời bị mất. Nó gửi lại lô đó với cùng số. Log vẫn chỉ có một bản ghi.
3. Consumer xử lý `PaymentSucceeded`, lưu xong, rồi chết trước khi commit offset. Lần sau nó thấy `payment-123` trong inbox và bỏ qua.

**Nên học tiếp.**

- At-most-once, at-least-once, exactly-once. Exactly-once của Kafka (**13.17**) chỉ đúng bên trong Kafka. Database vẫn cần inbox.
- Bài toán hai vị tướng ở **30.1**: qua mạng, bạn không bao giờ chắc message đã tới. Vì vậy cứ gửi lại, và làm cho việc đó idempotent.
- Zombie và epoch: khi nào cần `transactional.id`?
- Nếu tắt idempotence mà `max.in.flight.requests.per.connection` lớn hơn 1, gửi lại có thể làm lộn thứ tự. Bật idempotence thì giữ nó từ 5 trở xuống.

🎤 **Hỏi: Producer đã idempotent, consumer còn phải chống trùng không?** "Có. Producer chỉ bảo đảm một message không bị ghi hai lần. Consumer chết trước khi commit thì đọc lại đúng message đó. Chỉ inbox chặn được chuyện này."

### 13.24 Poison message và Dead Letter

**Vấn đề.** Consumer đọc lần lượt từng message. Không qua được một message thì mọi thứ phía sau phải chờ. Kafka không có sẵn dead letter queue. Một message hỏng (sai schema, có null, hay bug lúc nào cũng lỗi với nó) cứ quay lại mãi. Thêm consumer cũng vô ích, vì chỉ một cái đọc partition này (**13.6**).

**Làm gì với message hỏng?** Lờ lỗi rồi commit: việc mất luôn, và không còn gì để xem lại. Chờ rồi thử mãi: consumer ngừng gọi `poll`, quá `max.poll.interval.ms`, và Kafka tưởng nó chết. Cách tốt: **trục trặc tạm thời? Thử lại vài lần. Bản thân message hỏng? Chuyển nó sang topic khác rồi đi tiếp.**

**Dead letter topic (DLT) cho bạn gì.**

- Partition vẫn chạy. Một message hỏng không chặn phần còn lại.
- Message hỏng vẫn còn đó, trên `orders-dlt`, kèm offset và lỗi. Bạn sửa rồi gửi lại được. (Spring Kafka giờ dùng tên `<topic>-dlt`. Bản cũ dùng `<topic>.DLT`.)
- Gửi lại vẫn an toàn, nếu consumer có inbox (**13.23**).

DLT không tự sửa được gì. Không ai để ý thì message cứ âm thầm biến mất ở đó. Vì vậy hãy đặt cảnh báo, như với lỗi 5xx.

**Cách hoạt động.**

**Poison pill** là message **lần nào cũng lỗi**, vì chính nó có vấn đề. DB timeout thì khác: lần sau có thể chạy được.

```
 Partition 0
  offset 41  xử lý xong, được commit
  offset 42  Avro không khớp schema  ← deserializer lỗi, listener chưa chạy
  offset 43..45  không được giao cho đến khi 42 được bước qua
```

Nếu message còn không đọc ra được (deserialize), lỗi xảy ra **trước** hàm của bạn. Khi đó consumer cứ quay lại đúng message đó mãi. Spring có `ErrorHandlingDeserializer` cho việc này: nó bắt lỗi và đưa cho error handler, và error handler chuyển message sang DLT.

Trong code của bạn, hãy tách hai loại lỗi:

| Lỗi | Ví dụ | Xử lý |
| --- | --- | --- |
| Sẽ tự hết | Hết DB connection, `NOT_LEADER` lúc đang bầu leader | Mỗi lần chờ lâu hơn, cộng chút ngẫu nhiên (**15.14**), và dừng sau vài lần |
| Không bao giờ hết | Sai schema, thiếu `seatId`, NullPointerException (NPE) với message này | Thử vài lần cho chắc, rồi DLT |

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

Trong lúc handler chờ và thử lại, consumer bị bận, và có thể vượt `max.poll.interval.ms`. Cần thử nhiều lần thì dùng **retry topic**. Gửi message vào `orders-retry-1000`. Consumer khác đọc nó sau 1 giây. Consumer đầu đi tiếp ngay. Đó là sơ đồ ở **13.16**.

`DeadLetterPublishingRecoverer` còn ghi lại message tới từ đâu và lỗi gì:

- `kafka_dlt-original-topic`, `kafka_dlt-original-partition`, `kafka_dlt-original-offset`
- `kafka_dlt-exception-fqcn`, `kafka_dlt-exception-message`

Muốn gửi lại: sửa message rồi ghi về topic gốc với **đúng key cũ** (`seatId`). Như vậy nó vào đúng partition cũ. Nếu inbox đã có nó thì bỏ qua.

```
 orders ──▶ listener ── OK ──▶ commit
              │ lỗi vĩnh viễn
              ▼
          orders-dlt
              │ người sửa, hoặc producer phát lại
              ▼
          orders, key = A1
```

⚠️ Nếu không ghi được vào DLT, vì chính Kafka đang sập thì sao? Đừng commit offset, không thì mất message. Thử lại khi Kafka chạy trở lại.

**Nên học tiếp.**

- `max.poll.interval.ms` và `max.poll.records`: quyết định bạn được làm một lô trong bao lâu.
- Head-of-line blocking: một người chậm đứng đầu làm cả hàng phải chờ.
- Retry topic, khi phải chờ lâu hơn một lần poll.
- Gửi lại message cho an toàn (**13.23**): không có inbox thì trừ thêm một ghế nữa.
- SQS thì khác. Nó có sẵn DLQ: sau N lần thử, message tự sang đó. Với Kafka, app của bạn phải tự làm.

🎤 **Hỏi: Sao biết là poison pill, không phải trục trặc tạm thời?** "Trục trặc tạm thời thì lần thử sau là hết. Với poison pill, log lặp mãi một offset, và lag chỉ tăng ở một partition. Tôi chuyển message sang DLT rồi commit. Thêm consumer không giúp gì."

### 13.25 Cập nhật và mở rộng

**Kafka 4.x thay đổi những gì?**

| Chủ đề | Trước đây | Kafka 4.x |
| --- | --- | --- |
| Metadata | ZooKeeper hoặc KRaft | **Chỉ KRaft** |
| Rebalance | Một consumer tính cách chia (classic) | Broker tính (**KIP-848**). Bật bằng `group.protocol=consumer` |
| Hàng đợi | Trong group, chỉ 1 consumer đọc một partition | **Share group** (KIP-932, dùng được cho production từ **4.2**): nhiều consumer đọc một partition, mỗi message được ack riêng |
| `linger.ms` | 0 | 5 |
| Java | Broker 11+ | **Broker 17+**, client 11+ |

**Khi nào dùng share group?** Khi mỗi message là một việc riêng, thứ tự không quan trọng, và việc xử lý chậm. Cần đúng thứ tự theo key thì dùng consumer group bình thường.

**"Đúng một lần" của Kafka chỉ đúng bên trong Kafka** (đọc, xử lý, ghi lại vào Kafka). Đụng tới database hay API khác là bạn phải tự làm phần đó idempotent.

### 13.26 Kafka Streams tóm tắt

Kafka Streams là một **thư viện** trong chính app của bạn, không phải cluster khác. Nó đọc topic, xử lý, rồi ghi topic. Ví dụ này đếm số booking của mỗi chuyến bay theo từng phút:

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
| **State store** | Bộ nhớ trên máy này để đếm và join. Có bản sao trong **changelog topic**, nên instance khác dựng lại được |
| **Window** | Một khoảng thời gian. **Grace** = sự kiện tới muộn bao lâu vẫn nhận |

- Chỉ join được hai topic khi chúng có **cùng key và cùng số partition**. Không thì phải ghi lại dữ liệu theo key khác trước.
- `processing.guarantee=exactly_once_v2` gộp đọc, tính và ghi thành một transaction, **bên trong Kafka** (13.17). Gọi API khác thì không thuộc phần này.
- "Đọc message, lưu vào database" thì không cần Streams. Consumer thường dễ hơn. Dùng Streams để đếm, join và xử lý theo khoảng thời gian. Việc lớn hơn thì có Apache Flink.

### 13.27 RabbitMQ tóm tắt

```
 producer ─▶ exchange ──(binding: order.paid)──▶ queue "email"   ─▶ consumer ─▶ ack → bị xoá
                     └──(binding: order.*)─────▶ queue "audit"   ─▶ consumer
 direct = đúng key · topic = theo mẫu · fanout = mọi queue
```

1. **Publisher confirms:** broker báo "tôi nhận rồi". Không có nó thì bạn không biết. ⚠️ Message không khớp hàng đợi nào vẫn được báo nhận **rồi bị bỏ**, trừ khi gửi kèm `mandatory`.
2. **Quorum queue:** hàng đợi có bản sao trên nhiều server (Raft). Dùng cho dữ liệu không được mất.
3. **Manual ack:** chỉ báo "xong" sau khi đã làm xong. Consumer chết trước đó thì message tới lại. Nên việc đó phải idempotent.
4. **Prefetch:** một consumer được cầm bao nhiêu message trước khi báo "xong". Không giới hạn thì một consumer chậm có thể ôm hết.
5. **Dead letter exchange:** nơi message hỏng đi tới. Từ RabbitMQ 4.0, quorum queue dừng sau 20 lần thử, và **bỏ luôn message** nếu bạn không đặt dead letter exchange.

🎤 **Kafka hay RabbitMQ?** "Danh sách việc làm một lần rồi quên: RabbitMQ hoặc SQS. Một lịch sử mà nhiều team cùng đọc, mỗi team một tốc độ, có khi tháng sau đọc lại: Kafka."
