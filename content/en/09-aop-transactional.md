---
number: 9
title: AOP & @Transactional
core: "@Transactional works through a proxy. The proxy opens a transaction, calls your method, and closes it. If the call does not go through the proxy, there is no transaction."
ideas:
- "The most common mistake is **self-invocation**: you call `this.method()` in the same class, so the call does not go through the proxy."
- "Spring rolls back only for `RuntimeException` and `Error`. If you catch an error and say nothing, the transaction still commits."
- "**Propagation**: what happens if there is already a transaction? **Isolation**: how much of other people's work can I see?"
- "Keep transactions **short**. **Never call another system over HTTP** inside one."
quiz:
- q: "Method A calls this.B(), and B has @Transactional(REQUIRES_NEW). Is there a new transaction?"
  a: "No. The call stays inside the class, so it does not go through the proxy. Move B to another bean."
- q: "Does a method that throws IOException roll back?"
  a: "No, because it is a checked exception. Add rollbackFor = Exception.class."
- q: "Does NOT_SUPPORTED free the connection while you call a slow API?"
  a: "No. The outer transaction is only paused. It still holds its connection. Call the API outside the transaction."
- q: "When does UnexpectedRollbackException occur?"
  a: "The inner method shares the transaction (REQUIRED) and fails, so it marks the transaction \"must roll back\". The outer method catches the error and tries to commit. Too late: the mark is already there."
sources:
- title: 'Spring: Declarative transaction management'
  url: https://docs.spring.io/spring-framework/reference/data-access/transaction/declarative.html
- title: 'PostgreSQL: Transaction Isolation'
  url: https://www.postgresql.org/docs/current/transaction-iso.html
---

### 9.1 Proxy & self-invocation

**How it works:** Spring puts a **wrapper (a proxy)** around every bean with `@Transactional`, `@Async` or `@Cacheable`. When code from **outside** calls your method, it reaches the **proxy** first. The proxy opens a transaction, and then calls the real method. (The proxy is made with CGLIB, or is a JDK dynamic proxy.)

```
Controller → [PROXY: opens transaction] → the real OrderService → [PROXY: commit/rollback]
```

⚠️ **Self-invocation:** inside **the same class** you call `this.method()`. Here `this` is the **real object**, not the proxy. So there is **no transaction**. `@Async` and `@Cacheable` do not work either.

🧪 **The classic mistake:**

```java
@Service class OrderService {
    public void placeOrder() {
        validate();
        this.saveAll();                // ❌ internal call → @Transactional is IGNORED
    }
    @Transactional public void saveAll() { ... }
}
```

**How to fix it:**

1. **Move the method to another service.** This is the cleanest way: `orderPersistenceService.saveAll()`.
2. **Inject the bean into itself:** `@Autowired @Lazy OrderService self; self.saveAll();`.
3. `AopContext.currentProxy()` (requires `exposeProxy = true`).

### 9.2 AOP concepts

**AOP (Aspect-Oriented Programming):** some jobs are needed everywhere: transactions, logging, security, caching. AOP takes them **out of your business code** and keeps them in one place.

| Term | Meaning | Example |
| --- | --- | --- |
| **Aspect** | The class that does one such job | A logging aspect |
| **Pointcut** | **Where** it should run | `execution(* com.x.service.*.*(..))`, `@annotation(Transactional)` |
| **Advice** | **What** to do there, and when | `@Before`, `@After`, `@AfterReturning`, `@AfterThrowing`, `@Around` |
| **Join point** | A place where your code may come in | In Spring AOP, only a **method call** (AspectJ can do more) |

- `@Around` can do the most: it runs before and after, and it can even skip the real method. **`@Transactional` works like this.**

🧪 **Example: an aspect that measures time:**

```java
@Aspect @Component
class TimingAspect {
    @Around("execution(* com.x.service.*.*(..))")
    Object time(ProceedingJoinPoint pjp) throws Throwable {
        long t = System.nanoTime();
        try { return pjp.proceed(); }                      // call the real method
        finally { log.info("{} took {}ms", pjp.getSignature(), (System.nanoTime()-t)/1_000_000); }
    }
}
```

**For `@Transactional`:** the advice is a class of Spring, `TransactionInterceptor` (it extends `TransactionAspectSupport`), not an `@Aspect` that you write. The pointcut is "methods with this annotation". It works like `@Around`: **begin, then `proceed()`, then commit or rollback**.

### 9.3 Where a transaction really lives

- A transaction **always lives in the database**. `@Transactional` only says where it **starts and ends**.
- At the start, the proxy takes **1 Connection** and calls `connection.setAutoCommit(false)`. **All SQL in your method uses this one Connection.**
- 💡 **"Not committed" does not mean "nothing happened".** The SQL **has really run**. The database wrote the change, and also what it needs to take it back. (MySQL and Oracle keep an **undo log**. PostgreSQL writes a **new version of the row**.) Others cannot see it yet. Rollback throws the change away. Commit shows it to everybody.

🧪 A transfer: `UPDATE A -100`, then `UPDATE B +100`. Step 2 fails. Rollback takes step 1 back, although it already ran.

### 9.4 Propagation

| Type | Meaning | Typical use |
| --- | --- | --- |
| **REQUIRED** (default) | **Join** the transaction if there is one. If not, **start one** | Almost always |
| **REQUIRES_NEW** | **Always start a new one** and pause the old one (needs **2 connections**) | An **audit log** that must stay, even if the main work is rolled back |
| **NESTED** | Sets a **savepoint** in the same transaction, so you can take back only a part. The DB must support it. ⚠️ **`JpaTransactionManager` does not allow NESTED by default**: a savepoint brings back the database, but not the objects Hibernate holds in memory | Try an optional step, and undo only that step if it fails |
| SUPPORTS | Join if there is one. If not, run without |  |
| NOT_SUPPORTED | **Pause** the transaction and run without one | Code that needs no transaction. ⚠️ The old one is only **paused**. It **still holds its connection** |
| MANDATORY | There **must be** one already, or you get an error |  |
| NEVER | If there is one, you get an error |  |

🧪 **REQUIRES_NEW example:**

```java
@Transactional
void placeOrder() {
    try { orderRepo.save(o); throw new RuntimeException(); }
    finally { auditService.log("attempt"); }      // auditService.log is REQUIRES_NEW → still commits even if placeOrder rolls back
}
```

⚠️ REQUIRES_NEW needs **one more connection**. With a small pool, a thread that holds 1 connection waits for the second one, and so do all the others. Nobody can go on (**deadlock**).

### 9.5 TransactionManager

- The **`PlatformTransactionManager`** does the **real work**: begin, commit, rollback. `@Transactional` only says what you want. So you can change the technology (JDBC, JPA, JTA) **and your business code stays the same**.
- The types:
  - `DataSourceTransactionManager` (plain JDBC);
  - `JpaTransactionManager` (Spring Boot creates it when you use JPA);
  - `JtaTransactionManager` (several databases together).
- **Several databases need several TransactionManagers.** Choose one with `@Transactional("name")` or `@Primary`.
- ⚠️ **Two TransactionManagers do not give you one ACID transaction over 2 databases.** If DB1 has committed and DB2 fails, you **cannot** take DB1 back.

### 9.6 JPA vs JTA/XA

- **Normal JPA:** the `EntityManager` runs the transaction on **1 JDBC Connection**, to one database.
- **JTA/XA:** a **coordinator** (Atomikos, Narayana, an app server) leads several databases through a **2-Phase Commit (2PC)**:

  1. **Prepare:** it asks everybody "are you ready?", and everybody says yes;
  2. **Commit:** all commit together. If one said no, all roll back.

  - You need an `XADataSource`. The `EntityManager` only joins its connection to the big transaction. **The coordinator decides when to commit.**

⚠️ **Why people avoid JTA:**

- **It is slow:** 2 trips over the network, and the locks are held the whole time.
- The coordinator is a **single point of failure (SPOF)**. If it dies in the middle, the databases do not know what to do (**in doubt**).
- **It does not fit microservices.** Use a **Saga** there (see 15.4).

**Configuration:**

- 1 DataSource → `spring.datasource.url`.
- Several DataSources: choose your own keys (`app.datasource.primary/secondary`) and write your own `@Configuration`.
- It is real JTA only with a `JtaTransactionManager` and an `XADataSource`. Spring Boot 3 **took out** its own Atomikos setup (the keys `spring.jta.atomikos.*` are from Boot 2). Use the starter that Atomikos makes.
- ⚠️ **Having several DataSources is not JTA.**

### 9.7 Isolation Level

**Three things that can go wrong when two transactions run together:**

- **Dirty read:** you read data that somebody has **not committed**. Then they roll back, and you have read something that never existed.
- **Non-repeatable read:** you read **the same row** twice and get **two different values**, because somebody changed it in between.
- **Phantom read:** you run **the same query** twice and get **different rows**, because somebody added or deleted some in between.

🧪 **Non-repeatable, an example:** T1 reads the balance: 100. T2 moves money and commits. T1 reads again: 50. Two answers in one transaction.

| Level | Dirty | Non-repeatable | Phantom |
| --- | --- | --- | --- |
| READ_UNCOMMITTED | yes | yes | yes |
| **READ_COMMITTED** (default in PostgreSQL / Oracle / SQL Server) | no | yes | yes |
| **REPEATABLE_READ** (default in MySQL InnoDB; it uses a snapshot, and **gap locks** stop phantoms) | no | no | the SQL standard allows it; in real life **PostgreSQL never shows them** and InnoDB almost never |
| SERIALIZABLE | no | no | no |

- A **higher** level is safer but slower. InnoDB and SQL Server **lock more**. PostgreSQL SERIALIZABLE does not make you wait, but it **stops one of two transactions that disturb each other** (error `40001`). Then your app **must try again**.
- 💡 **In a bank:** use a high level **only where you write the balance**. To **show the list of old payments**, `READ_COMMITTED` is enough and faster.

### 9.8 📊 Proxies and the self-invocation mistake

```
CALLED FROM OUTSIDE (OK)                           INTERNAL CALL this.method() (BROKEN)
Controller                                          placeOrder()  ◀── already inside the real object
   │                                                    │
   ▼                                                    │ this.saveAll()  (direct, bypasses the proxy)
┌───────── PROXY ────────────┐                          ▼
│ begin transaction          │                     saveAll()  ◀── @Transactional is IGNORED
│   └▶ the real OrderService │
│ commit / rollback          │                  Fix: call through ANOTHER bean (a separate service)
└────────────────────────────┘                       Controller ─▶ A(proxy) ─▶ B(proxy).saveAll() ✔
```

### 9.9 📊 Sequence: one complete `@Transactional` call

```
Controller      Proxy(TxAspect)       TxManager        OrderService              DB (Connection)
    │ placeOrder()   │                     │                  │                         │
    │───────────────▶│ getTransaction()    │                  │                         │
    │                │────────────────────▶│ setAutoCommit(false) ─────────────────────▶│
    │                │ proceed()           │                  │                         │
    │                │────────────────────────────────────────▶│ INSERT/UPDATE ────────▶│ (written, not yet visible)
    │                │                     │                  │◀───────────────────────│
    │                │◀────────────────────────────────────────│ return                  │
    │                │ commit()            │                  │                         │
    │                │────────────────────▶│ COMMIT ────────────────────────────────────▶│ (data becomes visible to others)
    │◀───────────────│                     │                  │                         │
 (if a RuntimeException is thrown midway: "commit()" becomes "rollback()" → the DB drops the pending changes)
```

### 9.10 📊 Propagation: REQUIRED vs REQUIRES_NEW

```
REQUIRED  (A calls B, same transaction, 1 connection)
 A ┌─ TX1 ────────────────────────────────────┐
   │  does A's work ─▶ calls B (same TX1) ──▶ │  B fails ─▶ all of TX1 rolls back (both A and B)
   └──────────────────────────────────────────┘

REQUIRES_NEW  (B has its own transaction, a 2nd connection)
 A ┌─ TX1 ─────────────────┐
   │  does A's work        │
   │   ├─ suspend TX1 ─────┼─▶ B ┌─ TX2 ──┐   B commits independently
   │   │                   │     └────────┘
   │   └─ resume TX1       │   A rolls back later → B REMAINS (e.g. audit log)
   └───────────────────────┘
NESTED: same TX1, but B is a savepoint → if B fails, only back to the savepoint; A continues.
```

### 9.11 📊 Isolation: how the anomalies happen (timeline)

```
Dirty read (READ_UNCOMMITTED):
 T1: UPDATE bal=50 ........................ ROLLBACK
 T2:            SELECT bal → 50 (not committed!) ← reads "ghost" data

Non-repeatable read (READ_COMMITTED):
 T1: SELECT bal → 100 ............ SELECT bal → 50     ← same row, 2 different reads
 T2:            UPDATE bal=50; COMMIT

Phantom read:
 T1: SELECT COUNT(*) WHERE x>10 → 5 ........ SELECT COUNT(*) → 6     ← a new row appears
 T2:            INSERT (x=20); COMMIT
```

### 9.12 📊 Sequence: 2-Phase Commit (JTA/XA)

```
 Coordinator          DB-1                          DB-2
     │── PREPARE ────▶│                             │
     │── PREPARE ──────────────────────────────────▶│
     │◀── "OK, ready"    ─│                          │                  (each DB logs and HOLDS ITS LOCKS, waiting)
     │◀── "OK, ready"    ────────────────────────────│
     │── COMMIT ─────▶│                             │
     │── COMMIT ───────────────────────────────────▶│
 If one side answers "no": the Coordinator sends ROLLBACK to all.
 Risk: the Coordinator dies between the 2 phases → DB-1, DB-2 stuck "in-doubt", still holding locks ⇒ SPOF, slow.
```

### 9.13 Going further: common `@Transactional` traps

| Trap | Consequence | What to do |
| --- | --- | --- |
| You call `this.x()` in the same class | No transaction | Move it to another bean (9.8) |
| The method is **private** or **final** (CGLIB cannot override it) | The annotation does nothing. A `final` method even runs on the proxy itself, where your injected fields are `null` | Remove `final`. Since Spring 6, `protected` and package-private work with CGLIB too. JDK proxies need public |
| You catch the error and only log it: `try { ... } catch (Exception e) { log }` | **No rollback**: the proxy never sees the error | Throw it again, or call `setRollbackOnly()` |
| Throwing a **checked exception** | No rollback | `rollbackFor = Exception.class` |
| A catches the error of B (both `REQUIRED`) and goes on | `UnexpectedRollbackException` when A commits. B already marked the shared transaction **rollback-only** | Use `REQUIRES_NEW` for B, or let the error go up |
| You call a slow API inside the transaction | The connection is busy for a long time, and the pool runs empty | Call the API **before or after** the transaction. `NOT_SUPPORTED` does not help: the outer transaction still holds its connection |
| `@Transactional` on an **interface** | Works with CGLIB since Spring 5.0, but not with AspectJ weaving | Put it on the class, that is the safest |

- `@Transactional(readOnly = true)` tells Hibernate: "I will not change anything", so it does less work. It does **not** send the query to a replica. For that you write an `AbstractRoutingDataSource` that looks at this flag (together with a `LazyConnectionDataSourceProxy`).
- `@Transactional(timeout = 5)` gives the transaction 5 seconds. Spring and the driver check the clock only **when SQL runs**. They do not stop your Java code. So after a 20-second API call, you see the error at the next SQL. If there is no next SQL, it may even commit. It counts only when a **new transaction starts** (`REQUIRED`, `REQUIRES_NEW`).
- `@TransactionalEventListener(phase = AFTER_COMMIT)` sends the email or event only **after the commit has worked**. So you never send a mail for work that was rolled back.
- ⚠️ In an `AFTER_COMMIT` listener, the old transaction is **already over**. To write to the DB there, add `@Transactional(propagation = REQUIRES_NEW)`. If not, your data is not committed.

### 9.14 Updates and further notes

**Two more problems that people forget,** besides dirty, non-repeatable and phantom reads:

- **Lost update:** two transactions both read 100, both take away 10, both write 90. One of them is lost. Use `UPDATE … SET x = x - 10`, a lock, or a version. At `REPEATABLE READ`, **PostgreSQL** notices and stops the second one (error `40001`, you must try again). **InnoDB says nothing**, so do not trust isolation here.
- **PostgreSQL never has dirty reads.** You can ask for `READ_UNCOMMITTED`, but you get `READ_COMMITTED`.
- **Write skew:** two transactions read the same thing, then change two **different** rows, and together they break a rule. Example: two doctors are on call. Each sees "the other one is still here" and goes home. Now nobody is there. A snapshot does not stop this. Use `SERIALIZABLE`, or lock one row that both must take.

**`REQUIRES_NEW` needs two connections at the same time** in each thread. If the pool is not bigger than the number of threads, they can all wait for ever. Spring's documentation says: make the pool larger than the number of threads, by at least 1.

**Work after the commit:** use `@TransactionalEventListener(phase = AFTER_COMMIT)` to send email or clear a cache. But if the app dies at that moment, the email is lost. If it must never be lost, use an outbox (**15.22**).
