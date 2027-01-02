---
number: 30
title: "Foundations of distributed systems"
core: "When the network breaks, you must choose: answer now, or answer right. This whole chapter is about living with that choice."
ideas:
- "**CAP** is only about the moment when the network is broken. **PACELC** adds: on a normal day you also choose, between fast and always right."
- "In **Raft** the machines vote, and the **majority** decides. 3 nodes can lose 1. 5 nodes can lose 2."
- "With **consistent hashing**, a new node moves only about `1/N` of the data."
- "The clocks of two machines are **never the same**. Do not use the time to decide what happened first."
quiz:
- q: "A 5-node Raft cluster loses 2 nodes. Can it still write?"
  a: "Yes. 3 of 5 is still a majority. If one more dies, nobody can write."
- q: "What does R + W > N mean?"
  a: "The nodes you read from and the nodes you write to share at least one node. So a read always meets the newest write."
- q: "What does PACELC add to CAP?"
  a: "Even when the network works (Else), you choose: Latency (fast) or Consistency (always right)."
- q: "Does eventual consistency mean \"it may be wrong\"?"
  a: "It means: when nobody writes any more, all copies will soon be the same. Until then, you may read an older value."
sources:
- title: Raft
  url: https://raft.github.io/
- title: 'RFC 9562: UUID'
  url: https://www.rfc-editor.org/rfc/rfc9562
- title: 'Martin Kleppmann: Please stop calling databases CP or AP'
  url: https://martin.kleppmann.com/2015/05/11/please-stop-calling-databases-cp-or-ap.html
---

### 30.1 Why is it hard when there are many machines?

```
 One machine:  call a function ───────────────────────────▶ certain to get a result or an exception
 Several machines: call over the network ────────────▶ possible: ① the request is lost  ② the server finished but the reply is lost
                                                               ③ the server is slow (dead or slow? unknown)        ④ the machines' clocks disagree
```

- **8 things people wrongly believe:** the network never fails. It needs no time. It can carry any amount. It is safe. It never changes. One person looks after it. Sending costs nothing. All parts are the same.
- So always use a **timeout**, make it safe to **try again**, and accept that data is sometimes **a little late**.

🧪 **Two generals:** two armies want to attack together. They send messengers, but a messenger can be caught. Can they ever be 100% sure that both know the time? **No.** The network is the same. So we do not hope for "exactly once". We **answer "got it", send again, and make it safe to do twice**.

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

- The network **will break one day (P)**. Then you **choose**. Keep **C** (always right): you must refuse some requests. Or keep **A** (always answer): the answer may be old.
- **CP (right first):** ZooKeeper, etcd, HBase, Kafka (it refuses a write when `min.insync.replicas` is not reached). **AP (answer first):** Cassandra, DynamoDB (by default), DNS.
- **PACELC:** *if there is a Partition, choose A or C. **Else**, choose **Latency** or **Consistency**.* In simple words: also on a good day, "always right" is **slower**.

🧪 **In the booking problem:** holding a seat needs **C**. When Redis or the DB is not sure, say **no**, or take the slow way. Never "just let them book". **Search** can take **A**: if it is a few seconds old, nobody is hurt.

### 30.3 How fresh is what I read?

| Level | Meaning | Example |
| --- | --- | --- |
| **Strong / Linearizable** | You always read the newest value, as if there were only 1 copy | Money, holding a seat |
| **Read-your-writes** | You always see **your own** last change | After you write, read from the Writer |
| **Monotonic reads** | You never go back in time (after v2 you do not see v1 again) | Always read from the same replica |
| **Eventual** | Some time all copies are the same, but nobody promises when | Search, cache, replicas |

### 30.4 📊 Consistent hashing: add a node and move only a little data

```
 Hash ring (0 .. 2^32−1, joined into a circle):

                 N1 ●
              ╱         ╲
      k3 ·  ╱             ╲  · k1                 A key goes clockwise to the first node it meets:
          ●N4              ● N2              k1 → N2,  k2 → N3,         k3 → N1,  k4 → N4
       k4 · ╲             ╱
             ╲   · k2   ╱
                 ● N3

 Add node N5 between N2 and N3: only keys in the range (N2, N5] move to N5; the rest do NOT change.
 (ordinary hash(key) % N: change N  ⇒ almost EVERY key moves         ⇒ mass cache misses)
 Virtual nodes: each physical node appears at many points on the ring ⇒ the load is spread more evenly.
```

**Who uses it:** Cassandra, DynamoDB, memcached clients, load balancers, caches on several machines.

### 30.5 📊 Raft: how the machines choose a leader

```
 At first: everyone is a FOLLOWER, and each node has a random "election timer".
  F1 ─── times out first ────────────────────────────▶ becomes CANDIDATE (term+1), "asks for votes" from the other nodes
  F2, F3 ◀── receives ────────────── votes for F1 (1 vote per node per term)
  F1 gets a MAJORITY   ────────▶ LEADER ──regular heartbeat───────────▶ F2, F3             (keeps its position)
  Writing data: Client ───────▶ Leader ─▶ copies the log to Followers ─────▶ once a MAJORITY has written ⇒ COMMIT ⇒ reply to the client
  Leader dies ────────▶ Followers receive no more heartbeats ─▶ time out ──────▶ elect again.
```

- You need a **majority (a quorum)**: 3 nodes can lose 1, and 5 nodes can lose 2. That is why people take an **odd** number (3, 5).
- **Who uses it:** etcd (Kubernetes), KRaft (Kafka), Consul. Paxos does the same job but is harder to understand.

### 30.6 📊 Ids from many machines: Snowflake

```
 64 bit:                   | 1 bit | 41 bit timestamp (ms) | 10 bit machine id | 12 bit sequence |
            sign    increases over time                1 id per machine                       0..4095 within one ms
 ⇒ each machine creates IDs itself, with NO call to a central service; IDs increase roughly with time (good for a B-Tree index);
   1 machine creates at most 4096 IDs/ms.  ⚠️ depends on the clock: if it goes backwards ⇒ duplicates are possible ⇒ must be handled.
```

| Way to create IDs | Pros | Cons |
| --- | --- | --- |
| The DB counts up | Simple | Two shards give the same number. Others can see how fast you grow |
| **UUID v4** | Every machine can make one alone | 128 bits and random, so the index is a mess. You cannot sort by time |
| **UUID v7 / ULID** | Starts with the time, so you can sort it. UUID v7 is a standard (RFC 9562, 2024), and PostgreSQL 18 has `uuidv7()` | Everybody can see when it was made |
| **Snowflake** | Goes up, short (64 bits), every machine makes its own | Needs a good clock, and a number for each machine |
| Blocks of numbers | (see section 20.3) | You need a service that hands out the blocks |

### 30.7 📊 Bloom filter: "surely not there" or "maybe there"

```
 A bit array (m bits, all 0 at first) + k hash functions

 add("abc"):   h1→2, h2→5, h3→9          set bits 2,5,9 = 1
 add("xyz"):   h1→5, h2→7, h3→11         set bits 5,7,11 = 1
 bit:  idx       0 1 2 3 4 5 6 7 8 9 10 11
            0 0 1 0 0 1 0 1 0 1  0       1

 contains("abc") → bits 2,5,9 are all 1  ⇒ "MAYBE present"  (can be wrong: false positive)
 contains("hello")→ h→(3,…): bit 3 = 0 ⇒ "DEFINITELY absent"          (never a false negative)
```

- Needs very little RAM and is very fast. You **cannot delete** from it (only from a counting version). Use it for: ids that do not exist (**cache penetration**), pages you have already visited, user names that are taken.

### 30.8 Words you will meet

| Term | In short |
| --- | --- |
| **Quorum** | So many nodes must say yes: the majority (N/2 + 1) |
| **Leader–Follower** | 1 node writes, the others copy it |
| **Gossip protocol** | Each node tells the news to a few others, and soon everybody knows it (Cassandra) |
| **Split-brain** | The network breaks, and 2 groups both think "I am the leader". The data gets broken. A quorum stops this |
| **Heartbeat** | "I am alive", sent again and again |
| **Idempotent** | Do it once or ten times: the same result |
| **Backpressure** | "Slow down, I have too much work" |

### 30.9 Updates and further notes

**You cannot choose "CA".** The network can always break. So you choose CP or AP **for the time when it is broken**. One single database is not "CA". It is just not distributed.

**Why an odd number?** 4 nodes need 3 votes, so they can lose only 1. That is the same as with 3 nodes. The fourth one costs money and helps nothing.

**UUID v7 or v4 as a primary key?** v7 grows with the time, so new rows go to the end of the index. v4 is random, so they go everywhere, and that is slow. But v7 shows when it was made. Do not use it as a secret code.
