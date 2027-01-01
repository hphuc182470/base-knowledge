---
number: 7
title: Concurrency
part: A
core: 'Code đồng thời hỏng vì ba lý do: thao tác không nguyên tử, thread này không thấy thay đổi của thread kia, và các khoá chờ nhau.'
ideas:
- 'Chia sẻ ít lại là cách an toàn nhất: dữ liệu bất biến, biến cục bộ, hoặc chuyển dữ liệu qua queue.'
- '**volatile** lo nhìn thấy và thứ tự; **synchronized / Lock** lo cả nguyên tử; **Atomic** dùng CAS cho một biến.'
- '**ThreadPoolExecutor**: đủ core → vào queue → queue đầy mới lên max → hết chỗ thì từ chối. Queue không giới hạn làm `maxPoolSize` vô dụng.'
- '**Deadlock** hết khi mọi nơi lấy khoá theo cùng một thứ tự.'
quiz:
- q: volatile int count; count++ có an toàn không?
  a: 'Không. count++ là đọc, cộng, ghi: ba bước. volatile không gộp chúng lại. Dùng AtomicInteger hoặc LongAdder.'
- q: core=5, max=10, queue=100. Task thứ 6 đi đâu?
  a: Vào queue. Chỉ khi queue đủ 100 thì pool mới tạo thread thứ 6.
- q: wait() và sleep() khác nhau thế nào?
  a: wait nhả khoá và phải gọi trong synchronized; sleep không nhả khoá. Luôn gọi wait trong vòng while vì có thể thức giấc giả.
- q: '@Async không có tác dụng thường vì sao?'
  a: Gọi nội bộ cùng class nên không qua proxy, hoặc quên @EnableAsync.
- q: Happens-before là gì?
  a: 'Cam kết của JMM: nếu A happens-before B thì mọi thay đổi trước A đều nhìn thấy được ở B. Nhả khoá rồi lấy cùng khoá, và ghi rồi đọc cùng biến volatile, đều tạo ra quan hệ này.'
sources:
- title: Java Language Specification, chương 17
  url: https://docs.oracle.com/javase/specs/jls/se25/html/jls-17.html
- title: 'Spring Boot: Task Execution and Scheduling'
  url: https://docs.spring.io/spring-boot/reference/features/task-execution-and-scheduling.html
- title: 'JEP 374: tắt biased locking'
  url: https://openjdk.org/jeps/374
---

### 7.1 Thread pool (`ThreadPoolExecutor`)

**Tham số chính:** `corePoolSize`, `maxPoolSize`, `queue`, `keepAliveTime`, `RejectedExecutionHandler`.

**Luồng xử lý khi có task mới (rất hay bị hỏi):**

1. Số thread đang chạy **< `corePoolSize`** → **tạo thread mới** để chạy ngay.
2. **Đủ số core thread** (không cần biết chúng bận hay rảnh) → task vào **queue**, thread rảnh sẽ tự lấy ra.
3. **Queue đầy** và số thread **< `maxPoolSize`** → **tạo thêm thread**.
4. Đầy hết → gọi **`RejectedExecutionHandler`** (throw / `CallerRunsPolicy` / Discard…).
5. Thread rảnh lấy task tiếp từ queue; thread dư quá `keepAliveTime` bị huỷ.

🧪 **Ví dụ số:** core=5, max=10, queue=25.

- Task 1–5 → 5 thread core chạy.
- Task 6–30 → vào queue (25 chỗ).
- Task 31–35 → queue đầy → tạo thêm 5 thread (đạt max 10).
- Task 36 trở đi → **bị reject**.

⚠️ **Điều ngược trực giác:** thread thứ 6 chỉ được tạo **sau khi queue đầy**, chứ không phải ngay khi 5 core bận.

**Các loại có sẵn trong `Executors` và vì sao nguy hiểm:**

| Hàm | Vấn đề |
| --- | --- |
| `newFixedThreadPool` | Queue **không giới hạn** → task dồn mãi → **OOM** |
| `newCachedThreadPool` | Số thread **không giới hạn** → **cạn tài nguyên** |
| `newSingleThreadExecutor` | Chạy tuần tự (queue cũng không giới hạn) |
| `newScheduledThreadPool` | Chạy theo lịch |
| `newWorkStealingPool` | Dựa trên ForkJoin |

✅ **Production:** tự tạo `ThreadPoolExecutor` với **queue có giới hạn** + **reject policy rõ ràng** (fail-fast thay vì OOM âm thầm).

```java
new ThreadPoolExecutor(5, 10, 60, TimeUnit.SECONDS,
    new ArrayBlockingQueue<>(25),
    new ThreadPoolExecutor.CallerRunsPolicy());   // quá tải thì chính thread gọi tự chạy → tự giảm tốc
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

- Mỗi Executor bean = **1 pool riêng hoàn toàn**; `@Async("tên")` uỷ quyền đúng vào pool đó (thông qua AOP proxy).
- **Lợi ích so với Executor "thô":** Spring quản lý **lifecycle** (khởi tạo / graceful shutdown), cho phép **nhiều executor** cho nhiều loại task, có `AsyncUncaughtExceptionHandler`.
- ⚠️ **Nếu không tự define Executor:**
  - **Spring Boot** tự tạo `ThreadPoolTaskExecutor` (bean `applicationTaskExecutor`): 8 core thread và queue **không giới hạn** → không nổ thread nhưng task có thể dồn tới OOM. Chỉnh bằng `spring.task.execution.pool.*`. Nếu bật virtual thread thì là `SimpleAsyncTaskExecutor` chạy virtual thread.
  - **Spring Framework thuần** (không Boot) mới rơi về `SimpleAsyncTaskExecutor` — **tạo thread mới cho mỗi task, không có pool**.
- ⚠️ `@Async` dựa trên proxy nên cũng dính lỗi **self-invocation** (xem 9.1).

**Bulkhead (vách ngăn):** tách pool riêng cho từng loại việc.
🧪 Pool `emailExecutor` và pool `externalApiExecutor`. Nếu API ngoài treo, chiếm hết thread của `externalApiExecutor` thì **email vẫn gửi bình thường** (như khoang tàu ngăn nước).

**Ngân sách thread:** tổng thread **worst-case** = cộng dồn mọi pool + thread framework/JVM.
🧪 3 pool × 10 = 30 thread + Tomcat (200) + GC/JIT… → phải tính theo CPU/RAM.

- **CPU-bound:** số thread ≈ số core.
- **I/O-bound:** có thể nhiều hơn, nhưng bị giới hạn bởi số **DB connection** (xem 4.6).

### 7.3 `synchronized` & visibility

**Hai việc `synchronized` làm được:**

1. **Mutual exclusion** (loại trừ lẫn nhau): chỉ 1 thread vào vùng găng.
2. **Visibility** (nhìn thấy): thay đổi của thread này được thread khác thấy.

⚠️ **Nhưng chỉ khi mọi thread (cả đọc lẫn ghi) cùng `synchronized` trên cùng 1 object.** Nếu thread ghi có `synchronized`, thread đọc **không** → reader có thể đọc **dữ liệu cũ (stale)** vì Java Memory Model (JMM) không thiết lập quan hệ *happens-before* cho nó.

🧪 **Ví dụ sai:**

```java
class Counter {
    private int n;
    public synchronized void inc() { n++; }
    public int get() { return n; }     // ❌ không sync → có thể thấy giá trị cũ
}
```

**`volatile`:** đảm bảo **visibility** và **thứ tự** (ghi volatile *happens-before* mọi lần đọc sau đó của cùng biến). **Không** làm cho thao tác ghép như `counter++` thành atomic.

```java
volatile int counter;
counter++;     // ❌ vẫn race: gồm 3 bước (đọc, +1, ghi) — 2 thread chen vào giữa sẽ mất update
AtomicInteger counter = new AtomicInteger(); counter.incrementAndGet();   // ✅ atomic
```

**Atomic (CAS):**

- Nhanh khi **contention thấp**, không block, không context switch.
- Khi contention **rất cao**, các thread cứ **spin** (thử lại liên tục) → tốn CPU (khi đó cân nhắc `LongAdder`).

### 7.4 Lock

**ReentrantLock** — linh hoạt hơn `synchronized`: `tryLock(timeout)`, `lockInterruptibly()`, chọn fair/unfair.

```java
lock.lock();
try { ... } finally { lock.unlock(); }    // ⚠️ bắt buộc unlock trong finally, quên là LEAK lock
```

- **`lockInterruptibly()`:** thread **đang chờ** lock có thể bị `interrupt()` để **thoát** (ném `InterruptedException`). Còn `synchronized` thì ở trạng thái **BLOCKED**, **không interrupt được**. 🧪 Dùng cho watchdog / timeout tổng của một request.

**ReadWriteLock:** nhiều **reader** chạy song song; **writer** độc quyền. Hợp cache **đọc nhiều, ghi ít**.

**Semaphore:** giới hạn **N thread** cùng truy cập. 🧪 Tối đa 3 call đồng thời tới API ngoài.

**CountDownLatch:** chờ **N sự kiện** xong rồi mới đi tiếp, **dùng 1 lần**. 🧪 Chờ 5 service khởi động xong. (`CyclicBarrier` thì **reset được** để dùng lại.)

**CopyOnWriteArrayList:** mỗi lần **ghi** là **copy cả mảng** (O(n)); **đọc** không lock, không bị CME. Hợp danh sách **listener** (ghi cực hiếm, đọc rất nhiều).

**ConcurrentLinkedQueue:** lock-free (CAS).
**BlockingQueue:** `put` block khi đầy, `take` block khi rỗng → nền tảng của **producer–consumer** và là queue bên trong `ThreadPoolExecutor`.

**Immutable object** tự thread-safe (field `final`, DTO, `record`) — cách đơn giản nhất để tránh lỗi concurrency.

🎤 **Câu trả lời mẫu cho "làm sao tránh race condition?":** "Ưu tiên immutable object và stateless; nếu có shared state thì dùng cấu trúc concurrent hoặc Atomic cho thao tác đơn, lock cho nhóm thao tác phức hợp, và để ý visibility (`volatile`/`synchronized` đồng nhất cả đọc lẫn ghi)."

### 7.5 📊 Sơ đồ ThreadPoolExecutor (luồng quyết định khi nhận task)

```
          task mới
             │
             ▼
   số thread < corePoolSize? ──Có──▶ TẠO THREAD MỚI chạy task
             │ Không
             ▼
   queue còn chỗ? ───────────Có──▶ ĐƯA VÀO QUEUE (chờ thread rảnh)
             │ Không (queue đầy)
             ▼
   số thread < maxPoolSize? ──Có──▶ TẠO THÊM THREAD chạy task
             │ Không
             ▼
   RejectedExecutionHandler:  Abort (throw) | CallerRuns | Discard | DiscardOldest
```

### 7.6 📊 Sơ đồ trạng thái của một Thread

```
        start()                       lấy được CPU
 NEW ───────────▶ RUNNABLE ◀────────────────────────────┐
                     │  │                                 │
      chờ khoá       │  │ wait()/join()                   │ notify()/hết thời gian/thread kia xong
     synchronized    │  └───────────▶ WAITING ────────────┤
          ▼          │ sleep(t)/wait(t)                   │
       BLOCKED       └────────────▶ TIMED_WAITING ────────┘
          │                                            
          └── lấy được khoá ──▶ RUNNABLE            run() kết thúc ──▶ TERMINATED
```

### 7.7 📊 Sơ đồ deadlock và cách tránh

```
Thread 1:  lock(A) ──▶ muốn lock(B)  ──┐
                          ▲             │  chờ lẫn nhau mãi mãi
Thread 2:  lock(B) ──▶ muốn lock(A)  ──┘

Cách tránh:  (1) luôn khoá theo CÙNG MỘT THỨ TỰ (A rồi B) ở mọi nơi
             (2) dùng tryLock(timeout) rồi nhả nếu không lấy đủ
             (3) giảm phạm vi khoá, tránh khoá lồng
Phát hiện:   jstack <pid>  → phần "Found one Java-level deadlock"
```

🧪 Ngoài DB: `UPDATE` 2 account theo thứ tự `id` tăng dần để 2 giao dịch chuyển chéo tiền không deadlock.

### 7.8 📊 Sơ đồ visibility (vì sao `volatile` cần thiết)

```
 CPU core 1 (Thread A)          CPU core 2 (Thread B)
 ┌──────────────┐               ┌──────────────┐
 │ cache: flag=T│               │ cache: flag=F│  ← B vẫn thấy giá trị cũ!
 └──────┬───────┘               └──────┬───────┘
        └────────── Main memory ───────┘   flag = true
Nguyên nhân thật: compiler/CPU được phép sắp lại lệnh, giữ biến trong thanh ghi hoặc store buffer
volatile: ghi happens-before đọc → thread khác chắc chắn thấy, nhưng KHÔNG làm count++ thành atomic
(hình trên là mô hình đơn giản hoá để dễ nhớ, không phải cách CPU thật hoạt động từng bước)
```

### 7.9 📊 Mô hình Producer – Consumer với BlockingQueue

```
 Producer 1 ──┐                               ┌──▶ Consumer 1
 Producer 2 ──┼──▶  [ BlockingQueue (cap=N) ] ┼──▶ Consumer 2
 Producer 3 ──┘      put(): chờ nếu ĐẦY       └──▶ Consumer 3
                     take(): chờ nếu RỖNG
 → tự điều tiết tốc độ (backpressure): producer nhanh quá thì bị chặn khi queue đầy
```

### 7.10 Mở rộng: `synchronized` hoạt động ra sao bên trong

```
Không tranh chấp ─▶ Thin lock (CAS trên object header, rất rẻ)
Có tranh chấp    ─▶ Inflated / Fat lock (dùng monitor của OS, có thể block thread)
```

- Mỗi object Java có **monitor**; `synchronized(obj)` = lấy monitor của `obj`.
- `synchronized` method **static** khoá trên `Class` object; method **instance** khoá trên `this`.
- ⚠️ Khoá trên **String literal / Integer cache** (dùng chung toàn JVM) là lỗi kinh điển → hai đoạn code không liên quan tranh khoá lẫn nhau.

### 7.11 Mở rộng: những "bệnh" concurrency cần phân biệt

| Bệnh | Là gì | Ví dụ |
| --- | --- | --- |
| **Race condition** | Kết quả phụ thuộc thứ tự thread chạy | `count++` không đồng bộ |
| **Deadlock** | Chờ nhau mãi mãi | Xem 7.7 |
| **Livelock** | Cả hai cứ nhường nhau, không ai tiến | Hai người tránh nhau trong hành lang |
| **Starvation** | Một thread không bao giờ được chạy | Lock không fair, thread ưu tiên thấp |

### 7.12 Mở rộng: `ThreadLocal` và `LongAdder`

- **`ThreadLocal<T>`:** mỗi thread có bản sao riêng của biến (VD `SecurityContext`, MDC). Trong **thread pool** thread được tái sử dụng → **bắt buộc `remove()`** sau khi dùng (xem 2.3), nếu không dữ liệu của request cũ rò sang request sau.
- **`LongAdder`:** thay `AtomicLong` khi **contention rất cao** (nhiều thread cùng tăng counter): chia counter thành nhiều ô, cộng lại khi đọc → ít tranh chấp CAS hơn. Đổi lại `sum()` không "tức thời" tuyệt đối.

### 7.13 Cập nhật và mở rộng

**Chọn cách chạy tác vụ trong Spring Boot hiện nay**

| Tình huống | Nên dùng |
| --- | --- |
| Nhiều I/O, Java 21+ | `spring.threads.virtual.enabled=true` |
| Cần giới hạn số việc chạy cùng lúc | `ThreadPoolTaskExecutor` với **queue có giới hạn** và chính sách từ chối rõ ràng |
| Tính toán nặng CPU | Pool cố định, số thread gần bằng số core |

**ThreadLocal và virtual thread.** Vẫn chạy đúng, nhưng hàng triệu thread × dữ liệu lớn sẽ tốn heap. Dữ liệu chỉ đọc thì `ScopedValue` (Java 25) gọn hơn. Với thread pool, luôn `remove()` trong `finally`.

**Biased locking đã bị tắt từ Java 15** (JEP 374). Câu trả lời phỏng vấn nhắc tới nó như tối ưu hiện hành là lỗi thời.
