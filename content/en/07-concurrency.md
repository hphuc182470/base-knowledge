---
number: 7
title: Concurrency
part: A
core: "Concurrent code breaks for three reasons: operations that are not atomic, threads that do not see each other's changes, and locks that wait for one another."
ideas:
- "Sharing less is the safest approach: immutable data, local variables, or passing data through a queue."
- "**volatile** takes care of visibility and ordering; **synchronized / Lock** also gives atomicity; **Atomic** uses CAS on a single variable."
- "**ThreadPoolExecutor**: core full → queue → only when the queue is full does it grow to max → no room left, reject. An unbounded queue makes `maxPoolSize` useless."
- "**Deadlocks** disappear when every place takes its locks in the same order."
quiz:
- q: "With volatile int count, is count++ safe?"
  a: "No. count++ is read, add, write: three steps. volatile does not merge them. Use AtomicInteger or LongAdder."
- q: "core=5, max=10, queue=100. Where does the 6th task go?"
  a: "Into the queue. The pool creates a 6th thread only once the queue holds 100 tasks."
- q: "How do wait() and sleep() differ?"
  a: "wait releases the lock and must be called inside synchronized; sleep does not release locks. Always call wait in a while loop, because spurious wake-ups happen."
- q: "Why does @Async often have no effect?"
  a: "It was called from within the same class, so it bypassed the proxy, or @EnableAsync is missing."
- q: "What is happens-before?"
  a: "A promise of the JMM: if A happens-before B, every change made before A is visible to B. Releasing and then acquiring the same lock, and writing and then reading the same volatile variable, both create this relationship."
sources:
- title: "Java Language Specification, chapter 17"
  url: https://docs.oracle.com/javase/specs/jls/se25/html/jls-17.html
- title: 'Spring Boot: Task Execution and Scheduling'
  url: https://docs.spring.io/spring-boot/reference/features/task-execution-and-scheduling.html
- title: "JEP 374: disable biased locking"
  url: https://openjdk.org/jeps/374
---

### 7.1 Thread pool (`ThreadPoolExecutor`)

**Main parameters:** `corePoolSize`, `maxPoolSize`, `queue`, `keepAliveTime`, `RejectedExecutionHandler`.

**What happens when a new task arrives (asked very often):**

1. Running threads **< `corePoolSize`** → **create a new thread** to run it at once.
2. **Core thread count reached** (whether they are busy or idle does not matter) → the task goes into the **queue**, and a free thread picks it up.
3. **Queue full** and threads **< `maxPoolSize`** → **create another thread**.
4. Everything full → call the **`RejectedExecutionHandler`** (throw / `CallerRunsPolicy` / Discard…).
5. Idle threads take the next task from the queue; extra threads idle longer than `keepAliveTime` are destroyed.

🧪 **With numbers:** core=5, max=10, queue=25.

- Tasks 1–5 → run on 5 core threads.
- Tasks 6–30 → go into the queue (25 slots).
- Tasks 31–35 → queue full → 5 more threads are created (reaching max 10).
- Task 36 onwards → **rejected**.

⚠️ **The counter-intuitive part:** the 6th thread is created only **after the queue is full**, not as soon as the 5 core threads are busy.

**The ready-made pools in `Executors` and why they are dangerous:**

| Method | Problem |
| --- | --- |
| `newFixedThreadPool` | **Unbounded** queue → tasks pile up forever → **OOM** |
| `newCachedThreadPool` | **Unbounded** number of threads → **resource exhaustion** |
| `newSingleThreadExecutor` | Runs sequentially (its queue is unbounded too) |
| `newScheduledThreadPool` | Runs on a schedule |
| `newWorkStealingPool` | Based on ForkJoin |

✅ **Production:** create your own `ThreadPoolExecutor` with a **bounded queue** + a **clear rejection policy** (fail fast instead of a silent OOM).

```java
new ThreadPoolExecutor(5, 10, 60, TimeUnit.SECONDS,
    new ArrayBlockingQueue<>(25),
    new ThreadPoolExecutor.CallerRunsPolicy());   // overloaded: the calling thread runs the task → slows itself down
```

### 7.2 `@Async` + custom Executor (Spring)

```java
@Bean(name="customExecutor")
public Executor customExecutor(){
  var e = new ThreadPoolTaskExecutor();
  e.setCorePoolSize(5); e.setMaxPoolSize(10); e.setQueueCapacity(25);
  e.setThreadNamePrefix("MyApp-Async-"); e.initialize(); return e;
}

@Async("customExecutor")
public CompletableFuture<String> doIt(){ ... }
```

- Each Executor bean = **a completely separate pool**; `@Async("name")` delegates to exactly that pool (through the AOP proxy).
- **Benefits over a "raw" Executor:** Spring manages the **lifecycle** (initialisation / graceful shutdown), allows **several executors** for different kinds of task, and offers `AsyncUncaughtExceptionHandler`.
- ⚠️ **If you do not define your own Executor:**
  - **Spring Boot** creates a `ThreadPoolTaskExecutor` (bean `applicationTaskExecutor`) with 8 core threads and an **unbounded** queue → threads do not explode, but tasks can pile up until OOM. Tune it with `spring.task.execution.pool.*`. With virtual threads enabled, it is a `SimpleAsyncTaskExecutor` running virtual threads.
  - Only **plain Spring Framework** (without Boot) falls back to `SimpleAsyncTaskExecutor`, which **creates a new thread per task, with no pool**.
- ⚠️ `@Async` is proxy-based, so it also suffers from **self-invocation** (see 9.1).

**Bulkhead:** a separate pool for each kind of work.
🧪 A pool `emailExecutor` and a pool `externalApiExecutor`. If the external API hangs and occupies every `externalApiExecutor` thread, **emails still go out normally** (like watertight compartments in a ship).

**Thread budget:** the **worst-case** total = the sum of all pools + framework/JVM threads.
🧪 3 pools × 10 = 30 threads + Tomcat (200) + GC/JIT… → size it against CPU/RAM.

- **CPU-bound:** number of threads ≈ number of cores.
- **I/O-bound:** can be more, but limited by the number of **DB connections** (see 4.6).

### 7.3 `synchronized` & visibility

**The two things `synchronized` does:**

1. **Mutual exclusion**: only 1 thread enters the critical section.
2. **Visibility**: other threads see the changes this thread made.

⚠️ **But only if all threads (readers and writers) `synchronize` on the same object.** If the writer uses `synchronized` and the reader does **not** → the reader may see **stale data**, because the Java Memory Model (JMM) establishes no *happens-before* relationship for it.

🧪 **A wrong example:**

```java
class Counter {
    private int n;
    public synchronized void inc() { n++; }
    public int get() { return n; }     // ❌ not synchronized → may see an old value
}
```

**`volatile`:** guarantees **visibility** and **ordering** (a volatile write *happens-before* every later read of the same variable). It does **not** make a compound operation such as `counter++` atomic.

```java
volatile int counter;
counter++;     // ❌ still a race: 3 steps (read, +1, write), so 2 interleaved threads lose an update
AtomicInteger counter = new AtomicInteger(); counter.incrementAndGet();   // ✅ atomic
```

**Atomic (CAS):**

- Fast under **low contention**: no blocking, no context switch.
- Under **very high** contention, threads keep **spinning** (retrying) → burns CPU (consider `LongAdder` then).

### 7.4 Lock

**ReentrantLock** is more flexible than `synchronized`: `tryLock(timeout)`, `lockInterruptibly()`, a choice of fair/unfair.

```java
lock.lock();
try { ... } finally { lock.unlock(); }    // ⚠️ always unlock in finally; forgetting it LEAKS the lock
```

- **`lockInterruptibly()`:** a thread **waiting** for the lock can be `interrupt()`ed so that it **gives up** (throws `InterruptedException`). With `synchronized` the thread is **BLOCKED** and **cannot be interrupted**. 🧪 Used for a watchdog or an overall request timeout.

**ReadWriteLock:** many **readers** run in parallel; a **writer** is exclusive. Suits caches that are **read often, written rarely**.

**Semaphore:** limits access to **N threads** at once. 🧪 At most 3 concurrent calls to an external API.

**CountDownLatch:** waits for **N events** before continuing, and is **single-use**. 🧪 Wait until 5 services have started. (`CyclicBarrier` **can be reset** and reused.)

**CopyOnWriteArrayList:** every **write copies the whole array** (O(n)); **reads** take no lock and never hit a CME. Suits **listener** lists (written very rarely, read very often).

**ConcurrentLinkedQueue:** lock-free (CAS).
**BlockingQueue:** `put` blocks when full, `take` blocks when empty → the foundation of **producer–consumer** and the queue inside `ThreadPoolExecutor`.

**Immutable objects** are thread-safe by nature (`final` fields, DTOs, `record`): the simplest way to avoid concurrency bugs.

🎤 **Sample answer to "how do you avoid race conditions?":** "I prefer immutable objects and stateless code. If there is shared state, I use concurrent collections or Atomic classes for single operations and a lock for compound ones, and I watch visibility (`volatile`/`synchronized` applied consistently to both reads and writes)."

### 7.5 📊 ThreadPoolExecutor (the decision made when a task arrives)

```
          new task
             │
             ▼
   threads < corePoolSize?       ────Yes──▶ CREATE A THREAD to run it
             │ No
             ▼
   room in the queue? ───────────Yes────▶ PUT IN THE QUEUE (wait for a thread)
             │ No (queue full)
             ▼
   threads < maxPoolSize?   ──────Yes────▶ CREATE ANOTHER THREAD to run it
             │ No
             ▼
   RejectedExecutionHandler:         Abort (throw) | CallerRuns | Discard | DiscardOldest
```

### 7.6 📊 The states of a Thread

```
        start()                       gets the CPU
 NEW ───────────▶ RUNNABLE ◀────────────────────────────┐
                     │  │                                 │
      waits for lock │  │ wait()/join()                   │ notify()/timeout/other thread done
     synchronized    │  └───────────▶ WAITING ────────────┤
          ▼          │ sleep(t)/wait(t)                   │
       BLOCKED       └────────────▶ TIMED_WAITING ────────┘
          │
          └── gets the lock ──▶ RUNNABLE            run() ends     ──▶ TERMINATED
```

### 7.7 📊 Deadlocks and how to avoid them

```
Thread 1:  lock(A) ──▶ wants lock(B) ──┐
                          ▲            │  wait for each other forever
Thread 2:  lock(B) ──▶ wants lock(A) ──┘

How to avoid:  (1) always lock in the SAME ORDER (A then B) everywhere
               (2) use tryLock(timeout) and release if you cannot get them all
               (3) narrow the lock scope, avoid nested locks
Detect:        jstack <pid> → the "Found one Java-level deadlock" section
```

🧪 The same applies in a DB: `UPDATE` 2 accounts in ascending `id` order so that two crossing transfers do not deadlock.

### 7.8 📊 Visibility (why `volatile` is needed)

```
 CPU core 1 (Thread A)          CPU core 2 (Thread B)
 ┌──────────────┐               ┌──────────────┐
 │ cache: flag=T│               │ cache: flag=F│  ← B still sees the old value!
 └──────┬───────┘               └──────┬───────┘
        └───────── Main memory ────────┘   flag = true
The real cause: the compiler/CPU may reorder instructions and keep a variable in a register or store buffer
volatile: a write happens-before a read → other threads are sure to see it, but it does NOT make count++ atomic
(the picture above is a simplified memory aid, not how a real CPU works step by step)
```

### 7.9 📊 Producer – Consumer with a BlockingQueue

```
 Producer 1 ──┐                               ┌──▶ Consumer 1
 Producer 2 ──┼──▶  [ BlockingQueue (cap=N) ] ┼──▶ Consumer 2
 Producer 3 ──┘      put(): waits if FULL     └──▶ Consumer 3
                     take(): waits if EMPTY
 → self-regulating speed (backpressure): a producer that is too fast is blocked when the queue is full
```

### 7.10 Going further: how `synchronized` works inside

```
No contention    ─▶ Thin lock (CAS on the object header, very cheap)
Contention       ─▶ Inflated / Fat lock (uses an OS monitor, may block the thread)
```

- Every Java object has a **monitor**; `synchronized(obj)` = acquire the monitor of `obj`.
- A `synchronized` **static** method locks the `Class` object; an **instance** method locks `this`.
- ⚠️ Locking on a **String literal / cached Integer** (shared across the JVM) is a classic mistake → two unrelated pieces of code compete for one lock.

### 7.11 Going further: concurrency "diseases" to tell apart

| Disease | What it is | Example |
| --- | --- | --- |
| **Race condition** | The result depends on the order threads run | unsynchronised `count++` |
| **Deadlock** | Waiting for each other forever | See 7.7 |
| **Livelock** | Both keep giving way and nobody progresses | Two people dodging each other in a corridor |
| **Starvation** | A thread never gets to run | Unfair lock, low-priority thread |

### 7.12 Going further: `ThreadLocal` and `LongAdder`

- **`ThreadLocal<T>`:** each thread has its own copy of the variable (e.g. `SecurityContext`, MDC). In a **thread pool** threads are reused → you **must call `remove()`** afterwards (see 2.3), or data from one request leaks into the next.
- **`LongAdder`:** replaces `AtomicLong` under **very high contention** (many threads incrementing one counter): it splits the counter into cells and adds them up on read → fewer CAS conflicts. In exchange, `sum()` is not a perfectly instantaneous snapshot.

### 7.13 Updates and further notes

**Choosing how to run tasks in Spring Boot today**

| Situation | Use |
| --- | --- |
| Lots of I/O, Java 21+ | `spring.threads.virtual.enabled=true` |
| Need to cap how much runs at once | `ThreadPoolTaskExecutor` with a **bounded queue** and a clear rejection policy |
| Heavy CPU computation | A fixed pool with roughly as many threads as cores |

**ThreadLocal and virtual threads.** It still works correctly, but millions of threads × large data uses a lot of heap. For read-only data, `ScopedValue` (Java 25) is leaner. In thread pools, always `remove()` in `finally`.

**Biased locking has been disabled since Java 15** (JEP 374). An interview answer that presents it as a current optimisation is out of date.
