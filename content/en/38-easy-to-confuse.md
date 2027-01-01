---
number: 38
title: "Points that are easy to confuse"
part: H
core: "Places where the original text was unclear or easy to misread."
ideas: []
quiz: []
sources: []
---

The points that are **easy to misunderstand** are recorded here (rather than quietly picking one side and hiding the other):

1. **Optimistic or Pessimistic for Flight?**
   - Section 10.3 suggests Flight → Optimistic (hundreds of seats per flight, rare conflicts); section 17.7 uses Optimistic **per specific seat**.
   - Section 17.12 (multi-leg, counting stock by tier) chooses **Pessimistic**, because Optimistic would retry the whole transaction.
   - → No contradiction, just a different **level of detail**: specific seats → Optimistic; multi-leg counters → Pessimistic/a conditional UPDATE. In an interview, **say which level you are at**.
2. **The title of 15.4b** in the original ("Distributed lock & at the boundary") did not match its content (Orchestration vs Choreography) → renamed.
3. **Section 22 (Rate Limiter)** had no API or estimates in the original → added at the end of section 22.
4. **Sections 18 (Hotel) & 19 (Parking)** say "like Flight" in many places: read Flight (17) first.
5. **Partition vs Sharding** appears in both 12.3 and 20.3 (the same idea); both are kept because the context differs.
6. **How stable are KRaft / ZGC:** KRaft has been production-ready since Kafka 3.3 and is the **only** mode since 4.0; ZGC has been production-ready since Java 15, with only the generational version left since Java 24. In an interview, mention the version.
