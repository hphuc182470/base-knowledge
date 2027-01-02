---
number: 4
title: 'Java 8 → 27: tính năng cần biết'
core: Java 8 đưa vào phong cách hàm, 17 làm gọn mô hình dữ liệu, 21 đổi cách viết code đồng thời bằng virtual thread, và 25 là LTS mới nhất.
ideas:
- '**Stream** lười: không có terminal operation thì không có gì chạy. Dùng cho biến đổi dữ liệu, không dùng để gây side effect.'
- '**CompletableFuture** nối các tác vụ bất đồng bộ. Luôn truyền executor riêng khi có I/O.'
- '**record + sealed + pattern matching** đi cùng nhau: mô tả dữ liệu rõ ràng và để compiler bắt thiếu nhánh.'
- '**Virtual thread** tăng số tác vụ **I/O** chạy cùng lúc, không làm code CPU nhanh hơn. Không pool chúng; giới hạn tài nguyên bằng `Semaphore`.'
quiz:
- q: Vì sao không nên pool virtual thread?
  a: Chúng rất rẻ, tạo mới cho từng tác vụ là đúng thiết kế. Pool chỉ có ích với tài nguyên đắt. Muốn giới hạn số kết nối tới DB thì dùng Semaphore.
- q: synchronized có ghim virtual thread không?
  a: Có ở JDK 21–23. Từ JDK 24 (JEP 491) thì không. Còn native frame trên stack thì bản nào cũng ghim.
- q: map và flatMap khác nhau thế nào?
  a: map biến mỗi phần tử thành một phần tử. flatMap biến mỗi phần tử thành một stream rồi gộp phẳng lại.
- q: orElse và orElseGet khác nhau ở đâu?
  a: orElse luôn tính giá trị mặc định, kể cả khi không cần. orElseGet chỉ gọi hàm khi Optional rỗng.
- q: LTS mới nhất và LTS kế tiếp là bản nào?
  a: Java 25 (9/2025). Oracle dự kiến LTS kế tiếp là Java 29 (9/2027).
sources:
- title: 'JDK 25: danh sách tính năng'
  url: https://openjdk.org/projects/jdk/25/
- title: 'JDK 27: danh sách tính năng'
  url: https://openjdk.org/projects/jdk/27/
- title: 'JEP 444: Virtual Threads'
  url: https://openjdk.org/jeps/444
- title: 'JEP 491: Synchronize Virtual Threads without Pinning'
  url: https://openjdk.org/jeps/491
- title: 'JEP 506: Scoped Values'
  url: https://openjdk.org/jeps/506
- title: 'JEP 533: Structured Concurrency (preview lần 7)'
  url: https://openjdk.org/jeps/533
---

### 4.1 Java 8: Stream, Optional, Lambda, CompletableFuture

#### Stream — transform / filter / aggregate

🧪 **Ví dụ:** lấy tên các user trên 18 tuổi, sắp xếp:

```java
List<String> names = users.stream()
    .filter(u -> u.getAge() > 18)
    .map(User::getName)
    .sorted()
    .collect(Collectors.toList());
```

**Trade-off cần biết:**

- Debug khó hơn `for` (xem 4.2).
- Chain quá dài → khó đọc.
- Với collection **nhỏ**, Stream có overhead so với `for`.
- **`parallelStream()`** dùng chung `ForkJoinPool.commonPool()` → chỉ nên dùng khi **dữ liệu lớn + CPU-bound**. ❌ **Không** dùng cho I/O-bound (gọi API/DB) vì sẽ làm nghẽn commonPool dùng chung của toàn JVM.

#### Optional

✅ **Chỉ dùng làm kiểu trả về** của method để buộc người gọi xử lý trường hợp "không có".

```java
Optional<User> findById(Long id);                       // ✅ tốt
String name = repo.findById(1L).map(User::getName).orElse("N/A");
```

❌ **Anti-pattern:**

```java
class Order { private Optional<Customer> customer; }   // ❌ làm field Entity
void send(Optional<String> email) {...}                // ❌ làm parameter
repo.findById(1L).get();                               // ❌ get() bừa → NoSuchElementException
```

#### Lambda

**Lợi ích:** giảm boilerplate (thay anonymous class), code **declarative**, truyền **behavior như tham số**, là nền tảng cho Stream/CompletableFuture/Optional; có **method reference** `User::getName`.

🧪 Trước và sau:

```java
// Trước
list.sort(new Comparator<User>() { public int compare(User a, User b){ return a.getAge()-b.getAge(); } });
// Sau
list.sort(Comparator.comparingInt(User::getAge));
```

**Giới hạn:**

- Lambda dài thì khó đọc/khó test → **extract thành method có tên**.
- Biến được capture phải **effectively final** (không được gán lại). Workaround khi cần đếm: `AtomicInteger`.

```java
int count = 0;
list.forEach(x -> count++);            // ❌ lỗi compile
AtomicInteger count = new AtomicInteger();
list.forEach(x -> count.incrementAndGet());   // ✅
```

- Lần gọi **đầu tiên** có overhead do `invokedynamic`.

#### CompletableFuture — ghép các tác vụ bất đồng bộ

| Hàm | Ý nghĩa | Tương tự |
| --- | --- | --- |
| `thenApply` | biến đổi kết quả | `map` |
| `thenCompose` | nối với 1 tác vụ async khác | `flatMap` |
| `thenCombine` | gộp kết quả 2 tác vụ độc lập | |
| `allOf` / `anyOf` | chờ tất cả / chờ cái đầu tiên | |
| `exceptionally` / `handle` | xử lý lỗi | |

🧪 **Ví dụ: gọi 2 API song song rồi gộp**

```java
CompletableFuture<User> userF   = CompletableFuture.supplyAsync(() -> userApi.get(id), ioExecutor);
CompletableFuture<List<Order>> ordersF = CompletableFuture.supplyAsync(() -> orderApi.get(id), ioExecutor);

Profile profile = userF.thenCombine(ordersF, Profile::new)
                       .exceptionally(ex -> Profile.empty())
                       .join();
```

**Cần lưu ý (production):**

- ✅ Dùng **custom Executor** (như `ioExecutor` ở trên) thay vì `commonPool` mặc định.
- ✅ **Xử lý exception đúng chỗ** (nếu không ai gọi `join()`/`get()` hay gắn `exceptionally`/`whenComplete`, lỗi nằm im trong future và không hiện ra log).
- ✅ **Propagate MDC / trace ID** qua các thread — vì MDC dùng ThreadLocal, sang thread khác là mất log context (xem 15.6).

### 4.2 Vì sao stack trace trong Stream khó đọc

🧪 **Ví dụ stack trace khi lỗi trong `map`:**

```
at com.x.OrderService.lambda$process$3(OrderService.java:42)
at java.base/java.util.stream.ReferencePipeline$3$1.accept(ReferencePipeline.java:197)
at java.base/java.util.ArrayList$ArrayListSpliterator.forEachRemaining(...)
at java.base/java.util.stream.AbstractPipeline.copyInto(AbstractPipeline.java:509)
... (hàng chục dòng frame nội bộ)
at com.x.OrderService.process(OrderService.java:40)
```

**Các lý do:**

1. **Internal iteration:** JVM tự điều khiển vòng lặp → bạn mất biến index / phần tử đang xử lý.
2. Stack bị "ô nhiễm" bởi frame nội bộ (`ReferencePipeline$3.accept`, `AbstractPipeline.copyInto`…).
3. Lambda biên dịch thành **synthetic method** tên `lambda$method$0,1,2` → khó biết cái nào là cái nào.
4. **Lazy evaluation:** lỗi hiện ở *terminal operation* (`collect`) dù nguyên nhân nằm ở `map` phía trên.
5. **`parallelStream`:** lỗi xảy ra trên thread khác → mất MDC/ThreadLocal.

✅ **Cách khắc phục:**

```java
// Tách lambda phức tạp thành method có tên
.map(this::toOrderDto)

// Hoặc try-catch + log input ngay trong lambda
.map(o -> { try { return toDto(o); }
            catch (Exception e) { log.error("Lỗi với order {}", o.getId(), e); throw e; } })
```

Hoặc dùng `for` khi cần dễ debug.

### 4.3 ForkJoinPool & so sánh với CompletableFuture

**ForkJoinPool (Java 7)** — chia để trị: `fork` (chia nhỏ bài toán) → `join` (gộp kết quả), dùng `RecursiveTask`.

🧪 **Ví dụ: tính tổng mảng bằng chia để trị**

```java
class SumTask extends RecursiveTask<Long> {
    int[] a; int lo, hi;
    protected Long compute() {
        if (hi - lo <= 1000) { long s=0; for (int i=lo;i<hi;i++) s+=a[i]; return s; }
        int mid = (lo+hi)/2;
        SumTask left = new SumTask(a, lo, mid), right = new SumTask(a, mid, hi);
        left.fork();                       // đẩy task trái cho thread khác
        return right.compute() + left.join();
    }
}
```

**Cơ chế work-stealing:** mỗi worker có **deque riêng** (hàng đợi 2 đầu).

- **Chủ sở hữu (owner)** lấy task từ **đầu** deque (kiểu LIFO) → tận dụng *cache locality*, hợp với đệ quy chia để trị.
- Thread **rảnh** sẽ "ăn cắp" từ **đuôi** deque của thread đang bận → lấy task **cũ/lớn hơn** (nhiều việc hơn, ít phải đi ăn cắp lại).
- 💡 **Ví dụ:** thread A fork task 3 rồi task 5 → deque của A là `[5,3]` (5 ở đầu). A tự làm 5; thread B rảnh sẽ lấy **3** từ đuôi (không phải 5).
- Task nộp từ **bên ngoài** (`submit`) đi vào **external queue**, gần giống FIFO.
- **Không có "dispatcher" trung tâm:** mỗi worker làm hết **deque riêng** rồi **quét các queue khác** (gồm deque của worker khác và các submission queue bên ngoài) để lấy việc, không có thứ tự ưu tiên cố định giữa hai loại. Phi tập trung nên **scale tốt**.

**Hạn chế của ForkJoinPool thuần:** chỉ hợp **CPU-bound** chia nhỏ được; API cứng; xử lý lỗi thủ công.

**CompletableFuture** là lớp API cao hơn chạy **trên cùng engine** (mặc định `commonPool`, hoặc Executor tuỳ chọn), dùng để **ghép nhiều tác vụ async I/O**.

| | ForkJoinPool | CompletableFuture |
| --- | --- | --- |
| Mục đích | Chia bài toán CPU lớn thành nhiều phần nhỏ | Ghép chuỗi/đồng thời nhiều tác vụ async |
| Hợp với | CPU-bound | I/O-bound (gọi API, DB) |
| API | Thấp, cứng | Cao, linh hoạt, có xử lý lỗi |

### 4.4 Java 17 (LTS)

- **Sealed classes:** giới hạn ai được kế thừa (`sealed interface Shape permits Circle, Square`).
- **Pattern matching cho `instanceof`** (có từ 16): `if (o instanceof String s) { s.length(); }` — khỏi ép kiểu thủ công.
- **Records** (có từ 16): class dữ liệu bất biến gọn: `record Point(int x, int y) {}`.
- **Strong encapsulation** của JDK internals: không còn truy cập tuỳ tiện các class nội bộ bằng reflection.

### 4.5 Java 21 (LTS)

- **Virtual Threads** (JEP 444) — xem 4.6.
- **Pattern matching cho `switch`** và **Record patterns**.
- **Sequenced Collections:** thêm `getFirst()`, `getLast()`, `reversed()` cho List/Deque/LinkedHashSet…
- **Structured Concurrency** (preview): quản lý nhóm tác vụ như một đơn vị. Tới Java 27 **vẫn là preview** (lần thứ bảy), chưa nên dùng ở production.

### 4.6 Virtual Thread chi tiết

**Vấn đề cũ:** platform thread ~1MB stack, chỉ chạy được **vài nghìn** → buộc dùng pool nhỏ (VD 200) + **reactive** (WebFlux) để xử lý nhiều request → code khó viết, khó debug.

**Virtual thread (Java 21):**

- Rất nhẹ: stack nằm trên heap và lớn dần theo nhu cầu (từ vài trăm byte), tạo hàng triệu cái được.
- Được **mount** lên **carrier thread** (platform thread thật; số carrier ≈ số core).
- Khi gặp **block I/O** (chờ DB, chờ HTTP) → **unmount**, nhường carrier cho virtual thread khác (cơ chế **continuation**, giống coroutine Kotlin/Go).
- → Bạn viết code **blocking bình thường, tuần tự, dễ đọc** mà vẫn đạt concurrency khổng lồ.

🧪 **Cách dùng:**

```java
Thread.ofVirtual().start(() -> handle(request));
try (var exec = Executors.newVirtualThreadPerTaskExecutor()) {
    exec.submit(() -> callApi());     // mỗi task 1 virtual thread, không cần pool
}
// Spring Boot 3.2+: spring.threads.virtual.enabled=true
```

**Vì sao connection pool "nổ" khi mới dùng virtual thread?**

- Trước đây, Tomcat có ~**200 thread**: con số này vô tình là **van điều tiết ngầm (backpressure ẩn)** đứng trước DB pool (VD chỉ **20 connection**) — tối đa 200 request cùng tranh 20 connection.
- Virtual thread **bỏ giới hạn 200** → hàng chục nghìn request cùng lúc ùa tới connection pool → xếp hàng, **timeout, lỗi dây chuyền**.
- ⚠️ Đây **không phải bug** của virtual thread, mà là **bottleneck dịch chuyển xuống tầng dưới** (DB pool).

**Thread pinning — câu trả lời phụ thuộc phiên bản JDK:**

- **JDK 21–23:** virtual thread đang trong khối `synchronized` mà bị **block** → bị **ghim** vào carrier, carrier không chạy được thread khác → mất lợi ích. Cách tránh: dùng `ReentrantLock` ở đoạn có block I/O, và nâng driver/thư viện lên bản đã sửa.
- **JDK 24 trở lên (gồm Java 25 LTS):** JEP 491 cho phép virtual thread **nhả carrier ngay cả trong `synchronized`**. Không cần đổi sang `ReentrantLock` vì lý do này nữa.
- Vẫn bị ghim ở mọi bản: block khi đang có **native frame** trên stack (native gọi ngược về Java, đang nạp class hoặc chạy static initializer). Riêng việc **chờ thread khác** khởi tạo class thì từ JDK 26 phần lớn không còn ghim.
- Phát hiện bằng sự kiện JFR `jdk.VirtualThreadPinned`.

✅ **Bài học:** tự thêm giới hạn concurrency ở downstream:

```java
Semaphore dbPermits = new Semaphore(20);   // tối đa 20 cùng truy cập DB
dbPermits.acquire();
try { repo.query(); } finally { dbPermits.release(); }
```

🎤 **Câu trả lời mẫu:** "Virtual thread giúp mở rộng concurrency mà không cần reactive, nhưng bỏ luôn van điều tiết ngầm của thread pool, nên em phải chủ động giới hạn ở downstream bằng Semaphore hoặc rate limiter, và nếu còn ở JDK 21–23 thì để ý pinning với synchronized (từ JDK 24 đã hết)."

### 4.7 📊 Sơ đồ Stream pipeline (lazy — chưa có terminal thì chưa chạy)

```
 SOURCE            INTERMEDIATE (lazy)                    TERMINAL (kích hoạt chạy)
┌────────┐   ┌────────┐   ┌────────┐   ┌────────┐       ┌────────────┐
│ users  │──▶│ filter │──▶│  map   │──▶│ sorted │──────▶│ collect()  │──▶ List<String>
│ .stream│   │ age>18 │   │ getName│   │        │       │            │
└────────┘   └────────┘   └────────┘   └────────┘       └────────────┘
   Từng phần tử đi qua cả chuỗi (trừ sorted phải gom hết rồi mới sort)
```

- **Stateless** (`filter`, `map`): xử lý từng phần tử độc lập. **Stateful** (`sorted`, `distinct`): phải giữ dữ liệu → tốn bộ nhớ, không "stream" thật sự.
- **Short-circuit** (`findFirst`, `limit`, `anyMatch`): dừng sớm khi đủ.

🧪 **`groupingBy`** (hay gặp):

```java
Map<String, List<Order>> byUser = orders.stream().collect(Collectors.groupingBy(Order::getUserId));
Map<String, Long> count = orders.stream().collect(Collectors.groupingBy(Order::getStatus, Collectors.counting()));
```

### 4.8 📊 Sơ đồ CompletableFuture: chạy song song rồi gộp

```
                    ┌── supplyAsync(getUser)   ──▶ userF   ──┐
 thread gọi ───────▶│                                         ├─ thenCombine ──▶ Profile
 (không bị chặn)    └── supplyAsync(getOrders) ──▶ ordersF ──┘                       │
                                                                              exceptionally → fallback
 Thời gian: max(getUser, getOrders)  thay vì  getUser + getOrders
```

- `thenApply` = biến đổi (như `map`); `thenCompose` = nối thêm một tác vụ async (như `flatMap`) — dùng `thenCompose` khi bước kế tiếp **trả về CompletableFuture** để tránh bị lồng `CF<CF<T>>`.

### 4.9 📊 Sơ đồ work-stealing của ForkJoinPool

```
 Worker A (bận)           Worker B (rảnh)          Worker C (bận)
 deque: [5][3][1]          deque: []                deque: [9][8]
         ▲    ▲                      ▲                      ▲
         │    └── "đuôi": B ăn cắp ─┘ (lấy task 1 cũ/lớn nhất)
         └── "đầu": A tự lấy (LIFO, task 5 mới nhất, cache còn nóng)
 Task nộp từ ngoài ──▶ external queue (gần FIFO) ──▶ worker nào rảnh lấy
```

### 4.10 📊 Sơ đồ virtual thread: mount / unmount

```
 Virtual threads (hàng nghìn..triệu)         Carrier threads (≈ số core)
 ┌─────┐┌─────┐┌─────┐┌─────┐┌─────┐             ┌────────┐ ┌────────┐
 │ VT1 ││ VT2 ││ VT3 ││ VT4 ││ VT5 │   mount ──▶ │ OS thr1│ │ OS thr2│
 └─────┘└─────┘└─────┘└─────┘└─────┘             └────────┘ └────────┘
 VT1 gọi DB (chờ I/O) ─▶ UNMOUNT (lưu stack vào heap) ─▶ carrier chạy VT4 ngay
 DB trả về ─▶ VT1 xếp hàng ─▶ MOUNT lại lên một carrier rảnh
 JDK 21–23: VT1 đang trong synchronized + block ─▶ PINNED: carrier bị giữ ✖
 JDK 24+  : synchronized + block vẫn UNMOUNT được ✔ (chỉ native frame mới còn bị ghim)
```

### 4.11 📊 Bottleneck dịch chuyển khi dùng virtual thread

```
TRƯỚC (Tomcat 200 thread):   Request ─▶ [200 thread] ─▶ [DB pool: 20] ─▶ DB
                                         ▲ van điều tiết ngầm: tối đa 200 cùng lúc

SAU (virtual thread):        Request ─▶ [~không giới hạn] ─▶ [DB pool: 20] ─▶ DB
                                         50 000 request ─▶ xếp hàng ─▶ timeout ✖

FIX: thêm van điều tiết có chủ đích:   ─▶ [Semaphore 20] ─▶ [DB pool: 20] ─▶ DB
```

### 4.12 Bảng tóm tắt tính năng Java 9 → 27 (hay hỏi)

| Version | Tính năng đáng nhớ |
| --- | --- |
| 9 | Module system (JPMS), `List.of`, `Map.of` (immutable), G1 mặc định |
| 10 | `var` (suy luận kiểu biến cục bộ) |
| 11 (LTS) | `HttpClient` chuẩn, `String.isBlank/lines/strip`, chạy file `.java` trực tiếp |
| 14–16 | `switch` expression, **text block** `"""`, **record** (16), pattern `instanceof` |
| 17 (LTS) | **sealed class**, strong encapsulation |
| 21 (LTS) | **virtual thread**, pattern `switch`, record patterns, sequenced collections |
| 22–24 | Unnamed variables `_` (22), Generational ZGC mặc định (23), **virtual thread hết bị ghim bởi `synchronized`** (24), Stream Gatherers (24) |
| **25 (LTS)** | **Scoped Values**, compact object headers, Generational Shenandoah, compact source file + instance `main`, flexible constructor bodies |
| 26–27 | HTTP/3 cho `HttpClient` (26), **G1 mặc định ở mọi môi trường** (27), compact object headers bật mặc định (27) |

🧪 **Code Java hiện đại gọn hơn:**

```java
record Point(int x, int y) {}                         // class dữ liệu bất biến 1 dòng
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

### 4.13 Cập nhật và mở rộng

**Java 25 (LTS, 9/2025) có gì đáng kể khi phỏng vấn?**

| Tính năng | Ý nghĩa |
| --- | --- |
| **Scoped Values** (JEP 506) | Chia sẻ dữ liệu bất biến xuống các lời gọi bên trong, thay `ThreadLocal` khi có rất nhiều virtual thread |
| **Flexible constructor bodies** (JEP 513) | Được kiểm tra tham số **trước** `super(...)` |
| **Module import** (JEP 511) | `import module java.base;` |
| **Compact source files** (JEP 512) | `void main() { IO.println("Xin chào"); }` là chương trình hợp lệ |

```java
static final ScopedValue<String> USER = ScopedValue.newInstance();

ScopedValue.where(USER, "an").run(() -> handle());   // trong handle(): USER.get() → "an"
```

**`Stream.toList()`** (Java 16) ngắn hơn `collect(Collectors.toList())` nhưng trả về list **không sửa được**.

**Đừng so sánh bằng phép trừ.** `(a, b) -> a.getAge() - b.getAge()` có thể tràn số với giá trị lớn hoặc âm. Dùng `Comparator.comparingInt(User::getAge)`.
