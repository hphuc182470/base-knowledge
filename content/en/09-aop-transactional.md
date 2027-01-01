---
number: 9
title: AOP & @Transactional
part: B
core: "@Transactional is a proxy that opens and closes a transaction around a method. Bypass the proxy and there is no transaction."
ideas:
- "**Self-invocation** (calling `this.method()`) bypasses the proxy; it is the most common mistake."
- "By default only `RuntimeException` and `Error` cause a rollback. Catch and swallow an error and the transaction still commits."
- "**Propagation** answers \"what if a transaction already exists\"; **isolation** answers \"what can I see of other people's work\"."
- "Keep transactions **short**, and make **no HTTP calls** inside them."
quiz:
- q: "Method A calls this.B(), and B has @Transactional(REQUIRES_NEW). Is there a new transaction?"
  a: "No. An internal call does not go through the proxy. Move B to another bean."
- q: "Does a method that throws IOException roll back?"
  a: "Not by default, because it is a checked exception. Add rollbackFor = Exception.class."
- q: "Does NOT_SUPPORTED free the connection while you call a slow API?"
  a: "No. The outer transaction is only suspended and still holds its connection. Call the API outside the transaction."
- q: "When does UnexpectedRollbackException occur?"
  a: "An inner method sharing the transaction (REQUIRED) throws and marks it rollback-only. The outer method catches the error and commits, but the transaction is already marked."
sources:
- title: 'Spring: Declarative transaction management'
  url: https://docs.spring.io/spring-framework/reference/data-access/transaction/declarative.html
- title: 'PostgreSQL: Transaction Isolation'
  url: https://www.postgresql.org/docs/current/transaction-iso.html
---

### 9.1 Proxy & self-invocation

**How it works:** a bean with `@Transactional` / `@Async` / `@Cacheable`… is **wrapped in a proxy** (a CGLIB subclass or a JDK dynamic proxy). When **outside** code calls the method → it goes through the **proxy** → the proxy opens a transaction → then calls the real method.

```
Controller → [PROXY: opens transaction] → the real OrderService → [PROXY: commit/rollback]
```

⚠️ **Self-invocation:** calling `this.method()` inside **the same class** → `this` is the **real object**, so the call **bypasses the proxy** → **no transaction** (`@Async` and `@Cacheable` do not work either).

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

**Fixes:**

1. **Move it to another service** (the cleanest): `orderPersistenceService.saveAll()`.
2. **Inject the bean into itself** (self): `@Autowired @Lazy OrderService self; self.saveAll();`.
3. `AopContext.currentProxy()` (requires `exposeProxy = true`).

### 9.2 AOP concepts

**AOP (Aspect-Oriented Programming):** takes **cross-cutting concerns** (transactions, logging, security, caching) out of the business code.

| Term | Meaning | Example |
| --- | --- | --- |
| **Aspect** | A module that packages 1 cross-cutting concern | A logging aspect |
| **Pointcut** | An expression saying "**where**" | `execution(* com.x.service.*.*(..))`, `@annotation(Transactional)` |
| **Advice** | The **action** taken there | `@Before`, `@After`, `@AfterReturning`, `@AfterThrowing`, `@Around` |
| **Join point** | A point where code can be inserted | Spring AOP supports only **method execution** (a subset of AspectJ) |

- `@Around` is the most powerful (controls before and after, and may skip the original method). **`@Transactional` uses this kind.**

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

**For `@Transactional`:** the advice is `TransactionInterceptor` (a subclass of `TransactionAspectSupport`), wired in by Spring rather than written as an `@Aspect` class; Pointcut = annotated methods; it behaves like `@Around`: **begin → `proceed()` → commit/rollback**.

### 9.3 Where a transaction really lives

- A transaction **always belongs to the DB**. `@Transactional` only **marks the boundaries** (what is grouped, from where to where).
- On entering the method → the proxy calls `connection.setAutoCommit(false)` on **1 Connection** → **all SQL in the method shares that Connection**.
- 💡 **"Not committed yet" does not mean the DB is untouched:** the SQL **has really run**, and the DB has written the change along with what it needs to undo it (MySQL/Oracle: the **undo log**; PostgreSQL: a **new row version**), not yet visible to others. On error → rollback (drop those changes). On commit → they become visible.

🧪 A transfer: `UPDATE A -100`, then `UPDATE B +100`. If step 2 fails → rollback → step 1 is undone even though it "ran".

### 9.4 Propagation

| Type | Meaning | Typical use |
| --- | --- | --- |
| **REQUIRED** (default) | **Join** an existing transaction, or **create one** | Most cases |
| **REQUIRES_NEW** | **Always create a new one** and **suspend** the outer one (needs **2 connections**) | Writing an **audit log** even if the outer transaction rolls back |
| **NESTED** | A **savepoint** within the same transaction (partial rollback); the DB must support savepoints. ⚠️ **`JpaTransactionManager` disables NESTED by default**, because a savepoint can roll back JDBC but not the persistence context | Trying an optional step and rolling back only that step on failure |
| SUPPORTS | Join if there is one, otherwise run without a transaction |  |
| NOT_SUPPORTED | **Suspend** the transaction and run outside it | Code that needs no transaction. ⚠️ The outer transaction is only **paused** and **still holds its connection** |
| MANDATORY | One **must already exist**, otherwise error |  |
| NEVER | Error if a transaction exists |  |

🧪 **REQUIRES_NEW example:**

```java
@Transactional
void placeOrder() {
    try { orderRepo.save(o); throw new RuntimeException(); }
    finally { auditService.log("attempt"); }      // auditService.log is REQUIRES_NEW → still commits even if placeOrder rolls back
}
```

⚠️ REQUIRES_NEW uses **one extra connection**. With a small pool it can **deadlock itself** (a thread holding 1 connection waits for a second).

### 9.5 TransactionManager

- The **`PlatformTransactionManager`** is what **performs** begin/commit/rollback. `@Transactional` only declares intent; the proxy **delegates** to it → you can change technology (JDBC → JPA → JTA) **without changing business code**.
- The types:
  - `DataSourceTransactionManager` (plain JDBC);
  - `JpaTransactionManager` (auto-configured with JPA);
  - `JtaTransactionManager` (distributed).
- **Several DataSources → several TransactionManagers**; pick one with `@Transactional("name")` or `@Primary`.
- ⚠️ **2 independent TransactionManagers ≠ ACID across 2 DBs.** If DB1 has committed and DB2 fails, DB1 **cannot** be undone.

### 9.6 JPA vs JTA/XA

- **Ordinary JPA:** the `EntityManager` manages the transaction over **1 JDBC Connection** (local, 1 resource).
- **JTA/XA:** a **coordinator** (Atomikos / Narayana / app server) runs a **2-Phase Commit (2PC)** across several resources:

  1. **Prepare:** every resource reports "ready";
  2. **Commit/Rollback** all together.

  - The DataSource must be an `XADataSource`; the `EntityManager` only **enlists** its connection in the JTA transaction, and **the coordinator decides the commit**.

⚠️ **Drawbacks of JTA:**

- **Slow:** 2 network rounds, with locks held through both phases.
- The coordinator is a **SPOF**: if it dies midway → resources are left **in doubt**.
- **A poor fit for microservices** → use **Saga** (see 15.4).

**Configuration:**

- 1 DataSource → `spring.datasource.url`.
- Several DataSources → your own keys (`app.datasource.primary/secondary`) + your own `@Configuration`.
- It is real JTA only with a `JtaTransactionManager` + `XADataSource`. Spring Boot 3 **removed** its built-in auto-configuration for Atomikos (the `spring.jta.atomikos.*` keys belong to Boot 2); use the starter provided by Atomikos itself.
- ⚠️ **Several DataSources ≠ JTA.**

### 9.7 Isolation Level

**Three anomalies:**

- **Dirty read:** reading another transaction's **uncommitted** data (it then rolls back → you have read "ghost" data).
- **Non-repeatable read:** reading **the same row** again in one transaction gives **a different value** (someone just UPDATEd + committed).
- **Phantom read:** running **the same query** again returns **a different set of rows** (someone just INSERTed/DELETEd).

🧪 **Non-repeatable example:** T1 reads the balance = 100. T2 transfers money and commits, balance = 50. T1 reads again → 50. Two different reads within one transaction.

| Level | Dirty | Non-repeatable | Phantom |
| --- | --- | --- | --- |
| READ_UNCOMMITTED | yes | yes | yes |
| **READ_COMMITTED** (default in PostgreSQL / Oracle / SQL Server) | no | yes | yes |
| **REPEATABLE_READ** (default in MySQL InnoDB; MVCC snapshot, **gap locks** block phantoms) | no | no | allowed by the SQL standard; in practice **PostgreSQL blocks them completely** and InnoDB almost completely |
| SERIALIZABLE | no | no | no |

- A **higher** level → fewer anomalies but lower throughput: InnoDB/SQL Server **lock more**, while PostgreSQL SERIALIZABLE takes no blocking extra locks but **aborts conflicting transactions** (error `40001`), so the application **must retry**.
- 💡 **Banking:** use high isolation **only where balances are written**; **reading transaction history** stays at `READ_COMMITTED` for speed.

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
| Internal call `this.x()` | No transaction | Move it to another bean (9.8) |
| **private** / **final** method (CGLIB cannot override it) | The annotation is ignored; a `final` method also runs on the proxy itself, so injected fields are `null` | Make it non-final. Since Spring 6, `protected` and package-private also work with CGLIB proxies; JDK proxies require public |
| `try { ... } catch (Exception e) { log }` swallows the error | **No rollback** (the proxy never sees the exception) | Rethrow, or `setRollbackOnly()` |
| Throwing a **checked exception** | No rollback | `rollbackFor = Exception.class` |
| A catches an exception from B (both `REQUIRED`) and carries on | `UnexpectedRollbackException` when A commits: B already marked the shared transaction **rollback-only** | Give B `REQUIRES_NEW`, or let the error go up |
| Calling a slow API inside a transaction | The connection is held for long → the pool runs dry | Call the API **before or after** the transaction. `NOT_SUPPORTED` does not help: the outer transaction still holds its connection |
| `@Transactional` on an **interface** | Recognised with CGLIB too since Spring 5.0, but not with AspectJ weaving | Still safest on the class |

- `@Transactional(readOnly = true)`: a hint that lets Hibernate skip dirty checking. It does **not** route to a replica by itself: for that, write an `AbstractRoutingDataSource` that reads this flag (with a `LazyConnectionDataSourceProxy`).
- `@Transactional(timeout = 5)`: sets a 5-second deadline. Spring and the driver check it **when SQL runs**; they do not interrupt Java code. After a 20-second API call the error only appears at the next SQL statement, and if there is none left the transaction may still commit. It only applies when a **new transaction starts** (`REQUIRED`, `REQUIRES_NEW`).
- `@TransactionalEventListener(phase = AFTER_COMMIT)`: sends the event/email only **after a successful commit** (avoids sending mail and then rolling back).
- ⚠️ In an `AFTER_COMMIT` listener the old transaction is **already finished**: to write to the DB there, use `@Transactional(propagation = REQUIRES_NEW)`, or the data will not be committed.

### 9.14 Updates and further notes

**Two concurrency anomalies people often miss** besides dirty / non-repeatable / phantom reads:

- **Lost update:** two transactions both read 100, both subtract 10 and both write 90. Prevent it with `UPDATE … SET x = x - 10`, a lock, or a version. At `REPEATABLE READ`, **PostgreSQL** detects this and aborts the later writer (error `40001`, retry needed); **InnoDB says nothing**, so do not rely on isolation here.
- **PostgreSQL has no dirty reads:** if you ask for `READ_UNCOMMITTED`, it still behaves like `READ_COMMITTED`.
- **Write skew:** two transactions read the same condition and write two **different** rows, and together they break a rule. For example, two doctors both take leave because each sees that "someone else is still on call". Snapshot isolation does not stop this; you need `SERIALIZABLE` or a lock on one shared row.

**`REQUIRES_NEW` needs two connections at once** per thread. If the pool is no larger than the number of threads, they can wait for each other forever. Spring's documentation advises a pool larger than the number of concurrent threads by at least 1.

**Work after the commit:** use `@TransactionalEventListener(phase = AFTER_COMMIT)` to send email or evict caches. It is still lost if the process dies in between; when it must not be lost, use an outbox (**15.22**).
