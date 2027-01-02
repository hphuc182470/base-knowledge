---
number: 12
title: Database
core: "An index helps you read fewer pages. A transaction keeps the data right when many people write. To grow, you can partition, copy or shard, and each of these has a price."
ideas:
- "An **index** makes reading faster, writing slower, and needs disk space. An index on several columns works from the left: the **leftmost prefix** rule."
- "Is a query slow? Look at **`EXPLAIN (ANALYZE, BUFFERS)`** first. Do not guess."
- "**MVCC**: readers do not stop writers, and writers do not stop readers. Each transaction sees its own picture of the data."
- "Grow in this order: fix the queries, add a cache, add read replicas, partition, and **shard only at the very end**."
quiz:
- q: "Index (A, B, C). Can a query that filters on B use it?"
  a: "Usually not, because A comes first in the index and you did not give it. In PostgreSQL 18+, skip scan can help when A has only a few different values."
- q: "There is an index, so why does the DB still do a full scan?"
  a: "The query wants most of the table. Or there is a function around the column, a hidden type change, or LIKE that starts with %. Or the statistics are old."
- q: "How do WHERE and HAVING differ?"
  a: "WHERE removes rows before grouping. HAVING removes groups after GROUP BY."
- q: "You read right after writing and see old data. Why, and what is the fix?"
  a: "You read from a replica that is a little behind. If you must see your own write, read from the primary. Or send this user to the primary for a few seconds after each write."
- q: "What if CREATE INDEX CONCURRENTLY fails midway?"
  a: "It leaves an INVALID index. Nobody can read with it, but it still slows down every write. DROP it and create it again."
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
| **A** tomicity | All or nothing | A transfer: take from A and give to B. Both happen, or neither |
| **C** onsistency | The data always follows the rules | Constraints, rules of your business (the total money stays the same) |
| **I** solation | Two transactions do not disturb each other | See 9.7 |
| **D** urability | After the commit, it is **there for good**, even if the server crashes | The change is written to a log on disk (**WAL**) before you get "OK" (Redis AOF has the same idea) |

**Connections to remember:**

- **Isolation** ↔ Optimistic/Pessimistic lock.
- **Atomicity** ↔ **Saga**. Services cannot share one transaction, so a Saga does "all or nothing" with steps and undo steps.

### 12.2 Index

**What it is:** a second, small structure next to the table (usually a **B-Tree/B+Tree**, only 3–4 levels deep). It holds the values of a column **in order**, and for each value **a pointer to the row**. Finding something takes **O(log n)** steps. Going from the index to the table is called a **heap fetch**.

💡 **Think of the index at the back of a book.** You look up the word, you get a page number, you open that page. Without it, you turn every page (a full scan).

**Covering index:** the index already has **every column** you ask for. So the database **never opens the table** (*Index Only Scan*).
🧪 `CREATE INDEX idx ON orders(user_id, status);` Then `SELECT user_id, status FROM orders WHERE user_id=5` reads only the index.

**The price:**

- ✅ `SELECT`, `WHERE`, `JOIN` and `ORDER BY` get faster.
- ❌ `INSERT/UPDATE/DELETE` get **slower**, because every index must change too. And it takes space. So index only the columns you **search by often**.
- Many reads: more indexes. Many writes (a log table): few.

**It helps with:** `=`, `>`, `<`, `>=`, `<=`, `BETWEEN`, `IN`, `ORDER BY`, `JOIN`.

**LIKE:**

- `LIKE 'John%'` (you know the beginning): the index **works**. ⚠️ In PostgreSQL, if the DB does not use the `C` locale, create the index with `text_pattern_ops`.
- `LIKE '%John'` or `'%John%'` (you do not know the beginning): a B-tree **does not work**. To find a piece of text, use a **trigram index** (`pg_trgm` + GIN). To find **words**, use a **full-text index** (GIN on a `tsvector`) or **Elasticsearch**.

**An index on (A,B,C) works from the left (leftmost prefix).** It helps when you search by `A`, by `A+B`, or by `A+B+C`. It usually does **not** help when you search only by `B` or `C`.

- A newer exception is **skip scan** (PostgreSQL 18+, MySQL 8.0.13+, Oracle). It can jump over the first column when that column has **very few different values**. Do not plan your indexes around it.
- Which column first? The ones you compare with `=` first. The ones with a range (`>`, `BETWEEN`) after them.
💡 **Example `(last_name, first_name)`:** a phone book is sorted by **last name, then first name**. You find a last name quickly. To find everybody called "Anna", you must read the whole book.

**EXPLAIN** (PostgreSQL): `EXPLAIN ANALYZE SELECT ...`

- `Index Scan` / `Index Only Scan`: it uses an index. `Seq Scan`: it reads the whole table.
  - Sometimes the database **chooses a Seq Scan on purpose**: the table is small, or you want almost all of it.
- Look at `cost`, `actual time` and `rows`. Is the **guess far from the real number**? The statistics are old. Run `ANALYZE`.
- MySQL: in `EXPLAIN`, look at the `type` column (ref/range/const = good, **ALL** = bad) and `key`.

**Adding an index in production:** in PostgreSQL this normally **stops all writes** to the table (reads still work). Use `CREATE INDEX CONCURRENTLY`. It is slower, but people can keep writing. It **cannot run inside a transaction**. If it fails in the middle, it leaves an `INVALID` index that you must drop yourself. MySQL InnoDB does not stop writes here (Online DDL).

### 12.3 Partition

**What it is:** you cut **1 big table into several smaller ones** on disk. Your queries still see one table. There is a **parent table** (**it holds no data**) and **child tables** (they hold the data).

```sql
CREATE TABLE orders(id INT, order_date DATE, amount DECIMAL) PARTITION BY RANGE(order_date);
CREATE TABLE orders_2024 PARTITION OF orders FOR VALUES FROM ('2024-01-01') TO ('2025-01-01');
```

**Types:**

- **Range:** by a range, mostly by time. One partition per month gives 12 child tables a year.
- **Hash:** spread the rows evenly, by a hash of the key.
- **List:** by fixed values, such as the country.

**Partition pruning:** if your `WHERE` uses the **partition key**, the database **skips** all the partitions that cannot match.
🧪 `SELECT * FROM orders WHERE order_date BETWEEN '2024-03-01' AND '2024-03-31'` → reads only the March partition.
**Why it is faster:** it **reads less from disk**, and **each child table has a smaller index**. Check with `EXPLAIN`.

**It also helps you to:**

- throw away old data in **a moment**: drop the whole partition (PostgreSQL: `DROP TABLE` / `DETACH PARTITION`, MySQL: `ALTER TABLE … DROP PARTITION`). A big `DELETE` is slow and writes a lot of log;
- keep old partitions on **cheaper disks**.

**Partitioning a table that people are using** is risky. Create the new table. Copy the data **piece by piece**. While you copy, **write to both tables** (or use triggers). Then **swap the names**. Do it when few people are online, and **have a way back**.

**Partition vs Sharding:**

| | Partition | Sharding |
| --- | --- | --- |
| Where | **One database server** | **Several separate database servers**: each shard is its own server |
| Why | Faster queries, easier cleaning | One server is **not big enough** any more |
| Who finds the right place | The database | **Your app**, or a layer in between (Vitess, Citus) |

### 12.4 Aurora (RDS) read/write

- A cluster has **1 Writer and several Readers**. They all use **the same storage**. A Reader is usually less than **100 ms** behind.
- There are two addresses: the **writer endpoint** and the **reader endpoint**. The reader endpoint spreads **new connections**, not queries. So a pool that keeps its connections for a long time can send most work to one Reader.
- In Spring you set up **2 DataSources** (writer and reader) and choose with `@Transactional(readOnly=true)` or `@Qualifier`.
- `FOR UPDATE` locks only on the **Writer**. Readers **do not wait** for it. (Being a little behind is a different problem.)
- ⚠️ Must you **read what you have just written**? Read from the Writer, because a Reader may be behind.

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

- `WHERE` runs **before** `SELECT`, so you **cannot use a name you gave in SELECT** there. `HAVING` runs **after** grouping.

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
| **Gap lock** | The **empty space between** rows (InnoDB) | Nobody can insert there, so no **phantoms** at REPEATABLE_READ |
| **Next-key lock** | A row + the gap just before it | Gap + row |
| **Table lock** | The whole table | Changing the table (DDL). In InnoDB, an `UPDATE` **without an index** locks **every row it reads**, which is almost the whole table |
| **Advisory lock** | A name that your app chooses | `pg_advisory_lock`. Use it when a job must run only once at a time |

### 12.14 Going further: normalisation in brief

- **1NF:** one cell, one value. No lists inside a column.
- **2NF:** (1NF) and every column belongs to the **whole** primary key, not to a part of it.
- **3NF:** (2NF) and a normal column **does not depend on another normal column**. If the zip code tells you the city, do not store `zip_code→city` again next to `city` in every row.
- **Denormalisation:** you store the same data twice **on purpose**, so that reading is fast and needs no JOIN. The price: you must keep the copies the same. Good for reports and read models.

### 12.15 Going further: NoSQL, which kind?

| Kind | Example | Good for |
| --- | --- | --- |
| **Key-Value** | Redis, DynamoDB | Cache, session, counter |
| **Document** | MongoDB | Data that looks like JSON, where the fields can differ |
| **Wide-column** | Cassandra | A huge number of writes, data over time, very many servers |
| **Graph** | Neo4j | Many connections (friends of friends, recommendations) |
| **Search** | Elasticsearch | Full-text search, aggregation |

- Rule: **start with SQL**. You get ACID and joins. Change only for a clear reason: too many writes, very free data, or special queries.

### 12.16 Updates and further notes

**PostgreSQL 18 and 19.** Version 18 (September 2025) brought **skip scan** for B-trees, `uuidv7()`, and asynchronous I/O. Version 19 came out in November 2026. Each version is supported for 5 years.

**Covering index in PostgreSQL.** `CREATE INDEX … ON orders(user_id) INCLUDE (status, total)` lets the database answer from the index alone. But it must still check which pages are clean (the visibility map). If the table is rarely vacuumed, it reads the table anyway.

**InnoDB stores rows in a different way.** It keeps the whole row inside the primary key index (**clustered index**). So random keys such as UUID v4 make a mess on disk, and every other index needs one more search, by primary key. PostgreSQL keeps the rows in a separate place, the heap.

**Page 10,000 is slow.** `OFFSET 100000` still reads 100,000 rows and throws them away. Instead, remember the last row of the page and go on from there (keyset pagination):

```sql
SELECT * FROM orders
WHERE (created_at, id) < (:last_created_at, :last_id)
ORDER BY created_at DESC, id DESC
LIMIT 20;
```

**In a partitioned table, the primary key must contain the partition key.** PostgreSQL and MySQL have no unique index over all partitions. So `PRIMARY KEY (id)` fails when you partition by `order_date`. It must be `(id, order_date)`. This means: the database no longer checks that `id` alone is unique in the whole table.

**A JOIN can multiply rows.** The picture with two circles does not show this. A user with 3 orders gives you **3 rows** in an `INNER JOIN`. That is why `SUM` is often wrong after you join two child tables. Add up each table first, then join.
