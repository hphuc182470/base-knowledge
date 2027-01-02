---
number: 4
title: "Java 8 → 27: features you need to know"
core: "Java 8 gave us streams and lambdas. Java 17 made data classes short. Java 21 changed concurrent code with virtual threads. Java 25 is the newest LTS."
ideas:
- "A **stream** is lazy: nothing runs until you call the last step (a terminal operation). Use streams to change data into other data, not to change things outside."
- "**CompletableFuture** joins async tasks together. When a task waits for I/O, always give it your own executor."
- "**record + sealed + pattern matching** work as a team. They describe your data clearly, and the compiler tells you when you forget a case."
- "**Virtual threads** let more tasks **wait for I/O** at the same time. They do not make calculations faster. Do not pool them. To protect a small resource, use a `Semaphore`."
quiz:
- q: "Why shouldn't you pool virtual threads?"
  a: "They are very cheap, so create one for each task. A pool only helps when a thing is expensive to create. To limit database connections, use a Semaphore."
- q: "Does synchronized pin a virtual thread?"
  a: "On JDK 21–23, yes. Since JDK 24 (JEP 491), no. Native code on the stack pins the thread in every version."
- q: "What is the difference between map and flatMap?"
  a: "map turns one element into one element. flatMap turns one element into a whole stream, and then joins all the streams into one."
- q: "How do orElse and orElseGet differ?"
  a: "orElse always works out the default value, even when nobody needs it. orElseGet does it only when the Optional is empty."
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

#### Stream: change, filter, sum up

🧪 **Example:** get the names of users over 18, sorted:

```java
List<String> names = users.stream()
    .filter(u -> u.getAge() > 18)
    .map(User::getName)
    .sorted()
    .collect(Collectors.toList());
```

**What it costs you:**

- Harder to debug than `for` (see 4.2).
- A very long chain is hard to read.
- For a **small** list, a simple `for` is a bit faster.
- **`parallelStream()`** uses `ForkJoinPool.commonPool()`, which the whole JVM shares. Use it only for **a lot of data and pure calculation**. ❌ **Never** use it for API or DB calls: waiting tasks block the pool for everybody.

#### Optional

✅ **Use it only as the return type of a method.** It reminds the caller that there may be nothing.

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

**Why it is good:** less code (no more anonymous classes), you say **what** you want instead of how, and you can **pass an action as a parameter**. Stream, CompletableFuture and Optional all need it. There is also a short form, the **method reference**: `User::getName`.

🧪 Before and after:

```java
// Before
list.sort(new Comparator<User>() { public int compare(User a, User b){ return a.getAge()-b.getAge(); } });
// After
list.sort(Comparator.comparingInt(User::getAge));
```

**Limits:**

- A long lambda is hard to read and to test. **Move it into a method with a name.**
- A lambda can use an outside variable only if that variable never changes (**effectively final**). Need a counter? Use `AtomicInteger`.

```java
int count = 0;
list.forEach(x -> count++);            // ❌ compile error
AtomicInteger count = new AtomicInteger();
list.forEach(x -> count.incrementAndGet());   // ✅
```

- The **first** call is a little slower, because of `invokedynamic`.

#### CompletableFuture: join async tasks

| Method | Meaning | Similar to |
| --- | --- | --- |
| `thenApply` | changes the result | `map` |
| `thenCompose` | starts another async task after this one | `flatMap` |
| `thenCombine` | joins the results of 2 tasks that do not depend on each other |  |
| `allOf` / `anyOf` | waits for all of them / for the first one |  |
| `exceptionally` / `handle` | handles errors |  |

🧪 **Example: call 2 APIs in parallel, then combine**

```java
CompletableFuture<User> userF   = CompletableFuture.supplyAsync(() -> userApi.get(id), ioExecutor);
CompletableFuture<List<Order>> ordersF = CompletableFuture.supplyAsync(() -> orderApi.get(id), ioExecutor);

Profile profile = userF.thenCombine(ordersF, Profile::new)
                       .exceptionally(ex -> Profile.empty())
                       .join();
```

**Be careful in production:**

- ✅ Give it **your own Executor** (like `ioExecutor` above). Do not use the default `commonPool`.
- ✅ **Always handle the error.** If nobody calls `join()`/`get()` or adds `exceptionally`/`whenComplete`, the error stays hidden in the future. You will never see it in the log.
- ✅ **Carry the trace ID to the new thread.** The log context (MDC) lives in a ThreadLocal, so another thread does not see it (see 15.6).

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

**Why it is hard:**

1. **The JVM runs the loop, not you.** So you do not know which element caused the error.
2. The trace is full of Java's own lines (`ReferencePipeline$3.accept`, `AbstractPipeline.copyInto`…).
3. Java gives each lambda a name like `lambda$method$0,1,2`. You cannot tell which one it is.
4. **Streams are lazy:** the error appears at the last step (`collect`), but the cause is in the `map` above it.
5. With **`parallelStream`**, the error happens on another thread, so the log context is lost too.

✅ **How to fix it:**

```java
// Move complex lambdas into a named method
.map(this::toOrderDto)

// Or try-catch and log the input right inside the lambda
.map(o -> { try { return toDto(o); }
            catch (Exception e) { log.error("Failed for order {}", o.getId(), e); throw e; } })
```

Or use a normal `for` when easy debugging matters more.

### 4.3 ForkJoinPool compared with CompletableFuture

**ForkJoinPool (Java 7)** cuts one big problem into small ones. `fork` splits the problem, `join` puts the answers together. You write it as a `RecursiveTask`.

🧪 **Example: add up a big array by cutting it into pieces**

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

**Work stealing:** each worker has **its own list of tasks** (a deque: you can take from both ends).

- The **owner** takes from the **head**: the newest task first (LIFO). Its data is probably still in the CPU cache, so this is fast.
- A thread with **nothing to do** "steals" from the **tail** of a busy thread. It gets the **oldest and biggest** task, so it does not have to steal often.
- 💡 **Example:** thread A forks task 3, then task 5. Its deque is now `[5,3]`, with 5 at the head. A does 5 itself. B has nothing to do and steals **3** from the tail.
- Tasks from **outside** (`submit`) go into a separate queue, roughly first in, first out (FIFO).
- **Nobody gives out the work.** Each worker finishes **its own deque**, then looks at the other queues. There is no fixed order between them. With no boss in the middle, it **stays fast with many threads**.

**Its limits:** it is only good for **calculation** that can be cut into pieces. The API is hard to use, and you must handle errors yourself.

**CompletableFuture** runs on **the same engine** (`commonPool`, or your own Executor), but it is easier to use. It is made for **joining many async I/O tasks**.

| | ForkJoinPool | CompletableFuture |
| --- | --- | --- |
| What for | Cut one big calculation into many small ones | Run many async tasks, one after another or side by side |
| Best for | CPU-bound | I/O-bound (API and DB calls) |
| API | Basic, hard to change | Easy to combine, with error handling |

### 4.4 Java 17 (LTS)

- **Sealed classes:** you list who may extend the class (`sealed interface Shape permits Circle, Square`).
- **Pattern matching for `instanceof`** (since 16): `if (o instanceof String s) { s.length(); }`. You do not cast by hand any more.
- **Records** (since 16): a data class in one line that never changes: `record Point(int x, int y) {}`.
- **The inside of the JDK is closed.** Reflection can no longer open Java's internal classes freely (strong encapsulation).

### 4.5 Java 21 (LTS)

- **Virtual Threads** (JEP 444): see 4.6.
- **Pattern matching for `switch`** and **record patterns**.
- **Sequenced Collections:** add `getFirst()`, `getLast()`, `reversed()` to List/Deque/LinkedHashSet…
- **Structured Concurrency** (preview): treats a group of tasks as one task. In Java 27 it is **still a preview** (the seventh), so do not use it in production yet.

### 4.6 Virtual threads in detail

**The old problem:** a platform thread needs a ~1MB stack, so you can have only **a few thousand**. To serve many requests you needed a small pool (for example 200) plus **reactive** code (WebFlux). That code is hard to write and hard to debug.

**Virtual thread (Java 21):**

- It is very light. Its stack lives on the heap and starts with a few hundred bytes. You can create millions.
- To run, it **sits on** a real thread, called the **carrier thread**. There are about as many carriers as CPU cores.
- When it has to **wait for I/O** (the DB, HTTP), it **gets off** the carrier, and another virtual thread takes the seat. (This is called a **continuation**. Kotlin coroutines and goroutines work in a similar way.)
- So you write **normal code, line by line, easy to read**, and still serve a huge number of requests.

🧪 **Usage:**

```java
Thread.ofVirtual().start(() -> handle(request));
try (var exec = Executors.newVirtualThreadPerTaskExecutor()) {
    exec.submit(() -> callApi());     // 1 virtual thread per task, no pool needed
}
// Spring Boot 3.2+: spring.threads.virtual.enabled=true
```

**Why does the connection pool "explode" when you start to use virtual threads?**

- Before, Tomcat had ~**200 threads**. This number was a **hidden limit**. At most 200 requests could fight for, say, **20 DB connections**.
- Virtual threads **take the limit of 200 away**. Now tens of thousands of requests run to the pool at once. They queue, they **time out**, and the failure spreads to other parts.
- ⚠️ This is **not a bug** in virtual threads. The **narrow point only moved down** to the DB pool.

**Pinning (a virtual thread gets stuck on its carrier) depends on the JDK version:**

- **JDK 21–23:** a virtual thread that **waits** inside `synchronized` is **stuck** on its carrier, and nobody else can use that carrier. To avoid this, use `ReentrantLock` around I/O, and update your drivers and libraries.
- **JDK 24 and later (also Java 25 LTS):** with JEP 491 a virtual thread **leaves its carrier even inside `synchronized`**. You do not need `ReentrantLock` for this reason any more.
- Every version still gets stuck when there is **native code** on the stack: native code that calls Java, class loading, or a static initializer. Since JDK 26, just **waiting for another thread** to initialise a class mostly does not pin any more.
- JFR shows it to you: look for the event `jdk.VirtualThreadPinned`.

✅ **The lesson:** put your own limit in front of the slow thing:

```java
Semaphore dbPermits = new Semaphore(20);   // at most 20 accessing the DB at once
dbPermits.acquire();
try { repo.query(); } finally { dbPermits.release(); }
```

🎤 **Sample answer:** "With virtual threads I can serve many requests and still write normal code. But they also remove the hidden limit that the thread pool gave us. So I limit the database calls myself, with a Semaphore or a rate limiter. On JDK 21–23 I also watch for pinning in synchronized. That is fixed since JDK 24."

### 4.7 📊 The Stream pipeline (lazy: nothing runs without a terminal operation)

```
 SOURCE            INTERMEDIATE (lazy)                    TERMINAL (triggers execution)
┌────────┐   ┌────────┐   ┌────────┐   ┌────────┐       ┌────────────┐
│ users  │──▶│ filter │──▶│  map   │──▶│ sorted │──────▶│ collect()  │──▶ List<String>
│ .stream│   │ age>18 │   │ getName│   │        │       │            │
└────────┘   └────────┘   └────────┘   └────────┘       └────────────┘
   Each element flows through the whole chain (except sorted, which must collect everything before sorting)
```

- **Stateless** steps (`filter`, `map`) look at one element at a time. **Stateful** steps (`sorted`, `distinct`) must keep many elements, so they need memory.
- **Short-circuiting** steps (`findFirst`, `limit`, `anyMatch`) stop as soon as they have enough.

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

- `thenApply` changes the result (like `map`). `thenCompose` starts another async task (like `flatMap`). Use `thenCompose` when the next step **returns a CompletableFuture**. If not, you get one future inside another: `CF<CF<T>>`.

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
| **Scoped Values** (JEP 506) | Give data that never changes to all the methods you call. Better than `ThreadLocal` when you have very many virtual threads |
| **Flexible constructor bodies** (JEP 513) | You may check the arguments **before** you call `super(...)` |
| **Module import** (JEP 511) | `import module java.base;` |
| **Compact source files** (JEP 512) | `void main() { IO.println("Hello"); }` is a valid program |

```java
static final ScopedValue<String> USER = ScopedValue.newInstance();

ScopedValue.where(USER, "an").run(() -> handle());   // inside handle(): USER.get() → "an"
```

**`Stream.toList()`** (Java 16) is shorter than `collect(Collectors.toList())`, but you **cannot change** the list it returns.

**Do not compare with minus.** `(a, b) -> a.getAge() - b.getAge()` gives a wrong sign when the numbers are very big or negative (overflow). Use `Comparator.comparingInt(User::getAge)`.
