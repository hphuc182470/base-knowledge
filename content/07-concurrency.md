---
number: 7
title: Concurrency
core: "Code nhiều thread hỏng vì ba lý do. Một việc bị cắt ngang giữa chừng. Thread này không thấy thứ thread kia đã đổi. Hoặc hai khoá chờ nhau."
ideas:
- "Cách an toàn nhất là chia sẻ ít đi: dữ liệu không đổi, biến cục bộ, hoặc chuyền dữ liệu qua hàng đợi."
- "**volatile**: thread khác thấy thay đổi, đúng thứ tự. **synchronized / Lock**: thêm nữa, mỗi lúc chỉ một thread. **Atomic**: một biến, sửa an toàn mà không cần khoá (CAS)."
- "**ThreadPoolExecutor**: dùng thread core trước, rồi tới hàng đợi. Chỉ khi hàng đợi đầy nó mới tạo thêm thread tới max. Hết nữa thì từ chối. Hàng đợi không giới hạn thì `maxPoolSize` không bao giờ được dùng."
- "**Deadlock** biến mất khi mọi chỗ đều lấy khoá theo cùng một thứ tự."
quiz:
- q: volatile int count; count++ có an toàn không?
  a: "Không. count++ là ba bước: đọc, cộng, ghi. volatile không gộp chúng thành một. Dùng AtomicInteger hoặc LongAdder."
- q: core=5, max=10, queue=100. Task thứ 6 đi đâu?
  a: "Vào hàng đợi. Pool chỉ tạo thread thứ 6 khi hàng đợi đã có đủ 100 việc."
- q: wait() và sleep() khác nhau thế nào?
  a: "wait trả lại khoá, và phải gọi trong synchronized. sleep thì vẫn giữ khoá. Luôn gọi wait trong vòng while, vì thread có thể tự tỉnh dậy mà không có lý do."
- q: '@Async không có tác dụng thường vì sao?'
  a: "Bạn gọi nó từ bên trong cùng class, nên lời gọi không đi qua proxy của Spring. Hoặc bạn quên @EnableAsync."
- q: Happens-before là gì?
  a: "Là lời hứa trong luật bộ nhớ của Java (JMM). Nếu A happens-before B thì B thấy mọi thay đổi có trước A. Bạn có lời hứa này khi một thread nhả khoá và thread khác lấy đúng khoá đó. Cũng có khi một thread ghi biến volatile và thread khác đọc biến đó."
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

**Có việc mới tới thì sao (rất hay hỏi):**

1. Số thread còn ít hơn **`corePoolSize`**? **Tạo thread mới** và chạy ngay.
2. **Đã đủ thread core?** (Bận hay rảnh không quan trọng.) Cho việc vào **hàng đợi**. Thread nào rảnh sẽ lấy.
3. **Hàng đợi đầy**, mà số thread còn ít hơn **`maxPoolSize`**? **Tạo thêm một thread**.
4. Đầy hết rồi? **`RejectedExecutionHandler`** quyết định: ném lỗi, để người gọi tự làm (`CallerRunsPolicy`), hoặc bỏ việc đó (Discard).
5. Thread rảnh lấy việc tiếp theo từ hàng đợi. Thread thêm mà ngồi không quá `keepAliveTime` thì bị bỏ.

🧪 **Ví dụ số:** core=5, max=10, queue=25.

- Việc 1–5 chạy trên 5 thread core.
- Việc 6–30 chờ trong hàng đợi (25 chỗ).
- Việc 31–35: hàng đợi đầy, nên tạo thêm 5 thread. Giờ có 10, mức tối đa.
- Việc 36 trở đi: **bị từ chối**.

⚠️ **Đa số trả lời sai chỗ này:** thread thứ 6 chỉ được tạo **sau khi hàng đợi đầy**. Năm thread đang bận chưa đủ lý do.

**Các pool có sẵn trong `Executors` rất nguy hiểm:**

| Hàm | Vấn đề |
| --- | --- |
| `newFixedThreadPool` | Hàng đợi **không giới hạn**. Việc dồn mãi tới khi hết bộ nhớ (**OOM**) |
| `newCachedThreadPool` | Số thread **không giới hạn**. Có thể ăn hết cả máy |
| `newSingleThreadExecutor` | Làm lần lượt từng việc (hàng đợi cũng không giới hạn) |
| `newScheduledThreadPool` | Chạy theo lịch |
| `newWorkStealingPool` | Dựa trên ForkJoin |

✅ **Trên production:** tự tạo `ThreadPoolExecutor`. Cho hàng đợi một **giới hạn**, và quyết định **khi đầy thì làm gì**. Báo lỗi rõ ràng ngay còn hơn hết bộ nhớ về sau.

```java
new ThreadPoolExecutor(5, 10, 60, TimeUnit.SECONDS,
    new ArrayBlockingQueue<>(25),
    new ThreadPoolExecutor.CallerRunsPolicy());   // quá tải thì chính thread gọi tự chạy → tự giảm tốc
```

### 7.2 `@Async` với Executor của riêng bạn (Spring)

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

- Mỗi bean Executor là **một pool riêng**. `@Async("name")` gửi việc tới đúng pool có tên đó.
- **Sao không dùng Executor thường?** Spring lo việc bật và tắt pool, cho bạn có **nhiều pool**, và có một chỗ chung để bắt lỗi (`AsyncUncaughtExceptionHandler`).
- ⚠️ **Nếu không tự define Executor:**
  - **Spring Boot** tạo `ThreadPoolTaskExecutor` (bean `applicationTaskExecutor`) với 8 thread core và hàng đợi **không giới hạn**. Thread không bùng nổ, nhưng việc có thể dồn tới hết bộ nhớ. Chỉnh bằng `spring.task.execution.pool.*`. Nếu bật virtual thread, bạn nhận `SimpleAsyncTaskExecutor` chạy bằng virtual thread.
  - **Spring không có Boot** dùng `SimpleAsyncTaskExecutor`: **mỗi việc một thread mới, không có pool**.
- ⚠️ `@Async` chạy qua proxy. Gọi hàm từ cùng class (**self-invocation**) thì nó không có tác dụng (xem 9.1).

**Bulkhead:** mỗi loại việc một pool riêng.
🧪 Bạn có `emailExecutor` và `externalApiExecutor`. API bên ngoài bị treo và chiếm hết thread của `externalApiExecutor`. **Email vẫn gửi bình thường.** Con tàu cũng vậy: một khoang ngập nước, các khoang khác vẫn khô.

**Tổng cộng bao nhiêu thread?** Trong **trường hợp xấu nhất**: mọi pool của bạn, cộng thread của framework và JVM.
🧪 3 pool × 10 = 30 thread, cộng Tomcat (200), cộng GC và JIT. Kiểm tra xem CPU và RAM có gánh nổi không.

- **Việc tính toán (CPU-bound):** số thread xấp xỉ số core.
- **Việc đứng chờ (I/O-bound):** có thể nhiều hơn, nhưng không quá mức **kết nối DB** phục vụ nổi (xem 4.6).

### 7.3 `synchronized` & visibility

**Hai việc `synchronized` làm được:**

1. **Từng người một (mutual exclusion):** chỉ 1 thread ở bên trong.
2. **Ai cũng thấy thay đổi (visibility):** thread vào sau thấy thứ thread này đã ghi.

⚠️ **Chỉ đúng khi mọi thread, cả đọc lẫn ghi, `synchronized` trên cùng một object.** Nếu bên ghi có mà bên đọc **không** có, bên đọc vẫn có thể thấy **giá trị cũ**. Luật bộ nhớ của Java (JMM) không hứa gì với nó: không có *happens-before*.

🧪 **Ví dụ sai:**

```java
class Counter {
    private int n;
    public synchronized void inc() { n++; }
    public int get() { return n; }     // ❌ không sync → có thể thấy giá trị cũ
}
```

**`volatile`:** mọi lần đọc đều thấy lần ghi cuối, đúng thứ tự (lần ghi *happens-before* lần đọc). Nhưng nó **không** biến `counter++` thành một bước duy nhất.

```java
volatile int counter;
counter++;     // ❌ vẫn race: gồm 3 bước (đọc, +1, ghi) — 2 thread chen vào giữa sẽ mất update
AtomicInteger counter = new AtomicInteger(); counter.incrementAndGet();   // ✅ atomic
```

**Atomic (CAS):**

- Nhanh khi **ít thread** cùng tranh một biến: không ai phải dừng lại chờ.
- Khi **rất nhiều** thread cùng tranh, chúng cứ thử đi thử lại và đốt CPU. Lúc đó dùng `LongAdder`.

### 7.4 Lock

**ReentrantLock** làm được nhiều hơn `synchronized`. Bạn có thể chỉ chờ một lúc (`tryLock(timeout)`), bỏ chờ giữa chừng (`lockInterruptibly()`), hoặc cho thread vào theo lượt (fair).

```java
lock.lock();
try { ... } finally { lock.unlock(); }    // ⚠️ bắt buộc unlock trong finally, quên là LEAK lock
```

- **`lockInterruptibly()`:** thread khác gọi `interrupt()` thì thread đang chờ **bỏ cuộc** (`InterruptedException`). Với `synchronized`, thread đang chờ ở trạng thái **BLOCKED** và **không ai dừng được nó**. 🧪 Có ích khi request có hạn thời gian.

**ReadWriteLock:** nhiều thread **đọc** cùng lúc được, nhưng thread **ghi** thì phải một mình. Hợp với cache **đọc nhiều, ghi ít**.

**Semaphore:** chỉ cho **N thread** vào cùng lúc. 🧪 Tối đa 3 lời gọi tới API bên ngoài cùng lúc.

**CountDownLatch:** chờ tới khi **N việc** xong. Chỉ dùng **được một lần**. 🧪 Chờ 5 service khởi động xong. (`CyclicBarrier` thì dùng lại được nhiều lần.)

**CopyOnWriteArrayList:** mỗi lần **ghi là chép lại cả mảng** (O(n)). **Đọc** thì không cần khoá và không bao giờ gặp ConcurrentModificationException. Hợp với danh sách **listener**.

**ConcurrentLinkedQueue:** hàng đợi không dùng khoá (CAS).
**BlockingQueue:** đầy thì `put` chờ, rỗng thì `take` chờ. Mô hình **producer–consumer** dựa trên nó, và hàng đợi trong `ThreadPoolExecutor` cũng vậy.

**Object không bao giờ đổi** thì luôn an toàn với thread (field `final`, DTO, `record`). Đây là cách dễ nhất để tránh loại bug này.

🎤 **Trả lời mẫu cho câu "làm sao tránh race condition?":** "Trước hết tôi cố không chia sẻ: object không đổi, code không giữ trạng thái. Nếu buộc phải chia sẻ, tôi dùng concurrent collection hoặc Atomic cho một bước, và dùng khoá cho nhiều bước liền nhau. Và tôi bảo vệ cả lúc đọc lẫn lúc ghi, bằng `volatile` hoặc `synchronized`."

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

🧪 Mẹo này dùng được cả trong database. Luôn `UPDATE` 2 tài khoản theo thứ tự `id`, thì hai lệnh chuyển tiền ngược chiều không chặn nhau.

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

- Object Java nào cũng có một **monitor** (ổ khoá). `synchronized(obj)` nghĩa là: lấy monitor của `obj`.
- `synchronized` method **static** khoá trên `Class` object; method **instance** khoá trên `this`.
- ⚠️ Đừng bao giờ khoá trên **String viết thẳng trong code hay Integer có cache**. Cả JVM dùng chung chúng, nên hai đoạn code chẳng liên quan lại tranh nhau một khoá.

### 7.11 Đào sâu: bốn "căn bệnh" của thread

| Bệnh | Là gì | Ví dụ |
| --- | --- | --- |
| **Race condition** | Kết quả tuỳ xem ai tới trước | `count++` không khoá |
| **Deadlock** | Chờ nhau mãi mãi | Xem 7.7 |
| **Livelock** | Cả hai cứ nhường nhau, không ai qua được | Hai người trong hành lang hẹp, cùng né sang một bên |
| **Starvation** | Một thread không bao giờ tới lượt | Khoá không công bằng, thread ưu tiên thấp |

### 7.12 Mở rộng: `ThreadLocal` và `LongAdder`

- **`ThreadLocal<T>`:** mỗi thread có bản riêng của giá trị (ví dụ `SecurityContext`, hay ngữ cảnh log MDC). **Thread pool** dùng lại thread, nên bạn **phải gọi `remove()`** khi xong (xem 2.3). Không thì request sau sẽ thấy dữ liệu của request trước.
- **`LongAdder`:** tốt hơn `AtomicLong` khi **rất nhiều thread** cùng cộng vào một bộ đếm. Nó giữ nhiều bộ đếm nhỏ và cộng lại khi đọc. Nhờ vậy các thread ít cản nhau hơn. Cái giá: `sum()` không chính xác ở từng khoảnh khắc.

### 7.13 Cập nhật và mở rộng

**Chọn cách chạy tác vụ trong Spring Boot hiện nay**

| Tình huống | Nên dùng |
| --- | --- |
| Nhiều I/O, Java 21+ | `spring.threads.virtual.enabled=true` |
| Phải giới hạn số việc chạy cùng lúc | `ThreadPoolTaskExecutor` với **hàng đợi có giới hạn**, và quy tắc rõ ràng khi đầy |
| Tính toán nhiều | Pool cố định, số thread xấp xỉ số core |

**ThreadLocal và virtual thread.** Vẫn chạy đúng. Nhưng một triệu thread, mỗi cái ôm dữ liệu lớn, sẽ làm đầy heap. Với dữ liệu chỉ đọc, `ScopedValue` (Java 25) nhẹ hơn. Trong thread pool, luôn gọi `remove()` trong `finally`.

**Biased locking đã tắt từ Java 15** (JEP 374). Nếu bạn kể nó như thứ Java đang dùng, câu trả lời đã lỗi thời.
