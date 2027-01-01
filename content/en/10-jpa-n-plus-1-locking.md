---
number: 10
title: JDBC / ORM / JPA, N+1, Lock
part: B
core: "An ORM saves you from writing SQL, but it does not excuse you from knowing which SQL it runs."
ideas:
- "**N+1**: 1 query for the list, then N more, one per element. Fix it with `LEFT JOIN FETCH`, `@EntityGraph`, a batch size or a DTO projection."
- "**Optimistic locking** when conflicts are rare, **pessimistic locking** when contention is high, and **a single conditional UPDATE** whenever you can express it that way."
- "A **small connection pool** is often faster than a large one. A starting formula: `cores × 2 + number of disks`."
- "Make every relationship `LAZY` by default, then fetch explicitly per use case."
quiz:
- q: "How do JOIN FETCH and LEFT JOIN FETCH differ?"
  a: "JOIN FETCH is an inner join and drops parents with no children. LEFT JOIN FETCH keeps them all."
- q: "Why not JOIN FETCH a collection together with Pageable?"
  a: "LIMIT would apply to the multiplied rows, so Hibernate has to load everything and paginate in RAM."
- q: "How does UPDATE … WHERE id=? AND stock >= ? differ from optimistic locking?"
  a: "Both check the number of affected rows. This one checks the actual business condition, so it rejects fewer requests needlessly than a version does."
- q: "Where should the retry for a version conflict go?"
  a: "Outside the transaction, in another bean. Each attempt must be a new transaction that reads fresh data."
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
| **JDBC** | The **low-level** standard for DB access (`Connection`, `PreparedStatement`, `ResultSet`). You write the SQL and **map each column** yourself → tedious and error-prone (*object-relational impedance mismatch*: the gap between the world of objects and the world of tables) |
| **ORM** | The **technique** of mapping objects ↔ tables |
| **JPA** | The Java ORM **specification**: `@Entity`, `EntityManager`… only interfaces/conventions |
| **Hibernate** | The most popular **implementation** of JPA (EclipseLink and OpenJPA are others) |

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

**Definition:** query **N** entities (**1** query) + lazy-load an association of **each** entity (**N** queries) = **N+1** queries.

🧪 **Example:** 100 orders, each with a list of items.

```java
List<Order> orders = orderRepo.findAll();            // 1 query: SELECT * FROM orders
for (Order o : orders) o.getItems().size();           // +100 query: SELECT * FROM items WHERE order_id=?
// Total: 101 queries
```

**⚠️ EAGER does not save you:**

- EAGER only decides **when** to load; it does **not decide** whether that takes 1 query or N.
- `findAll()` + an EAGER `@ManyToOne` → **still up to N extra queries**, one per distinct parent row (even **worse than LAZY**, because you always pay, needed or not).
- `@ManyToOne` / `@OneToOne` are **EAGER by default** → **override them to LAZY**.

**4 solutions:**

**1) `JOIN FETCH`** in JPQL → **1 query**:

```java
@Query("SELECT o FROM Order o LEFT JOIN FETCH o.items")
List<Order> findAllWithItems();
```

- Overrides the entity's fetch type **for that query only** (works the same for EAGER/LAZY).
- Use `LEFT` to keep orders **with no items**; a plain `JOIN FETCH` is an inner join and drops them.
- Hibernate 5 needs `DISTINCT` to avoid repeated orders; Hibernate 6 removes duplicates itself.
- ⚠️ **Do not combine it with `Pageable`:** Hibernate has to load **everything** and paginate in RAM (warning `HHH000104`/`HHH90003004`). The right way: query 1 gets a page of IDs, query 2 fetches by those IDs.
- ⚠️ Fetching **2 `List` collections** at once → `MultipleBagFetchException` (split the query; switching to `Set` only removes the error, the Cartesian product below remains).

**2) `@EntityGraph`** on a repository method (opt-in per use case; generates a LEFT JOIN):

```java
@EntityGraph(attributePaths = {"items"})
List<Order> findAll();
```

**3) `@BatchSize(size=20)`** on the association → groups loads into `IN (...)`: 100 orders → **5 queries** (not 1, but still lazy).
**4) DTO projection:** `SELECT new com.x.OrderDto(o.id, o.total) FROM Order o` fetches only the columns you need.

**Duplicate rows (Cartesian product) when joining several collections:**

- 💡 An order has **3 items** and **2 payments** → joining both gives **3 × 2 = 6 rows** in the result set the DB returns (not a temporary table). Hibernate merges them by PK at the object level, **but the DB still sends 6 rows** over the network.
- **Fix:** split into **several queries / separate EntityGraphs** (the first-level cache merges duplicate entities) or write a custom query.

✅ **Best practice:**

- Default to **LAZY**; use EntityGraph/JOIN FETCH **per use case**; keep `BatchSize` as a **safety net**.
- Turn on `generate_statistics` / SQL logging; use an APM (Datadog…) to **detect** it.
- Write a **test that counts queries** (the `datasource-proxy` library) so CI warns you when N+1 appears.
- Use **DTO projections** for read-only APIs.

🎤 **Sample answer:** "N+1 is 1 query for the list and then N lazy-load queries. EAGER does not solve it, because it only changes when the loading happens. I keep LAZY as the default, use EntityGraph or JOIN FETCH where a use case needs it, keep BatchSize as a safety net, and have a test that counts queries."

### 10.3 Optimistic vs Pessimistic Lock

#### Pessimistic (lock right when you read)

```java
@Lock(LockModeType.PESSIMISTIC_WRITE)
@Query("select a from Account a where a.id=:id")
Optional<Account> findByIdForUpdate(Long id);   // SELECT ... FOR UPDATE
```

- **`PESSIMISTIC_WRITE`** (`FOR UPDATE`): blocks other transactions that want to *read for update* or *write*. They **wait** (they do not fail at once unless there is a lock timeout).
- **`PESSIMISTIC_READ`** (`FOR SHARE`): many can read together, **writes are blocked**.
- An ordinary `SELECT` still reads as usual (thanks to the MVCC snapshot).
- The lock only holds **within a transaction** → `@Transactional` is required; put `@Lock` on a repository method, and **only that method** generates `FOR UPDATE`.

**Pros:** no conflicts, **no retries needed**.
**Cons:** less concurrency; a risk of **deadlock** (A locks row 1 then waits for row 2, B locks row 2 then waits for row 1). Combining them as `WHERE id IN (...) ORDER BY id FOR UPDATE` locks in a **consistent order** (without `ORDER BY` the lock order depends on the execution plan).

🧪 A transfer: lock both accounts **in ascending id order** to avoid a deadlock.

#### Optimistic (no lock, check when writing)

```java
@Version private Long version;   // a REAL column in the table
// Hibernate generates: UPDATE ... SET version=version+1 WHERE id=? AND version=?
// If 0 rows are affected → throws OptimisticLockException
```

**Example:** T1 and T2 both read `version=5`. T1 writes first → the version becomes 6. T2 writes with `WHERE version=5` → **0 rows** → error → T2 must **read again and retry**.

- `version` is stored **in the DB table itself** → **a schema change is required**.
- Hibernate **does not retry for you** → write your own retry loop:

```java
// called FROM OUTSIDE: doUpdate() is in another bean with @Transactional, so each attempt is a new transaction
for (int i = 0; i < 3; i++) {
    try { return accountTx.doUpdate(id, amount); }
    catch (ObjectOptimisticLockingFailureException e) { /* read fresh data, then retry */ }
}
throw new ConflictException();     // out of attempts: report the error, do not stay silent
```

- `@Lock(OPTIMISTIC)` **still requires `@Version`**; the difference is that it **verifies the version at the end of the transaction** even if you only read.

**Don't want to add a column?**

- Use an existing one (a Timestamp `updated_at` as `@Version`; its precision is limited by the clock resolution).
- Roll your own optimistic lock: `UPDATE ... WHERE id=? AND balance=:old`, then check `rowsAffected`.
- Keep the version in Redis (less reliable).

#### Defaults & how to choose

- **No `@Lock` and no `@Version` → `NONE`** (no locking at the app level). **Optimistic is not the default.**
- **Choosing:**
  - Conflicts are **rare** + retries are **cheap** → **Optimistic** (consider it first).
  - Conflicts are **frequent**, or retries are complex / have side effects that are hard to undo → **Pessimistic**.
- 🧪 **Example:** flights (hundreds of seats, two people rarely pick the same one) → Optimistic; parking at rush hour, or finance → Pessimistic.
- **How they react:** Pessimistic **waits** and then continues by itself; Optimistic **does not wait**, it throws and you retry.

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

🧪 **Dirty checking:** inside `@Transactional`, `order.setStatus("PAID")` **needs no `save()`**. At commit, Hibernate compares the state and issues the `UPDATE` itself.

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

- The right fix: load what you need in the service with **JOIN FETCH/EntityGraph**, or return a **DTO**.
- **Open Session In View (OSIV)** (on by default in Spring Boot) keeps the session open for the whole request, so the error "disappears", but in exchange it **holds the connection for longer** and hides N+1. Many teams turn it off: `spring.jpa.open-in-view=false`.

### 10.9 Going further: the connection pool (HikariCP) and how to size it

```
 Request threads (200) ─▶ [ Hikari pool: 10–20 connection ] ─────▶ DB
                              ▲ no connection left → thread WAITS (connectionTimeout) → error if too long
```

- A **bigger pool is not always better**: the DB only works well in parallel when the number of connections is ≈ a few times its core count.
- A reference rule: `pool ≈ (DB cores × 2) + number of disks`. Start small (10–20), **measure**, then increase.
- Cascade, orphan:
  - `cascade = ALL`: operations on the parent spread to its children (persist/remove).
  - `orphanRemoval = true`: removing a child from the parent's list **also deletes** it from the DB.

### 10.10 Updates and further notes

**Choosing an N+1 fix**

| Situation | What fits |
| --- | --- |
| One relationship, no pagination | `LEFT JOIN FETCH` or `@EntityGraph` |
| With pagination | Get a page of IDs first, then fetch by ID; or `hibernate.default_batch_fetch_size` |
| Several collections | Batch fetching; avoid several JOIN FETCHes because the rows multiply |
| Display only | **DTO projection**: fetch exactly the columns you need, create no entities |

**Turn OSIV off.** `spring.jpa.open-in-view` is `true` by default: the session stays open until the response is sent, so lazy loading silently runs outside the service. Set it to `false` so errors show up early.

**Catch N+1 in tests:** turn on `hibernate.generate_statistics` and assert the number of SQL statements executed, so the problem does not come back.

**`save()` is not always an INSERT.** For a new entity Spring Data calls `persist()`; for one that already has an id it calls `merge()`, which runs a `SELECT` before writing. Always use the object that `save()` **returns**.

**Writing many rows:** set `hibernate.jdbc.batch_size` (10–50), and call `flush()` + `clear()` after each batch so the persistence context does not grow. ⚠️ `GenerationType.IDENTITY` makes Hibernate **turn off INSERT batching**; use `SEQUENCE` if you need it.
