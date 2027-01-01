---
number: 37
title: "Quick glossary"
part: H
core: "Look up a term quickly before the interview."
ideas: []
quiz: []
sources: []
---

| Term | Short explanation |
| --- | --- |
| **TOCTOU** | Time-Of-Check to Time-Of-Use: something changed between checking and using (the classic race condition) |
| **CAS** | Compare-And-Swap: an atomic CPU instruction, "change it if the value is as expected, otherwise fail" |
| **MVCC** | Multi-Version Concurrency Control: the DB keeps several versions of a row so reads do not block writes |
| **WAL** | Write-Ahead Log: the log is written to disk before the commit is confirmed (ensures Durability) |
| **ISR** | In-Sync Replicas (Kafka): the replicas keeping up with the Leader |
| **HW** | High Watermark (Kafka): the smallest LEO in the ISR; consumers only read offsets below it |
| **CDC** | Change Data Capture: capturing DB changes (through the WAL) to send them elsewhere |
| **Outbox** | Write the event to a table in the business transaction and publish it later → avoids dual writes |
| **Saga** | A chain of local transactions + compensating transactions in place of ACID across services |
| **2PC** | Two-Phase Commit: Prepare, then Commit/Rollback together (JTA/XA) |
| **DLQ** | Dead Letter Queue: where messages that failed processing go |
| **Bulkhead** | Isolating resources (pools) per dependency so failures do not spread |
| **Backpressure** | A way to tell the sender to slow down when the receiver is overloaded |
| **Noisy neighbour** | 1 tenant/service hogs shared resources and slows the others |
| **Fail-open / Fail-closed** | When the control system breaks: let everything through (favours availability) / block everything (favours safety) |
| **Jitter** | A little randomness added to a TTL/backoff so things do not all happen at once |
| **Pinning** | A virtual thread stuck to its carrier thread (because of a native frame; on JDK 21–23 also because of `synchronized`) |
| **PECS** | Producer Extends, Consumer Super (wildcard generics) |
| **DDD / Bounded Context** | Domain-driven design / the boundary within which a business model applies |
| **Idempotent** | Doing it many times gives the same result as doing it once |
| **Eventual consistency** | Data becomes consistent after some time, not instantly |
| **Hot key** | 1 key that gets far more traffic than the rest |
| **Partition pruning** | The DB skips irrelevant partitions in a query |
| **SPOF** | Single Point of Failure: one part that takes the whole system down when it breaks |
