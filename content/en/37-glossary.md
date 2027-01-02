---
number: 37
title: "Quick glossary"
core: "Look up a term quickly before the interview."
ideas: []
quiz: []
sources: []
---

| Term | Short explanation |
| --- | --- |
| **TOCTOU** | Time-Of-Check to Time-Of-Use: you look, then you act, and somebody changed it in between |
| **CAS** | Compare-And-Swap: one CPU step that says "change it only if it is still what I think" |
| **MVCC** | Multi-Version Concurrency Control: the DB keeps several versions of a row, so readers and writers do not stop each other |
| **WAL** | Write-Ahead Log: the DB writes into its diary first, and only then says "saved" |
| **ISR** | In-Sync Replicas (Kafka): the copies that are up to date |
| **HW** | High Watermark (Kafka): the point that all copies in the ISR have reached. Consumers read only up to there |
| **CDC** | Change Data Capture: read the changes from the log of the DB (WAL) and send them on |
| **Outbox** | Save the event in a table, in the same transaction as the data. Send it later |
| **Saga** | Many small transactions, and an undo step for each |
| **2PC** | Two-Phase Commit: first everybody says "ready", then all commit together (JTA/XA) |
| **DLQ** | Dead Letter Queue: the place for messages that always fail |
| **Bulkhead** | Each partner gets its own pool, so one problem does not reach the others |
| **Backpressure** | "Slow down, I have too much work" |
| **Noisy neighbour** | One service takes too much of something shared, and the others get slow |
| **Fail-open / Fail-closed** | The guard is broken: let everybody in (keep working), or let nobody in (stay safe) |
| **Jitter** | A small random bit, so that not everything happens at the same moment |
| **Pinning** | A virtual thread is stuck on its real thread (because of native code; on JDK 21–23 also because of `synchronized`) |
| **PECS** | Producer Extends, Consumer Super: `extends` to take out, `super` to put in (generics) |
| **DDD / Bounded Context** | Build the software around the business / the area in which a word has one clear meaning |
| **Idempotent** | Do it once or ten times: the same result |
| **Eventual consistency** | The copies are not the same right now, but soon they will be |
| **Hot key** | One key that everybody wants |
| **Partition pruning** | The DB skips the partitions that cannot have your rows |
| **SPOF** | Single Point of Failure: this one part breaks, and everything stops |
| **CTE** | Common Table Expression: a named subquery (`WITH …`); the recursive form walks trees |
| **Window function** | Computes over neighbouring rows and keeps every row (`ROW_NUMBER`, `LAG`) |
| **Expand–contract** | Change a table in small steps, so that the old and the new app both work |
| **Quorum** | Enough copies have said yes. With `R + W > N` a read always meets the newest write |
| **Inverted index** | Word → list of documents that contain it (Elasticsearch, full-text search) |
| **Fan-out** | One event that leads to many writes or messages |
| **Fencing token** | A number that increases with each lock, so an old lock holder is refused |
| **Presigned URL** | A short-lived link that allows one operation on one object |
| **p99** | 99% of requests are at least this fast; 1% are slower |
| **Cardinality** | How many different values there are. Too many in a metric label is dangerous |
| **Burn rate** | How many times faster than allowed the error budget is used |
| **RPO / RTO** | How much data may be lost / how long the system may be down |
| **IaC** | Infrastructure as Code: servers and networks described in files |
| **Feature flag** | A switch that turns a feature on or off without a deploy |
| **RLS** | Row-Level Security: the database itself filters the rows a role may see |
| **RAG** | Retrieval-Augmented Generation: search first, then let the model answer |
| **Embedding** | A list of numbers that stands for the meaning of a text. Similar texts have similar numbers |
