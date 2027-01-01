---
number: 13
title: Kafka
part: D
core: "Kafka is an append-only log split into partitions; order exists only within one partition, and consumers must cope with duplicate messages themselves."
ideas:
- "The **key decides the partition**, and the partition decides the order. Same order ID, same key."
- "No data loss: `acks=all` + RF=3 + **`min.insync.replicas=2`**, and commit the offset **after** processing."
- "The default is **at-least-once**, so consumers must be **idempotent**."
- "If a group has more consumers than partitions, the extra ones sit idle."
quiz:
- q: "A topic has 6 partitions and the group has 8 consumers. What happens?"
  a: "6 consumers work and 2 sit idle (as spares). With a share group, all 8 can receive work."
- q: "Can you still lose data with acks=all?"
  a: "Yes, if the ISR has shrunk to the leader alone and min.insync.replicas=1. When the leader dies, the data is gone. You need min.insync.replicas=2."
- q: "Commit the offset before or after processing?"
  a: "After: you may process twice (at-least-once). Before: you may lose messages (at-most-once). Usually choose after, with idempotency."
- q: "What is the High Watermark?"
  a: "The smallest LEO in the ISR. Consumers can only read offsets below the HW."
- q: "Lag grows on exactly one partition and the log keeps repeating one offset. What is it?"
  a: "A poison pill. Use ErrorHandlingDeserializer and a dead letter topic to move that message out."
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

### 13.1 The model

**Core concepts:**

- **Broker** = 1 Kafka instance (1 server). It **stores the partitions assigned to it** and serves produce/fetch requests. **Writes** always go to the Leader; **reads** also go to the Leader by default, but since Kafka 2.4 (KIP-392) a consumer can read from the **nearest follower** (same rack/AZ) if `client.rack` is configured.
  - Each broker usually holds **many partitions** (Leader of some, Follower of others).
  - A broker **only stores the data of its assigned partitions**, **not the whole cluster**.
- **Topic:** a "channel" of messages on one subject, split into **N partitions**.
- **Partition:** an **append-only log**, split into **segment files**. Each message in a partition has an increasing **offset** (0, 1, 2…).
- **Replica:** a copy of a partition (**Leader + Followers**, placed on **different brokers**).

⚠️ **Two concepts that are often confused:**

- **Partitions are how you SHARD**: each message goes to **exactly 1 partition**; they are **not copies**.
- **Replicas are the copies** (for fault tolerance).

**How does a producer choose a partition?**

- **With a key** → `murmur2(key) % numPartitions`. **Same key → same partition → order is guaranteed.**
- **Without a key** → **sticky**: fill a batch for one partition, then move to another (since 2.4; older versions used round-robin per message).

🧪 **An ordering example:** the `inventory` topic has 3 partitions. With `key = productId`:

- Every message for product `P1` (`+5`, `-2`, `-1`) goes to **the same partition** → the consumer processes them in order.
- Without a key: `+5` goes to partition 0 and `-2` to partition 1 → 2 consumers work in parallel and may subtract before adding → **wrong stock**.

**The rule:** order is **guaranteed only within 1 partition**. Need order per entity (e.g. `productId`) → `key = productId`. When "2 messages for the same product land in 2 partitions and race", the real cause is **a badly chosen key**.

**Number of partitions:**

- More partitions → **more parallelism**, but more file handles / RAM and **longer elections**.
- **You can only increase it, never decrease it** (and increasing breaks key hashing: `% N` changes → the same key goes to a different partition → order is lost).

**Replication factor (RF) < number of brokers:** a broker may **hold no data** for some partitions. That is normal and is how you scale out.
🧪 **Example:** 5 brokers, 5 partitions, RF=3. Broker B1 is **Leader** of P0, **Follower** of P3 and P4, and **does not hold** P1 and P2.

### 13.2 Zero-copy & sequential writes

Why is Kafka fast even though it writes to disk?

- **Sequential writes** (appending to the end of a file) → many times faster than random writes, and `write()` only touches the page cache, so there is no waiting for the disk.
- **Reads use `sendfile()` (zero-copy):** data goes from the OS **page cache** **straight to the network card (NIC)**, **skipping the copy** into application memory (user space) → saves CPU and memory bandwidth. ⚠️ With **TLS** on, zero-copy is lost, because the broker must encrypt the data in user space before sending. Pages, the page cache and why the JVM heap should not swallow all the RAM: **13.20**.

### 13.3 Replication

- **Followers pull** from the Leader with **Fetch requests** (the Leader does not push) → each follower sets its own pace.
- **ISR (In-Sync Replicas):** the replicas that are **sufficiently in sync** (not lagging longer than `replica.lag.time.max.ms`, 30s by default).
- **`acks=all`:** the producer waits until **the whole ISR** has written before counting it as success (the most durable).
- **High Watermark (HW):** the **smallest log end offset (LEO) in the ISR**. **Consumers only read offsets < HW** → any message you can read is **already on every replica in the ISR**, so losing one Leader does not lose it. (If the ISR is down to the Leader alone, "the whole ISR" is one machine, which is why you need `min.insync.replicas=2`.)
- A follower that **lags too much** → is **removed from the ISR** → **cannot be elected Leader**, unless `unclean.leader.election.enable=true` (which accepts the risk of **losing data**).

🧪 **HW example:** the Leader has offsets 0–9; Follower A has 0–9; Follower B (lagging) has 0–6. B's LEO = 7 (the next offset to be written). If B is still in the ISR then **HW = 7**, and consumers can read offsets **0 to 6**.

### 13.4 Controller, ZooKeeper vs KRaft

**Controller:** a cluster has **exactly 1 broker acting as Controller**, which manages metadata and makes decisions (leader election for each partition…).

**With ZooKeeper:**

- Whichever broker **creates the ephemeral znode `/controller`** (an **atomic** operation) wins: a *race to create*. **ZooKeeper is only the referee** and makes no decisions.
- The Controller dies → the znode **disappears** → the other brokers **race again**.
- The Controller (not ZK) **makes the decisions**, then **writes the results to ZK** as a "notice board".

**Leader election is not random:** it picks from the **ISR**, preferring the **preferred replica** (first in the assignment list). **No ISR left** → the partition is temporarily **unavailable** (unless unclean election is on).
**Replica assignment:** spread evenly, **never 2 replicas of the same partition on 1 broker**, with support for **rack awareness** (replicas are not all in the same rack).

**KRaft** (production-ready since Kafka 3.3; **the only mode since 4.0**, where ZooKeeper was **removed entirely**): **no ZooKeeper**. A cluster still on ZooKeeper must migrate to KRaft on version 3.9 before moving to 4.x. A **Controller quorum** (3 or 5 nodes, separate from or combined with brokers) runs **Raft** (a consensus algorithm); metadata lives in the internal topic **`__cluster_metadata`**.

| | ZooKeeper | KRaft |
| --- | --- | --- |
| Infrastructure | 2 systems (ZK + Kafka) | **1 system** |
| Metadata latency | High (an external hop) | Low |
| Scaling partitions | Limited in practice | Much better |
| Restarting a large cluster | Slow | Fast |
| Status | Removed in Kafka 4.0 | The only mode since 4.0 |

### 13.5 Metadata

**The "map" of the cluster:** which brokers are alive, the list of topics/partitions, the **Leader/Followers/ISR** of each partition, the current Controller, topic configuration (retention, RF…).

**A client only needs `bootstrap.servers`** (any few brokers):

1. Send a **Metadata Request** → learn who leads the partition it needs.
2. **Cache** the metadata.
3. Connect **directly to the Leader broker** to produce/fetch.
4. On a `NOT_LEADER_OR_FOLLOWER` error (formerly `NOT_LEADER_FOR_PARTITION`; the Leader has changed) → **refresh the metadata** and retry.

### 13.6 Consumer Group

**The core rule:** **each partition is read by only 1 consumer in the same group.** The assignment is stable until a rebalance (reads are not random).

- **Number of partitions = the ceiling on parallelism.** 🧪 A topic with 3 partitions + 5 consumers → 2 consumers **sit idle**.
- Two different groups read the same topic **independently** (each group receives every message).

**Group Coordinator:** 1 broker (chosen by hashing the `group id` into `__consumer_offsets`) that handles **heartbeats**, **rebalancing** and **storing offsets**.

**Rebalance** (redistributing partitions when a consumer joins/leaves):

- **Eager:** **stop-the-world**. Every consumer **revokes all** its partitions, one consumer runs the **assignor** (Range / RoundRobin / Sticky), and they are shared out again. There is a "freeze".
- **Cooperative** (`CooperativeStickyAssignor`, 2.4+): moves **only the partitions that need to move**; the rest keep running.
- **Static membership** (`group.instance.id`): a consumer that **restarts before `session.timeout.ms` expires** (a rolling deploy) **does not trigger a rebalance**.
- **The new protocol (KIP-848, GA since Kafka 4.0):** partition assignment moves from the client to the **broker**, rebalancing is incremental, and the whole group no longer stops together. Enable it on the consumer with `group.protocol=consumer` (the default is still `classic`).
- Tuning: `session.timeout.ms`, `max.poll.interval.ms` (taking too long over one batch → considered dead → rebalance).

**Offset commits** go to `__consumer_offsets`:

- **Auto-commit:** risks **losing** or **repeating** messages.
- **Manual commit after processing** → **at-least-once**.

**Delivery semantics:**

- The default is **at-least-once** → you may receive **duplicates** → consumer code **must be idempotent** (see 17.10).
- **Exactly-once:** a **transactional producer** + `enable.idempotence=true`, with consumers at `read_committed` (for a *consume → transform → produce* flow).

🧪 **At-least-once example:** a consumer finishes the message at offset 10 and crashes **before committing** → after a restart it reads offset 10 again → processes it **a second time**. So check `processed_events` and skip it if already done.

### 13.7 Security

- **Authentication:** SASL/PLAIN (with TLS), SASL/SCRAM (salted hash), SASL/GSSAPI (Kerberos), **mTLS** (two-way certificates).
- **Encryption:** TLS between client and broker and between brokers. ⚠️ **It only protects data in transit**; data **at rest** (on disk) needs disk/EBS encryption or message encryption in the app.
- **Authorization:** **ACLs** (principal + operation + resource + pattern type), following **least privilege**.
  - 🧪 `payment-service` may only **WRITE** to `payment-events` and may not read other topics.

### 13.8 📊 A Kafka cluster: 5 brokers, 5 partitions, RF=3

```
 Topic "orders": P0..P4, each partition has 1 Leader (L) + 2 Followers (f)

            Broker 1     Broker 2     Broker 3     Broker 4     Broker 5
   P0:        L            f            f            -            -
   P1:        -            L            f            f            -
   P2:        -            -            L            f            f
   P3:        f            -            -            L            f
   P4:        f            f            -            -            L

 Each broker holds 3 partitions (1 L + 2 f or similar), NOT all 5     → data spreads evenly, scales out.
 Producers write to the LEADER; consumers also read from the LEADER by default (they can read the nearest follower, KIP-392).
```

### 13.9 📊 Producer → partition → offset

```
 Producer ──(key=product-1)──▶ hash(key) % 3 = 1 ──▶ Partition 1
 Producer ──(key=product-2)──▶ hash(key) % 3 = 0 ──▶ Partition 0
 Producer ──(key=product-1)──▶ hash(key) % 3 = 1 ──▶ Partition 1   (same key ⇒ same partition ⇒ correct order)

 Partition 1 (a log, append-only):
   offset: 0     1     2     3     4   ◀── new messages always go to the end
         [m_a] [m_b] [m_c] [m_d] [m_e]
 (each consumer group remembers "which offset I have read up to")
```

### 13.10 📊 Consumer Groups: partitions are shared among consumers

```
 The topic has 3 partitions:
  Group "billing" with 2 consumers:      Group "billing" with 3 consumers:     Group "billing" with 5 consumers:
   P0 ─▶ C1                               P0 ─▶ C1                              P0 ─▶ C1
   P1 ─▶ C1                               P1 ─▶ C2                              P1 ─▶ C2
   P2 ─▶ C2                               P2 ─▶ C3                              P2 ─▶ C3     C4, C5: IDLE (spare)
  A partition belongs to only 1 consumer / group. Adding consumers beyond the partition count is useless.
  Group "analytics" (another group) RE-READS THE WHOLE topic independently of "billing".
```

### 13.11 📊 Replication timeline: ISR and High Watermark

```
 Leader         : [0][1][2][3][4][5][6][7][8][9]                   ← LEO(log end) = 10
 Follower A: [0][1][2][3][4][5][6][7][8][9]                         (in sync)
 Follower B: [0][1][2][3][4][5][6]                                  (slower, still in the ISR)
                                    ▲
                                    HW = 7 (smallest LEO in the ISR; offsets 0..6 are readable)
 Consumers only read up to just before the HW → whatever they read is DEFINITELY replicated.
 If B lags more than 30s ─▶ removed from the ISR ───────────▶ HW jumps to 10. Leader dies ─▶ elect from the ISR (A).
```

### 13.12 📊 Sequence: rebalance (Eager vs Cooperative)

```
EAGER (stop-the-world)                          COOPERATIVE
 C3 joins the group                              C3 joins the group
  │                                               │
  ▼                                               ▼
 EVERY consumer revokes ALL partitions          Round 1: only "take back" partitions that must move (e.g. C2's P2)
 (the whole group freezes ⏸)                    Round 2: give P2 to C3
  ▼                                               C1 and the rest of C2 KEEP running normally
 1 consumer runs the assignor
  ▼
 the group gets the new assignment and continues
```

### 13.13 📊 ZooKeeper vs KRaft

```
ZOOKEEPER                                            KRAFT
 ┌───────────── ZK ensemble ──────────────┐          ┌──── Controller quorum (3/5 nodes, Raft) ───┐
 │  /controller (znode), metadata         │          │  Leader controller ─▶ metadata topic       │
 └───────▲─────────────────────▲──────────┘          │  __cluster_metadata (replicated with Raft) │
         │ race to create znode│ writes results      └───────────────▲────────────────────────────┘
   ┌─────┴──────┐        ┌─────┴──────┐                              │ brokers fetch metadata
   │ Broker 1   │        │ Broker 2   │ ...                   ┌──────┴─────┐ ┌────────────┐
   │(Controller)│        │            │                       │ Broker 1   │ │ Broker 2   │ ...
   └────────────┘        └────────────┘                       └────────────┘ └────────────┘
 2 systems to operate                                1 system, metadata inside Kafka itself
```

### 13.14 Going further: Retention and Log Compaction

```
 DELETE (default): deletes OLD segments by time/size (retention.ms, retention.bytes)
   [seg0 old ✖][seg1 old ✖][seg2][seg3 (being written)]

 COMPACT: keeps at least the latest value for EACH KEY  (for a "current state table")
   Before: (A,1)(B,1)(A,2)(C,1)(A,3)(B,2)                 After: (C,1)(A,3)(B,2)
```

- Compaction suits **changelog** topics (configuration, user profiles): a new consumer that re-reads the topic gets the final state without needing the whole history.

### 13.15 Going further: important Producer settings

| Setting | Effect |
| --- | --- |
| `acks=0/1/all` | Do not wait / wait for the Leader / wait for the whole ISR (safest) |
| `enable.idempotence=true` | The producer writes no duplicates on retry (in order within 1 partition) |
| `retries`, `delivery.timeout.ms` | Retry on temporary errors |
| `linger.ms`, `batch.size` | Build batches for more throughput (at the cost of slight delay) |
| `compression.type` | gzip/snappy/lz4/zstd, reduces bandwidth |
| `min.insync.replicas` (broker/topic) | The minimum ISR size for accepting writes with `acks=all` |

✅ **"No data loss" configuration:** `acks=all` + `min.insync.replicas=2` + RF=3 + `enable.idempotence=true`.

- Since **Kafka 3.0**, producers default to `acks=all` and `enable.idempotence=true`. What you must set yourself is **RF=3** and **`min.insync.replicas=2`** on the topic/broker (the default is 1).
- Since **Kafka 4.0**, `linger.ms` defaults to **5** instead of 0.

### 13.16 📊 The retry + DLQ pattern for consumers

```
 topic "orders" ──▶ Consumer ──processed OK───▶ commit offset
                       │ temporary error
                       ▼
                 topic "orders.retry.5s"      (wait 5s) ──▶ Consumer retries
                       │ still failing after N tries
                       ▼
                 topic "orders.DLQ"  ───────▶ alert, a person/tool handles it
 Goal: 1 broken message (a "poison pill") must NOT block the whole partition.
 Why one broken message blocks a partition, which messages to retry, and DLT headers: 13.24.
```

### 13.17 📊 Exactly-once: consume → transform → produce

```
 [topic in] ─▶ Consumer ─▶ process ─▶ Producer(transactional) ─▶ [topic out]
                    └─────── commit offset ─────┘  (in ONE Kafka transaction)
 Either both succeed or both are aborted    ⇒ no loss, no duplicates (within Kafka).
 Outside Kafka (DB, external APIs) you still need an idempotent consumer (processed_events).
```

### 13.18 Going further: monitoring consumer lag

- **Lag = (the partition's latest offset) − (the offset the consumer committed).** Steadily growing lag = the consumer is slower than the producers.
- Tools: `kafka-consumer-groups.sh --describe`, Burrow, the `records-lag-max` metric. Set alerts on lag.
- Reducing lag: add consumers (at most = number of partitions), optimise processing, process in batches, add partitions (mind the effect on per-key order).

### 13.19 Going further: Kafka vs RabbitMQ vs SQS (summary)

| | Kafka | RabbitMQ | AWS SQS |
| --- | --- | --- | --- |
| Model | A distributed **log** that keeps messages | A **broker** + queues, deleted once acked | A managed queue |
| Replay | **Yes** (by offset) | No (except streams) | No |
| Order | Within a partition | Within 1 queue | Optional FIFO queue |
| Throughput | Very high | Medium–high | High (managed) |
| Complex routing | Limited | **Strong** (exchange, routing key) | Basic |
| Good for | Event streaming, CDC, logs, many independent consumers | Tasks/jobs, flexible routing | Simple queues, little to operate |

### 13.20 OS pages and the page cache

**The problem.** A broker must take in hundreds of MB/s, write it to disk, and serve many consumers at the same time. If every write waited for the disk, and every read copied messages into the Java heap before pushing them to the network card, the CPU and disk would choke before the network did. Building your own message cache inside the JVM is even worse: the data sits in two places (the heap and the OS cache), the GC has to scan the heap copy, and you lose the `sendfile` path.

**Why rely on the page cache.** The operating system already has a file cache in RAM, shared by every process. Kafka only has to write its log as append-only files, and the OS caches them. When many consumers read the same stretch of log, the kernel keeps **one copy**. The broker does not deserialize messages when serving a fetch, so the bytes on disk and the bytes on the network have the same layout.

**What you gain.**

- When consumers keep up with producers, the broker **barely reads the disk**. The Kafka design doc notes that a cluster in this state shows no disk reads.
- Throughput approaches the limit of the network card rather than the limit of memory copying.
- The JVM heap stays small, leaving the machine's RAM to the kernel.

What you do not get: the page cache **does not survive a power cut**. A broker that dies suddenly can lose recent messages that no replica has received. The cluster's durability still comes from replication (`acks=all`, `min.insync.replicas`), not from an fsync per record.

**How it works.**

Linux manages RAM in **pages**, usually **4 KiB**. A file page may be on disk, in RAM, or both. A page in RAM whose content is newer than the disk is a **dirty page**. The kernel writes dirty pages to disk later (writeback), not at the moment the application calls `write()`.

```
 Producer sends 1 KB
      │
      ▼
 Broker appends to a .log segment
      │   write() returns once the bytes are in the page cache
      ▼
 Page cache: a 4 KiB page holds the message, marked dirty
      │                          │
      │ consumer fetches at once │ seconds to tens of seconds later, kernel writeback
      ▼                          ▼
 sendfile: page cache → NIC     the disk has a persistent copy
```

The copy path if you read it yourself in Java:

```
 disk → page cache → buffer JVM → socket buffer → NIC     (data touched 4 times)
 sendfile: page cache → NIC                               (skips the two middle steps)
```

`sendfile` / `FileChannel.transferTo` tells the kernel to move pages straight to the socket. The broker does not pull messages into user space, so it spends no young-gen GC on each fetch.

🧪 **A broker with 64 GB.** With a 50 GB heap, only a little over 10 GB is left for the page cache after the OS. A consumer re-reading old log misses the cache, turning into disk reads, and latency rises. A large heap also makes GC slow. How to set it: give the heap just enough for the broker to run (usually a few GB to a little over ten, depending on the number of partitions), and **the remaining RAM is page cache**. To see whether the cache is doing its job, watch the broker's disk reads while consumer lag is near 0. Almost no disk reads is the right picture.

⚠️ **`acks=all` waits for replicas to write into the followers' page cache, not for every machine to fsync.** If the whole ISR loses power at once, the last batch can still be lost. That trade-off is accepted to avoid an fsync per message. A bank that needs more durability can flush more often and accept lower throughput, or let the business layer (ledger, outbox) be responsible for exactly-once. See **13.3** and **13.15**.

**What to learn next.**

- Virtual memory, page tables, page faults: why reading one byte can pull a whole 4 KiB page from disk.
- Dirty pages and writeback: why `write()` returns before the disk has the data.
- Sequential and random I/O: why appending to a log is fast while updating the middle of a file is not. Connects to segments in **13.1**.
- Zero-copy and DMA: the network card takes data from RAM without the CPU copying it around.
- `fsync` versus replication: two ways to avoid losing data, at different prices.

🎤 **Q: Kafka writes to disk and is still fast. Where is the data?** In the page cache. `write()` only needs the bytes to reach the kernel's RAM. When a consumer keeps up, `sendfile` pushes that page to the network and the broker does not copy it into the heap. The disk is the long-term copy. When one machine loses power, the replicas that already received the batch save you, not an fsync per record.

### 13.21 Serialization: JSON, Avro, Protobuf

**The problem.** Kafka only moves bytes. It does not know whether `sagaId` is a string or a number. A Java producer and a consumer written in another language must agree: which fields, which types, in what order, and what to do when a field is missing. Without a contract, each team adds fields on its own. A consumer that reads the wrong name (`seatId` became `seat_id`) gets `null`, deducts the wrong seat, and the bug only shows up in production.

**Why choose a format instead of "just JSON, it's quicker".** JSON carries its field names, so people can read it, which suits public APIs. On an internal topic, field names repeat in every message, there are no rules for versioning, and a field that changes from number to string can still be published. Avro and Protobuf move the contract into a schema. The payload holds only values. A schema change that breaks the rules is stopped when the schema is registered, before millions of broken messages sit on the topic.

**What a schema-based format gives you.**

- Shorter messages, because field names are not repeated. Compression (`lz4`, `zstd`) still happens afterwards and does not replace the schema.
- Producers and consumers generate code from the same schema, so mismatched types do not compile, or the registry rejects them.
- Old messages on a topic with long retention remain readable if the new schema is compatible (**13.22**).

What you lose: you cannot read Avro/Protobuf messages with `kafka-console-consumer` the way you read JSON, unless your tools know the schema. Debug logging is harder. That is why public APIs and internal topics do not have to use the same format.

**How it works.**

The serializer follows the schema and writes values, not names. The deserializer can only rebuild the object if it has the exact schema used to write it (the writer schema). One wrong byte shifts the rest of the record and throws an error. That error happens **before** the business code. If the consumer does not send it to a dead letter topic, the whole partition stalls (**13.24**).

| | JSON | Avro | Protobuf |
| --- | --- | --- | --- |
| Form | Text | Binary | Binary |
| Contract | Not required | A JSON schema, fields matched by name | A `.proto` file, fields matched by **number** |
| Renaming a field | Old consumers read null | **You must declare `aliases`**: Avro matches by name, so a plain rename is a different field | Fine, as long as **the number does not change** |
| Changing number / order | There are no numbers | Write order may change because names are matched | Changing a field number means reading the wrong field |
| No schema when reading | You can still parse the JSON tree | Unreadable | You only see field numbers and raw values, no names/types |
| Good for | Public REST, logs people read | Kafka topics with many versions | gRPC and Kafka topics |

🧪 **The same seat-hold event.**

```json
{"sagaId":"saga-An","seatId":"A1","price":150000}
```

The JSON version is about 50 bytes and grows with every new field, because names travel with the message. The Avro version of the same three fields is just string length + content + zigzag numbers, plus 5 bytes for the schema id. The name `sagaId` lives in the registry, not on the topic.

Change `price` from a number to a string in JSON: the new producer can send it, and it is the old consumer that throws a parse error (or silently converts it, depending on the library). The same type change in Avro is rejected by the registry when compatibility is on.

**What to learn next.**

- Schema-first and code-first: either the schema is the source of truth and classes are generated, or the class is the source and the schema is derived. For Kafka prefer schema-first, so several languages can share it.
- Key and value have two independent serializers. The key is usually an id string (`A1`) used to choose the partition. The value is Avro.
- Compression happens in the producer (`compression.type`), on the whole batch after serialization. See **13.15**.
- Schema Registry and the BACKWARD/FORWARD/FULL rules: **13.22**. Without a registry, Avro on Kafka has to embed the schema in the message, which costs space and leaves nowhere to check compatibility.

🎤 **Q: Why not use JSON for every topic?** JSON suits the boundary with people and outside clients. An internal topic keeps data for days, and many services deploy at different versions, so it needs a schema and versioning rules. JSON cannot stop a producer from changing a field's type. Avro stops it when the schema is registered.

### 13.22 Avro schemas and Schema Registry

**The problem.** Avro binary contains no field names. If everyone embedded the full schema in each message, the schema would be longer than the data, and nobody would stop a new schema from breaking running consumers. Meanwhile the topic keeps old messages for days, or forever with log compaction. Today's consumer must be able to read last week's messages.

**Why move the schema into a Schema Registry.** The registry (Confluent's, or a compatible one such as Apicurio) stores each schema once and gives it an increasing **schema id**. Messages carry only the id. When a producer registers a new schema, the registry checks it against the compatibility mode of the topic's subject. If it fails, the producer cannot send. Consumers look up the id, cache the schema and decode.

**What you gain.**

- Producers and consumers can deploy at different times, within the chosen mode.
- Old messages on a compacted topic stay readable: the old id is still in the registry and is never overwritten.
- One schema reused across topics has the same id and is cached once.

What you take on: the registry becomes a dependency when **registering a new schema** and when a consumer **has never seen an id**. Once ids are cached, producing/consuming with the old schemas keeps working even if the registry is down. If a consumer meets an unknown id for the first time while the registry is down, it cannot decode that message. Run several registry instances and store schemas durably (Confluent uses the `_schemas` topic).

**How it works.**

A record schema is written in JSON. During resolution, fields are matched **by name**. The writer schema is the one used to write. The reader schema is the one in the running consumer's code.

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

The rules in the Avro specification (Schema Resolution):

- The writer has a field the reader does not declare: the reader skips it. That is how an old consumer swallows new messages with extra fields.
- The reader has a field the writer did not write: the default is used. No default means an error. That is how a new consumer reads old messages.
- `int` can be promoted to `long`, `float` or `double`. `string` to `long` cannot.
- Adding a symbol to an enum: the reader needs a default, otherwise an unknown symbol is an error.

The wire format of the Confluent serializer, which is not an Avro container file (container files are for files holding many records; in Kafka each record has its own schema id, so the header must be short):

```
 byte 0      magic = 0x00          marks it as using the registry
 byte 1..4   schema id, int32 big-endian
 byte 5..    Avro binary, no schema included
```

```
 Producer                          Registry                           Consumer
    │ POST subject seat-events-value  │                                   │
    │ schema v1 ─────────────────────▶│ stored, id = 7                    │
    │◀─────────────────────────── id 7│                                   │
    │ cache (schema → 7)              │                                   │
    │ message [0x00][00 00 00 07][bytes] ────────────────────────────────▶│ takes the first 5 bytes, id = 7
    │                                 │◀─ on a cache miss ────────────────│ GET /schemas/ids/7
    │                                 │                                   │ decode with writer schema id 7
    │                                 │                                   │ map to the reader class in use
```

The default subject, with `TopicNameStrategy`: the value of topic `seat-events` is subject `seat-events-value`, and the key is `seat-events-key`. Changing the strategy midway makes the producer look up the wrong subject and be rejected, or write the schema where consumers do not read.

**Compatibility** is checked at registration, not at consume time. Schema Registry's default is **BACKWARD**.

| Mode | What can be read | What is allowed | Who upgrades first |
| --- | --- | --- | --- |
| BACKWARD | New code reads data with the old schema | Add a field with a default. Delete a field | Consumers, then producers |
| FORWARD | Old code reads data with the new schema | Add a field. Delete a field only if it has a default | Producers, then consumers |
| FULL | Both directions | Add a field with a default. Delete a field only if it has a default | Any order is fine |
| *_TRANSITIVE | Against every version of the subject, not just the previous one | Same rules, stricter | As the base mode |
| NONE | The registry does not check | Any change, even a type change | You must coordinate deploys by hand |

🧪 **BACKWARD broken, then fixed.** v1 has no `currency`. v2 adds `currency` without a default. A new consumer reading last week's message has no value to fill in. The registry returns an error and the v2 producer cannot publish. Add `"default": "VND"` and v2 becomes a FULL change: old messages read as `VND`, and new messages with `USD` are still fine for old consumers, which skip the unknown field.

Deployment order when the mode is BACKWARD:

```
 1. The registry accepts schema v2 (with a default)  ← if you forgot the default, it stops here, safely
 2. Upgrade all consumers to code that can read v2
 3. Upgrade producers to start writing v2
 Why must consumers upgrade FIRST when the mode is BACKWARD?
  - ADDING a field: old consumers can still read, because an Avro reader always skips unknown fields.
  - DELETING a field without a default: BACKWARD allows it, but old consumers break because the field is missing.
 BACKWARD does not check that second direction, so upgrading consumers first is the order that is safe for every change.
```

⚠️ With `NONE`, changing `price` from long to string breaks deserialization in every consumer. That is a mass poison pill (**13.24**). The magic byte `0x00` helps the other way round too: if a producer accidentally writes raw JSON to an Avro topic, the first byte is not `0x00` and the deserializer fails on the very first record.

**What to learn next.**

- The Avro specification, Schema Resolution section: the source of the rules on defaults and promotion.
- Protobuf: field numbers, `reserved` for retired numbers, and why changing a number means misreading. The same problem as Avro, but the key is a number instead of a name.
- The registry lifecycle: the `_schemas` topic, and why deleting a subject that ids on a topic still point to makes old messages unreadable.
- Subject strategies other than `TopicNameStrategy` (by record name): for a topic that carries several kinds of event. Understand them before use, because consumers must know which schema to choose.
- Log compaction (**13.14**): a key that stays on the topic forever needs its schema to stay in the registry forever too.

🎤 **Q: Why not put the schema in every message?** The schema is longer than the payload. The registry stores it once, and each message adds 5 bytes. Registering a new schema also triggers a compatibility check, which embedding the schema in the payload cannot do.

🎤 **Q: When adding a field, who upgrades first?** Look at the mode set on the subject. BACKWARD: consumers first. FORWARD: producers first. If the topic keeps data for long and the two teams do not deploy together, use FULL and always give new fields a default.

### 13.23 Three layers of idempotency

**The problem.** On a timeout, the network does not tell you whether the request arrived. The sender must retry, or the work is lost. If the receiver had already finished, a retry does the work twice: two seats deducted, two charges, two emails. There is no single "exactly-once" switch that covers everything from the customer's button to the database. Each leg has its own kind of duplicate.

**Why three layers.** Duplicates from a Kafka producer retry, from a consumer re-reading an offset, and from an HTTP client clicking again are three different mechanisms. Turning on `enable.idempotence=true` does not stop a customer's double click. A unique `Idempotency-Key` does not stop Kafka from redelivering a message. An interview answer that lumps all three together as "we made it idempotent" has not said where the key is recorded.

**What all three layers together give you.**

- One customer intention creates exactly one order.
- One batch the producer retries does not become two records on the log.
- One Kafka event that is processed and read again does not deduct a second seat.

What it still does not solve: two different customers buying the same seat. That is a saga race, stopped with `WHERE remaining > 0` (**15.4c**), not with idempotency.

**How it works.**

| Layer | Stops | Does not stop |
| --- | --- | --- |
| `enable.idempotence=true` | The broker appending a batch twice within one producer session | A process that dies and resends the business action. Two HTTP requests |
| Inbox `processed_events` | A message delivered again because the offset was not committed | Two different `sagaId`s |
| `Idempotency-Key` | A `POST` resent by the client or gateway | Kafka messages |

**The producer layer, since KIP-98 (Kafka 0.11).** At startup the producer receives a **producer id**. Each batch for a partition carries a continuously increasing **sequence number**. The Leader remembers the last number for that id.

```
 Producer (id=42)                                     Leader partition seat-0
    │ batch seq=0        SeatReserved An ─────────────▶ writes offset 10, remembers seq 0
    │ batch seq=1        SeatReserved Binh────────────▶ timeout, the producer sees no ack
    │ batch seq=1 is sent again ──────────────▶ seq 1 already there → returns success, does not append
    │ batch seq=3 while 2 has not arrived ▶ rejected (there is a gap, batch 2 may be lost)
```

The guarantee: **one producer session, one partition, no duplicates and no reordering** of retried batches. The broker remembers only a short window (a few batches), which is why the client keeps at most 5 requests in flight per connection with idempotence on. `acks` must be `all`.

`transactional.id` is a stable name set by the application that survives restarts. A new process with the same name receives a higher **epoch**. The broker rejects an old process that is still sending (a zombie). Without `transactional.id`, a process that dies comes back with a new producer id, and this layer cannot recognise "the same business action sent again".

**The consumer layer.** At-least-once is the default: finish processing, crash before `commitSync`, and the message is read again. The inbox row goes in the same transaction as the data change.

```sql
BEGIN;
INSERT INTO processed_events(event_id) VALUES ('saga-An:reserve');
-- duplicate key: roll back, treat as already processed, do not send to dead letter
UPDATE seat
SET remaining = remaining - 1, holder = 'saga-An'
WHERE id = 'A1' AND remaining > 0;
COMMIT;
```

Crash after `COMMIT` but before the offset commit: the second `INSERT` hits the unique constraint, the transaction rolls back, and the seats do not change. Crash before `COMMIT`: the database sees neither the inbox row nor the seat change, so running it again from the start is correct.

⚠️ A business side effect outside the transaction (calling a payment API, then writing the inbox) still runs twice. The safe order: write the inbox + change the DB in one transaction, and call out with an idempotency key for that call itself.

**The HTTP layer.** `POST /bookings` creates a new resource on every call unless there is a key. The client generates an `Idempotency-Key` and keeps the same key when retrying. The server stores the key, a hash of the body, and the response.

```
 Attempt 1  key=8f2c  body= seat A1    → key not seen → hold seat → store 201 + body
 Attempt 2  key=8f2c  body= seat A1       → return the stored 201, hold no more seats
 Attempt 3  key=8f2c  body= seat B2       → 422, same key but a different intention
 Two parallel requests with the same key  → one transaction wins the unique key, the other waits or reads the row in progress
```

Checking "key not seen" and then inserting is still a race. The unique constraint is what settles it. See **21.4**.

🧪 **One ticket booking, three places for duplicates.**

1. An's app times out after the server has created the order. It retries with the same `Idempotency-Key`. The HTTP layer returns the existing order.
2. Booking writes the outbox, and the producer times out after the broker has written the batch. It retries with the same producer id and sequence. The log holds one record.
3. The Booking consumer processes `PaymentSucceeded`, commits the DB, and dies before committing the offset. The second time it finds `payment-123` in the inbox and skips it.

**What to learn next.**

- At-most-once, at-least-once, exactly-once: Kafka's exactly-once (consume-transform-produce transactions, **13.17**) only covers what happens inside Kafka. A DB still needs an inbox.
- The two generals problem in **30.1**: why you cannot prove "sent exactly once" over a network that loses packets, and so you retry + stay idempotent.
- Producer epochs and zombie fencing: when you need `transactional.id`, and when idempotence within one process is enough.
- The broker's dedup window is limited. With idempotence off, a `max.in.flight.requests.per.connection` above 1 can produce duplicates and reordering on retry. With idempotence on, the client must keep it at 5 or below.

🎤 **Q: With producer idempotence on, does the consumer still need to guard against duplicates?** Yes. The producer layer only removes one producer session's retries on the log. The consumer still re-reads a message whose offset was not committed. The inbox is still what stops the second delivery.

### 13.24 Poison messages and Dead Letter topics

**The problem.** The offset is a pointer. If a consumer does not step past a record, every later record on the same partition waits behind it. Kafka has no dead letter queue on the broker. A message that is broken by its schema, a null, or a bug that always throws on those exact bytes is pulled back again and again. Adding consumers does not help: that partition still belongs to only one consumer in the group (**13.6**).

**Why you need a way out.** Swallow the exception and commit, and the work is lost with no bytes left to investigate. `sleep` and retry forever inside the listener, and the thread stops calling `poll`; past `max.poll.interval.ms` it is considered dead, the group rebalances, and the message it just handled is processed again. The way out is to classify errors, retry temporary ones a limited number of times, move permanent ones to another topic, and only then advance the offset.

**What a dead letter topic gives you.**

- The partition stays alive. Lag does not grow because of one record.
- The original bytes are still on `orders-dlt` (Spring Kafka's current default name is `<topic>-dlt`; older versions used `<topic>.DLT`) with the offset and the exception, so they can be fixed and replayed.
- Replays are safe if the consumer has an inbox (**13.23**): if the first attempt committed to the DB, the replay does not deduct another seat.

What it does not do: a DLT does not repair data by itself. Without alerts, a DLT is where messages vanish silently. Measure records entering the DLT the way you measure 5xx errors.

**How it works.**

A poison pill is a record whose **same bytes fail every time**. That is different from a DB timeout, which may succeed next time.

```
 Partition 0
  offset 41          processed, can be committed
  offset 42  Avro does not match the schema  ← deserializer fails, listener never ran
  offset 43..45          not delivered until 42 is stepped past
```

The deserialize error happens **before** the business method. By default the consumer keeps seeking back to that record. Spring's `ErrorHandlingDeserializer` wraps the error in a record the error handler can see, so the handler can push it to the DLT instead of getting stuck in a deserialize loop.

Inside the listener, separate two kinds:

| Error | Example | What to do |
| --- | --- | --- |
| Temporary | Out of DB connections, `NOT_LEADER` during an election | Exponential backoff + jitter (**15.14**), with a cap |
| Permanent | Wrong schema, missing `seatId`, an NPE bug on this payload | Retry a few times to be sure, then DLT |

Spring Kafka `DefaultErrorHandler` + `DeadLetterPublishingRecoverer`:

```
 poll batch
   │ record fails
   ▼
 seek back to that offset (earlier records in the batch may be committed)
   │ retries left and the error is temporary
   ▼
 retry with backoff
   │ no retries left, or the error is on the do-not-retry list
   ▼
 publish to orders-dlt    (once that succeeds)
   ▼
 commit offset 42, poll on to 43
```

Retries inside the handler keep the consumer thread busy. Long backoffs can still hit `max.poll.interval.ms`. For many retries use a **retry topic**: publish to `orders-retry-1000`, let another consumer read it after 1 second, and have the original consumer move on at once. It is the same idea as the diagram in **13.16**, but the reason for it is not to hold up the poll loop.

Headers that `DeadLetterPublishingRecoverer` adds to the DLT record:

- `kafka_dlt-original-topic`, `kafka_dlt-original-partition`, `kafka_dlt-original-offset`
- `kafka_dlt-exception-fqcn`, `kafka_dlt-exception-message`

Replay: fix the payload and write it back to the original topic with **the same key** (`seatId`), so the order on that seat's partition does not change. If the inbox has it already, it is skipped.

```
 orders ──▶ listener ── OK ──▶ commit
              │ permanent error
              ▼
          orders-dlt
              │ a person fixes it, or the producer resends
              ▼
          orders, key = A1
```

⚠️ A DLT for the DLT. If a record cannot be published to the DLT (Kafka is down), do not commit the original offset, or you lose track of it. Process it again once Kafka is healthy.

**What to learn next.**

- `max.poll.interval.ms` and `max.poll.records`: retries inside a listener interact directly with these two settings.
- Head-of-line blocking: one slow item at the front of a line slows the whole line. A poison pill is that phenomenon on a partition.
- Non-blocking retry (retry topics) when the wait is longer than one poll cycle.
- Idempotent replay (**13.23**): without an inbox, replaying from the DLT deducts a second seat.
- Unlike SQS: SQS has a broker-side DLQ after N receives. Kafka does not. The DLQ is a topic the application creates and publishes to itself.

🎤 **Q: How is a poison pill different from a one-off failure?** A timeout is gone next time, so leave it to retries. A poison pill is the same offset and the same bytes, a log that repeats forever, and lag growing on one partition while the others are fine. Rescue it with a DLT and a commit, not with more consumers.

### 13.25 Updates and further notes

**What changed in Kafka 4.x?**

| Topic | Before | Kafka 4.x |
| --- | --- | --- |
| Metadata | ZooKeeper or KRaft | **KRaft only** |
| Rebalance | Clients share out partitions (classic) | The broker does it (**KIP-848**), enabled with `group.protocol=consumer` |
| Queues | 1 partition for only 1 consumer in the group | **Share groups** (KIP-932, production-ready in **4.2**): several consumers read one partition and acknowledge each message |
| `linger.ms` | 0 | 5 |
| Java | Broker 11+ | **Broker 17+**, client 11+ |

**When should you use a share group?** When each message is an independent job, order does not matter, and processing is slow. If you need order per key, keep the ordinary consumer group.

**Kafka's "exactly-once" only holds within Kafka** (read → process → write back to Kafka). Once a DB or external API is involved, you still need idempotency there.

### 13.26 Kafka Streams in brief

A **library** inside your own application, not another cluster. It reads topics, computes, and writes topics. This counts bookings per flight per minute:

```java
StreamsBuilder builder = new StreamsBuilder();
builder.stream("bookings", Consumed.with(Serdes.String(), Serdes.String()))
       .groupByKey()                                                          // key = flightId
       .windowedBy(TimeWindows.ofSizeWithNoGrace(Duration.ofMinutes(1)))
       .count()
       .toStream((window, count) -> window.key() + "@" + window.window().startTime())
       .to("bookings-per-minute", Produced.with(Serdes.String(), Serdes.Long()));
```

| Term | Meaning |
| --- | --- |
| **KStream** | Every record is a new event |
| **KTable** | Only the latest value of each key, like a table |
| **State store** | Local memory for counts and joins, backed up to a **changelog topic** so another instance can rebuild it |
| **Window** | A slice of time. **Grace** = how long late events are still accepted |

- Two topics can be joined only if they have the **same key and the same number of partitions** (co-partitioned). Otherwise the data must first be written again with another key.
- `processing.guarantee=exactly_once_v2` makes reading, state and writing one transaction, **inside Kafka** (13.17). A call to an external API is still outside it.
- A simple "read, change, save to a database" does not need Streams: an ordinary consumer is easier. Use Streams for counting, joining and windows. Apache Flink is the next step for larger or more complex cases.

### 13.27 RabbitMQ in brief

```
 producer ─▶ exchange ──(binding: order.paid)──▶ queue "email"   ─▶ consumer ─▶ ack → deleted
                     └──(binding: order.*)─────▶ queue "audit"   ─▶ consumer
 direct = exact key · topic = pattern · fanout = every queue
```

1. **Publisher confirms:** the broker answers when it has the message. Without them, you do not know. ⚠️ A message that matches no queue is confirmed **and dropped**, unless it was sent with `mandatory`.
2. **Quorum queue:** copies on several nodes (Raft). Use it for data you cannot lose.
3. **Manual ack:** acknowledge after the work is done. If the consumer dies first, the message comes back, so the handler must be idempotent.
4. **Prefetch:** how many unacknowledged messages one consumer may hold. Without a limit, one slow consumer can take everything.
5. **Dead letter exchange:** where rejected messages go. Since RabbitMQ 4.0, a quorum queue gives up after 20 failed deliveries by default, and **drops** the message if no dead letter exchange is set.

🎤 **Kafka or RabbitMQ?** "A list of tasks where each is done once and then forgotten: RabbitMQ or SQS. A history that several teams read, each at its own speed, and perhaps again next month: Kafka."
