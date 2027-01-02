---
number: 10
title: JDBC / ORM / JPA, N+1, Lock
core: "An ORM writes the SQL for you. But you still have to know which SQL it runs."
ideas:
- "**N+1**: 1 query gets the list, then N more queries, one for each row. Fix it with `LEFT JOIN FETCH`, `@EntityGraph`, a batch size, or a DTO that has only the columns you need."
- "Two people rarely touch the same row? **Optimistic locking**. They often do? **Pessimistic locking**. Can you write the rule inside one UPDATE? Then use **one UPDATE with a condition**."
- "A **small connection pool** is often faster than a big one. Start with `cores × 2 + number of disks`."
- "Make every relationship `LAZY`. Then each use case loads just what it needs."
quiz:
- q: "How do JOIN FETCH and LEFT JOIN FETCH differ?"
  a: "JOIN FETCH drops parents that have no children (it is an inner join). LEFT JOIN FETCH keeps all parents."
- q: "Why not JOIN FETCH a collection together with Pageable?"
  a: "After the join, one parent takes many rows, so LIMIT would cut in the wrong place. Hibernate has to load everything and make the page in RAM."
- q: "How does UPDATE … WHERE id=? AND stock >= ? differ from optimistic locking?"
  a: "Both look at how many rows changed. This one checks the real rule (is there enough stock?). A version check also refuses people when something unimportant changed."
- q: "Where should the retry for a version conflict go?"
  a: "Outside the transaction, in another bean. Each try must be a new transaction that reads fresh data."
sources:
- title: Hibernate 6 Migration Guide
  url: https://docs.hibernate.org/orm/6.0/migration-guide/
- title: 'HikariCP: About Pool Sizing'
  url: https://github.com/brettwooldridge/HikariCP/wiki/About-Pool-Sizing
- title: 'PostgreSQL: Explicit Locking'
  url: https://www.postgresql.org/docs/current/explicit-locking.html
---

### 10.1 JDBC – ORM – JPA – Hibernate

| Concept | What it is |
| --- | --- |
| **JDBC** | The **basic** way to talk to a DB (`Connection`, `PreparedStatement`, `ResultSet`). You write the SQL and **copy each column into your object** yourself. It is boring, and easy to get wrong. (Objects and tables do not fit together well. This gap has a name: *object-relational impedance mismatch*) |
| **ORM** | The **idea**: objects and tables are translated into each other for you |
| **JPA** | The **rule book** for ORM in Java: `@Entity`, `EntityManager`… Only interfaces, no working code |
| **Hibernate** | The library that **does the work** of JPA. Most people use it (EclipseLink and OpenJPA are others) |

**The flow:** `Service → JPA → Hibernate (generates SQL, maps objects) → JDBC → Driver (PostgreSQL/MySQL)`.

🧪 **The same job, two ways:**

```java
// Plain JDBC
PreparedStatement ps = c.prepareStatement("SELECT id,name FROM users WHERE id=?");
ps.setLong(1, id); ResultSet rs = ps.executeQuery();
User u = rs.next() ? new User(rs.getLong("id"), rs.getString("name")) : null;
// JPA
User u = entityManager.find(User.class, id);
```

### 10.2 N+1 Problem

**What it is:** **1** query gets **N** rows. Then, for **each** row, one more query gets its children. Together: **N+1** queries.

🧪 **Example:** 100 orders, and each order has a list of items.

```java
List<Order> orders = orderRepo.findAll();            // 1 query: SELECT * FROM orders
for (Order o : orders) o.getItems().size();           // +100 query: SELECT * FROM items WHERE order_id=?
// Total: 101 queries
```

**⚠️ EAGER does not help:**

- EAGER only says **when** to load. It does **not say** how many queries that takes.
- `findAll()` with an EAGER `@ManyToOne` **still sends up to N extra queries**, one for each different parent. It is even **worse than LAZY**: you pay every time, also when you do not need the data.
- `@ManyToOne` and `@OneToOne` are **EAGER by default**. **Change them to LAZY.**

**4 ways to fix it:**

**1) `JOIN FETCH`** in JPQL gives you **1 query**:

```java
@Query("SELECT o FROM Order o LEFT JOIN FETCH o.items")
List<Order> findAllWithItems();
```

- It works **only for this query**. The rest of your app keeps LAZY or EAGER as before.
- Write `LEFT` to keep orders **with no items**. Plain `JOIN FETCH` is an inner join and loses them.
- In Hibernate 5, add `DISTINCT`, or you get the same order several times. Hibernate 6 does this for you.
- ⚠️ **Do not use it with `Pageable`.** Hibernate would load **everything** and cut the page in RAM (you see the warning `HHH000104`/`HHH90003004`). Do it in two steps: query 1 gets the IDs of the page, query 2 loads the orders with these IDs.
- ⚠️ Two `List`s in one fetch give you `MultipleBagFetchException`. Use 2 queries. Changing to `Set` only hides the error: the database still multiplies the rows (see below).

**2) `@EntityGraph`** on a repository method. Spring writes the LEFT JOIN for you, only for this method:

```java
@EntityGraph(attributePaths = {"items"})
List<Order> findAll();
```

**3) `@BatchSize(size=20)`** loads the children in groups, with `IN (...)`. 100 orders need **5 queries**. Not 1, but far better than 100.
**4) DTO:** `SELECT new com.x.OrderDto(o.id, o.total) FROM Order o` reads only the columns you need.

**Why rows multiply when you join several lists (Cartesian product):**

- 💡 An order has **3 items** and **2 payments**. Join both, and you get **3 × 2 = 6 rows**. Hibernate puts them back together into one order. **But the database still sends all 6 rows** over the network.
- **Fix:** use **several queries or several EntityGraphs**. Hibernate remembers the objects it already has (first-level cache) and joins them. Or write your own query.

✅ **Best practice:**

- Everything **LAZY**. Add an EntityGraph or JOIN FETCH **where you need it**. Keep `BatchSize` as a **safety net**.
- Turn on `generate_statistics` or the SQL log, or use an APM tool (Datadog…), so you **can see** the problem.
- Write a **test that counts the queries** (library: `datasource-proxy`). Then CI warns you when N+1 comes back.
- For an API that only reads, use a **DTO**.

🎤 **Sample answer:** "N+1 means 1 query for the list, and then one more query for every row. EAGER does not fix it, because it only changes when the data is loaded. I keep everything LAZY. Where I need the children, I use EntityGraph or JOIN FETCH. BatchSize is my safety net, and I have a test that counts the queries."

### 10.3 Optimistic vs Pessimistic Lock

#### Pessimistic (lock the row when you read it)

```java
@Lock(LockModeType.PESSIMISTIC_WRITE)
@Query("select a from Account a where a.id=:id")
Optional<Account> findByIdForUpdate(Long id);   // SELECT ... FOR UPDATE
```

- **`PESSIMISTIC_WRITE`** (`FOR UPDATE`): others who want to change this row, or also read it *for update*, **must wait**. They do not fail at once, unless there is a lock timeout.
- **`PESSIMISTIC_READ`** (`FOR SHARE`): many can read together, but **nobody can write**.
- A normal `SELECT` is not stopped. It reads the last committed version (MVCC).
- The lock lives **only inside a transaction**, so you need `@Transactional`. Put `@Lock` on a repository method. **Only that method** sends `FOR UPDATE`.

**Good:** no conflicts, and **you never have to try again**.
**Bad:** people wait for each other, and there can be a **deadlock**: A holds row 1 and waits for row 2, B holds row 2 and waits for row 1. To avoid it, lock all rows **in the same order**: `WHERE id IN (...) ORDER BY id FOR UPDATE`. Without `ORDER BY`, the database chooses the order.

🧪 A transfer: always lock the account with the **smaller id first**. Then there is no deadlock.

#### Optimistic (no lock, check when you write)

```java
@Version private Long version;   // a REAL column in the table
// Hibernate generates: UPDATE ... SET version=version+1 WHERE id=? AND version=?
// If 0 rows are affected → throws OptimisticLockException
```

**Example:** T1 and T2 both read `version=5`. T1 writes first, and the version becomes 6. T2 writes with `WHERE version=5` and changes **0 rows**. That is an error. T2 must **read again and try again**.

- `version` is a real column in your table, so **you must add it to the table**.
- Hibernate **does not try again for you**. Write the loop yourself:

```java
// called FROM OUTSIDE: doUpdate() is in another bean with @Transactional, so each attempt is a new transaction
for (int i = 0; i < 3; i++) {
    try { return accountTx.doUpdate(id, amount); }
    catch (ObjectOptimisticLockingFailureException e) { /* read fresh data, then retry */ }
}
throw new ConflictException();     // out of attempts: report the error, do not stay silent
```

- `@Lock(OPTIMISTIC)` **also needs `@Version`**. The difference: it checks the version **at the end of the transaction**, even if you only read.

**You do not want a new column?**

- Use one you have: the time in `updated_at` can be the `@Version`. (Two changes in the same instant look the same.)
- Check the old value yourself: `UPDATE ... WHERE id=? AND balance=:old`, then look at `rowsAffected`.
- Keep the version in Redis (not as safe).

#### What is the default, and how to choose

- **No `@Lock` and no `@Version` means `NONE`:** your app does not lock at all. **Optimistic is not the default.**
- **How to choose:**
  - Conflicts are **rare**, and trying again is **cheap**: **Optimistic**. Think of this one first.
  - Conflicts happen **often**, or it is hard to try again (an email was sent, money was moved): **Pessimistic**.
- 🧪 **Example:** a flight has hundreds of seats, and two people rarely click the same one: Optimistic. Parking at rush hour, or money: Pessimistic.
- **What you feel:** Pessimistic makes you **wait**, then goes on. Optimistic **does not wait**: it gives an error, and you try again.

### 10.4 📊 The layers: JPA / Hibernate / JDBC

```
 Your code:      orderRepo.save(order)                                    (Spring Data JPA)
                         │
                         ▼
 JPA API:        EntityManager.persist(order)                             (spec: interface)
                         │
                         ▼
 Hibernate:      Persistence Context (first-level cache) ─▶ generates SQL ─▶ map object↔row
                         │
                         ▼
 JDBC:           PreparedStatement.execute()
                         │
                         ▼
 Connection Pool (HikariCP) ─▶ Driver ───────▶ 🗄 PostgreSQL / MySQL
```

### 10.5 📊 The lifecycle of an Entity (4 states)

```
              new Order()                                 em.find / query
 TRANSIENT ──────────────▶ (not tied to the DB yet)  ┌──────────────────────┐
     │ persist()/save()                               │                      ▼
     ▼                                                │              ┌────────────┐
 MANAGED  ◀───────────────────────────────────────────┘              │  MANAGED   │ ← inside the Persistence Context
 (change a field → Hibernate DETECTS it (dirty checking) and UPDATEs on flush/commit)
     │ detach / session closed / transaction over              │ remove()
     ▼                                                          ▼
 DETACHED (still has data, but no longer tracked)              REMOVED ──(commit)──▶ is DELETEd
     │ merge()  ─▶ returns a managed COPY; the old object stays DETACHED
```

🧪 **Dirty checking:** inside `@Transactional`, you write `order.setStatus("PAID")` and you **do not need `save()`**. At commit, Hibernate sees the change and sends the `UPDATE` itself.

### 10.6 📊 Sequence: N+1 and how to fix it

```
N+1 (LAZY, no fetch):
 App ──SELECT * FROM orders────────────────────▶ DB     (1 query)  → 100 order
 App ──SELECT * FROM items WHERE order_id=1────▶ DB     ┐
 App ──SELECT * FROM items WHERE order_id=2────▶ DB     │ 100 more queries
 ...                                                    ┘            Total: 101

JOIN FETCH / EntityGraph:
 App ──SELECT o.*, i.* FROM orders o LEFT JOIN items i ON ...──▶ DB    Total: 1 query

@BatchSize(20):
 App ──SELECT * FROM orders──▶ DB                            (1)
 App ──SELECT * FROM items WHERE order_id IN (1..20)──▶ DB   ┐ 5 query
 App ──... IN (21..40) ...                                   ┘ Total: 6
```

### 10.7 📊 Timeline: Optimistic vs Pessimistic with 2 people editing

```
PESSIMISTIC (lock on read, the second one WAITS)
 T1: BEGIN; SELECT .. FOR UPDATE ─────────▶ holds lock ──── UPDATE; COMMIT  ┐ releases
 T2:              BEGIN; SELECT .. FOR UPDATE ─────▶ ⏳ wait ⏳ ... ... ... ┘▶ gets the lock, reads the NEW value, continues
 Result: both succeed, one after the other. No retry needed.

OPTIMISTIC (no lock, the second one FAILS and then retries)
 T1: read (v=5) ─────────────────────────────────── UPDATE ... WHERE v=5 → OK, v=6
 T2: read (v=5) ─────────────────────────────────── UPDATE ... WHERE v=5 → 0 row ✖ OptimisticLockException
 T2: (retry) reads again (v=6) ───▶ edits ────▶ UPDATE ... WHERE v=6 → OK, v=7
```

### 10.8 Going further: `LazyInitializationException` and OSIV

```
 Controller ─▶ Service(@Transactional) ─▶ load Order (LAZY items not loaded) ─▶ transaction ENDS
                                                                                     │
 Controller / JSON serializer calls order.getItems() ────────────────────────────────┘
   session already closed ✖ LazyInitializationException
```

- The right way: load what you need in the service, with **JOIN FETCH/EntityGraph**, or return a **DTO**.
- **Open Session In View (OSIV)** is on by default in Spring Boot. It keeps the session open for the whole request, so you do not see the error. But it **keeps the connection longer**, and it hides N+1. Many teams turn it off: `spring.jpa.open-in-view=false`.

### 10.9 Going further: the connection pool (HikariCP) and how to size it

```
 Request threads (200) ─▶ [ Hikari pool: 10–20 connection ] ─────▶ DB
                              ▲ no connection left → thread WAITS (connectionTimeout) → error if too long
```

- **A bigger pool is not always better.** A database can work on only a few things at once: about a few times the number of its cores. The rest just wait.
- A first guess: `pool ≈ (DB cores × 2) + number of disks`. Start small (10–20), **measure**, then make it bigger if you need to.
- Cascade, orphan:
  - `cascade = ALL`: what you do to the parent also happens to its children (save, delete).
  - `orphanRemoval = true`: take a child out of the parent's list, and it is **deleted** from the DB too.

### 10.10 Updates and further notes

**Choosing an N+1 fix**

| Situation | What fits |
| --- | --- |
| One relationship, no pages | `LEFT JOIN FETCH` or `@EntityGraph` |
| With pages | First the IDs of the page, then load by ID. Or set `hibernate.default_batch_fetch_size` |
| Several lists | Load them in batches. Several JOIN FETCHes multiply the rows |
| You only show data | **DTO**: just the columns you need, no entities |

**Turn OSIV off.** `spring.jpa.open-in-view` is `true` by default. The session then stays open until the answer is sent, and extra queries run outside your service without you knowing. Set it to `false`, and you see such mistakes early.

**Catch N+1 in a test:** turn on `hibernate.generate_statistics` and check how many SQL statements ran. Then the problem cannot come back unseen.

**`save()` is not always an INSERT.** For a new entity, Spring Data calls `persist()`. If the entity already has an id, it calls `merge()`, and that sends a `SELECT` first. Always go on with the object that `save()` **returns**.

**Writing many rows:** set `hibernate.jdbc.batch_size` (10–50). After each batch call `flush()` and `clear()`, or Hibernate keeps every object in memory. ⚠️ With `GenerationType.IDENTITY`, Hibernate **cannot group INSERTs**. Use `SEQUENCE` instead.
