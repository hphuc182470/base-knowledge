---
number: 30
title: "Foundations of distributed systems"
part: G
core: "When the network breaks, a distributed system must choose between answering now and answering correctly. Every pattern here is a way of living with that choice."
ideas:
- "**CAP** only speaks about the moment the network breaks; **PACELC** adds that in normal times you still choose between latency and consistency."
- "**Consensus** (Raft) needs a **majority**: 3 nodes survive losing 1, 5 nodes survive losing 2."
- "**Consistent hashing** means that adding or removing a node only moves about `1/N` of the data."
- "The clocks of different machines **do not agree**. Do not use system time to decide the order of events."
quiz:
- q: "A 5-node Raft cluster loses 2 nodes. Can it still write?"
  a: "Yes. 3 out of 5 is a majority. Lose a third node and writes stop."
- q: "What does R + W > N mean?"
  a: "The read set and the write set are sure to share at least one node, so a read reaches the latest write."
- q: "What does PACELC add to CAP?"
  a: "When there is no partition (Else), the system still has to choose between Latency and Consistency."
- q: "Does eventual consistency mean \"it may be wrong\"?"
  a: "It means the replicas will agree once writes stop. Until they do, a reader may see an older version."
sources:
- title: Raft
  url: https://raft.github.io/
- title: 'RFC 9562: UUID'
  url: https://www.rfc-editor.org/rfc/rfc9562
- title: 'Martin Kleppmann: Please stop calling databases CP or AP'
  url: https://martin.kleppmann.com/2015/05/11/please-stop-calling-databases-cp-or-ap.html
---

### 30.1 Why are distributed systems hard?

```
 One machine:  call a function ───────────────────────────▶ certain to get a result or an exception
 Several machines: call over the network ────────────▶ possible: ① the request is lost  ② the server finished but the reply is lost
                                                               ③ the server is slow (dead or slow? unknown)        ④ the machines' clocks disagree
```

- **The 8 classic fallacies:** the network is reliable; latency = 0; bandwidth is infinite; the network is secure; topology never changes; there is only 1 admin; transport cost = 0; the network is homogeneous.
- The design consequence: always have a **timeout** and **idempotent retries**, and accept **eventual consistency**.

🧪 **The Two Generals problem:** sending orders over a channel that can lose messages → it is **impossible** to be 100% sure both received them. That is why we use **idempotency + ack + retry** rather than hoping for an absolute "exactly once".

### 30.2 📊 CAP theorem

```
                 Consistency (C)
                 every node sees the same latest data
                             ▲
                            ╱ ╲
              CA ◀─────────╱   ╲───▶ CP
  (only when the network  ╱     ╲   (network broken: reject some requests
   is NOT broken)        ╱       ╲   to keep the data right)
                 ╱               ╲
   Availability (A) ◀────────────▶ Partition tolerance (P)
   always answers                 keeps running when the network between nodes breaks
                             AP  (network broken: still answers, data may be old)
```

- When the **network breaks (P is unavoidable in practice)**, you **choose**: keep **C** (reject some requests → lose A) or keep **A** (return possibly old data → lose C).
- **CP:** ZooKeeper, etcd, HBase, Kafka (refuses writes when `min.insync.replicas` is not met). **AP:** Cassandra, DynamoDB (by default), DNS.
- **PACELC:** *if there is a Partition, choose A or C; **Else** (normal times) choose **Latency** or **Consistency***. In other words, even with a healthy network, stronger synchronisation → **slower**.

🧪 **Applied to Booking:** holding a seat needs **C** (never sell twice) → when Redis/the DB is uncertain, **reject or fall back slowly** rather than "let them book anyway". **Search**, by contrast, accepts **A** (ES a few seconds out of date is fine).

### 30.3 Consistency models

| Level | Meaning | Example |
| --- | --- | --- |
| **Strong / Linearizable** | Every read sees the latest write, as if there were 1 copy | Ledger, seat holds |
| **Read-your-writes** | You always see what **you just wrote** | Reading from the Writer after writing |
| **Monotonic reads** | Time never "goes backwards" (after v2 you never see v1 again) | Sticky sessions to 1 replica |
| **Eventual** | It will become consistent, with no promised time | Search index, cache, replicas |

### 30.4 📊 Consistent Hashing (splitting data with little reshuffling)

```
 Hash ring (0 .. 2^32−1, joined into a circle):

                 N1 ●
              ╱         ╲
      k3 ·  ╱             ╲  · k1                 A key goes clockwise to the first node it meets:
          ●N4              ● N2              k1 → N2,  k2 → N3,         k3 → N1,  k4 → N4
            ╲             ╱
             ╲   · k2   ╱
                 ● N3

 Add node N5 between N2 and N3: only keys in the range (N2, N5] move to N5; the rest do NOT change.
 (ordinary hash(key) % N: change N  ⇒ almost EVERY key moves         ⇒ mass cache misses)
 Virtual nodes: each physical node appears at many points on the ring ⇒ the load is spread more evenly.
```

**Used in:** Cassandra, DynamoDB, memcached clients, load balancers (hash by key), cache sharding.

### 30.5 📊 Raft (consensus): electing a Leader

```
 At first: everyone is a FOLLOWER, and each node has a random "election timer".
  F1 ─── times out first ────────────────────────────▶ becomes CANDIDATE (term+1), "asks for votes" from the other nodes
  F2, F3 ◀── receives ────────────── votes for F1 (1 vote per node per term)
  F1 gets a MAJORITY   ────────▶ LEADER ──regular heartbeat───────────▶ F2, F3             (keeps its position)
  Writing data: Client ───────▶ Leader ─▶ copies the log to Followers ─────▶ once a MAJORITY has written ⇒ COMMIT ⇒ reply to the client
  Leader dies ────────▶ Followers receive no more heartbeats ─▶ time out ──────▶ elect again.
```

- You need a **majority (quorum)**: 3 nodes survive losing 1; 5 nodes survive losing 2. That is why clusters usually have an **odd** number of nodes (3, 5).
- **Used in:** etcd (K8s), KRaft (Kafka), Consul. Paxos is a harder-to-understand "relative".

### 30.6 📊 Generating distributed IDs: Snowflake

```
 64 bit:                   | 1 bit | 41 bit timestamp (ms) | 10 bit machine id | 12 bit sequence |
            sign    increases over time                1 id per machine                       0..4095 within one ms
 ⇒ each machine creates IDs itself, with NO call to a central service; IDs increase roughly with time (good for a B-Tree index);
   1 machine creates at most 4096 IDs/ms.  ⚠️ depends on the clock: if it goes backwards ⇒ duplicates are possible ⇒ must be handled.
```

| Way to create IDs | Pros | Cons |
| --- | --- | --- |
| DB auto-increment | Simple | Clashes across shards, reveals your growth rate |
| **UUID v4** | No coordination | 128 bits, random ⇒ fragmented index, not sortable by time |
| **UUID v7 / ULID** | Has a time part ⇒ sortable. UUID v7 is a standard (RFC 9562, 2024), and PostgreSQL 18 has `uuidv7()` built in | Reveals the creation time |
| **Snowflake** | Increasing, self-generated, compact (64 bits) | Depends on the clock, needs machine ids assigned |
| Range allocation | (see section 20.3) | Needs a service that hands out ranges |

### 30.7 📊 Bloom Filters (checking "maybe present / definitely absent")

```
 A bit array (m bits, all 0 at first) + k hash functions

 add("abc"):   h1→2, h2→5, h3→9          set bits 2,5,9 = 1
 add("xyz"):   h1→5, h2→7, h3→11         set bits 5,7,11 = 1
 bit:  idx       0 1 2 3 4 5 6 7 8 9 10 11
            0 0 1 0 0 1 0 1 0 1  0       1

 contains("abc") → bits 2,5,9 are all 1  ⇒ "MAYBE present"  (can be wrong: false positive)
 contains("hello")→ h→(3,…): bit 3 = 0 ⇒ "DEFINITELY absent"          (never a false negative)
```

- Very little RAM, very fast. **Cannot delete** (except in counting variants). Used to: stop **cache penetration** (ids that do not exist), check whether a URL has been crawled, check whether a username is taken.

### 30.8 Terms you will meet

| Term | In short |
| --- | --- |
| **Quorum** | The majority of nodes that must agree (N/2 + 1) |
| **Leader–Follower** | 1 node writes, the others copy |
| **Gossip protocol** | Nodes "gossip" their state to a few random nodes → it spreads through the cluster (Cassandra) |
| **Split-brain** | A network break leaves 2 groups each believing it is the Leader → corrupted data; a quorum prevents it |
| **Heartbeat** | A regular "I am alive" signal |
| **Idempotent** | Doing it many times = doing it once |
| **Backpressure** | An overloaded receiver → tells the sender to slow down |

### 30.9 Updates and further notes

**CA is not a real option.** The network can always break, so a distributed system only chooses CP or AP **while the network is broken**. A single-node database is not "CA"; it simply is not distributed.

**Odd numbers of nodes.** 4 nodes need a majority of 3 and still survive losing only 1, just like 3 nodes. The extra even node costs money without adding resilience.

**UUID v7 or v4 as a primary key?** v7 increases with time, so rows go to the end of the index with little fragmentation. v4 is random, so they scatter across the index. In exchange, v7 reveals its creation time, so do not use it as a secret code.
