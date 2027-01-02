---
number: 2
title: Garbage Collection (GC)
core: "The GC keeps every object it can reach from the GC Roots and clears the rest. When you choose a GC, you choose what matters most: total work done, short pauses, or less memory."
ideas:
- "Most objects die young. So the heap has two parts: **Young** is cleaned often and cheaply, **Old** is cleaned rarely and costs more."
- "A **memory leak in Java** is an object you do not need any more, but a GC Root can still reach it."
- "**G1** is good at everything. **ZGC / Shenandoah** stop the app for a very short time. **Parallel** does the most work in total, so it suits batch jobs."
- "Read the GC log before you change any flag. Most \"GC problems\" are really **code that creates too many objects**, or a leak."
quiz:
- q: "What counts as a GC Root?"
  a: "Local variables on the stacks of running threads, static variables of loaded classes, JNI references, and locks that are held right now."
- q: "Why are two objects that reference each other still collected?"
  a: "Java does not count references. It starts from the GC Roots and looks at what it can reach. If no root leads to the two objects, both are garbage."
- q: "Which G1 phases still stop the app?"
  a: "The app stops while G1 copies live objects to new regions (evacuation), in Young and Mixed GCs. It also stops for Initial Mark, Remark and a part of Cleanup. Only concurrent marking runs next to the app."
- q: "When should you choose ZGC?"
  a: "When pauses must be under 1ms, or the heap is very big. You pay with more CPU and some spare memory."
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
2. When Eden is full, a **Minor GC** runs. Live objects move to a **Survivor** space. Dead objects are gone.
3. **S0 and S1 take turns** as *From* and *To*. At each Minor GC, the living objects are copied from From to To, and their **age goes up by 1**.
4. When an object is old enough (**15** by default, `-XX:MaxTenuringThreshold`), it **moves to Old Gen**.
5. When **Old is full**, a **Major / Full GC** runs. It costs more and happens less often.

💡 **The idea behind it:** "most objects die very young" (the generational hypothesis). One HTTP request creates thousands of small objects and throws them all away at the end. So it is cheaper to clean only Young, and do it often, than to clean the whole heap.

🧪 **Concrete examples:**

- A request creates a `List<Dto>` with 1000 elements. The request ends and **the whole list dies in Eden**. The Minor GC clears it almost for free.
- A `Map` used as a cache lives for a long time. It survives many Minor GCs and moves to **Old**.

**Telling them apart:**

- **Minor GC:** cleans only Young. Often, and fast.
- **Major/Full GC:** cleans Old (Full means the whole heap). Not often, but it costs more and can stop the app for a long time.
- G1 also has a **Mixed GC**. It cleans Young and some Old regions together, so the line between Minor and Major is less clear.

### 2.2 Types of GC

| GC | What it is like | Use it when |
| --- | --- | --- |
| **Serial** (`-XX:+UseSerialGC`) | One thread cleans, and the app stops while it cleans (**stop-the-world**). Before JDK 27, the JVM **chose Serial by itself** on a machine with only 1 CPU or under 1792 MB of RAM | Small apps, machines with one core |
| **Parallel** (`UseParallelGC`, default in Java 8) | Many threads clean, and the app still stops. It gets the most work done in total (**throughput**) | Batch jobs, where a long pause is no problem |
| **G1** (`UseG1GC`, default since Java 9) | Cuts the heap into many **regions** and cleans **the ones with the most garbage first** (*Garbage First*). It **marks** while the app runs, but the app **stops while it copies objects** (evacuation). Set the pause you want with `MaxGCPauseMillis` | Normal servers (a good first choice) |
| **ZGC** (production since Java 15) | Stops the app for **less than 1ms**, **even with a huge heap**. It uses *colored pointers* and *load barriers*, and more CPU. The **generational** version came in Java 21, became the default in 23, and is the only one since 24 | Work that must answer fast (trading, games), heaps of hundreds of GB |

**More on G1:**

- **IHOP** (*Initiating Heap Occupancy Percent*) starts at **45%**. When **Old** fills this much of the whole heap, G1 starts **marking while the app runs**. It starts early so that it finishes before the heap is full. Since Java 9, G1 **changes** this number by itself (Adaptive IHOP). 45% is only the first value.
- You set a goal with `-XX:MaxGCPauseMillis=200`. G1 then cleans only as many regions as it can in about 200ms. It is a goal, not a promise.

💡 **Quick choice:** not sure? G1. Pauses must be very short? ZGC. A nightly batch? Parallel.

### 2.3 Diagnosing a memory leak vs GC pressure

These two problems look the same from outside, but the causes are very different:

| | Memory leak | GC pressure |
| --- | --- | --- |
| What you see | The heap **keeps growing** and **does not go down** after a Full GC | Minor GCs run **very often** and use a lot of CPU |
| Why | Something **still holds the objects**, so they cannot be cleaned | The code **creates objects too fast**, and most of them live very short |
| The graph | A **staircase** going up | The teeth of a **saw**: up and down, always back to the same level |

**How to find the cause, step by step:**

1. **CloudWatch Container Insights:** look at the pod's memory. Does it only go up, or up and down?
2. **Save a JFR recording** (Java Flight Recorder) and open it in **JMC**. Look at *Allocation by Class*, *Old Object Sample* and *GC pause*.
3. At the same time, watch Old / Survivor / Young in **AppDynamics**.
4. Want to know *who holds the objects*? Take a **heap dump** with `jmap -dump`, or let the JVM do it with `-XX:+HeapDumpOnOutOfMemoryError`. Open it in **Eclipse MAT** and look at **Dominator Tree**, **Leak Suspects** and **GC roots**.

**Common causes of a leak, with examples:**

1. **A static collection or cache that never throws anything away**

```java
public class UserCache {
    private static final Map<Long, User> CACHE = new HashMap<>(); // only ever added to, never removed
    public static void put(User u) { CACHE.put(u.getId(), u); }  // → grows forever
}
```

✅ Fix: use a cache with a size limit and a TTL (Caffeine, Guava).

⚠️ Do **not** use a `WeakHashMap` here. It holds its **keys** weakly. Nobody else holds the `Long` key, so the next GC removes it, and your cache is almost always empty. `WeakHashMap` is only for extra data that should live exactly as long as the key object.

2. **A `ThreadLocal` without `remove()` in a thread pool**

```java
private static final ThreadLocal<UserContext> CTX = new ThreadLocal<>();
// Pool threads live a very long time → the value you set is kept alive
try { CTX.set(ctx); handle(); }
finally { CTX.remove(); }   // ✅ cleanup is mandatory
```

3. **Connections or streams that nobody closes.** Use try-with-resources instead of calling `close()` by hand.
4. **Listeners that are never removed.** The publisher holds them for ever.
5. **An inner class that holds its outer object.** The outer object can never be cleaned.

**How to give the GC less work:**

- Choose a good `-Xmx`. With Parallel or Serial you can also set `-XX:NewRatio` (the size of Old compared with Young). With **G1, do not** fix `-Xmn` or `NewRatio`: G1 changes the size of Young by itself to keep pauses short.
- In a loop, use `StringBuilder`. Do not join `String`s with `+`.
- In loops that run very often, use `int`, not `Integer` (**boxing** creates objects).
- **Use an object again** only when it is **expensive to create**: big buffers, connections, threads. Small objects are fine: they die in Eden, which costs almost nothing. Object pools you write yourself often cause leaks and bugs.

**JFR vs heap dump:**

- **JFR** is a **video** (a dashcam). It records **over time**, so you see how objects are created. It costs little (~1–2%).
- **A heap dump** is a **photo** of **one moment**. It shows *who holds the memory now*, but not how it got there.

🎤 **Sample answer:** "I look at the heap graph after a Full GC. If the lowest point keeps going up, it is a leak. I take a heap dump and open the Dominator Tree in MAT. If the lowest point stays the same but Minor GCs run very often, the code creates too many objects. Then I use Allocation by Class in JFR to find where."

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

💡 After each Minor GC, **one of S0/S1 is always empty**. It is the "To" space for the next time.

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

**One G1 cycle:** Young GC runs often. Old reaches IHOP (45% of the heap at first). G1 **marks while the app runs**. Then **Mixed GC** cleans Young and a few Old regions with a lot of garbage. Then it starts again.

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

- Java **does not count references**. It starts from the roots and **marks** everything it can reach. The rest is cleaned. So two objects that point at each other (E ↔ F) **are not a leak** if no root leads to them.
- **A leak in Java** is an object your app does not use any more, but a root still leads to it. For example, it sits in a static `Map`.

**Three steps in some GCs:** *Mark* the living, *Sweep* away the dead, *Compact*: push the living together so there are no holes. In Young, the GC does the last two at once: it **copies the living objects to a new area**.

### 2.8 Going further: the 4 reference types

| Type | When it is collected | Used for |
| --- | --- | --- |
| **Strong** (`A a = new A()`) | Never, while something still points to it | The normal kind |
| **Soft** | Only when **RAM is almost gone** | Caches that may shrink |
| **Weak** | At the **next GC**, if nothing strong points to it | `WeakHashMap`, listeners that must not leak |
| **Phantom** | It does not keep the object alive. When nothing can reach the object, the reference goes into a `ReferenceQueue`, so you can clean up | Freeing native memory (Cleaner) |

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

- Is the memory used **after GC** higher every time? Suspect a **leak**. Are pauses much longer than usual? Look at IHOP and `MaxGCPauseMillis`, or think about ZGC.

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

**Shenandoah** is the other GC with very short pauses, next to ZGC. Its **generational** version is official since Java 25 (JEP 521). Some builds, such as Oracle JDK, do not include Shenandoah.

**G1 is the default everywhere since Java 27** (JEP 523). Before that, a container with 1 CPU or under 1792 MB of RAM used Serial GC without telling you. To see which GC is really running:

```bash
java -XX:+PrintFlagsFinal -version | grep -E "Use(Serial|Parallel|G1|Z)GC"
jcmd <pid> VM.flags
```

**An object can reach Old before 15 GCs.** 15 is the highest value of `MaxTenuringThreshold`. When Survivor gets full, the JVM lowers the number by itself. When Survivor has no room at all, objects go straight to Old (premature promotion).
