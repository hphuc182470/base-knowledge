---
number: 7
title: Concurrency
core: "Code with many threads breaks for three reasons. A step is cut in the middle. One thread does not see what another one changed. Or two locks wait for each other."
ideas:
- "The safest way is to share less: data that never changes, local variables, or passing data through a queue."
- "**volatile**: other threads see the change, in the right order. **synchronized / Lock**: also, only one thread at a time. **Atomic**: one variable, changed safely without a lock (CAS)."
- "**ThreadPoolExecutor**: first the core threads, then the queue. Only when the queue is full does it create threads up to max. After that it refuses. If the queue has no limit, `maxPoolSize` is never used."
- "**Deadlocks** go away when all code takes its locks in the same order."
quiz:
- q: "With volatile int count, is count++ safe?"
  a: "No. count++ is three steps: read, add, write. volatile does not join them into one. Use AtomicInteger or LongAdder."
- q: "core=5, max=10, queue=100. Where does the 6th task go?"
  a: "Into the queue. The pool creates a 6th thread only when the queue already holds 100 tasks."
- q: "How do wait() and sleep() differ?"
  a: "wait gives the lock back, and you must call it inside synchronized. sleep keeps the lock. Always call wait in a while loop, because a thread can wake up for no reason."
- q: "Why does @Async often have no effect?"
  a: "You called it from inside the same class, so the call did not go through Spring's proxy. Or you forgot @EnableAsync."
- q: "What is happens-before?"
  a: "A promise of Java's memory rules (the JMM). If A happens-before B, then B sees everything that changed before A. You get this promise when one thread releases a lock and another takes the same lock. You also get it when one thread writes a volatile variable and another reads it."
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

**What happens when a new task comes in (a very common question):**

1. Fewer threads than **`corePoolSize`**? **Create a new thread** and run the task now.
2. **Enough core threads?** (Busy or not does not matter.) Put the task in the **queue**. The next free thread takes it.
3. **Queue full**, but fewer threads than **`maxPoolSize`**? **Create one more thread**.
4. Everything full? The **`RejectedExecutionHandler`** decides: throw an error, let the caller do the work (`CallerRunsPolicy`), or drop the task (Discard).
5. A free thread takes the next task from the queue. An extra thread with nothing to do for `keepAliveTime` is removed.

🧪 **With numbers:** core=5, max=10, queue=25.

- Tasks 1–5 run on 5 core threads.
- Tasks 6–30 wait in the queue (25 places).
- Tasks 31–35: the queue is full, so 5 more threads are created. Now there are 10, the maximum.
- Task 36 and later: **refused**.

⚠️ **Most people get this wrong:** the 6th thread is created only **after the queue is full**. Five busy threads are not enough reason.

**The ready-made pools in `Executors` are dangerous:**

| Method | Problem |
| --- | --- |
| `newFixedThreadPool` | The queue has **no limit**. Tasks pile up until memory is gone (**OOM**) |
| `newCachedThreadPool` | **No limit** on threads. It can use up the whole machine |
| `newSingleThreadExecutor` | One task after another (and its queue has no limit either) |
| `newScheduledThreadPool` | Runs on a schedule |
| `newWorkStealingPool` | Based on ForkJoin |

✅ **In production:** create your own `ThreadPoolExecutor`. Give the queue a **limit**, and decide **what happens when it is full**. A clear error at once is better than running out of memory later.

```java
new ThreadPoolExecutor(5, 10, 60, TimeUnit.SECONDS,
    new ArrayBlockingQueue<>(25),
    new ThreadPoolExecutor.CallerRunsPolicy());   // overloaded: the calling thread runs the task → slows itself down
```

### 7.2 `@Async` with your own Executor (Spring)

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

- Each Executor bean is **its own pool**. `@Async("name")` sends the work to the pool with that name.
- **Why not a plain Executor?** Spring starts and stops the pool for you, lets you have **several pools**, and gives you one place for errors (`AsyncUncaughtExceptionHandler`).
- ⚠️ **If you do not define your own Executor:**
  - **Spring Boot** creates a `ThreadPoolTaskExecutor` (the bean `applicationTaskExecutor`) with 8 core threads and a queue with **no limit**. So threads do not explode, but tasks can pile up until memory is gone. Change it with `spring.task.execution.pool.*`. If virtual threads are on, you get a `SimpleAsyncTaskExecutor` that uses virtual threads.
  - **Spring without Boot** uses `SimpleAsyncTaskExecutor`: **a new thread for each task, no pool**.
- ⚠️ `@Async` works through a proxy. If you call the method from the same class (**self-invocation**), it does nothing special (see 9.1).

**Bulkhead:** one pool for each kind of work.
🧪 You have `emailExecutor` and `externalApiExecutor`. The external API hangs and takes every thread of `externalApiExecutor`. **Emails still go out.** A ship works the same way: water in one room does not fill the others.

**How many threads in total?** In the **worst case**: all your pools, plus the threads of the framework and the JVM.
🧪 3 pools × 10 = 30 threads, plus Tomcat (200), plus GC and JIT. Check that your CPU and RAM can carry this.

- **Work that calculates (CPU-bound):** about as many threads as cores.
- **Work that waits (I/O-bound):** you can have more, but not more than your **DB connections** can serve (see 4.6).

### 7.3 `synchronized` & visibility

**The two things `synchronized` does:**

1. **One at a time (mutual exclusion):** only 1 thread is inside.
2. **Everybody sees the change (visibility):** the next thread sees what this one wrote.

⚠️ **This works only if all threads, readers and writers, use `synchronized` on the same object.** If the writer does and the reader does **not**, the reader may still see the **old value**. Java's memory rules (JMM) promise it nothing: there is no *happens-before*.

🧪 **A wrong example:**

```java
class Counter {
    private int n;
    public synchronized void inc() { n++; }
    public int get() { return n; }     // ❌ not synchronized → may see an old value
}
```

**`volatile`:** every read sees the last write, in the right order (the write *happens-before* the read). But it does **not** make `counter++` one single step.

```java
volatile int counter;
counter++;     // ❌ still a race: 3 steps (read, +1, write), so 2 interleaved threads lose an update
AtomicInteger counter = new AtomicInteger(); counter.incrementAndGet();   // ✅ atomic
```

**Atomic (CAS):**

- Fast when **few threads** want the same variable: nobody has to stop and wait.
- When **very many** threads want it, they try again and again and burn CPU. Then use `LongAdder`.

### 7.4 Lock

**ReentrantLock** can do more than `synchronized`. You can wait only for some time (`tryLock(timeout)`), stop waiting (`lockInterruptibly()`), or let threads in by turn (fair).

```java
lock.lock();
try { ... } finally { lock.unlock(); }    // ⚠️ always unlock in finally; forgetting it LEAKS the lock
```

- **`lockInterruptibly()`:** another thread can call `interrupt()`, and the waiting thread **gives up** (`InterruptedException`). With `synchronized` a waiting thread is **BLOCKED** and **nobody can stop it**. 🧪 Useful when a request has a time limit.

**ReadWriteLock:** many threads can **read** together, but a **writer** is alone. Good for a cache that you **read often and write rarely**.

**Semaphore:** lets only **N threads** in at the same time. 🧪 At most 3 calls to an outside API at once.

**CountDownLatch:** waits until **N things** have happened. You can use it **only once**. 🧪 Wait until 5 services have started. (`CyclicBarrier` can be used again and again.)

**CopyOnWriteArrayList:** each **write copies the whole array** (O(n)). **Reading** needs no lock and never throws a ConcurrentModificationException. Good for a list of **listeners**.

**ConcurrentLinkedQueue:** a queue without locks (CAS).
**BlockingQueue:** `put` waits when it is full, `take` waits when it is empty. **Producer–consumer** is built on it, and so is the queue inside `ThreadPoolExecutor`.

**Objects that never change** are always safe for threads (`final` fields, DTOs, `record`). This is the easiest way to avoid these bugs.

🎤 **Sample answer to "how do you avoid race conditions?":** "First I try not to share: objects that do not change, code that keeps no state. If I must share, I use a concurrent collection or an Atomic class for one step, and a lock for several steps together. And I protect both the read and the write, with `volatile` or `synchronized`."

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

🧪 The same trick works in a database. Always `UPDATE` the 2 accounts in order of `id`, and two transfers in opposite directions cannot block each other.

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

- Every Java object has a **monitor** (a lock). `synchronized(obj)` means: take the monitor of `obj`.
- A `synchronized` **static** method locks the `Class` object; an **instance** method locks `this`.
- ⚠️ Never lock on a **String literal or a cached Integer**. The whole JVM shares them, so two pieces of code that have nothing to do with each other fight for one lock.

### 7.11 Going further: four "illnesses" of threads

| Disease | What it is | Example |
| --- | --- | --- |
| **Race condition** | The result depends on who comes first | `count++` without a lock |
| **Deadlock** | Waiting for each other forever | See 7.7 |
| **Livelock** | Both keep making way, and nobody gets through | Two people in a corridor, both stepping aside |
| **Starvation** | One thread never gets its turn | An unfair lock, a thread with low priority |

### 7.12 Going further: `ThreadLocal` and `LongAdder`

- **`ThreadLocal<T>`:** each thread has its own copy of the value (for example `SecurityContext` or the log context, MDC). A **thread pool** uses its threads again, so you **must call `remove()`** at the end (see 2.3). If not, the next request sees data from the last one.
- **`LongAdder`:** better than `AtomicLong` when **very many threads** add to one counter. It keeps several small counters and adds them up when you read. So threads get in each other's way less. The price: `sum()` is not exact at every moment.

### 7.13 Updates and further notes

**Choosing how to run tasks in Spring Boot today**

| Situation | Use |
| --- | --- |
| Lots of I/O, Java 21+ | `spring.threads.virtual.enabled=true` |
| You must limit how many run at once | `ThreadPoolTaskExecutor` with a **limited queue**, and a clear rule for when it is full |
| A lot of calculation | A fixed pool with about as many threads as cores |

**ThreadLocal and virtual threads.** It still works. But a million threads, each with big data, fills the heap. For data you only read, `ScopedValue` (Java 25) is lighter. In a thread pool, always call `remove()` in `finally`.

**Biased locking is off since Java 15** (JEP 374). If you talk about it as something Java does today, your answer is out of date.
