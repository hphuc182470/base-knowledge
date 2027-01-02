---
number: 4
title: "Java 8 → 27: features you need to know"
core: "Java 8 brought functional style, 17 made data models compact, 21 changed how we write concurrent code with virtual threads, and 25 is the latest LTS."
ideas:
- "**Streams** are lazy: with no terminal operation, nothing runs. Use them to transform data, not to cause side effects."
- "**CompletableFuture** chains asynchronous tasks. Always pass your own executor when there is I/O."
- "**record + sealed + pattern matching** belong together: they describe data clearly and let the compiler catch missing branches."
- "**Virtual threads** increase how many **I/O** tasks run at once; they do not make CPU code faster. Do not pool them; limit resources with a `Semaphore`."
quiz:
- q: "Why shouldn't you pool virtual threads?"
  a: "They are very cheap, and creating one per task is how they are meant to be used. Pools only help with expensive resources. To limit database connections, use a Semaphore."
- q: "Does synchronized pin a virtual thread?"
  a: "Yes on JDK 21–23. Not since JDK 24 (JEP 491). A native frame on the stack pins it in every version."
- q: "What is the difference between map and flatMap?"
  a: "map turns each element into one element. flatMap turns each element into a stream and then flattens them into one."
- q: "How do orElse and orElseGet differ?"
  a: "orElse always evaluates the default value, even when it is not needed. orElseGet calls its function only when the Optional is empty."
- q: "Which are the latest LTS and the next LTS?"
  a: "Java 25 (September 2025). Oracle plans Java 29 (September 2027) as the next LTS."
sources:
- title: "JDK 25: feature list"
  url: https://openjdk.org/projects/jdk/25/
- title: "JDK 27: feature list"
  url: https://openjdk.org/projects/jdk/27/
- title: 'JEP 444: Virtual Threads'
  url: https://openjdk.org/jeps/444
- title: 'JEP 491: Synchronize Virtual Threads without Pinning'
  url: https://openjdk.org/jeps/491
- title: 'JEP 506: Scoped Values'
  url: https://openjdk.org/jeps/506
- title: "JEP 533: Structured Concurrency (7th preview)"
  url: https://openjdk.org/jeps/533
---

### 4.1 Java 8: Stream, Optional, Lambda, CompletableFuture

#### Stream — transform / filter / aggregate

🧪 **Example:** get the names of users over 18, sorted:

```java
List<String> names = users.stream()
    .filter(u -> u.getAge() > 18)
    .map(User::getName)
    .sorted()
    .collect(Collectors.toList());
```

**Trade-offs to know:**

- Harder to debug than `for` (see 4.2).
- Chains that are too long → hard to read.
- For **small** collections, a Stream has overhead compared with `for`.
- **`parallelStream()`** shares `ForkJoinPool.commonPool()` → use it only for **large data + CPU-bound** work. ❌ **Never** for I/O-bound work (API/DB calls): it clogs the commonPool shared by the whole JVM.

#### Optional

✅ **Use it only as a method's return type**, to force callers to handle the "nothing there" case.

```java
Optional<User> findById(Long id);                       // ✅ good
String name = repo.findById(1L).map(User::getName).orElse("N/A");
```

❌ **Anti-pattern:**

```java
class Order { private Optional<Customer> customer; }   // ❌ as an Entity field
void send(Optional<String> email) {...}                // ❌ as a parameter
repo.findById(1L).get();                               // ❌ careless get() → NoSuchElementException
```

#### Lambda

**Benefits:** less boilerplate (replaces anonymous classes), **declarative** code, **behaviour passed as a parameter**, the foundation of Stream/CompletableFuture/Optional, and **method references** such as `User::getName`.

🧪 Before and after:

```java
// Before
list.sort(new Comparator<User>() { public int compare(User a, User b){ return a.getAge()-b.getAge(); } });
// After
list.sort(Comparator.comparingInt(User::getAge));
```

**Limitations:**

- Long lambdas are hard to read and test → **extract them into a named method**.
- Captured variables must be **effectively final** (never reassigned). Workaround when you need a counter: `AtomicInteger`.

```java
int count = 0;
list.forEach(x -> count++);            // ❌ compile error
AtomicInteger count = new AtomicInteger();
list.forEach(x -> count.incrementAndGet());   // ✅
```

- The **first** call has overhead because of `invokedynamic`.

#### CompletableFuture: combining asynchronous tasks

| Method | Meaning | Similar to |
| --- | --- | --- |
| `thenApply` | transforms the result | `map` |
| `thenCompose` | chains another async task | `flatMap` |
| `thenCombine` | merges the results of 2 independent tasks |  |
| `allOf` / `anyOf` | waits for all / for the first one |  |
| `exceptionally` / `handle` | handles errors |  |

🧪 **Example: call 2 APIs in parallel, then combine**

```java
CompletableFuture<User> userF   = CompletableFuture.supplyAsync(() -> userApi.get(id), ioExecutor);
CompletableFuture<List<Order>> ordersF = CompletableFuture.supplyAsync(() -> orderApi.get(id), ioExecutor);

Profile profile = userF.thenCombine(ordersF, Profile::new)
                       .exceptionally(ex -> Profile.empty())
                       .join();
```

**Points to watch (production):**

- ✅ Use a **custom Executor** (like `ioExecutor` above) instead of the default `commonPool`.
- ✅ **Handle exceptions in the right place** (if nobody calls `join()`/`get()` or attaches `exceptionally`/`whenComplete`, the error sits silently in the future and never reaches the log).
- ✅ **Propagate the MDC / trace ID** across threads, because the MDC uses ThreadLocal and the log context is lost on another thread (see 15.6).

### 4.2 Why stack traces in Streams are hard to read

🧪 **Example stack trace for an error inside `map`:**

```
at com.x.OrderService.lambda$process$3(OrderService.java:42)
at java.base/java.util.stream.ReferencePipeline$3$1.accept(ReferencePipeline.java:197)
at java.base/java.util.ArrayList$ArrayListSpliterator.forEachRemaining(...)
at java.base/java.util.stream.AbstractPipeline.copyInto(AbstractPipeline.java:509)
... (dozens of internal frames)
at com.x.OrderService.process(OrderService.java:40)
```

**The reasons:**

1. **Internal iteration:** the JVM controls the loop → you lose the index / the element being processed.
2. The stack is "polluted" by internal frames (`ReferencePipeline$3.accept`, `AbstractPipeline.copyInto`…).
3. Lambdas compile to **synthetic methods** named `lambda$method$0,1,2` → hard to tell which is which.
4. **Lazy evaluation:** the error shows up at the *terminal operation* (`collect`) although the cause is in the `map` above.
5. **`parallelStream`:** the error happens on another thread → the MDC/ThreadLocal is lost.

✅ **How to fix it:**

```java
// Move complex lambdas into a named method
.map(this::toOrderDto)

// Or try-catch and log the input right inside the lambda
.map(o -> { try { return toDto(o); }
            catch (Exception e) { log.error("Failed for order {}", o.getId(), e); throw e; } })
```

Or use `for` when easy debugging matters.

### 4.3 ForkJoinPool compared with CompletableFuture

**ForkJoinPool (Java 7)** is divide and conquer: `fork` (split the problem) → `join` (merge the results), using `RecursiveTask`.

🧪 **Example: summing an array by divide and conquer**

```java
class SumTask extends RecursiveTask<Long> {
    int[] a; int lo, hi;
    protected Long compute() {
        if (hi - lo <= 1000) { long s=0; for (int i=lo;i<hi;i++) s+=a[i]; return s; }
        int mid = (lo+hi)/2;
        SumTask left = new SumTask(a, lo, mid), right = new SumTask(a, mid, hi);
        left.fork();                       // hand the left task to another thread
        return right.compute() + left.join();
    }
}
```

**Work stealing:** each worker has **its own deque** (double-ended queue).

- The **owner** takes tasks from the **head** of its deque (LIFO) → benefits from *cache locality* and suits divide-and-conquer recursion.
- An **idle** thread "steals" from the **tail** of a busy thread's deque → it takes the **older/larger** task (more work, fewer steals needed).
- 💡 **Example:** thread A forks task 3, then task 5 → A's deque is `[5,3]` (5 at the head). A does 5 itself; idle thread B takes **3** from the tail (not 5).
- Tasks submitted from **outside** (`submit`) go to an **external queue**, roughly FIFO.
- **There is no central "dispatcher":** each worker empties **its own deque**, then **scans the other queues** (other workers' deques and the external submission queues) for work, with no fixed priority between the two kinds. Being decentralised, it **scales well**.

**Limits of a plain ForkJoinPool:** it only suits **CPU-bound** work that can be split; the API is rigid; error handling is manual.

**CompletableFuture** is a higher-level API running **on the same engine** (`commonPool` by default, or your own Executor), used to **combine many async I/O tasks**.

| | ForkJoinPool | CompletableFuture |
| --- | --- | --- |
| Purpose | Split one large CPU problem into many small parts | Chain or run many async tasks concurrently |
| Best for | CPU-bound | I/O-bound (API and DB calls) |
| API | Low-level, rigid | High-level, flexible, with error handling |

### 4.4 Java 17 (LTS)

- **Sealed classes:** restrict who may extend them (`sealed interface Shape permits Circle, Square`).
- **Pattern matching for `instanceof`** (since 16): `if (o instanceof String s) { s.length(); }`, with no manual cast.
- **Records** (since 16): compact immutable data classes: `record Point(int x, int y) {}`.
- **Strong encapsulation** of JDK internals: no more free access to internal classes through reflection.

### 4.5 Java 21 (LTS)

- **Virtual Threads** (JEP 444) — see 4.6.
- **Pattern matching for `switch`** and **record patterns**.
- **Sequenced Collections:** add `getFirst()`, `getLast()`, `reversed()` to List/Deque/LinkedHashSet…
- **Structured Concurrency** (preview): manages a group of tasks as one unit. As of Java 27 it is **still a preview** (the seventh), so do not use it in production yet.

### 4.6 Virtual threads in detail

**The old problem:** a platform thread has a ~1MB stack and only **a few thousand** can run → you were forced into a small pool (e.g. 200) + **reactive** code (WebFlux) to handle many requests → code that is hard to write and debug.

**Virtual thread (Java 21):**

- Very light: the stack lives on the heap and grows on demand (from a few hundred bytes), so you can create millions.
- **Mounted** onto a **carrier thread** (a real platform thread; number of carriers ≈ number of cores).
- On **blocking I/O** (waiting for the DB or HTTP) → it **unmounts** and gives the carrier to another virtual thread (the **continuation** mechanism, similar to Kotlin coroutines or goroutines).
- → You write **ordinary blocking code, sequential and easy to read**, and still get enormous concurrency.

🧪 **Usage:**

```java
Thread.ofVirtual().start(() -> handle(request));
try (var exec = Executors.newVirtualThreadPerTaskExecutor()) {
    exec.submit(() -> callApi());     // 1 virtual thread per task, no pool needed
}
// Spring Boot 3.2+: spring.threads.virtual.enabled=true
```

**Why do connection pools "blow up" when you first adopt virtual threads?**

- Before, Tomcat had ~**200 threads**: that number happened to act as a **hidden throttle (implicit backpressure)** in front of the DB pool (e.g. only **20 connections**), so at most 200 requests competed for 20 connections.
- Virtual threads **remove the limit of 200** → tens of thousands of requests rush at the connection pool at once → queues, **timeouts, cascading failures**.
- ⚠️ This is **not a bug** in virtual threads; the **bottleneck has moved to the layer below** (the DB pool).

**Thread pinning: the answer depends on the JDK version:**

- **JDK 21–23:** a virtual thread that **blocks** inside a `synchronized` block is **pinned** to its carrier, which cannot run other threads → the benefit is lost. To avoid it, use `ReentrantLock` around blocking I/O and upgrade drivers/libraries to fixed versions.
- **JDK 24 and later (including Java 25 LTS):** JEP 491 lets a virtual thread **release its carrier even inside `synchronized`**. Switching to `ReentrantLock` for this reason is no longer necessary.
- Still pinned in every version: blocking with a **native frame** on the stack (native code calling back into Java, class loading, or running a static initializer). Merely **waiting for another thread** to initialise a class mostly no longer pins since JDK 26.
- Detect it with the JFR event `jdk.VirtualThreadPinned`.

✅ **The lesson:** add your own concurrency limit in front of the downstream:

```java
Semaphore dbPermits = new Semaphore(20);   // at most 20 accessing the DB at once
dbPermits.acquire();
try { repo.query(); } finally { dbPermits.release(); }
```

🎤 **Sample answer:** "Virtual threads scale concurrency without going reactive, but they also remove the thread pool's hidden throttle. So I limit the downstream explicitly with a Semaphore or rate limiter, and on JDK 21–23 I watch for pinning with synchronized (gone since JDK 24)."

### 4.7 📊 The Stream pipeline (lazy: nothing runs without a terminal operation)

```
 SOURCE            INTERMEDIATE (lazy)                    TERMINAL (triggers execution)
┌────────┐   ┌────────┐   ┌────────┐   ┌────────┐       ┌────────────┐
│ users  │──▶│ filter │──▶│  map   │──▶│ sorted │──────▶│ collect()  │──▶ List<String>
│ .stream│   │ age>18 │   │ getName│   │        │       │            │
└────────┘   └────────┘   └────────┘   └────────┘       └────────────┘
   Each element flows through the whole chain (except sorted, which must collect everything before sorting)
```

- **Stateless** (`filter`, `map`): handles each element independently. **Stateful** (`sorted`, `distinct`): must hold data → uses memory and does not truly "stream".
- **Short-circuiting** (`findFirst`, `limit`, `anyMatch`): stops early once it has enough.

🧪 **`groupingBy`** (seen often):

```java
Map<String, List<Order>> byUser = orders.stream().collect(Collectors.groupingBy(Order::getUserId));
Map<String, Long> count = orders.stream().collect(Collectors.groupingBy(Order::getStatus, Collectors.counting()));
```

### 4.8 📊 CompletableFuture: run in parallel, then combine

```
                        ┌── supplyAsync(getUser)      ──▶ userF   ──┐
 calling thread ───────▶│                                            ├─ thenCombine ──▶ Profile
 (not blocked)          └── supplyAsync(getOrders) ─────▶ ordersF ──┘                       │
                                                                                     exceptionally → fallback
 Time: max(getUser, getOrders)           instead of  getUser + getOrders
```

- `thenApply` = transform (like `map`); `thenCompose` = chain another async task (like `flatMap`). Use `thenCompose` when the next step **returns a CompletableFuture**, to avoid a nested `CF<CF<T>>`.

### 4.9 📊 Work stealing in ForkJoinPool

```
 Worker A (busy)                     Worker B (idle)           Worker C (busy)
 deque: [5][3][1]                     deque: []                 deque: [9][8]
         ▲    ▲                                 ▲                       ▲
         │    └───────────── "tail": B steals ──┘ (takes task 1, oldest/largest)
         └────────────── "head": A takes its own (LIFO, task 5 is newest, cache still warm)
 Tasks submitted from outside ──▶ external queue (near FIFO) ──▶ taken by any idle worker
```

### 4.10 📊 Virtual threads: mount / unmount

```
 Virtual threads (thousands..millions)                           Carrier threads (≈ number of cores)
 ┌─────┐┌───────┐┌──────────────────┐┌─────┐┌─────┐             ┌─────────────┐ ┌────────┐
 │ VT1 ││ VT2   ││ VT3              ││ VT4 ││ VT5 │   mount ──▶ │ OS thr1     │ │ OS thr2│
 └─────┘└───────┘└──────────────────┘└─────┘└─────┘             └─────────────┘ └────────┘
 VT1 calls the DB (waits for I/O) ────▶ UNMOUNT (stack saved to the heap) ─▶ the carrier runs VT4 at once
 DB responds ─▶ VT1 queues up ──────────────────▶ MOUNTs again on a free carrier
 JDK 21–23: VT1 inside synchronized + block     ─────────────────────▶ PINNED: the carrier is held ✖
 JDK 24+  : synchronized + block can still UNMOUNT ✔ (only native frames still pin)
```

### 4.11 📊 How the bottleneck moves with virtual threads

```
BEFORE (Tomcat 200 threads):  Request ─▶ [200 thread] ─▶ [DB pool: 20] ─▶ DB
                                          ▲ hidden throttle: at most 200 at once

AFTER (virtual thread):       Request ─▶ [~unlimited]      ─▶ [DB pool: 20] ─▶ DB
                                          50 000 request ─▶ queueing ─▶ timeout ✖

FIX: add a deliberate throttle:         ─▶ [Semaphore 20] ─▶ [DB pool: 20] ─▶ DB
```

### 4.12 Java 9 → 27 features at a glance (often asked)

| Version | Features to remember |
| --- | --- |
| 9 | Module system (JPMS), `List.of`, `Map.of` (immutable), G1 by default |
| 10 | `var` (local variable type inference) |
| 11 (LTS) | Standard `HttpClient`, `String.isBlank/lines/strip`, running a `.java` file directly |
| 14–16 | `switch` expression, **text block** `"""`, **record** (16), pattern `instanceof` |
| 17 (LTS) | **sealed class**, strong encapsulation |
| 21 (LTS) | **virtual thread**, pattern `switch`, record patterns, sequenced collections |
| 22–24 | Unnamed variables `_` (22), Generational ZGC by default (23), **virtual threads no longer pinned by `synchronized`** (24), Stream Gatherers (24) |
| **25 (LTS)** | **Scoped Values**, compact object headers, Generational Shenandoah, compact source file + instance `main`, flexible constructor bodies |
| 26–27 | HTTP/3 for `HttpClient` (26), **G1 by default in every environment** (27), compact object headers on by default (27) |

🧪 **Modern Java is more compact:**

```java
record Point(int x, int y) {}                         // an immutable data class in 1 line
sealed interface Shape permits Circle, Square {}
double area(Shape s) {
    return switch (s) {                               // pattern matching switch
        case Circle c -> Math.PI * c.r() * c.r();
        case Square q -> q.side() * q.side();
    };
}
var list = new ArrayList<String>();                   // var
String json = """
    {"name": "An"}
    """;                                              // text block
```

### 4.13 Updates and further notes

**What matters about Java 25 (LTS, September 2025) in an interview?**

| Feature | Meaning |
| --- | --- |
| **Scoped Values** (JEP 506) | Share immutable data with the calls below you; replaces `ThreadLocal` when there are very many virtual threads |
| **Flexible constructor bodies** (JEP 513) | You may validate arguments **before** `super(...)` |
| **Module import** (JEP 511) | `import module java.base;` |
| **Compact source files** (JEP 512) | `void main() { IO.println("Hello"); }` is a valid program |

```java
static final ScopedValue<String> USER = ScopedValue.newInstance();

ScopedValue.where(USER, "an").run(() -> handle());   // inside handle(): USER.get() → "an"
```

**`Stream.toList()`** (Java 16) is shorter than `collect(Collectors.toList())` but returns an **unmodifiable** list.

**Do not compare by subtracting.** `(a, b) -> a.getAge() - b.getAge()` can overflow with large or negative values. Use `Comparator.comparingInt(User::getAge)`.
