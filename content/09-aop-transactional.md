---
number: 9
title: AOP & @Transactional
core: "@Transactional chạy nhờ proxy. Proxy mở transaction, gọi hàm của bạn, rồi đóng lại. Lời gọi không đi qua proxy thì không có transaction."
ideas:
- "Lỗi hay gặp nhất là **self-invocation**: bạn gọi `this.method()` trong cùng class, nên lời gọi không đi qua proxy."
- "Spring chỉ rollback với `RuntimeException` và `Error`. Bắt lỗi rồi im lặng thì transaction vẫn commit."
- "**Propagation**: nếu đã có sẵn transaction thì sao? **Isolation**: tôi thấy được bao nhiêu việc người khác đang làm?"
- "Giữ transaction **thật ngắn**. **Đừng bao giờ gọi HTTP sang hệ thống khác** bên trong nó."
quiz:
- q: Method A gọi this.B(), B có @Transactional(REQUIRES_NEW). Có transaction mới không?
  a: "Không. Lời gọi ở trong cùng class nên không đi qua proxy. Hãy chuyển B sang bean khác."
- q: Method ném IOException có rollback không?
  a: "Không, vì nó là checked exception. Thêm rollbackFor = Exception.class."
- q: NOT_SUPPORTED có giúp nhả connection khi gọi API chậm không?
  a: "Không. Transaction bên ngoài chỉ tạm dừng, vẫn giữ connection. Hãy gọi API bên ngoài transaction."
- q: UnexpectedRollbackException xảy ra khi nào?
  a: "Hàm bên trong dùng chung transaction (REQUIRED) rồi lỗi, nên nó đánh dấu \"phải rollback\". Hàm bên ngoài bắt lỗi rồi vẫn muốn commit. Muộn rồi: dấu đã có."
sources:
- title: 'Spring: Declarative transaction management'
  url: https://docs.spring.io/spring-framework/reference/data-access/transaction/declarative.html
- title: 'PostgreSQL: Transaction Isolation'
  url: https://www.postgresql.org/docs/current/transaction-iso.html
---

### 9.1 Proxy & self-invocation

**Cách chạy:** Spring bọc một **lớp vỏ (proxy)** quanh mỗi bean có `@Transactional`, `@Async` hoặc `@Cacheable`. Khi code **bên ngoài** gọi hàm của bạn, nó gặp **proxy** trước. Proxy mở transaction, rồi mới gọi hàm thật. (Proxy được tạo bằng CGLIB, hoặc là JDK dynamic proxy.)

```
Controller → [PROXY: mở transaction] → OrderService thật → [PROXY: commit/rollback]
```

⚠️ **Self-invocation:** trong **cùng class**, bạn gọi `this.method()`. Ở đây `this` là **object thật**, không phải proxy. Nên **không có transaction**. `@Async` và `@Cacheable` cũng không chạy.

🧪 **Ví dụ lỗi kinh điển:**

```java
@Service class OrderService {
    public void placeOrder() {
        validate();
        this.saveAll();                // ❌ gọi nội bộ → @Transactional BỊ BỎ QUA
    }
    @Transactional public void saveAll() { ... }
}
```

**Cách chữa:**

1. **Chuyển hàm sang service khác.** Đây là cách sạch nhất: `orderPersistenceService.saveAll()`.
2. **Inject bean vào chính nó:** `@Autowired @Lazy OrderService self; self.saveAll();`.
3. `AopContext.currentProxy()` (cần bật `exposeProxy = true`).

### 9.2 Khái niệm AOP

**AOP (Aspect-Oriented Programming):** có những việc chỗ nào cũng cần: transaction, log, bảo mật, cache. AOP đưa chúng **ra khỏi code nghiệp vụ** và để ở một chỗ.

| Thuật ngữ | Ý nghĩa | Ví dụ |
| --- | --- | --- |
| **Aspect** | Class làm một việc như vậy | Aspect ghi log |
| **Pointcut** | Chạy **ở đâu** | `execution(* com.x.service.*.*(..))`, `@annotation(Transactional)` |
| **Advice** | **Làm gì** ở đó, và lúc nào | `@Before`, `@After`, `@AfterReturning`, `@AfterThrowing`, `@Around` |
| **Join point** | Nơi code của bạn được phép chen vào | Trong Spring AOP chỉ có **lời gọi hàm** (AspectJ làm được nhiều hơn) |

- `@Around` làm được nhiều nhất: chạy cả trước lẫn sau, thậm chí bỏ qua hàm thật. **`@Transactional` chạy kiểu này.**

🧪 **Ví dụ aspect đo thời gian:**

```java
@Aspect @Component
class TimingAspect {
    @Around("execution(* com.x.service.*.*(..))")
    Object time(ProceedingJoinPoint pjp) throws Throwable {
        long t = System.nanoTime();
        try { return pjp.proceed(); }                      // gọi method thật
        finally { log.info("{} took {}ms", pjp.getSignature(), (System.nanoTime()-t)/1_000_000); }
    }
}
```

**Với `@Transactional`:** advice là một class của Spring, `TransactionInterceptor` (kế thừa `TransactionAspectSupport`), không phải `@Aspect` bạn tự viết. Pointcut là "các hàm có annotation này". Nó chạy như `@Around`: **begin, rồi `proceed()`, rồi commit hoặc rollback**.

### 9.3 Transaction thật ra nằm ở đâu

- Transaction **luôn nằm trong database**. `@Transactional` chỉ nói nó **bắt đầu và kết thúc ở đâu**.
- Lúc bắt đầu, proxy lấy **1 Connection** và gọi `connection.setAutoCommit(false)`. **Mọi câu SQL trong hàm dùng chung Connection này.**
- 💡 **"Chưa commit" không có nghĩa là "chưa có gì xảy ra".** Câu SQL **đã chạy thật**. Database đã ghi thay đổi, và ghi cả thứ cần để lấy lại. (MySQL và Oracle giữ **undo log**. PostgreSQL ghi **một phiên bản mới của dòng**.) Người khác chưa thấy. Rollback thì bỏ thay đổi đi. Commit thì mọi người cùng thấy.

🧪 Chuyển tiền: `UPDATE A -100`, rồi `UPDATE B +100`. Bước 2 lỗi. Rollback lấy lại bước 1, dù nó đã chạy rồi.

### 9.4 Propagation

| Loại | Ý nghĩa | Ví dụ dùng |
| --- | --- | --- |
| **REQUIRED** (mặc định) | Có transaction thì **vào chung**. Chưa có thì **mở mới** | Hầu hết mọi lúc |
| **REQUIRES_NEW** | **Luôn mở cái mới** và tạm dừng cái cũ (cần **2 connection**) | Ghi **audit log** phải giữ lại, kể cả khi việc chính bị rollback |
| **NESTED** | Đặt một **savepoint** trong cùng transaction, để chỉ lấy lại một phần. DB phải hỗ trợ. ⚠️ **`JpaTransactionManager` mặc định không cho dùng NESTED**: savepoint đưa database trở lại, nhưng không đưa object Hibernate đang giữ trong bộ nhớ trở lại | Thử một bước phụ, hỏng thì chỉ bỏ bước đó |
| SUPPORTS | Có thì vào chung. Không có thì chạy không transaction |  |
| NOT_SUPPORTED | **Tạm dừng** transaction và chạy ở ngoài | Code không cần transaction. ⚠️ Cái cũ chỉ **tạm dừng**. Nó **vẫn giữ connection** |
| MANDATORY | **Phải có sẵn** transaction, không thì báo lỗi |  |
| NEVER | Có transaction là báo lỗi |  |

🧪 **Ví dụ REQUIRES_NEW:**

```java
@Transactional
void placeOrder() {
    try { orderRepo.save(o); throw new RuntimeException(); }
    finally { auditService.log("attempt"); }      // auditService.log là REQUIRES_NEW → vẫn commit dù placeOrder rollback
}
```

⚠️ REQUIRES_NEW cần **thêm một connection**. Với pool nhỏ, thread đang giữ 1 connection phải chờ cái thứ hai, và các thread khác cũng thế. Không ai đi tiếp được (**deadlock**).

### 9.5 TransactionManager

- **`PlatformTransactionManager`** mới là người **làm thật**: begin, commit, rollback. `@Transactional` chỉ nói bạn muốn gì. Nhờ vậy bạn đổi được công nghệ (JDBC, JPA, JTA) **mà code nghiệp vụ không đổi**.
- Các loại:
  - `DataSourceTransactionManager` (JDBC thuần);
  - `JpaTransactionManager` (Spring Boot tự tạo khi bạn dùng JPA);
  - `JtaTransactionManager` (nhiều database cùng lúc).
- **Nhiều database thì cần nhiều TransactionManager.** Chọn bằng `@Transactional("name")` hoặc `@Primary`.
- ⚠️ **Hai TransactionManager không cho bạn một transaction ACID trên 2 database.** DB1 đã commit mà DB2 lỗi thì **không** lấy lại DB1 được.

### 9.6 JPA vs JTA/XA

- **JPA thường:** `EntityManager` chạy transaction trên **1 JDBC Connection**, tới một database.
- **JTA/XA:** một **người điều phối** (Atomikos, Narayana, app server) dẫn nhiều database qua **2-Phase Commit (2PC)**:

  1. **Prepare:** hỏi từng bên "sẵn sàng chưa?", và ai cũng trả lời rồi;
  2. **Commit:** tất cả cùng commit. Có một bên nói không thì tất cả rollback.

  - Bạn cần `XADataSource`. `EntityManager` chỉ đưa connection của nó vào transaction lớn. **Người điều phối quyết định lúc commit.**

⚠️ **Vì sao người ta tránh JTA:**

- **Chậm:** 2 lượt đi về qua mạng, và khoá bị giữ suốt thời gian đó.
- Người điều phối là **điểm chết duy nhất (SPOF)**. Nó chết giữa chừng thì các database không biết phải làm gì (**in doubt**).
- **Không hợp với microservice.** Ở đó hãy dùng **Saga** (xem 15.4).

**Cấu hình:**

- 1 DataSource → `spring.datasource.url`.
- Nhiều DataSource: tự đặt key (`app.datasource.primary/secondary`) và tự viết `@Configuration`.
- Chỉ là JTA thật khi có `JtaTransactionManager` và `XADataSource`. Spring Boot 3 đã **bỏ** phần cấu hình sẵn cho Atomikos (các key `spring.jta.atomikos.*` là của Boot 2). Hãy dùng starter do chính Atomikos làm.
- ⚠️ **Có nhiều DataSource không có nghĩa là JTA.**

### 9.7 Isolation Level

**Ba chuyện có thể sai khi hai transaction chạy cùng lúc:**

- **Dirty read:** bạn đọc dữ liệu người khác **chưa commit**. Rồi họ rollback, và bạn đã đọc một thứ chưa từng tồn tại.
- **Non-repeatable read:** bạn đọc **cùng một dòng** hai lần mà ra **hai giá trị khác nhau**, vì có người sửa ở giữa.
- **Phantom read:** bạn chạy **cùng một câu query** hai lần mà ra **số dòng khác nhau**, vì có người thêm hoặc xoá ở giữa.

🧪 **Ví dụ non-repeatable:** T1 đọc số dư: 100. T2 chuyển tiền rồi commit. T1 đọc lại: 50. Hai câu trả lời trong một transaction.

| Level | Dirty | Non-repeatable | Phantom |
| --- | --- | --- | --- |
| READ_UNCOMMITTED | có | có | có |
| **READ_COMMITTED** (default PostgreSQL / Oracle / SQL Server) | không | có | có |
| **REPEATABLE_READ** (mặc định ở MySQL InnoDB; dùng snapshot, và **gap lock** chặn phantom) | không | không | chuẩn SQL cho phép; thực tế **PostgreSQL không bao giờ để xảy ra**, InnoDB thì gần như không |
| SERIALIZABLE | không | không | không |

- Mức **càng cao** càng an toàn nhưng càng chậm. InnoDB và SQL Server **khoá nhiều hơn**. PostgreSQL SERIALIZABLE không bắt bạn chờ, nhưng nó **huỷ một trong hai transaction làm phiền nhau** (lỗi `40001`). Khi đó app **phải thử lại**.
- 💡 **Trong ngân hàng:** chỉ dùng mức cao **ở chỗ ghi số dư**. Để **xem lịch sử giao dịch**, `READ_COMMITTED` là đủ và nhanh hơn.

### 9.8 📊 Sơ đồ proxy và lỗi self-invocation

```
GỌI TỪ NGOÀI (OK)                               GỌI NỘI BỘ this.method() (HỎNG)
Controller                                       placeOrder()  ◀── đã ở trong object thật
   │                                                 │
   ▼                                                 │ this.saveAll()  (đi thẳng, không qua proxy)
┌───────── PROXY ─────────┐                          ▼
│ begin transaction       │                     saveAll()  ◀── @Transactional BỊ BỎ QUA
│   └▶ OrderService thật  │
│ commit / rollback       │                  Fix: gọi qua bean KHÁC (service tách riêng)
└─────────────────────────┘                       Controller ─▶ A(proxy) ─▶ B(proxy).saveAll() ✔
```

### 9.9 📊 Sequence: một lần `@Transactional` hoàn chỉnh

```
Controller      Proxy(TxAspect)       TxManager        OrderService         DB (Connection)
    │ placeOrder()   │                     │                  │                    │
    │───────────────▶│ getTransaction()    │                  │                    │
    │                │────────────────────▶│ setAutoCommit(false) ────────────────▶│
    │                │ proceed()           │                  │                    │
    │                │────────────────────────────────────────▶│ INSERT/UPDATE ───▶│ (ghi tạm: undo/redo log)
    │                │                     │                  │◀──────────────────│
    │                │◀────────────────────────────────────────│ return             │
    │                │ commit()            │                  │                    │
    │                │────────────────────▶│ COMMIT ───────────────────────────────▶│ (dữ liệu hiện ra cho người khác)
    │◀───────────────│                     │                  │                    │
 (nếu ném RuntimeException ở giữa: thay "commit()" bằng "rollback()" → DB huỷ các thay đổi tạm)
```

### 9.10 📊 Propagation: REQUIRED vs REQUIRES_NEW

```
REQUIRED  (A gọi B, cùng 1 transaction, 1 connection)
 A ┌─ TX1 ───────────────────────────────┐
   │  làm việc A ─▶ gọi B (cùng TX1) ─▶  │  B lỗi ─▶ cả TX1 rollback (cả A lẫn B)
   └──────────────────────────────────────┘

REQUIRES_NEW  (B có transaction riêng, connection thứ 2)
 A ┌─ TX1 ──────────────┐
   │  làm việc A        │
   │   ├─ suspend TX1 ─▶ B ┌─ TX2 ─┐  B commit độc lập
   │   │                   └───────┘
   │   └─ resume TX1                      A rollback sau đó → B VẪN còn (VD audit log)
   └────────────────────┘
NESTED: cùng TX1 nhưng B là savepoint → B lỗi chỉ lùi về savepoint, A tiếp tục được.
```

### 9.11 📊 Isolation: cách các hiện tượng xảy ra (dòng thời gian)

```
Dirty read (READ_UNCOMMITTED):
 T1: UPDATE bal=50 ........................ ROLLBACK
 T2:            SELECT bal → 50 (chưa commit!) ← đọc dữ liệu "ma"

Non-repeatable read (READ_COMMITTED):
 T1: SELECT bal → 100 ............ SELECT bal → 50   ← cùng row, 2 lần đọc khác nhau
 T2:            UPDATE bal=50; COMMIT

Phantom read:
 T1: SELECT COUNT(*) WHERE x>10 → 5 ........ SELECT COUNT(*) → 6   ← xuất hiện row mới
 T2:            INSERT (x=20); COMMIT
```

### 9.12 📊 Sequence: 2-Phase Commit (JTA/XA)

```
 Coordinator          DB-1              DB-2
     │── PREPARE ────▶│                 │
     │── PREPARE ──────────────────────▶│
     │◀── "OK, sẵn sàng" ─│              │       (mỗi DB ghi log, GIỮ LOCK chờ lệnh)
     │◀── "OK, sẵn sàng" ────────────────│
     │── COMMIT ─────▶│                 │
     │── COMMIT ───────────────────────▶│
 Nếu 1 bên trả "không": Coordinator gửi ROLLBACK cho tất cả.
 Rủi ro: Coordinator chết giữa 2 pha → DB-1, DB-2 kẹt "in-doubt" và giữ lock ⇒ SPOF, chậm.
```

### 9.13 Mở rộng: các cạm bẫy `@Transactional` hay gặp

| Cạm bẫy | Hậu quả | Cách xử lý |
| --- | --- | --- |
| Gọi `this.x()` trong cùng class | Không có transaction | Chuyển sang bean khác (9.8) |
| Hàm là **private** hoặc **final** (CGLIB không override được) | Annotation không có tác dụng. Hàm `final` còn chạy trên chính proxy, nơi các field được inject là `null` | Bỏ `final`. Từ Spring 6, `protected` và package-private cũng chạy với CGLIB. JDK proxy thì cần public |
| Bắt lỗi rồi chỉ ghi log: `try { ... } catch (Exception e) { log }` | **Không rollback**: proxy không hề thấy lỗi | Ném lại, hoặc gọi `setRollbackOnly()` |
| Ném **checked exception** | Không rollback | `rollbackFor = Exception.class` |
| A bắt lỗi của B (cả hai `REQUIRED`) rồi chạy tiếp | `UnexpectedRollbackException` khi A commit. B đã đánh dấu transaction chung là **rollback-only** | Cho B dùng `REQUIRES_NEW`, hoặc để lỗi đi lên |
| Gọi API chậm bên trong transaction | Connection bị giữ lâu, pool cạn | Gọi API **trước hoặc sau** transaction. `NOT_SUPPORTED` không giúp được: transaction bên ngoài vẫn giữ connection |
| `@Transactional` trên **interface** | Chạy với CGLIB từ Spring 5.0, nhưng không chạy với AspectJ weaving | Đặt trên class là chắc nhất |

- `@Transactional(readOnly = true)` nói với Hibernate: "tôi không sửa gì đâu", nên nó đỡ việc. Nó **không** tự chuyển query sang replica. Muốn vậy, bạn viết `AbstractRoutingDataSource` đọc cờ này (kèm `LazyConnectionDataSourceProxy`).
- `@Transactional(timeout = 5)` cho transaction 5 giây. Spring và driver chỉ xem đồng hồ **khi chạy SQL**. Chúng không cắt ngang code Java. Nên gọi API mất 20 giây thì tới câu SQL kế tiếp mới báo lỗi. Nếu không còn câu SQL nào, nó vẫn có thể commit. Chỉ có tác dụng khi **mở transaction mới** (`REQUIRED`, `REQUIRES_NEW`).
- `@TransactionalEventListener(phase = AFTER_COMMIT)` chỉ gửi email hay sự kiện **sau khi commit thành công**. Nhờ vậy không gửi mail cho việc đã bị rollback.
- ⚠️ Trong listener `AFTER_COMMIT`, transaction cũ **đã kết thúc**. Muốn ghi DB ở đó, thêm `@Transactional(propagation = REQUIRES_NEW)`. Không thì dữ liệu không được commit.

### 9.14 Cập nhật và mở rộng

**Còn hai lỗi người ta hay quên,** ngoài dirty, non-repeatable và phantom read:

- **Lost update:** hai transaction cùng đọc 100, cùng trừ 10, cùng ghi 90. Mất một lần trừ. Dùng `UPDATE … SET x = x - 10`, khoá, hoặc version. Ở `REPEATABLE READ`, **PostgreSQL** phát hiện và huỷ cái ghi sau (lỗi `40001`, phải thử lại). **InnoDB thì im lặng**, nên đừng trông cậy vào isolation ở đây.
- **PostgreSQL không bao giờ có dirty read.** Bạn xin `READ_UNCOMMITTED` thì vẫn nhận `READ_COMMITTED`.
- **Write skew:** hai transaction cùng đọc một thứ, rồi sửa hai dòng **khác nhau**, và gộp lại thì phá luật. Ví dụ: hai bác sĩ đang trực. Ai cũng thấy "còn người kia ở lại" nên về nhà. Thế là không còn ai trực. Snapshot không chặn được chuyện này. Dùng `SERIALIZABLE`, hoặc khoá một dòng mà cả hai đều phải lấy.

**`REQUIRES_NEW` cần hai connection cùng lúc** trên mỗi thread. Nếu pool không lớn hơn số thread, chúng có thể chờ nhau mãi. Tài liệu Spring khuyên: pool phải lớn hơn số thread chạy cùng lúc ít nhất 1.

**Việc làm sau commit:** dùng `@TransactionalEventListener(phase = AFTER_COMMIT)` để gửi email hoặc xoá cache. Nhưng nếu app chết đúng lúc đó thì email mất. Nếu không được phép mất, dùng outbox (**15.22**).
