---
number: 13
title: Kafka
core: "Kafka is a long notebook. You only write at the end. It is cut into partitions, and the order is safe only inside one partition. A message can come twice, so your consumer must be ready for that."
ideas:
- "The **key chooses the partition**, and the partition keeps the order. So give all messages of one order the same key."
- "To lose nothing: `acks=all`, RF=3, **`min.insync.replicas=2`**, and commit the offset **after** the work is done."
- "By default a message comes **at least once**, so sometimes twice. The consumer must be **idempotent**: doing it again changes nothing."
- "More consumers in the group than partitions? The extra ones have nothing to do."
quiz:
- q: "A topic has 6 partitions and the group has 8 consumers. What happens?"
  a: "6 work and 2 wait as spares. With a share group, all 8 can get work."
- q: "Can you still lose data with acks=all?"
  a: "Yes. If only the leader is left in the ISR and min.insync.replicas=1, then \"all\" means one machine. When it dies, the data is gone. Set min.insync.replicas=2."
- q: "Commit the offset before or after processing?"
  a: "After: you may do the work twice (at-least-once). Before: you may lose a message (at-most-once). Usually choose after, and make the work idempotent."
- q: "What is the High Watermark?"
  a: "The point that every replica in the ISR has reached (the smallest LEO). Consumers can read only what is before it."
- q: "Lag grows on exactly one partition and the log keeps repeating one offset. What is it?"
  a: "A poison pill: one message that fails every time. Use ErrorHandlingDeserializer and move it to a dead letter topic."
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

- **Broker** = one Kafka server. It **stores some of the partitions** and answers write and read requests. **Writes** always go to the Leader. **Reads** go to the Leader too, unless you set `client.rack`: then a consumer may read from the **nearest follower** (since Kafka 2.4, KIP-392).
  - One broker usually holds **many partitions**. It is Leader of some and Follower of others.
  - It holds **only its own partitions**, **not everything**.
- **Topic:** the messages about one subject. It is cut into **N partitions**.
- **Partition:** a log where you can **only add at the end**. On disk it is several **segment files**. Each message has a number that goes up, its **offset** (0, 1, 2…).
- **Replica:** a copy of a partition (**one Leader and some Followers**, each on a **different broker**).

⚠️ **People often mix up these two:**

- **Partitions split the data.** Each message is in **exactly 1 partition**. They are **not copies**.
- **Replicas are the copies**, for the day a server dies.

**Which partition does a message go to?**

- **With a key:** `murmur2(key) % numPartitions`. **Same key, same partition, right order.**
- **Without a key:** the producer fills one batch for one partition, then goes on to the next (**sticky**, since 2.4). Older versions changed the partition after every message.

🧪 **Why order matters:** the topic `inventory` has 3 partitions. With `key = productId`:

- All messages about product `P1` (`+5`, `-2`, `-1`) are in **the same partition**. The consumer reads them in the right order.
- Without a key: `+5` goes to partition 0 and `-2` to partition 1. Two consumers work at the same time. One may take away before the other has added. **The stock is wrong.**

**The rule:** the order is safe **only inside 1 partition**. Want the right order for each product? Use `key = productId`. If two messages of one product race each other, the real mistake is **the wrong key**.

**How many partitions?**

- More partitions: **more consumers can work together**. But also more open files, more RAM, and a **longer wait when a new leader must be chosen**.
- **You can add partitions, but never remove them.** And adding changes `% N`: the same key now goes to another partition, and the order is broken.

**Copies (RF) are fewer than brokers.** So a broker may have **no data at all** for some partitions. This is normal. It is how Kafka grows.
🧪 **Example:** 5 brokers, 5 partitions, RF=3. Broker B1 is **Leader** of P0 and **Follower** of P3 and P4. It has **nothing** of P1 and P2.

### 13.2 Zero-copy & sequential writes

Kafka writes to disk. Why is it still so fast?

- **It writes only at the end of a file.** This is many times faster than jumping around on the disk. And `write()` only puts the data in the page cache (RAM), so nobody waits for the disk.
- **It reads with `sendfile()` (zero-copy).** The data goes from the **page cache** **straight to the network card**. It is **not copied** into Kafka's own memory first. This saves CPU and RAM. ⚠️ With **TLS** on, this does not work, because the broker must encrypt the data first. More about the page cache: **13.20**.

### 13.3 Replication

- **Followers fetch** the data from the Leader. The Leader does not push. So each follower works at its own speed.
- **ISR (In-Sync Replicas):** the copies that are **up to date**. A copy that falls behind for longer than `replica.lag.time.max.ms` (30s by default) is not in it.
- **`acks=all`:** the producer waits until **every copy in the ISR** has the message. This is the safest.
- **High Watermark (HW):** the point that **every copy in the ISR has reached**. **Consumers read only what is before the HW.** So every message you can read is **already on all copies in the ISR**. If the Leader dies, the message is still there. (If only the Leader is left in the ISR, "all copies" is one machine. That is why you need `min.insync.replicas=2`.)
- A follower that is **too far behind** is **taken out of the ISR**. Then it **cannot become Leader**. You can allow it with `unclean.leader.election.enable=true`, but then you may **lose data**.

🧪 **Example:** the Leader has messages 0–9. Follower A has 0–9. Follower B is slower and has 0–6, so its next one is 7. If B is still in the ISR, **HW = 7**, and consumers can read messages **0 to 6**.

### 13.4 Controller, ZooKeeper vs KRaft

**Controller:** **exactly 1 broker** is the boss of the cluster. It knows where everything is, and it chooses the Leader of each partition.

**In the old days, with ZooKeeper:**

- All brokers try to create the same entry, **`/controller`**. Only one can succeed, and it is the boss. **ZooKeeper is only the referee.** It decides nothing.
- When the Controller dies, the entry **disappears**, and the others **race again**.
- The Controller (not ZooKeeper) **decides**, and then **writes the result into ZooKeeper**, like on a notice board.

**A new Leader is not chosen by chance.** It must be in the **ISR**, and the first one in the list (the **preferred replica**) goes first. **Nobody left in the ISR?** Then the partition **does not work** for a while, unless you allow an unclean election.
**Where do the copies go?** They are spread evenly, and **never 2 copies of one partition on 1 broker**. Kafka can also put them in different racks (**rack awareness**).

**KRaft** is the new way: **no ZooKeeper**. It is ready for production since Kafka 3.3, and **the only way since 4.0**, where ZooKeeper was **removed**. A few brokers (3 or 5) are **controllers**. They agree with each other by voting (**Raft**), and keep the information in Kafka itself, in the topic **`__cluster_metadata`**. A cluster that still uses ZooKeeper must move to KRaft on version 3.9 first, and then go to 4.x.

| | ZooKeeper | KRaft |
| --- | --- | --- |
| Infrastructure | 2 systems (ZK + Kafka) | **1 system** |
| Metadata latency | High (an external hop) | Low |
| Scaling partitions | Limited in practice | Much better |
| Restarting a large cluster | Slow | Fast |
| Status | Removed in Kafka 4.0 | The only mode since 4.0 |

### 13.5 Metadata

**The map of the cluster:** which brokers are alive, which topics and partitions exist, who is **Leader, Follower and in the ISR**, who is the Controller, and the settings of each topic.

**Your app only needs `bootstrap.servers`**, the addresses of a few brokers:

1. It asks for the map: who leads the partition I need? (**Metadata Request**)
2. It **remembers** the map.
3. It talks **directly to that Leader**.
4. It gets `NOT_LEADER_OR_FOLLOWER` (old name: `NOT_LEADER_FOR_PARTITION`)? Then the Leader has changed. It **asks for a new map** and tries again.

### 13.6 Consumer Group

**The main rule:** inside one group, **each partition is read by only 1 consumer**. This stays the same until the next rebalance.

- **So you cannot use more consumers than partitions.** 🧪 3 partitions and 5 consumers: 2 consumers **do nothing**.
- Two groups do not know about each other. **Each group gets every message.**

**Group Coordinator:** one broker that looks after the group. It receives the **heartbeats** ("I am alive"), leads the **rebalance**, and **keeps the offsets**. Kafka finds it from a hash of the `group id` over `__consumer_offsets`.

**Rebalance:** when a consumer comes or goes, the partitions are shared out again.

- **Eager:** **everybody stops**. All consumers give back **all** partitions, one of them works out a new plan (Range / RoundRobin / Sticky), and then they start again. For a moment nobody reads.
- **Cooperative** (`CooperativeStickyAssignor`, 2.4+): **only the partitions that must move** are moved. The others keep running.
- **Static membership** (`group.instance.id`): a consumer that restarts quickly, **before `session.timeout.ms`**, gets its old partitions back. **No rebalance.** Good for rolling deploys.
- **The new way (KIP-848, ready since Kafka 4.0):** the **broker** shares out the partitions, not a consumer. It moves them little by little, and the group never stops as a whole. Turn it on with `group.protocol=consumer` (the default is still `classic`).
- Two settings to know: `session.timeout.ms` (no heartbeat for so long) and `max.poll.interval.ms` (too slow with one batch). In both cases Kafka thinks the consumer is dead and starts a rebalance.

**Offsets are saved in `__consumer_offsets`:**

- **Auto-commit:** you can **lose** a message or get it **twice**.
- **Commit it yourself after the work:** **at-least-once**.

**How often does a message come?**

- By default **at least once**, so you may get it **twice**. Your code **must be idempotent** (see 17.10).
- **Exactly once** is possible when you read from Kafka, change the data, and write back to Kafka. You need a **transactional producer**, `enable.idempotence=true`, and consumers with `read_committed`.

🧪 **How a message comes twice:** the consumer finishes message 10 and crashes **before the commit**. It starts again and reads message 10 **a second time**. So look into the table `processed_events` first. Done already? Skip it.

### 13.7 Security

- **Who are you? (authentication):** SASL/PLAIN (only with TLS), SASL/SCRAM (the password itself is never sent, and the server keeps only a salted hash), SASL/GSSAPI (Kerberos), or **mTLS** (both sides show a certificate).
- **Encryption:** TLS between the client and the broker, and between brokers. ⚠️ **TLS protects the data only on its way.** For data on the disk, encrypt the disk (EBS), or encrypt the message in your app.
- **What may you do? (authorization):** **ACLs** say who may do what on which topic. Give **only what is needed** (least privilege).
  - 🧪 `payment-service` may only **WRITE** to `payment-events`. It cannot read other topics.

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

- Compaction keeps only the last value of each key. It is good for settings or user profiles: a new consumer reads the topic once and knows how things are now. It does not need the whole story.

### 13.15 Going further: important Producer settings

| Setting | Effect |
| --- | --- |
| `acks=0/1/all` | Wait for nobody / for the Leader / for the whole ISR (safest) |
| `enable.idempotence=true` | A retry does not write the message twice (and the order in 1 partition stays right) |
| `retries`, `delivery.timeout.ms` | Try again after a short problem |
| `linger.ms`, `batch.size` | Wait a moment and send many messages together: much faster, a little later |
| `compression.type` | gzip/snappy/lz4/zstd: less data on the network |
| `min.insync.replicas` (broker/topic) | With `acks=all`: how many copies must be there, or the write is refused |

✅ **To lose nothing:** `acks=all` + `min.insync.replicas=2` + RF=3 + `enable.idempotence=true`.

- Since **Kafka 3.0**, `acks=all` and `enable.idempotence=true` are already the default. You still have to set **RF=3** and **`min.insync.replicas=2`** yourself (the default is 1).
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

- **Lag = (the newest offset) − (the offset your consumer has committed).** It tells you how far behind you are. If it keeps growing, the consumer is slower than the producers.
- How to see it: `kafka-consumer-groups.sh --describe`, Burrow, the metric `records-lag-max`. Set an alert on it.
- How to catch up: add consumers (not more than partitions), make the work faster, handle many messages at once, or add partitions (careful: the order per key changes).

### 13.19 Going further: Kafka vs RabbitMQ vs SQS (summary)

| | Kafka | RabbitMQ | AWS SQS |
| --- | --- | --- | --- |
| What it is | A **log** that keeps the messages | Queues. A message is deleted after the ack | A queue that AWS runs for you |
| Read old messages again | **Yes** (by offset) | No (except streams) | No |
| Order | Within a partition | Within 1 queue | Optional FIFO queue |
| Throughput | Very high | Medium–high | High (managed) |
| Complex routing | Limited | **Strong** (exchange, routing key) | Basic |
| Good for | Events, CDC, logs, many teams reading the same data | Jobs, sending each message to the right place | Simple queues with nothing to look after |

### 13.20 OS pages and the page cache

**The problem.** A broker takes in hundreds of MB every second, writes them to disk, and sends them to many consumers. If every write waited for the disk, it would be far too slow. If every read copied the messages into the Java heap first, the CPU would be busy only with copying. Could Kafka build its own cache in the heap? That is even worse. The same data would be in RAM twice, and the GC would have to look through all of it. And `sendfile` would not work any more.

**The idea.** The operating system already keeps files in RAM, in the **page cache**, and all programs share it. So Kafka only writes simple files, and the system does the caching. If many consumers read the same part, there is still only **one copy** in RAM. The bytes on the disk look exactly like the bytes on the network, so the broker does not have to open the messages.

**What you get.**

- When the consumers keep up, the broker **almost never reads the disk**. The data is still in RAM.
- The limit is the speed of the network card, not the speed of copying.
- The JVM heap stays small, and the rest of the RAM is for the page cache.

What you do not get: the page cache is **lost when the power goes off**. A broker that dies suddenly can lose the newest messages, if no other broker has them yet. So the safety comes from the **copies on other brokers** (`acks=all`, `min.insync.replicas`), not from writing every message to disk at once (fsync).

**How it works.**

Linux handles RAM in small pieces called **pages**, usually **4 KiB**. A piece of a file can be on disk, in RAM, or both. When the page in RAM is newer than the disk, it is called a **dirty page**. `write()` only changes the page in RAM. Linux writes the dirty pages to disk a little later (writeback).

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

If you read the file yourself in Java, the data is copied many times:

```
 disk → page cache → buffer JVM → socket buffer → NIC     (data touched 4 times)
 sendfile: page cache → NIC                               (skips the two middle steps)
```

With `sendfile` (in Java: `FileChannel.transferTo`), the system sends the pages straight to the network. The messages never enter Java, so the GC has nothing to do.

🧪 **A broker with 64 GB of RAM.** Give the heap 50 GB, and only a little more than 10 GB is left for the page cache. A consumer that reads old messages must then wait for the disk. And a big heap makes the GC slow. Better: give the heap only what the broker needs (a few GB, or a little over ten), and **leave the rest for the page cache**. To check: when consumer lag is near 0, the broker should read almost nothing from disk.

⚠️ **`acks=all` means "in the RAM of all copies", not "on the disk of all copies".** If all these machines lose power at the same moment, the last messages are gone. Kafka accepts this, because waiting for the disk each time is very slow. A bank can write to disk more often and be slower, or keep the exact record somewhere else (a ledger, an outbox). See **13.3** and **13.15**.

**What to learn next.**

- Virtual memory and page faults: why reading one byte brings a whole 4 KiB page from the disk.
- Dirty pages: why `write()` is finished before the disk has the data.
- Why adding at the end of a file is fast, and changing the middle is slow. See segments in **13.1**.
- Zero-copy and DMA: the network card takes the data from RAM by itself, without the CPU.
- `fsync` or copies on other machines: two ways not to lose data, with two different prices.

🎤 **Q: Kafka writes to disk and is still fast. Why?** "It writes into the page cache, which is RAM, and only at the end of a file. When a consumer keeps up, `sendfile` sends these pages straight to the network, without a copy in the heap. The disk gets the data a little later. If one machine loses power, the copies on the other brokers save us."

### 13.21 Serialization: JSON, Avro, Protobuf

**The problem.** Kafka only moves bytes. It does not know if `sagaId` is text or a number. The producer and the consumer must agree: which fields, which types, and what to do when a field is missing. Without an agreement, every team changes things as it likes. One day `seatId` becomes `seat_id`. The consumer finds nothing, reads `null`, and takes the wrong seat. You see the bug only in production.

**Why not just JSON?** People can read JSON, because every message carries the names of its fields. That is good for a public API. Inside your own system it is a waste: the same names again and again. And nobody stops a producer that changes a number into text. Avro and Protobuf put the agreement into a **schema**. The message holds only the values. A change that breaks the rules is stopped **when you register the schema**, before a million broken messages are on the topic.

**What a schema gives you.**

- Shorter messages, because the names are not in them. Compression (`lz4`, `zstd`) still helps on top of that.
- Both sides create their classes from the same schema. A wrong type does not compile, or the registry refuses it.
- You can still read old messages, if the new schema fits the old one (**13.22**).

What you lose: you cannot simply read the message with `kafka-console-consumer`. Your tool must know the schema, so debugging is harder. That is why many teams use JSON outside and Avro inside.

**How it works.**

The writer follows the schema and writes the values one after another, without names. The reader needs **exactly the schema that was used to write** (the writer schema). If one byte is wrong, everything after it is wrong too, and you get an error. The error comes **before** your own code runs. If you do not move such a message to a dead letter topic, the whole partition stands still (**13.24**).

| | JSON | Avro | Protobuf |
| --- | --- | --- | --- |
| Form | Text | Binary | Binary |
| Contract | Not required | A JSON schema, fields matched by name | A `.proto` file, fields matched by **number** |
| You rename a field | Old consumers read null | **You must add `aliases`**. Avro matches by name, so a new name is a new field | No problem, as long as **the number stays the same** |
| You change the number or the order | There are no numbers | The order may change, because names are matched | A new number means you read the wrong field |
| You read without a schema | You can still read the JSON | You cannot read it | You see numbers and raw values, no names or types |
| Good for | Public REST, logs people read | Kafka topics with many versions | gRPC and Kafka topics |

🧪 **The same seat-hold event.**

```json
{"sagaId":"saga-An","seatId":"A1","price":150000}
```

The JSON message has about 50 bytes, and it grows with every new field, because the names travel with it. The Avro message has only the three values, plus 5 bytes for the number of the schema. The name `sagaId` is in the registry, not on the topic.

Now change `price` from a number to text. In JSON, the producer can send it, and the **old consumer** breaks (or quietly converts it, this depends on the library). In Avro, the registry says no, and nothing is sent.

**What to learn next.**

- Schema-first or code-first: do you write the schema and create the classes, or the other way round? For Kafka, choose schema-first, so that several languages can use it.
- The key and the value are written separately. The key is usually a short text (`A1`) that chooses the partition. The value is Avro.
- Compression (`compression.type`) happens in the producer, on the whole batch. See **13.15**.
- Schema Registry and the rules BACKWARD/FORWARD/FULL: **13.22**. Without a registry you would have to put the schema into every message, and nobody would check it.

🎤 **Q: Why not JSON for every topic?** "JSON is good where people or other companies read it. But our own topics keep messages for days, and our services are deployed at different times. I want a schema there. JSON cannot stop a producer that changes the type of a field. Avro stops it when the schema is registered."

### 13.22 Avro schemas and Schema Registry

**The problem.** An Avro message has no field names, so you need the schema to read it. If you put the schema into every message, it would be longer than the data. And nobody would stop a new schema that breaks the consumers. At the same time, old messages stay on the topic for days, sometimes for ever. Today's consumer must still read last week's messages.

**The idea: a Schema Registry.** It is a small service (from Confluent, or for example Apicurio). It keeps every schema once and gives it a number, the **schema id**. A message carries only this number. When a producer brings a new schema, the registry checks that it fits the old one. If not, the producer cannot send. The consumer looks up the number, remembers the schema, and reads the message.

**What you gain.**

- You can deploy producers and consumers at different times.
- Old messages stay readable, because an old number never changes its meaning.
- Two topics with the same schema share one number.

The price: you now depend on the registry, but only at two moments. When somebody **registers a new schema**, and when a consumer **sees a number for the first time**. For numbers it already knows, everything works even if the registry is down. So run several registry servers, and keep the schemas safe (Confluent keeps them in the topic `_schemas`).

**How it works.**

You write a schema in JSON. Two schemas work together when you read: the **writer schema** (how it was written) and the **reader schema** (what your code expects). Avro matches their fields **by name**.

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

The rules (in the Avro specification they are called Schema Resolution):

- The message has a field your code does not know: it is skipped. So an old consumer can read new messages.
- Your code wants a field that the message does not have: the default is used. No default? Error. This is how a new consumer reads old messages.
- An `int` can be read as `long`, `float` or `double`. A `string` cannot be read as `long`.
- A new value in an enum: the reader needs a default, or the unknown value is an error.

On the topic, each message starts with a very short header from the Confluent serializer. (Avro also has a file format for many records. Kafka does not use it, because here each message needs its own schema number.)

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

In the registry, each topic has a name for its schemas, the **subject**. For the topic `seat-events`, the value uses `seat-events-value` and the key uses `seat-events-key` (this rule is called `TopicNameStrategy`). Do not change the rule later. The producer would look in the wrong place, or the consumers would not find the schema.

**The check** happens when you register a schema, not when you read a message. The default rule is **BACKWARD**.

| Mode | What can be read | What is allowed | Who upgrades first |
| --- | --- | --- | --- |
| BACKWARD | New code reads old data | Add a field with a default. Delete a field | Consumers, then producers |
| FORWARD | Old code reads new data | Add a field. Delete a field only if it has a default | Producers, then consumers |
| FULL | Both directions | Add a field with a default. Delete a field only if it has a default | Any order is fine |
| *_TRANSITIVE | Checked against all old versions, not only the last one | Same rules, more strict | Same as the rule above |
| NONE | Nobody checks | Everything, even a new type | You must plan every deploy by hand |

🧪 **An example.** v1 has no `currency`. v2 adds `currency`, but forgets the default. A new consumer reads a message from last week. What is the currency? It cannot know. So the registry refuses v2. Now add `"default": "VND"`. Old messages are read as `VND`. And old consumers simply skip the new field. Now it works in both directions (FULL).

With BACKWARD, deploy in this order:

```
 1. The registry accepts schema v2 (with a default)  ← if you forgot the default, it stops here, safely
 2. Upgrade all consumers to code that can read v2
 3. Upgrade producers to start writing v2
 Why must consumers upgrade FIRST when the mode is BACKWARD?
  - ADDING a field: old consumers can still read, because an Avro reader always skips unknown fields.
  - DELETING a field without a default: BACKWARD allows it, but old consumers break because the field is missing.
 BACKWARD does not check that second direction, so upgrading consumers first is the order that is safe for every change.
```

⚠️ With `NONE`, somebody changes `price` from long to string, and **every consumer breaks at once** (**13.24**). The first byte also helps you: in an Avro message it is always `0x00`. If a producer sends plain JSON by mistake, the consumer sees another byte and reports an error on the very first message.

**What to learn next.**

- The part "Schema Resolution" in the Avro specification: all rules about defaults and types.
- Protobuf: every field has a number. Mark old numbers as `reserved`, and never use them again.
- The topic `_schemas`, and why you must not delete a schema while old messages still use its number.
- Other naming rules than `TopicNameStrategy`, for a topic that carries several kinds of event.
- Log compaction (**13.14**): if a message stays for ever, its schema must stay for ever too.

🎤 **Q: Why not put the schema in every message?** "It would be longer than the data. The registry keeps it once, and each message needs only 5 more bytes. And the registry checks each new schema. Nobody can do that when the schema sits inside the message."

🎤 **Q: You add a field. Who is deployed first?** "It depends on the rule. BACKWARD: consumers first. FORWARD: producers first. If messages stay for a long time and two teams deploy separately, I use FULL, and every new field gets a default."

### 13.23 Three layers of idempotency

**The problem.** You send a request and get no answer. Did it arrive? You cannot know. If you do not send it again, the work may be lost. If you do, it may be done twice: two seats taken, two payments, two emails. And there is no single switch for "exactly once" from the customer's button to the database. Each part of the way has its own kind of double.

**Why three layers?** There are three ways to get a double. The Kafka producer sends a batch again. The consumer reads a message again. The customer clicks again. `enable.idempotence=true` does not help against a second click. An `Idempotency-Key` does not help when Kafka brings a message twice. So in an interview, do not just say "it is idempotent". Say **where** you write the key down.

**With all three layers:**

- One customer, one click or five, one order.
- A batch that is sent again is not written twice.
- An event that is read again does not take a second seat.

What this does not solve: two **different** customers want the same seat. For that you need `WHERE remaining > 0` (**15.4c**).

**How it works.**

| Layer | Stops | Does not stop |
| --- | --- | --- |
| `enable.idempotence=true` | The producer sends a batch again, and the broker writes it twice | The app dies and does the work again. Two HTTP requests |
| Inbox `processed_events` | A message comes again, because its offset was not committed | Two different `sagaId`s |
| `Idempotency-Key` | The client or gateway sends a `POST` again | Messages from Kafka |

**Layer 1, the producer** (KIP-98, since Kafka 0.11). When it starts, the producer gets a number, the **producer id**. It also counts its batches (**sequence number**). The Leader remembers the last count. If the same count comes again, it is a double.

```
 Producer (id=42)                                     Leader partition seat-0
    │ batch seq=0        SeatReserved An ─────────────▶ writes offset 10, remembers seq 0
    │ batch seq=1        SeatReserved Binh────────────▶ timeout, the producer sees no ack
    │ batch seq=1 is sent again ──────────────▶ seq 1 already there → returns success, does not append
    │ batch seq=3 while 2 has not arrived ▶ rejected (there is a gap, batch 2 may be lost)
```

This promises: **for one running producer and one partition, no doubles and the right order**. The broker remembers only the last few batches. So the client sends at most 5 requests at a time on one connection, and `acks` must be `all`.

`transactional.id` is a fixed name that you choose. It stays the same after a restart. When a new process comes with this name, it gets a higher number (**epoch**), and the broker no longer listens to the old process (a **zombie**). Without `transactional.id`, a restarted producer gets a new producer id. Then the broker cannot see that this is the same work again.

**Layer 2, the consumer.** You finish the work and crash before `commitSync`. The message comes again. So write its id into an **inbox table, in the same transaction** as the real change.

```sql
BEGIN;
INSERT INTO processed_events(event_id) VALUES ('saga-An:reserve');
-- duplicate key: roll back, treat as already processed, do not send to dead letter
UPDATE seat
SET remaining = remaining - 1, holder = 'saga-An'
WHERE id = 'A1' AND remaining > 0;
COMMIT;
```

Crash after `COMMIT`: the second `INSERT` finds the id, fails, and rolls back. The seats do not change. Crash before `COMMIT`: nothing was saved, neither the id nor the seat. So doing it again is right.

⚠️ A call to the outside (a payment API) is not in your transaction. If you call it and crash before you write the inbox, it is called twice. Safe order: first save the inbox and your data in one transaction. Then make the call, with its own idempotency key.

**Layer 3, HTTP.** Every `POST /bookings` makes a new booking. So the client creates an `Idempotency-Key` and sends **the same key** when it tries again. The server stores the key, a hash of the request, and the answer.

```
 Attempt 1  key=8f2c  body= seat A1    → key not seen → hold seat → store 201 + body
 Attempt 2  key=8f2c  body= seat A1       → return the stored 201, hold no more seats
 Attempt 3  key=8f2c  body= seat B2       → 422, same key but a different intention
 Two parallel requests with the same key  → one transaction wins the unique key, the other waits or reads the row in progress
```

"Look if the key is there, then insert it" is still two steps, and two requests can do it together. Only a **unique constraint** really decides. See **21.4**.

🧪 **One ticket, three chances for a double.**

1. The server created An's order, but the app got no answer. It sends the same `Idempotency-Key` again. The server returns the order that exists.
2. The producer sent a batch, the broker wrote it, but the answer was lost. It sends the batch again with the same number. The log still has one record.
3. The consumer handled `PaymentSucceeded`, saved it, and died before the offset commit. The next time it finds `payment-123` in the inbox and skips it.

**What to learn next.**

- At-most-once, at-least-once, exactly-once. Kafka's exactly-once (**13.17**) works only inside Kafka. A database still needs the inbox.
- The two generals problem in **30.1**: over a network you can never be sure that a message arrived. So you send again, and make the work idempotent.
- Zombies and epochs: when do you need `transactional.id`?
- If idempotence is off and `max.in.flight.requests.per.connection` is above 1, a retry can mix up the order. With idempotence on, keep it at 5 or less.

🎤 **Q: The producer is idempotent. Does the consumer still have to watch for doubles?** "Yes. The producer only makes sure that one message is not written twice. If the consumer crashes before the commit, it reads the same message again. Only the inbox stops that."

### 13.24 Poison messages and Dead Letter topics

**The problem.** A consumer reads one message after the other. If it cannot get past one message, everything behind it waits. Kafka has no dead letter queue of its own. A broken message (wrong schema, a null, a bug that always fails on it) comes back again and again. More consumers do not help, because only one of them reads this partition (**13.6**).

**What can you do with a bad message?** Ignore the error and commit: the work is lost, and you have nothing to look at. Wait and try for ever: the consumer stops calling `poll`, passes `max.poll.interval.ms`, and Kafka thinks it is dead. The good way: **is it a short problem? Try a few times. Is the message itself broken? Move it to another topic and go on.**

**What a dead letter topic (DLT) gives you.**

- The partition keeps moving. One bad message does not stop the rest.
- The bad message is still there, on `orders-dlt`, with its offset and its error. You can fix it and send it again. (Spring Kafka now uses the name `<topic>-dlt`. Older versions used `<topic>.DLT`.)
- Sending it again is safe, if the consumer has an inbox (**13.23**).

A DLT does not repair anything by itself. If nobody watches it, messages just disappear there. So set an alert, like you do for 5xx errors.

**How it works.**

A **poison pill** is a message that **fails every time**, because the message itself is the problem. A DB timeout is different: next time it may work.

```
 Partition 0
  offset 41          processed, can be committed
  offset 42  Avro does not match the schema  ← deserializer fails, listener never ran
  offset 43..45          not delivered until 42 is stepped past
```

If the message cannot even be read (deserialized), the error comes **before** your method. Then the consumer goes back to the same message again and again. Spring has `ErrorHandlingDeserializer` for this: it catches the error and hands it to the error handler, which can move the message to the DLT.

In your own code, separate two kinds of error:

| Error | Example | What to do |
| --- | --- | --- |
| Will go away | No free DB connection, `NOT_LEADER` during an election | Wait longer each time, plus a random bit (**15.14**), and stop after some tries |
| Will never go away | Wrong schema, no `seatId`, a NullPointerException (NPE) on this message | Try a few times to be sure, then DLT |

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

While the handler waits and tries again, the consumer is busy, and it can pass `max.poll.interval.ms`. If you need many tries, use a **retry topic**. Send the message to `orders-retry-1000`. Another consumer reads it after 1 second. The first consumer goes on at once. It is the picture in **13.16**.

`DeadLetterPublishingRecoverer` also writes down where the message came from and what went wrong:

- `kafka_dlt-original-topic`, `kafka_dlt-original-partition`, `kafka_dlt-original-offset`
- `kafka_dlt-exception-fqcn`, `kafka_dlt-exception-message`

To send it again: fix the message and write it back to the first topic with **the same key** (`seatId`). Then it lands in the same partition. If the inbox already knows it, it is skipped.

```
 orders ──▶ listener ── OK ──▶ commit
              │ permanent error
              ▼
          orders-dlt
              │ a person fixes it, or the producer resends
              ▼
          orders, key = A1
```

⚠️ What if you cannot write to the DLT, because Kafka itself is down? Then do not commit the offset, or the message is lost. Try again when Kafka is back.

**What to learn next.**

- `max.poll.interval.ms` and `max.poll.records`: they decide how long you may work on one batch.
- Head-of-line blocking: one slow person at the front makes the whole line wait.
- Retry topics, when you must wait longer than one poll.
- Sending messages again safely (**13.23**): without an inbox, you take a second seat.
- SQS is different. It has its own DLQ: after N tries the message goes there by itself. In Kafka your app must do it.

🎤 **Q: How do you know it is a poison pill, and not a short problem?** "A short problem is gone at the next try. With a poison pill, the log shows the same offset again and again, and the lag grows on one partition only. I move the message to the DLT and commit. More consumers would not help."

### 13.25 Updates and further notes

**What changed in Kafka 4.x?**

| Topic | Before | Kafka 4.x |
| --- | --- | --- |
| Metadata | ZooKeeper or KRaft | **KRaft only** |
| Rebalance | A consumer makes the plan (classic) | The broker makes it (**KIP-848**). Turn it on with `group.protocol=consumer` |
| Queues | Only 1 consumer of a group reads a partition | **Share groups** (KIP-932, ready for production in **4.2**): several consumers read one partition, and each message gets its own ack |
| `linger.ms` | 0 | 5 |
| Java | Broker 11+ | **Broker 17+**, client 11+ |

**When do you use a share group?** When each message is a separate job, the order does not matter, and the work is slow. If you need the order for each key, use a normal consumer group.

**Kafka's "exactly once" is true only inside Kafka** (read, work, write back to Kafka). As soon as you touch a database or another API, you must make that part idempotent yourself.

### 13.26 Kafka Streams in brief

Kafka Streams is a **library** in your own app, not another cluster. It reads topics, works on the data, and writes topics. This example counts the bookings of each flight per minute:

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
| **State store** | Memory on this machine for counting and joining. A copy is in a **changelog topic**, so another instance can build it again |
| **Window** | A piece of time. **Grace** = how late an event may still come |

- You can join two topics only if they have **the same key and the same number of partitions**. If not, the data must first be written again with another key.
- `processing.guarantee=exactly_once_v2` makes reading, counting and writing one transaction, **inside Kafka** (13.17). A call to another API is not part of it.
- "Read a message, save it in a database" does not need Streams. A normal consumer is easier. Use Streams to count, join and work with time windows. For bigger things there is Apache Flink.

### 13.27 RabbitMQ in brief

```
 producer ─▶ exchange ──(binding: order.paid)──▶ queue "email"   ─▶ consumer ─▶ ack → deleted
                     └──(binding: order.*)─────▶ queue "audit"   ─▶ consumer
 direct = exact key · topic = pattern · fanout = every queue
```

1. **Publisher confirms:** the broker tells you "I have it". Without this you do not know. ⚠️ A message that fits no queue is confirmed **and thrown away**, unless you send it with `mandatory`.
2. **Quorum queue:** the queue has copies on several servers (Raft). Use it for data you must not lose.
3. **Manual ack:** say "done" only after the work is done. If the consumer dies before, the message comes again. So the work must be idempotent.
4. **Prefetch:** how many messages one consumer may take before it says "done". Without a limit, one slow consumer can take them all.
5. **Dead letter exchange:** where bad messages go. Since RabbitMQ 4.0, a quorum queue stops after 20 tries, and **throws the message away** if you have no dead letter exchange.

🎤 **Kafka or RabbitMQ?** "A list of jobs that are done once and forgotten: RabbitMQ or SQS. A history that several teams read, each at its own speed, and maybe again next month: Kafka."
