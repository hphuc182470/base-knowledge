---
number: 38
title: "Points that are easy to confuse"
core: "Places in this book that are easy to misunderstand."
ideas: []
quiz: []
sources: []
---

These points look as if they say two different things. Here is why both are right:

1. **Flight: optimistic or pessimistic?**
   - Section 10.3 says optimistic, because a flight has hundreds of seats and people rarely want the same one. Section 17.7 uses it **for each single seat**.
   - Section 17.12 counts seats by class over several flights and says **pessimistic**, because optimistic would have to do everything again.
   - → Both are right. One seat: optimistic. A counter over several flights: pessimistic, or an UPDATE with a condition. In the interview, **say which of the two you mean**.
2. **Section 15.4b** had the wrong title in the first version ("Distributed lock & at the boundary"). It is about Orchestration and Choreography, so it has a new title.
3. **Section 22 (Rate limiter)** had no API and no numbers in the first version. They are now at the end of section 22.
4. **Hotel (18) and Parking (19)** often say "like Flight". So read Flight (17) first.
5. **Partition and sharding** are in 12.3 and again in 20.3. It is the same idea in two different stories.
6. **Always say the version.** KRaft is ready for production since Kafka 3.3 and is the **only** way since 4.0. ZGC is ready since Java 15, and since Java 24 only the generational one is left.
