---
number: 4
title: 'Java 8 → 27: tính năng cần biết'
core: "Java 8 mang tới stream và lambda. Java 17 giúp class dữ liệu ngắn gọn. Java 21 đổi cách viết code chạy đồng thời bằng virtual thread. Java 25 là bản LTS mới nhất."
ideas:
- "**Stream** rất lười: chưa gọi bước cuối (terminal operation) thì chưa có gì chạy. Dùng stream để biến dữ liệu này thành dữ liệu khác, đừng dùng để sửa thứ bên ngoài."
- "**CompletableFuture** nối các việc bất đồng bộ lại với nhau. Khi có việc phải chờ I/O, luôn truyền executor của riêng bạn."
- "**record + sealed + pattern matching** đi cùng một đội. Chúng mô tả dữ liệu rõ ràng, và trình biên dịch báo khi bạn quên một trường hợp."
- "**Virtual thread** cho phép nhiều việc cùng **chờ I/O** hơn. Chúng không làm phép tính nhanh hơn. Đừng đưa chúng vào pool. Muốn bảo vệ tài nguyên ít ỏi, dùng `Semaphore`."
quiz:
- q: Vì sao không nên pool virtual thread?
  a: "Chúng rất rẻ, nên mỗi việc cứ tạo một cái. Pool chỉ có ích khi thứ đó tốn kém để tạo. Muốn giới hạn kết nối database, dùng Semaphore."
- q: synchronized có ghim virtual thread không?
  a: "JDK 21–23 thì có. Từ JDK 24 (JEP 491) thì không. Còn nếu có code native trên stack thì bản nào cũng bị ghim."
- q: map và flatMap khác nhau thế nào?
  a: "map biến một phần tử thành một phần tử. flatMap biến một phần tử thành cả một stream, rồi nối mọi stream lại thành một."
- q: orElse và orElseGet khác nhau ở đâu?
  a: "orElse luôn tính giá trị mặc định, kể cả khi không cần. orElseGet chỉ tính khi Optional rỗng."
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

#### Stream: biến đổi, lọc, tổng hợp

🧪 **Ví dụ:** lấy tên các user trên 18 tuổi, sắp xếp:

```java
List<String> names = users.stream()
    .filter(u -> u.getAge() > 18)
    .map(User::getName)
    .sorted()
    .collect(Collectors.toList());
```

**Cái giá phải trả:**

- Debug khó hơn `for` (xem 4.2).
- Chuỗi quá dài thì khó đọc.
- Với danh sách **nhỏ**, `for` đơn giản nhanh hơn một chút.
- **`parallelStream()`** dùng `ForkJoinPool.commonPool()`, cái pool cả JVM dùng chung. Chỉ dùng khi **dữ liệu rất nhiều và chỉ tính toán**. ❌ **Không bao giờ** dùng để gọi API hay DB: việc đứng chờ sẽ làm tắc pool của mọi người.

#### Optional

✅ **Chỉ dùng làm kiểu trả về của hàm.** Nó nhắc người gọi rằng có thể không có gì cả.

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

**Vì sao hay:** ít code hơn (khỏi viết anonymous class), bạn nói **muốn gì** thay vì làm thế nào, và có thể **truyền một hành động làm tham số**. Stream, CompletableFuture và Optional đều cần nó. Còn có cách viết ngắn hơn là **method reference**: `User::getName`.

🧪 Trước và sau:

```java
// Trước
list.sort(new Comparator<User>() { public int compare(User a, User b){ return a.getAge()-b.getAge(); } });
// Sau
list.sort(Comparator.comparingInt(User::getAge));
```

**Hạn chế:**

- Lambda dài thì khó đọc và khó test. **Hãy tách ra thành một hàm có tên.**
- Lambda chỉ dùng được biến bên ngoài khi biến đó không bao giờ đổi (**effectively final**). Cần bộ đếm? Dùng `AtomicInteger`.

```java
int count = 0;
list.forEach(x -> count++);            // ❌ lỗi compile
AtomicInteger count = new AtomicInteger();
list.forEach(x -> count.incrementAndGet());   // ✅
```

- Lần gọi **đầu tiên** hơi chậm, vì `invokedynamic`.

#### CompletableFuture: nối các việc bất đồng bộ

| Hàm | Ý nghĩa | Tương tự |
| --- | --- | --- |
| `thenApply` | biến đổi kết quả | `map` |
| `thenCompose` | xong việc này thì chạy tiếp một việc bất đồng bộ khác | `flatMap` |
| `thenCombine` | ghép kết quả của 2 việc không phụ thuộc nhau |  |
| `allOf` / `anyOf` | chờ tất cả / chờ cái xong đầu tiên |  |
| `exceptionally` / `handle` | xử lý lỗi | |

🧪 **Ví dụ: gọi 2 API song song rồi gộp**

```java
CompletableFuture<User> userF   = CompletableFuture.supplyAsync(() -> userApi.get(id), ioExecutor);
CompletableFuture<List<Order>> ordersF = CompletableFuture.supplyAsync(() -> orderApi.get(id), ioExecutor);

Profile profile = userF.thenCombine(ordersF, Profile::new)
                       .exceptionally(ex -> Profile.empty())
                       .join();
```

**Trên production, nhớ:**

- ✅ Truyền **Executor của riêng bạn** (như `ioExecutor` ở trên). Đừng dùng `commonPool` mặc định.
- ✅ **Luôn xử lý lỗi.** Nếu không ai gọi `join()`/`get()` hay gắn `exceptionally`/`whenComplete`, lỗi nằm im trong future. Bạn sẽ không bao giờ thấy nó trong log.
- ✅ **Mang trace ID sang thread mới.** Ngữ cảnh log (MDC) nằm trong ThreadLocal, nên thread khác không thấy (xem 15.6).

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

**Vì sao khó:**

1. **JVM chạy vòng lặp, không phải bạn.** Nên bạn không biết phần tử nào gây lỗi.
2. Stack trace đầy những dòng nội bộ của Java (`ReferencePipeline$3.accept`, `AbstractPipeline.copyInto`…).
3. Java đặt tên lambda kiểu `lambda$method$0,1,2`. Bạn không biết đó là cái nào.
4. **Stream rất lười:** lỗi hiện ra ở bước cuối (`collect`), nhưng nguyên nhân nằm ở `map` phía trên.
5. Với **`parallelStream`**, lỗi xảy ra ở thread khác, nên mất luôn ngữ cảnh log.

✅ **Cách khắc phục:**

```java
// Tách lambda phức tạp thành method có tên
.map(this::toOrderDto)

// Hoặc try-catch + log input ngay trong lambda
.map(o -> { try { return toDto(o); }
            catch (Exception e) { log.error("Lỗi với order {}", o.getId(), e); throw e; } })
```

Hoặc dùng `for` bình thường khi cần dễ debug hơn.

### 4.3 ForkJoinPool & so sánh với CompletableFuture

**ForkJoinPool (Java 7)** cắt một bài toán lớn thành nhiều bài nhỏ. `fork` để chia, `join` để gộp kết quả. Bạn viết nó dưới dạng `RecursiveTask`.

🧪 **Ví dụ: cộng một mảng lớn bằng cách cắt nhỏ ra**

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

**Work stealing:** mỗi worker có **danh sách việc riêng** (deque: lấy được ở cả hai đầu).

- **Chủ** lấy từ **đầu**: việc mới nhất trước (LIFO). Dữ liệu của nó nhiều khả năng còn trong cache CPU, nên rất nhanh.
- Thread **rảnh** "trộm" từ **đuôi** của thread bận. Nó lấy được việc **cũ nhất và lớn nhất**, nên không phải đi trộm nhiều lần.
- 💡 **Ví dụ:** thread A fork việc 3, rồi việc 5. Deque của nó là `[5,3]`, với 5 ở đầu. A tự làm 5. B đang rảnh, trộm **3** từ đuôi.
- Việc gửi từ **bên ngoài** (`submit`) vào một hàng đợi riêng, gần như vào trước ra trước (FIFO).
- **Không có ai đứng ra chia việc.** Mỗi worker làm hết **deque của mình**, rồi ngó sang các hàng đợi khác. Không có thứ tự cố định giữa chúng. Không có "sếp" ở giữa nên **nhiều thread vẫn nhanh**.

**Hạn chế:** chỉ hợp với **việc tính toán** chia nhỏ được. API khó dùng, và bạn phải tự xử lý lỗi.

**CompletableFuture** chạy trên **cùng động cơ đó** (`commonPool`, hoặc Executor của bạn), nhưng dễ dùng hơn. Nó sinh ra để **nối nhiều việc I/O bất đồng bộ**.

| | ForkJoinPool | CompletableFuture |
| --- | --- | --- |
| Để làm gì | Cắt một phép tính lớn thành nhiều phép nhỏ | Chạy nhiều việc bất đồng bộ, nối tiếp hoặc song song |
| Hợp với | CPU-bound | I/O-bound (gọi API, DB) |
| API | Thô sơ, ít linh hoạt | Dễ ghép, có sẵn xử lý lỗi |

### 4.4 Java 17 (LTS)

- **Sealed class:** bạn liệt kê ai được phép kế thừa (`sealed interface Shape permits Circle, Square`).
- **Pattern matching cho `instanceof`** (từ 16): `if (o instanceof String s) { s.length(); }`. Không phải tự ép kiểu nữa.
- **Record** (từ 16): class dữ liệu viết trong một dòng, không sửa được: `record Point(int x, int y) {}`.
- **Phần ruột của JDK bị đóng lại.** Reflection không còn tự do mở class nội bộ của Java (strong encapsulation).

### 4.5 Java 21 (LTS)

- **Virtual Threads** (JEP 444): xem 4.6.
- **Pattern matching cho `switch`** và **Record patterns**.
- **Sequenced Collections:** thêm `getFirst()`, `getLast()`, `reversed()` cho List/Deque/LinkedHashSet…
- **Structured Concurrency** (preview): coi một nhóm việc như một việc. Ở Java 27 nó **vẫn là preview** (lần thứ bảy), nên chưa nên dùng trên production.

### 4.6 Virtual Thread chi tiết

**Vấn đề cũ:** platform thread cần stack ~1MB, nên chỉ có được **vài nghìn** cái. Muốn phục vụ nhiều request, bạn phải dùng pool nhỏ (ví dụ 200) cộng code **reactive** (WebFlux). Loại code này khó viết và khó debug.

**Virtual thread (Java 21):**

- Nó rất nhẹ. Stack của nó nằm trên heap, ban đầu chỉ vài trăm byte. Bạn tạo được hàng triệu cái.
- Muốn chạy, nó **ngồi lên** một thread thật, gọi là **carrier thread**. Số carrier xấp xỉ số core CPU.
- Khi phải **chờ I/O** (DB, HTTP), nó **rời** carrier, và virtual thread khác ngồi vào. (Cơ chế này gọi là **continuation**. Kotlin coroutine và goroutine cũng hoạt động tương tự.)
- Nhờ vậy bạn viết **code bình thường, từng dòng, dễ đọc**, mà vẫn phục vụ được rất nhiều request.

🧪 **Cách dùng:**

```java
Thread.ofVirtual().start(() -> handle(request));
try (var exec = Executors.newVirtualThreadPerTaskExecutor()) {
    exec.submit(() -> callApi());     // mỗi task 1 virtual thread, không cần pool
}
// Spring Boot 3.2+: spring.threads.virtual.enabled=true
```

**Vì sao connection pool "nổ" khi mới chuyển sang virtual thread?**

- Trước đây Tomcat có ~**200 thread**. Con số này là một **giới hạn ngầm**. Tối đa 200 request tranh nhau, ví dụ, **20 kết nối DB**.
- Virtual thread **bỏ mất giới hạn 200** đó. Giờ hàng chục nghìn request cùng lao vào pool. Chúng xếp hàng, rồi **timeout**, và lỗi lan sang chỗ khác.
- ⚠️ Đây **không phải bug** của virtual thread. **Chỗ hẹp chỉ chuyển xuống dưới**, tới DB pool.

**Bị ghim (pinning: virtual thread kẹt lại trên carrier) tuỳ vào phiên bản JDK:**

- **JDK 21–23:** virtual thread **đứng chờ** trong `synchronized` thì **bị kẹt** trên carrier, và không ai khác dùng được carrier đó. Để tránh, dùng `ReentrantLock` quanh chỗ có I/O, và cập nhật driver, thư viện.
- **JDK 24 trở đi (kể cả Java 25 LTS):** nhờ JEP 491, virtual thread **rời được carrier ngay cả trong `synchronized`**. Không cần đổi sang `ReentrantLock` vì lý do này nữa.
- Bản nào cũng vẫn bị kẹt khi có **code native** trên stack: code native gọi ngược vào Java, nạp class, hoặc chạy static initializer. Từ JDK 26, chỉ **chờ thread khác** khởi tạo class thì hầu như không bị ghim nữa.
- JFR chỉ ra cho bạn: tìm sự kiện `jdk.VirtualThreadPinned`.

✅ **Bài học:** tự đặt giới hạn trước chỗ yếu phía sau:

```java
Semaphore dbPermits = new Semaphore(20);   // tối đa 20 cùng truy cập DB
dbPermits.acquire();
try { repo.query(); } finally { dbPermits.release(); }
```

🎤 **Trả lời mẫu:** "Với virtual thread, tôi phục vụ được nhiều request mà vẫn viết code bình thường. Nhưng nó cũng bỏ mất giới hạn ngầm mà thread pool từng cho ta. Vì vậy tôi tự giới hạn lời gọi database bằng Semaphore hoặc rate limiter. Trên JDK 21–23 tôi còn để ý chuyện bị ghim trong synchronized. Từ JDK 24 thì đã hết."

### 4.7 📊 Sơ đồ Stream pipeline (lazy — chưa có terminal thì chưa chạy)

```
 SOURCE            INTERMEDIATE (lazy)                    TERMINAL (kích hoạt chạy)
┌────────┐   ┌────────┐   ┌────────┐   ┌────────┐       ┌────────────┐
│ users  │──▶│ filter │──▶│  map   │──▶│ sorted │──────▶│ collect()  │──▶ List<String>
│ .stream│   │ age>18 │   │ getName│   │        │       │            │
└────────┘   └────────┘   └────────┘   └────────┘       └────────────┘
   Từng phần tử đi qua cả chuỗi (trừ sorted phải gom hết rồi mới sort)
```

- Bước **stateless** (`filter`, `map`) chỉ nhìn từng phần tử. Bước **stateful** (`sorted`, `distinct`) phải giữ nhiều phần tử, nên tốn bộ nhớ.
- Bước **short-circuit** (`findFirst`, `limit`, `anyMatch`) dừng ngay khi đã đủ.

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

- `thenApply` biến đổi kết quả (giống `map`). `thenCompose` chạy tiếp một việc bất đồng bộ (giống `flatMap`). Dùng `thenCompose` khi bước sau **trả về CompletableFuture**. Nếu không, bạn nhận future lồng trong future: `CF<CF<T>>`.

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
| **Scoped Values** (JEP 506) | Đưa dữ liệu không đổi cho mọi hàm bạn gọi bên dưới. Tốt hơn `ThreadLocal` khi có rất nhiều virtual thread |
| **Flexible constructor bodies** (JEP 513) | Được kiểm tra tham số **trước khi** gọi `super(...)` |
| **Module import** (JEP 511) | `import module java.base;` |
| **Compact source files** (JEP 512) | `void main() { IO.println("Xin chào"); }` là chương trình hợp lệ |

```java
static final ScopedValue<String> USER = ScopedValue.newInstance();

ScopedValue.where(USER, "an").run(() -> handle());   // trong handle(): USER.get() → "an"
```

**`Stream.toList()`** (Java 16) ngắn hơn `collect(Collectors.toList())`, nhưng danh sách trả về **không sửa được**.

**Đừng so sánh bằng phép trừ.** `(a, b) -> a.getAge() - b.getAge()` cho sai dấu khi số rất lớn hoặc âm (tràn số). Dùng `Comparator.comparingInt(User::getAge)`.
