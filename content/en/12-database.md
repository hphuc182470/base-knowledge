---
number: 12
title: Database
part: C
core: "Indexes let you read fewer pages, transactions keep data correct when many people write, and partitioning, replicas and sharding are scaling steps that each have a price."
ideas:
- "**Indexes** speed up reads but slow down writes and use disk. Composite indexes follow the **leftmost prefix** rule."
- "Always look at **`EXPLAIN (ANALYZE, BUFFERS)`** before deciding why a query is slow."
- "**MVCC**: reads do not block writes and writes do not block reads; each transaction sees a snapshot."
- "The order of scaling: optimise queries → cache → read replicas → partitioning → **sharding last of all**."
quiz:
- q: "Index (A, B, C). Can a query that filters on B use it?"
  a: "Usually not, because the prefix A is missing. Skip scan (PostgreSQL 18+) helps when A has very few distinct values."
- q: "There is an index, so why does the DB still do a full scan?"
  a: "The condition returns most of the table, a function wraps the column, there is an implicit cast, LIKE starts with %, or the statistics are stale."
- q: "How do WHERE and HAVING differ?"
  a: "WHERE filters rows before grouping. HAVING filters groups after GROUP BY."
- q: "You read right after writing and see old data. Why, and what is the fix?"
  a: "You read from a replica that has not caught up. Read from the primary for operations that must see the write at once, or pin the user to the primary for a few seconds after writing."
- q: "What if CREATE INDEX CONCURRENTLY fails midway?"
  a: "It leaves an INVALID index behind: not used for reads, yet still slowing down writes. DROP it and create it again."
sources:
- title: 'PostgreSQL: Indexes'
  url: https://www.postgresql.org/docs/current/indexes.html
- title: 'PostgreSQL: CREATE INDEX'
  url: https://www.postgresql.org/docs/current/sql-createindex.html
- title: 'PostgreSQL: Versioning Policy'
  url: https://www.postgresql.org/support/versioning/
- title: Use The Index, Luke
  url: https://use-the-index-luke.com/
---

### 12.1 ACID

| Letter | Meaning | Example |
| --- | --- | --- |
| **A** tomicity | All or nothing | A transfer: debit A + credit B succeed together or fail together |
| **C** onsistency | From one valid state to another | Constraints, business invariants (the total balance does not change) |
| **I** solation | Concurrent transactions do not affect each other unexpectedly | See 9.7 |
| **D** urability | Once committed it is **durable**, even through a crash | The **WAL** is written to disk before the commit is confirmed (Redis AOF follows the same philosophy) |

**Connections to remember:**

- **Isolation** ↔ Optimistic/Pessimistic lock.
- **Atomicity** ↔ **Saga** (a Saga imitates atomicity at the business level when there is no ACID across services).

### 12.2 Index

**What it is:** an **auxiliary** data structure (usually a **B-Tree/B+Tree**, only 3–4 levels deep) that stores **sorted** column values + **pointers to rows** in the main table (it is not a "view"). Lookup is **O(log n)**. The jump from the index to the main table is called a **heap fetch**.

💡 **An analogy:** like the **index at the back of a book**: look up the word → get a page number → open that page, instead of turning every page (a full scan).

**Covering index:** the index contains **every column** the query needs → the answer comes straight from the index, **without reading the table** (*Index Only Scan*).
🧪 `CREATE INDEX idx ON orders(user_id, status);` then `SELECT user_id, status FROM orders WHERE user_id=5` → only the index is read.

**Trade-off:**

- ✅ Speeds up `SELECT` / `WHERE` / `JOIN` / `ORDER BY`.
- ❌ **Slows down** `INSERT/UPDATE/DELETE` (every index must be updated) and takes space → index only columns you **filter on often**.
- A **read-heavy** system → more indexes; a **write-heavy** one (logging) → few.

**Works with:** `=`, `>`, `<`, `>=`, `<=`, `BETWEEN`, `IN`, `ORDER BY`, `JOIN`.

**LIKE:**

- `LIKE 'John%'` (prefix) → **can use** the index. ⚠️ PostgreSQL: if the DB does not use the `C` locale, create the index with `text_pattern_ops`.
- `LIKE '%John'` / `'%John%'` (leading wildcard) → **cannot** use a B-tree → use a **trigram index** (`pg_trgm` + GIN) to find substrings, a **full-text index** (GIN on a `tsvector`) to find **words**, or **Elasticsearch**.

**Composite index (A,B,C), the leftmost prefix rule:** effective when filtering on `A`, `A+B` or `A+B+C`; usually **not** effective when filtering only on `B` or `C`.

- A newer exception: **skip scan** (PostgreSQL 18+, MySQL 8.0.13+, Oracle) can skip over the first column if it has **very few distinct values**. Do not design indexes around it.
- Column order: columns compared with `=` first, range columns (`>`, `BETWEEN`) after.
💡 **Example `(last_name, first_name)`:** like a printed phone book sorted by **last name, then first name**. Searching by last name is very fast, but searching by first name alone means scanning everything.

**EXPLAIN** (PostgreSQL): `EXPLAIN ANALYZE SELECT ...`

- `Index Scan` / `Index Only Scan` = an index is used; `Seq Scan` = the whole table is scanned.
  - The optimizer may **deliberately choose a Seq Scan** if the table is small, or the condition returns almost all of it.
- Read `cost`, `actual time`, `rows`. If the **estimate is far from the actual** → stale statistics → run `ANALYZE`.
- MySQL: in `EXPLAIN`, look at the `type` column (ref/range/const = good, **ALL** = bad) and `key`.

**Creating an index in production:** by default PostgreSQL **blocks writes** (reads still work) → use `CREATE INDEX CONCURRENTLY`: slower, but it does not block writes, **cannot run inside a transaction**, and if it fails midway leaves an `INVALID` index you must drop by hand. MySQL InnoDB already uses Online DDL for this by default.

### 12.3 Partition

**What it is:** splitting **1 large table into several physical child tables** (separate files) while queries still see one logical table. There is a **parent table** (logical, **holds no data**) + **child tables** (hold the data).

```sql
CREATE TABLE orders(id INT, order_date DATE, amount DECIMAL) PARTITION BY RANGE(order_date);
CREATE TABLE orders_2024 PARTITION OF orders FOR VALUES FROM ('2024-01-01') TO ('2025-01-01');
```

**Types:**

- **Range:** by interval, most often by time (monthly partitions → 12 child tables a year).
- **Hash:** spread evenly by a hash of the key.
- **List:** by discrete values (e.g. country).

**Partition pruning:** when `WHERE` has a condition on the **partition key**, the planner **eliminates** irrelevant partitions and opens only the files it needs.
🧪 `SELECT * FROM orders WHERE order_date BETWEEN '2024-03-01' AND '2024-03-31'` → reads only the March partition.
**Why it is faster:** **less I/O**, and **each partition's index is smaller/shallower**. Check with `EXPLAIN`.

**Other benefits:**

- Clear old data by dropping a whole partition (**almost instant**; PostgreSQL: `DROP TABLE` / `DETACH PARTITION`, MySQL: `ALTER TABLE … DROP PARTITION`) instead of a slow `DELETE` that generates lots of log.
- Put old partitions on **cheaper storage**.

**Converting a live table to partitions** (high risk): create the new partitioned table → migrate **in batches** → **double writes/triggers** to stay in sync meanwhile → **swap the names**. Do it at low traffic, with a **rollback plan**.

**Partition vs Sharding:**

| | Partition | Sharding |
| --- | --- | --- |
| Location | **The same DB instance** | **Several independent DB instances/servers** (each shard = its own node) |
| Purpose | Faster queries / easier data management | When 1 server **runs out of resources** |
| Routing | Handled by the DB | In the **application**, or by a middle layer (Vitess, Citus) |

### 12.4 Aurora (RDS) read/write

- A cluster has **1 Writer + several Readers** on **shared storage**; replica lag is usually **under 100 ms**.
- There are separate endpoints: the **writer endpoint** and the **reader endpoint** (balanced per **new connection**, not per query → a pool that keeps connections for a long time can skew the load).
- In Spring: configure **2 DataSources** (writer/reader), and route with `@Transactional(readOnly=true)` or `@Qualifier`.
- `FOR UPDATE` only locks on the **Writer**; Readers are **not blocked** (replication lag is a separate issue from locking).
- ⚠️ Because of the lag, **reading right after writing** (read-your-writes) should go to the Writer.

### 12.5 📊 A B+Tree index (why lookup is O(log n))

```
                          [ 50 | 100 ]                         ← root
                         /      |         \
              [10|30]        [60|80]         [120|150]               ← internal (only keys, for direction)
              /  |  \        /  |  \          /   |   \
 leaf:   [1..9][10..29][30..49] [50..59]... ... [150..]               ← LEAF: keys + pointers to rows
          ◀──▶ ◀──▶ ◀───▶ ◀──▶ ◀──▶ ...                              ← leaves are linked as a list (fast range scans)
Find 85: root (≥50,<100) → middle branch → [60|80] (≥80) → leaf holding 85 → pointer → read the row (heap fetch)
Only 3–4 steps even with tens of millions of rows.
```

### 12.6 📊 A composite index (leftmost prefix)

```
Index (last_name, first_name): sorted by last_name FIRST, and by first_name only within the same last_name
 (An,  Minh)
 (An,  Tuan)
 (Binh,An)
 (Binh,Lan)
 WHERE last_name='Binh'                              ✔ jumps straight to the "Binh" group
 WHERE last_name='Binh' AND first_name='An' ✔ narrows further
 WHERE first_name='An'                      ✖ "An" is scattered across every group → must scan everything
```

### 12.7 📊 Writing data: WAL + crash recovery (Durability)

```
 COMMIT ───▶ (1) write the change to the WAL, fsync to disk  ◀── only now report "success" to the client
            (2) (later, asynchronously) write the real data pages to the data files
 Crash between (1) and (2)?  On restart: the DB READS the WAL and "replays" committed transactions
                            → no committed data is lost; uncommitted transactions are dropped.
```

### 12.8 📊 MVCC (reads do not block writes)

```
 row "balance"  ─ version v1 (=100, created by tx10) ◀──── T_old reads (snapshot at tx10)
                └ version v2 (=50,    created by tx20)  ◀── T_new reads (snapshot after tx20)
 PostgreSQL: a write adds a new version and does NOT overwrite v1.
 InnoDB: updates in place and rebuilds the old version from the UNDO LOG. For readers the result is the same:
 each transaction sees its own consistent "snapshot".
 Old versions nobody needs are cleaned up (VACUUM in PostgreSQL, purge in InnoDB).
```

### 12.9 📊 Aurora / Primary-Replica and lag

```
 App ──write───▶ [ Writer ] ──(replicates, tens of ms of lag)──────────▶ [ Reader 1 ]
                     │                                          └─────▶ [ Reader 2 ]
 App ──read───────────────────────────────────▶ reader endpoint (load-balance Reader 1/2)
 Read-your-writes: you just wrote and must read that exact data → read from the WRITER (the reader may not have it yet)
```

### 12.10 📊 Partition pruning & sharding routing

```
PARTITIONING (same server):                        SHARDING (several servers):
orders (parent, logical)                           App ─▶ Router: shard = hash(user_id) % 3
 ├─ orders_2024_01                                      ├─▶ [Shard 0: server A] user 0,3,6...
 ├─ orders_2024_02  ◀─── WHERE order_date BETWEEN       ├─▶ [Shard 1: server B] user 1,4,7...
 └─ orders_2024_03       '2024-02-01'...                └─▶ [Shard 2: server C] user 2,5,8...
 reads only partition 02                            ⚠️ cross-shard queries (JOIN, aggregate) are hard;
 (the other partitions are "pruned")                   adding a shard means "rebalancing" data
```

### 12.11 Going further: the order in which SQL is executed

```
Written:  SELECT ... FROM ... JOIN ... WHERE ... GROUP BY ... HAVING ... ORDER BY ... LIMIT
Runs:     FROM/JOIN ─▶ WHERE ─▶ GROUP BY ─▶ HAVING ─▶ SELECT ─▶ ORDER BY ─▶ LIMIT
```

- Because `WHERE` runs **before** `SELECT`, you **cannot use a SELECT alias** in WHERE. `HAVING` filters **after** grouping.

### 12.12 Going further: types of JOIN

```
 A ∩ B  : INNER JOIN       → only rows present in BOTH tables
 A + (A∩B): LEFT JOIN       → every row of A; NULL where B has no match
 B + (A∩B): RIGHT JOIN
 A ∪ B  : FULL OUTER JOIN  → all rows from both
 A × B  : CROSS JOIN       → Cartesian product (m × n rows), beware of explosion
```

🧪 Find users **with no orders:** `SELECT u.* FROM users u LEFT JOIN orders o ON o.user_id=u.id WHERE o.id IS NULL;`

### 12.13 Going further: kinds of DB locks (InnoDB / Postgres)

| Lock | What it locks | Notes |
| --- | --- | --- |
| **Row lock** | 1 row | `FOR UPDATE` |
| **Gap lock** | The **gap between** rows (InnoDB) | Blocks **phantoms** at REPEATABLE_READ |
| **Next-key lock** | A row + the gap just before it | Gap + row |
| **Table lock** | The whole table | DDL. In InnoDB specifically, an `UPDATE` **without an index** locks **every row it scans** (in effect almost a table lock) |
| **Advisory lock** | A lock named by the app | `pg_advisory_lock`; for work that must run one at a time per key |

### 12.14 Going further: normalisation in brief

- **1NF:** each cell holds only 1 value (no lists stuffed into one column).
- **2NF:** (1NF) + every column depends on the **whole** primary key (not on part of a composite key).
- **3NF:** (2NF) + non-key columns **do not depend on other non-key columns** (e.g. do not store both `city` and `zip_code→city` in the same table).
- **Deliberate denormalisation** (duplicating data) makes reads faster / avoids JOINs, but you must keep the copies in sync yourself. Suits read models and reports.

### 12.15 Going further: NoSQL, which kind?

| Kind | Example | Good for |
| --- | --- | --- |
| **Key-Value** | Redis, DynamoDB | Cache, session, counter |
| **Document** | MongoDB | JSON-like data, flexible schema |
| **Wide-column** | Cassandra | Huge write volumes, time series, massive scale-out |
| **Graph** | Neo4j | Complex relationships (social networks, recommendations) |
| **Search** | Elasticsearch | Full-text search, aggregation |

- Rule: **start with SQL** (ACID, joins) unless there is a clear reason (write scale, a very flexible schema, special queries).

### 12.16 Updates and further notes

**PostgreSQL 18 and 19.** Version 18 (September 2025) has **skip scan** for B-trees, `uuidv7()` and asynchronous I/O. Version 19 was released in November 2026. Each version is supported for 5 years.

**Covering indexes.** `CREATE INDEX … ON orders(user_id) INCLUDE (status, total)` allows an index-only scan. PostgreSQL still has to consult the visibility map, so a table that is rarely vacuumed still reads the heap.

**InnoDB stores rows differently from PostgreSQL.** InnoDB keeps the whole row in the primary key index (clustered index), so random primary keys such as UUID v4 cause fragmentation, and secondary indexes need one more lookup through the primary key. PostgreSQL keeps rows in a separate heap.

**Deep pagination:** `OFFSET 100000` still reads and throws away 100,000 rows. Use keyset pagination:

```sql
SELECT * FROM orders
WHERE (created_at, id) < (:last_created_at, :last_id)
ORDER BY created_at DESC, id DESC
LIMIT 20;
```

**The primary key of a partitioned table must contain the partition key.** PostgreSQL (like MySQL) has no unique index across all partitions, so `PRIMARY KEY (id)` on a table partitioned by `order_date` fails; it has to be `(id, order_date)`. The consequence: the DB no longer guarantees that `id` alone is unique in the whole table.

**A JOIN can multiply rows.** The picture of two overlapping circles is only a memory aid: a user with 3 orders gives **3 rows** in an `INNER JOIN`. This is why `SUM` after joining two child tables is often wrong; total each table first, then join.
