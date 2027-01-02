---
number: 2
title: Garbage Collection (GC)
core: "The GC keeps whatever is still reachable from the GC Roots and clears the rest; choosing a GC means choosing between throughput, pause time and memory."
ideas:
- "Most objects die young, so the heap is split into **Young** (collected often, cheap) and **Old** (collected rarely, expensive)."
- "A **memory leak in Java** is an object you no longer need that can still be reached from a GC Root."
- "**G1** is the balanced choice; **ZGC / Shenandoah** give very short pauses; **Parallel** suits batch work that needs throughput."
- "Measure with GC logs before touching flags. Most GC problems are really **code that allocates too much**, or a leak."
quiz:
- q: "What counts as a GC Root?"
  a: "Local variables on the stacks of live threads, static variables of loaded classes, JNI references, and monitors currently held."
- q: "Why are two objects that reference each other still collected?"
  a: "Java's GC looks at reachability from the GC Roots; it does not count references. With no path from a root, the whole cycle is garbage."
- q: "Which G1 phases still stop the app?"
  a: "Evacuation (copying live objects to new regions) in Young and Mixed GCs, plus Initial Mark, Remark and part of Cleanup. Only concurrent marking runs alongside the app."
- q: "When should you choose ZGC?"
  a: "When you need pauses under 1ms or have a very large heap, and accept extra CPU and spare memory."
sources:
- title: HotSpot GC Tuning Guide
  url: https://docs.oracle.com/en/java/javase/25/gctuning/
- title: 'JEP 439: Generational ZGC'
  url: https://openjdk.org/jeps/439
- title: 'JEP 521: Generational Shenandoah'
  url: https://openjdk.org/jeps/521
- title: "JEP 523: G1 as the default in all environments"
  url: https://openjdk.org/jeps/523
---

### 2.1 The life of an object

```
Eden → (Minor GC) → Survivor S0/S1 → (old enough) → Old Gen → (Major/Full GC when Old is full)
```

**Step by step:**

1. A new object is born in **Eden**.
2. When Eden is full → **Minor GC**: live objects move to a **Survivor** space; dead ones are removed.
3. **S0 and S1 alternate** as *From* and *To*: on each Minor GC, survivors are copied from From to To and their **age goes up by 1**.
4. When the age passes the threshold (**15** by default, set with `-XX:MaxTenuringThreshold`) → the object is **promoted to Old Gen**.
5. When **Old is full** → **Major / Full GC** (more expensive, less frequent).

💡 **The underlying idea (generational hypothesis):** "most objects die very young". An HTTP request, for instance, creates thousands of temporary objects and drops them all when it ends. So cleaning only Young, often and cheaply, beats cleaning the whole heap.

🧪 **Concrete examples:**

- A request creates a `List<Dto>` of 1000 elements → the request ends and the **whole list dies in Eden** → the Minor GC clears it very cheaply.
- A `Map` cache holds data long term → survives many Minor GCs → moves to **Old**.

**Telling them apart:**

- **Minor GC:** cleans only Young; frequent; fast.
- **Major/Full GC:** cleans Old (Full = the whole heap); less frequent but costlier, and prone to long pauses.
- G1 has **Mixed GC** (cleans Young + some Old regions), so the Minor/Major line is blurrier.

### 2.2 Types of GC

| GC | Characteristics | Use when |
| --- | --- | --- |
| **Serial** (`-XX:+UseSerialGC`) | 1 thread, **stop-the-world** (pauses the app while cleaning). Before JDK 27, the JVM **picked Serial by itself** on a machine/container with only 1 CPU or under 1792 MB of RAM | Small apps, single-core machines |
| **Parallel** (`UseParallelGC`, default in Java 8) | Several cleaning threads, still stop-the-world, favours **throughput** (total work per second) | Batch jobs that do not care about long pauses |
| **G1** (`UseG1GC`, default since Java 9) | Splits the heap into many **regions**; cleans **the regions with the most garbage first** (*Garbage First*); **marking** runs concurrently with the app, while **copying objects (evacuation) is still stop-the-world**; tune pauses with `MaxGCPauseMillis` | General-purpose servers (a sensible default) |
| **ZGC** (production since Java 15) | Pauses **under 1ms** **no matter how big the heap is**; uses *colored pointers* + *load barriers*; costs more CPU. The **generational** version arrived in Java 21, became the default in 23, and is the only mode since 24 | Latency-critical work (trading, games), heaps of hundreds of GB |

**More on G1:**

- **IHOP** (*Initiating Heap Occupancy Percent*, starting at **45%**): when the **Old area** reaches this threshold (as a share of the total heap), G1 starts a **concurrent marking** cycle early, to finish before space runs out. Since Java 9, G1 **adjusts** the threshold itself (Adaptive IHOP); 45% is only the initial value.
- You set a target with `-XX:MaxGCPauseMillis=200`, and G1 tries to pick just enough regions to keep pauses ≤ 200ms (a goal, not a guarantee).

💡 **Quick pick:** not sure → G1. Need extremely short pauses → ZGC. Nightly batch → Parallel.

### 2.3 Diagnosing a memory leak vs GC pressure

Two problems with similar symptoms but very different causes:

| | Memory leak | GC pressure |
| --- | --- | --- |
| Symptom | The heap **keeps growing** and **does not drop** after a Full GC | Minor GCs are **very frequent**, high CPU spent on GC |
| Cause | Objects are **still referenced** (cannot be cleaned) | **High allocation rate**: too many short-lived objects |
| Heap graph | A **rising staircase** | A dense **sawtooth** that returns to the same level |

**A practical diagnosis, step by step:**

1. **CloudWatch Container Insights**: look at the pod's memory trend (steady rise or fluctuation).
2. **Export a JFR recording** (Java Flight Recorder) → open it in **JMC** and check *Allocation by Class*, *Old Object Sample* and *GC pause*.
3. In parallel, use **AppDynamics** to watch Old / Survivor / Young usage.
4. To find *who is holding the objects*: take a **heap dump** (`jmap -dump`, or automatically with `-XX:+HeapDumpOnOutOfMemoryError`) and open it in **Eclipse MAT** (see **Dominator Tree**, **Leak Suspects**, **GC roots**).

**Common causes of leaks (with examples):**

1. **A static collection / cache with no eviction**

```java
public class UserCache {
    private static final Map<Long, User> CACHE = new HashMap<>(); // only ever added to, never removed
    public static void put(User u) { CACHE.put(u.getId(), u); }  // → grows forever
}
```

✅ Fix: use a bounded cache with a TTL (Caffeine, Guava).

⚠️ Do **not** swap in a `WeakHashMap` for this example: it holds its **keys** by weak reference, so a `Long` key that nothing else references disappears at the next GC and the cache is almost always empty. `WeakHashMap` only fits when you want to attach extra data to the lifetime of the key object itself.

2. **A `ThreadLocal` without `remove()` in a thread pool**

```java
private static final ThreadLocal<UserContext> CTX = new ThreadLocal<>();
// Pool threads live a very long time → the value you set is kept alive
try { CTX.set(ctx); handle(); }
finally { CTX.remove(); }   // ✅ cleanup is mandatory
```

3. **Resources without `close()`** (connections, streams) → use try-with-resources.
4. **Listeners never unsubscribed** → the publisher keeps references to them forever.
5. **An inner class holding a reference to its outer class** → the outer object is never freed.

**Ways to reduce GC pressure:**

- Tune `-Xmx`. With Parallel/Serial you can also adjust `-XX:NewRatio` (the Old:Young ratio). With **G1, do not** fix `-Xmn`/`NewRatio`: G1 resizes Young itself to meet the pause target, and a fixed size takes that away.
- Use `StringBuilder` instead of concatenating `String`s in a loop.
- Avoid **boxing** (`Integer` ↔ `int`) in hot loops.
- **Reuse objects** only when they are **expensive to create** (large buffers, connections, threads). Just create small short-lived objects: they die in Eden, which is very cheap, while hand-written object pools tend to cause leaks and bugs.

**JFR vs heap dump:**

- **JFR:** like a "dashcam", it records **over time** (you see the allocation pattern) with low overhead (~1–2%).
- **Heap dump:** like a "photo" of **one moment**; it shows *who is holding memory right then* but not how things got there.

🎤 **Sample answer:** "I tell a leak from pressure by the heap graph after a Full GC. If the floor keeps rising it is a leak, so I take a heap dump and look at the Dominator Tree in MAT. If the floor is stable but Minor GCs are frequent, it is allocation pressure, so I use JFR's Allocation by Class to find where too many objects are created."

### 2.4 📊 How objects move through Young / Old

```
Step 1: new objects go to Eden
   Eden [a b c d e ......]           S0 [      ]   S1 [      ]   Old [         ]

Step 2: Eden full → Minor GC. Live: a, c.         Dead: b, d, e. Copy live ones to S0, age=1
   Eden [..............]             S0 [a1 c1 ]   S1 [      ]   Old [         ]

Step 3: Eden full again         → Minor GC. Live: c, f (a is dead). Copy from Eden+S0 to S1, age+1
   Eden [..............]             S0 [      ]   S1 [c2 f1 ]   Old [         ]

Step N: c is old enough (15) → moves to Old
   Eden [..............]             S0 [      ]   S1 [ ...  ]   Old [c  ...   ]

Old full → Major/Full GC (slow, may pause for long)
```

💡 During every Minor GC, **one of S0/S1 is always empty** (acting as "To" and receiving the survivors).

### 2.5 📊 G1: the heap is split into regions

```
┌────┬────┬────┬────┬────┬────┬────┬────┐
│ E  │ E  │ S  │ O  │ O  │ E  │ H  │ H  │   E = Eden   S = Survivor
├────┼────┼────┼────┼────┼────┼────┼────┤   O = Old    H = Humongous (a very large object)
│ O  │ E  │ O  │ ·  │ O  │ S  │ ·  │ E  │   · = empty region
└────┴────┴────┴────┴────┴────┴────┴────┘
G1 does not clean the whole heap at once. It scores each region (which has the most garbage)
and cleans only some regions, so that the pause ≤ MaxGCPauseMillis.
```

**G1's cycle:** Young GC (frequent) → Old reaches IHOP (45% of the heap at first) → **concurrent marking** (alongside the app) → **Mixed GC** (cleans Young + a few garbage-heavy Old regions) → repeat.

### 2.6 📊 Spotting a leak or pressure from the heap graph

```
LEAK (the floor after each GC keeps rising → until it ends in OOM)
heap
 ▲                                               /\    ← OOM
 │                              /\       /\     /  \
 │                  /\    /\   /  \     /    \_/
 │      /\    /\   /  \  /  \_/       \/
 │ /\  /  \  /  \_/    \/
 │/  \/    \/
 └────────────────────────────────────────────────▶ time
   (the sawtooth floor rises)

PRESSURE (stable floor, dense sawtooth → many Minor GCs, high CPU)
heap
 ▲ /\/\/\/\/\/\/\/\/\/\/\/\/\/\/\/\/\/\/\/\
 │/                                               (the floor always returns to the same level)
 └────────────────────────────────────────────────▶ time
```

### 2.7 Going further: how does the GC know an object is "dead"? (GC Roots)

```
GC Roots (starting points)               Heap
┌─────────────────────────────┐
│ local variables on the stack│──▶ A ──▶ B ──▶ C        ← still a path from a root = ALIVE
│ static variables            │──▶ D
│ running threads             │
│ JNI references              │          E ──▶ F        ← no path from a root = DEAD
└─────────────────────────────┘                           (even if E, F reference each other)
```

- Java **does not count references**; it starts from the roots and **marks** everything it can reach (*mark*); the rest is cleaned. So a **reference cycle** (E ↔ F) **does not leak** if no root leads to it.
- **A leak in Java = an object that still has a path from a root but that the app no longer uses** (e.g. sitting in a static `Map`).

**Three steps in some GCs:** *Mark* (mark the living) → *Sweep* (remove the dead) → *Compact* (pack the living together to fight fragmentation). A copying GC (as in Young) merges sweep and compact by **copying live objects to a new area**.

### 2.8 Going further: the 4 reference types

| Type | When it is collected | Used for |
| --- | --- | --- |
| **Strong** (`A a = new A()`) | Never while still referenced | The default |
| **Soft** | Only when **RAM is running low** | Memory-sensitive caches |
| **Weak** | At the **next GC** if there is no strong reference | `WeakHashMap`, avoiding listener leaks |
| **Phantom** | Does not keep the object alive; placed in a `ReferenceQueue` once the object is unreachable (for cleanup) | Cleaner, freeing native resources |

### 2.9 Going further: reading a GC log line quickly (G1)

```
[2.345s][info][gc] GC(12) Pause Young (Normal) (G1 Evacuation Pause) 512M->96M(1024M) 8.123ms
                            │     │                                   │     │   │      └ pause duration
                            │     │                                   │     │   └ current total heap
                            │     │                                   │     └ used AFTER GC
                            │     │                                   └ used BEFORE GC
                            │     └ pause type   └ reason
                            └ GC sequence number
```

- If usage **after GC** keeps rising from one GC to the next → suspect a **leak**. Unusually long pauses → revisit IHOP/`MaxGCPauseMillis`, or consider ZGC.

### 2.10 📊 Choosing a GC

```
Need very short pauses (<1ms) or a huge heap?
├─ Yes ─▶ ZGC
└── No
      ├─ Batch job, only needs high throughput? ─────────▶ Parallel GC
      ├─ Very small app / 1 core? ────────────────────────▶ Serial GC
      └─ Everything else (ordinary web servers) ─────────▶ G1 (default)
```

### 2.11 Updates and further notes

**Shenandoah** is the second low-pause GC alongside ZGC. Its **generational** version is a product feature since Java 25 (JEP 521). Some builds, including Oracle JDK, do not ship Shenandoah.

**G1 is the default in every environment since Java 27** (JEP 523). Before that, containers with 1 CPU or under 1792 MB of RAM silently used Serial GC. To know for certain which GC is running:

```bash
java -XX:+PrintFlagsFinal -version | grep -E "Use(Serial|Parallel|G1|Z)GC"
jcmd <pid> VM.flags
```

**Objects can reach Old before 15 GCs.** 15 is the ceiling for `MaxTenuringThreshold`. The JVM lowers the threshold by itself when Survivor fills up, and if Survivor has no room, objects are pushed straight to Old (premature promotion).
