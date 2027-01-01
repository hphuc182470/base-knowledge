---
number: 9
title: AOP & @Transactional
part: B
core: '@Transactional là một proxy mở và đóng transaction quanh method. Không đi qua proxy thì không có transaction.'
ideas:
- '**Self-invocation** (gọi `this.method()`) bỏ qua proxy, đây là lỗi phổ biến nhất.'
- Mặc định chỉ rollback với `RuntimeException` và `Error`. Bắt lỗi rồi nuốt thì transaction vẫn commit.
- '**Propagation** trả lời "đang có transaction thì làm gì"; **isolation** trả lời "nhìn thấy gì của người khác".'
- Giữ transaction **ngắn**, và **không gọi HTTP** bên trong.
quiz:
- q: Method A gọi this.B(), B có @Transactional(REQUIRES_NEW). Có transaction mới không?
  a: Không. Lời gọi nội bộ không qua proxy. Tách B sang bean khác.
- q: Method ném IOException có rollback không?
  a: Mặc định không, vì là checked exception. Thêm rollbackFor = Exception.class.
- q: NOT_SUPPORTED có giúp nhả connection khi gọi API chậm không?
  a: Không. Transaction cha chỉ bị tạm dừng và vẫn giữ connection. Hãy gọi API ngoài transaction.
- q: UnexpectedRollbackException xảy ra khi nào?
  a: Method con dùng chung transaction (REQUIRED) ném lỗi, đánh dấu rollback-only. Method cha bắt lỗi rồi commit, nhưng transaction đã bị đánh dấu.
sources:
- title: 'Spring: Declarative transaction management'
  url: https://docs.spring.io/spring-framework/reference/data-access/transaction/declarative.html
- title: 'PostgreSQL: Transaction Isolation'
  url: https://www.postgresql.org/docs/current/transaction-iso.html
---

### 9.1 Proxy & self-invocation

**Cơ chế:** bean có `@Transactional` / `@Async` / `@Cacheable`… được **bọc bởi một proxy** (CGLIB subclass hoặc JDK dynamic proxy). Khi code **bên ngoài** gọi method → đi qua **proxy** → proxy mở transaction → rồi mới gọi method thật.

```
Controller → [PROXY: mở transaction] → OrderService thật → [PROXY: commit/rollback]
```

⚠️ **Self-invocation:** gọi `this.method()` trong **cùng class** → `this` là **object thật**, **không đi qua proxy** → **không có transaction** (và `@Async`, `@Cacheable` cũng không hoạt động).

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

**Cách fix:**

1. **Tách sang service khác** (cách sạch nhất): `orderPersistenceService.saveAll()`.
2. **Tự inject chính mình** (self): `@Autowired @Lazy OrderService self; self.saveAll();`.
3. `AopContext.currentProxy()` (cần bật `exposeProxy = true`).

### 9.2 Khái niệm AOP

**AOP (Aspect-Oriented Programming):** tách các mối quan tâm **cắt ngang** (cross-cutting concerns: transaction, logging, security, cache) ra khỏi code nghiệp vụ.

| Thuật ngữ | Ý nghĩa | Ví dụ |
| --- | --- | --- |
| **Aspect** | Module đóng gói 1 cross-cutting concern | Aspect logging |
| **Pointcut** | Biểu thức "ở **đâu**" | `execution(* com.x.service.*.*(..))`, `@annotation(Transactional)` |
| **Advice** | **Hành động** thực hiện tại đó | `@Before`, `@After`, `@AfterReturning`, `@AfterThrowing`, `@Around` |
| **Join point** | Điểm có thể chen vào | Spring AOP chỉ hỗ trợ **method execution** (tập con của AspectJ) |

- `@Around` là mạnh nhất (kiểm soát cả trước/sau, có thể không gọi method gốc). **`@Transactional` dùng loại này.**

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

**Với `@Transactional`:** advice là `TransactionInterceptor` (lớp con của `TransactionAspectSupport`), Spring gắn sẵn chứ không phải một class `@Aspect`; Pointcut = method có annotation; kiểu chạy giống `@Around`: **begin → `proceed()` → commit/rollback**.

### 9.3 Transaction thực sự nằm ở đâu

- Transaction **luôn là của DB**. `@Transactional` chỉ **đánh dấu ranh giới** (từ đâu tới đâu gom chung).
- Vào method → proxy gọi `connection.setAutoCommit(false)` trên **1 Connection** → **mọi SQL trong method dùng chung Connection đó**.
- 💡 **"Chưa commit" không có nghĩa là chưa chạm DB:** SQL **đã chạy thật**, DB đã ghi thay đổi cùng thông tin để huỷ (MySQL/Oracle: **undo log**; PostgreSQL: tạo **phiên bản row mới**), chưa hiện với người khác. Nếu lỗi → rollback (bỏ các thay đổi đó). Commit → mới visible.

🧪 Chuyển tiền: `UPDATE A -100` rồi `UPDATE B +100`. Nếu bước 2 lỗi → rollback → bước 1 bị huỷ dù đã "chạy".

### 9.4 Propagation

| Loại | Ý nghĩa | Ví dụ dùng |
| --- | --- | --- |
| **REQUIRED** (mặc định) | Có transaction thì **join**, chưa có thì **tạo mới** | Hầu hết trường hợp |
| **REQUIRES_NEW** | **Luôn tạo mới**, **suspend** transaction cha (cần **2 connection**) | Ghi **audit log** dù transaction cha rollback |
| **NESTED** | **Savepoint** trong cùng transaction (rollback từng phần); DB phải hỗ trợ savepoint. ⚠️ **`JpaTransactionManager` tắt NESTED mặc định**, vì savepoint chỉ lùi được JDBC chứ không lùi persistence context | Thử bước phụ, lỗi thì chỉ rollback bước đó |
| SUPPORTS | Có thì join, không có thì chạy không transaction | |
| NOT_SUPPORTED | **Suspend** transaction, chạy ngoài | Đoạn không cần transaction. ⚠️ Transaction cha chỉ **tạm dừng**, **vẫn giữ connection** của nó |
| MANDATORY | **Bắt buộc có sẵn**, không có thì lỗi | |
| NEVER | Có transaction thì lỗi | |

🧪 **Ví dụ REQUIRES_NEW:**

```java
@Transactional
void placeOrder() {
    try { orderRepo.save(o); throw new RuntimeException(); }
    finally { auditService.log("attempt"); }      // auditService.log là REQUIRES_NEW → vẫn commit dù placeOrder rollback
}
```

⚠️ REQUIRES_NEW dùng **thêm 1 connection** — nếu pool nhỏ có thể **tự deadlock** (thread giữ 1 connection chờ connection thứ 2).

### 9.5 TransactionManager

- **`PlatformTransactionManager`** là nơi **thực thi** begin/commit/rollback. `@Transactional` chỉ khai báo ý định; proxy **uỷ quyền** cho nó → đổi công nghệ (JDBC → JPA → JTA) **mà không đổi code nghiệp vụ**.
- Các loại:
  - `DataSourceTransactionManager` (JDBC thuần);
  - `JpaTransactionManager` (auto-config khi có JPA);
  - `JtaTransactionManager` (distributed).
- **Nhiều DataSource → nhiều TransactionManager**; chỉ định bằng `@Transactional("tên")` hoặc `@Primary`.
- ⚠️ **2 TransactionManager độc lập ≠ ACID xuyên 2 DB.** Commit DB1 xong, DB2 lỗi thì DB1 **không** quay lại được.

### 9.6 JPA vs JTA/XA

- **JPA thường:** `EntityManager` tự quản transaction qua **1 JDBC Connection** (local, 1 resource).
- **JTA/XA:** có **coordinator** (Atomikos / Narayana / app server) điều phối **2-Phase Commit (2PC)** giữa nhiều resource:

  1. **Prepare:** mọi resource báo "sẵn sàng";
  2. **Commit/Rollback** đồng loạt.

  - DataSource phải là `XADataSource`; `EntityManager` chỉ **enlist** connection vào JTA transaction, **quyền commit thuộc về coordinator**.

⚠️ **Nhược điểm của JTA:**

- **Chậm:** 2 vòng network, giữ lock suốt 2 phase.
- Coordinator là **SPOF**: chết giữa chừng → resource bị **treo** (in-doubt).
- **Không hợp microservice** → dùng **Saga** (xem 15.4).

**Cấu hình:**

- 1 DataSource → `spring.datasource.url`.
- Nhiều DataSource → key tự đặt (`app.datasource.primary/secondary`) + tự viết `@Configuration`.
- Chỉ là JTA thật khi có `JtaTransactionManager` + `XADataSource`. Spring Boot 3 **đã bỏ** auto-config sẵn cho Atomikos (key `spring.jta.atomikos.*` là của Boot 2); nay dùng starter do chính Atomikos cung cấp.
- ⚠️ **Nhiều DataSource ≠ JTA.**

### 9.7 Isolation Level

**Ba hiện tượng bất thường:**

- **Dirty read:** đọc dữ liệu **chưa commit** của người khác (rồi họ rollback → bạn đã đọc dữ liệu "ma").
- **Non-repeatable read:** đọc lại **cùng 1 row** trong 1 transaction nhưng ra **giá trị khác** (người khác vừa UPDATE + commit).
- **Phantom read:** chạy lại **cùng 1 query** thì ra **số row khác** (người khác vừa INSERT/DELETE).

🧪 **Ví dụ Non-repeatable:** T1 đọc số dư = 100. T2 chuyển tiền, commit, số dư = 50. T1 đọc lại → 50. Cùng 1 transaction mà 2 lần đọc khác nhau.

| Level | Dirty | Non-repeatable | Phantom |
| --- | --- | --- | --- |
| READ_UNCOMMITTED | có | có | có |
| **READ_COMMITTED** (default PostgreSQL / Oracle / SQL Server) | không | có | có |
| **REPEATABLE_READ** (default MySQL InnoDB; MVCC snapshot, **gap lock** chặn phantom) | không | không | chuẩn SQL cho phép; thực tế **PostgreSQL chặn hoàn toàn**, InnoDB chặn gần hết |
| SERIALIZABLE | không | không | không |

- Level **cao hơn** → ít bug bất thường hơn nhưng giảm throughput: InnoDB/SQL Server **khoá nhiều hơn**, còn PostgreSQL SERIALIZABLE không khoá thêm mà **huỷ giao dịch xung đột** (lỗi `40001`), ứng dụng **phải retry**.
- 💡 **Banking:** dùng isolation cao **chỉ cho phần ghi số dư**; **đọc lịch sử giao dịch** vẫn để `READ_COMMITTED` cho nhanh.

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
| Gọi nội bộ `this.x()` | Không có transaction | Tách bean (9.8) |
| Method **private** / **final** (CGLIB không override được) | Annotation bị bỏ qua; gọi method `final` còn chạy trên chính proxy nên field tiêm vào là `null` | Đổi thành non-final. Từ Spring 6, `protected` và package-private cũng được với proxy CGLIB; JDK proxy thì bắt buộc public |
| `try { ... } catch (Exception e) { log }` nuốt lỗi | **Không rollback** (proxy không thấy exception) | Ném lại, hoặc `setRollbackOnly()` |
| Ném **checked exception** | Không rollback | `rollbackFor = Exception.class` |
| A bắt exception của B (cùng `REQUIRED`) rồi chạy tiếp | `UnexpectedRollbackException` lúc A commit: B đã đánh dấu **rollback-only** cho transaction chung | Cho B dùng `REQUIRES_NEW`, hoặc để lỗi đi lên |
| Gọi API chậm bên trong transaction | Giữ connection lâu → cạn pool | Gọi API **trước hoặc sau** transaction. `NOT_SUPPORTED` không giúp: connection của transaction cha vẫn bị giữ |
| `@Transactional` trên **interface** | Từ Spring 5.0 đã nhận cả với CGLIB, nhưng không chạy với AspectJ weaving | Vẫn nên đặt trên class cho chắc |

- `@Transactional(readOnly = true)`: gợi ý cho Hibernate bỏ dirty-checking. **Không tự** chuyển sang replica: muốn vậy phải tự viết `AbstractRoutingDataSource` đọc cờ này (kèm `LazyConnectionDataSourceProxy`).
- `@Transactional(timeout = 5)`: đặt hạn 5 giây. Spring và driver kiểm tra hạn **khi chạy câu SQL**, không cắt ngang code Java: gọi API chậm 20 giây thì lỗi chỉ hiện ở câu SQL kế tiếp, và nếu không còn câu SQL nào thì có thể vẫn commit. Chỉ có tác dụng khi **mở transaction mới** (`REQUIRED`, `REQUIRES_NEW`).
- `@TransactionalEventListener(phase = AFTER_COMMIT)`: chỉ gửi event/email **sau khi commit thành công** (tránh gửi mail rồi mới rollback).
- ⚠️ Trong listener `AFTER_COMMIT`, transaction cũ **đã xong**: ghi DB ở đó phải dùng `@Transactional(propagation = REQUIRES_NEW)`, nếu không dữ liệu sẽ không được commit.

### 9.14 Cập nhật và mở rộng

**Hai lỗi đồng thời hay bị bỏ sót** ngoài dirty / non-repeatable / phantom:

- **Lost update:** hai giao dịch cùng đọc 100, cùng trừ 10 rồi cùng ghi 90. Chặn bằng `UPDATE … SET x = x - 10`, khoá, hoặc version. Ở `REPEATABLE READ`, **PostgreSQL** phát hiện và huỷ giao dịch ghi sau (lỗi `40001`, phải thử lại); **InnoDB thì không báo gì**, nên đừng trông vào isolation.
- **PostgreSQL không có dirty read:** đặt `READ_UNCOMMITTED` thì nó vẫn chạy như `READ_COMMITTED`.
- **Write skew:** hai giao dịch đọc cùng một điều kiện rồi ghi hai row **khác nhau**, kết quả chung vi phạm luật. Ví dụ hai bác sĩ cùng xin nghỉ vì đều thấy "còn một người khác trực". Snapshot isolation không chặn được; cần `SERIALIZABLE` hoặc khoá chung một row.

**`REQUIRES_NEW` cần hai connection cùng lúc** cho một thread. Pool nhỏ hơn hoặc bằng số thread thì các thread có thể chờ nhau mãi mãi. Tài liệu Spring khuyên pool lớn hơn số thread đồng thời ít nhất 1.

**Việc sau khi commit:** dùng `@TransactionalEventListener(phase = AFTER_COMMIT)` để gửi email hay xoá cache. Process chết giữa chừng thì vẫn mất; cần chắc chắn thì dùng outbox (**15.22**).
