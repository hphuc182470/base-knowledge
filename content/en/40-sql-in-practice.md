---
number: 40
title: "SQL in practice"
core: "Almost every SQL question in an interview is one of five: the top N of each group, a running total, what is missing, duplicates, and a tree."
ideas:
- "\"The latest one of each group\" or \"the top N of each group\"? Use `ROW_NUMBER() OVER (PARTITION BY … ORDER BY …)`."
- "If there is one `NULL` in the list, `NOT IN` finds nothing. Use `NOT EXISTS`."
- "In `EXPLAIN`, first compare how many rows the DB **expected** with how many there **really** were."
- "Change a table that people are using in three steps: add the new, move over, remove the old (expand, migrate, contract)."
quiz:
- q: "How do you get the latest order of each customer?"
  a: "Number the orders inside each customer with `ROW_NUMBER() OVER (PARTITION BY customer_id ORDER BY created_at DESC, id DESC)` and keep number 1. The second sort column makes the result stable when two orders have the same time."
- q: "Why can `NOT IN (subquery)` return no rows at all?"
  a: "If the subquery returns one `NULL`, SQL cannot say if `x <> NULL` is true. So the condition is never true, and you get no rows. `NOT EXISTS` does not have this problem."
- q: "How do you rename a column with no downtime?"
  a: "Add the new column, write to both, copy old rows in batches, read from the new one, and drop the old column in a later release. Old and new versions of the app run side by side during the deploy, so both must work at every step."
- q: "Which type do you use for money and for a moment in time in PostgreSQL?"
  a: "`numeric` (or an integer count of the smallest unit) for money, never `float`. `timestamptz` for a moment in time."
sources:
- title: 'PostgreSQL: Window Functions'
  url: https://www.postgresql.org/docs/current/functions-window.html
- title: 'PostgreSQL: Using EXPLAIN'
  url: https://www.postgresql.org/docs/current/using-explain.html
- title: 'PostgreSQL: ALTER TABLE'
  url: https://www.postgresql.org/docs/current/sql-altertable.html
- title: 'PostgreSQL: Routine Vacuuming'
  url: https://www.postgresql.org/docs/current/routine-vacuuming.html
---

Chapter 12 explains how a database works inside. This chapter is about **writing** SQL. Every query here was run on PostgreSQL 19.

### 40.1 The tables used in this chapter

```sql
CREATE TABLE customers (id int PRIMARY KEY, name text NOT NULL, email text);
CREATE TABLE orders (
  id int PRIMARY KEY,
  customer_id int REFERENCES customers(id),   -- NULL = guest checkout
  total numeric(12,2) NOT NULL,
  status text NOT NULL,
  created_at timestamptz NOT NULL
);
INSERT INTO customers VALUES (1,'An','an@x.vn'), (2,'Binh','binh@x.vn'), (3,'Chi',NULL);
INSERT INTO orders VALUES
  (10, 1, 100, 'PAID',      '2026-01-01 09:00+07'),
  (11, 1, 250, 'PAID',      '2026-01-05 09:00+07'),
  (12, 1,  50, 'CANCELLED', '2026-01-09 09:00+07'),
  (13, 2, 300, 'PAID',      '2026-01-03 09:00+07'),
  (14, NULL, 80, 'PAID',    '2026-01-04 09:00+07');
```

Try each question yourself before you read the query.

### 40.2 The latest row in each group (top N per group)

**Question:** the latest order of each customer.

```sql
SELECT customer_id, id, total
FROM (
  SELECT o.*, ROW_NUMBER() OVER (
           PARTITION BY customer_id ORDER BY created_at DESC, id DESC) AS rn
  FROM orders o
  WHERE customer_id IS NOT NULL
) t
WHERE rn = 1
ORDER BY customer_id;
```

- A window function **keeps every row** and adds a column. `GROUP BY` folds rows into one.
- You cannot write `WHERE rn = 1` directly, because `WHERE` runs before window functions. That is why there is a subquery.

| Values 300, 300, 200 | Result | Use it for |
| --- | --- | --- |
| `ROW_NUMBER` | 1, 2, 3 | exactly N rows |
| `RANK` | 1, 1, 3 | competition ranking, with a gap after a tie |
| `DENSE_RANK` | 1, 1, 2 | "the 2nd highest salary" |

### 40.3 Running totals and the previous row

```sql
SELECT id, total,
       SUM(total) OVER (PARTITION BY customer_id ORDER BY created_at, id) AS running_total,
       total - LAG(total) OVER (PARTITION BY customer_id ORDER BY created_at, id) AS change
FROM orders
WHERE customer_id = 1
ORDER BY created_at;
```

⚠️ If you write `ORDER BY` in the window, it looks only from the start to the **current row**, not to the end of the group. So `LAST_VALUE(...)` gives you the current row. Sort the other way and use `FIRST_VALUE`, or write `ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING`.

### 40.4 Finding what is not there

**Question:** customers who have never ordered.

```sql
SELECT c.name
FROM customers c
WHERE NOT EXISTS (SELECT 1 FROM orders o WHERE o.customer_id = c.id);
```

The version below looks the same but returns **no rows**, because one order has `customer_id = NULL`:

```sql
SELECT name FROM customers
WHERE id NOT IN (SELECT customer_id FROM orders);
```

💡 Other `NULL` traps: `NULL = NULL` is not true (use `IS NULL`, or `IS NOT DISTINCT FROM`); `COUNT(email)` skips `NULL` while `COUNT(*)` does not; `SUM` over zero rows is `NULL`, not 0, so use `COALESCE(SUM(total), 0)`.

### 40.5 Counting several things in one pass

```sql
SELECT date_trunc('month', created_at AT TIME ZONE 'Asia/Ho_Chi_Minh') AS month,
       COUNT(*)                                   AS orders,
       COUNT(*) FILTER (WHERE status = 'PAID')    AS paid,
       SUM(total) FILTER (WHERE status = 'PAID')  AS revenue
FROM orders
GROUP BY 1
ORDER BY 1;
```

MySQL has no `FILTER`: write `SUM(CASE WHEN status = 'PAID' THEN total ELSE 0 END)`. Say which time zone a "month" belongs to, or orders near midnight land in the wrong month.

### 40.6 Removing duplicates

Keep the smallest `id` for each email, then add a constraint so it cannot happen again:

```sql
INSERT INTO customers VALUES (4,'An again','AN@x.vn');

DELETE FROM customers c
USING (
  SELECT id, ROW_NUMBER() OVER (PARTITION BY lower(email) ORDER BY id) AS rn
  FROM customers WHERE email IS NOT NULL
) d
WHERE c.id = d.id AND d.rn > 1;

CREATE UNIQUE INDEX customers_email_uq ON customers (lower(email));
```

With the unique index in place, "insert or update" is one atomic statement:

```sql
INSERT INTO customers (id, name, email) VALUES (5, 'An Nguyen', 'an@x.vn')
ON CONFLICT (lower(email)) DO UPDATE SET name = EXCLUDED.name;
```

### 40.7 Walking a tree with a recursive CTE

```sql
CREATE TABLE categories (id int PRIMARY KEY, parent_id int, name text);
INSERT INTO categories VALUES (1,NULL,'Travel'),(2,1,'Flights'),(3,2,'Domestic'),(4,1,'Hotels');

WITH RECURSIVE tree AS (
  SELECT id, name, 1 AS depth, name AS path FROM categories WHERE parent_id IS NULL
  UNION ALL
  SELECT c.id, c.name, t.depth + 1, t.path || ' > ' || c.name
  FROM categories c JOIN tree t ON c.parent_id = t.id
)
SELECT depth, path FROM tree ORDER BY path;
```

The first `SELECT` is the start; the second runs again and again until it adds no rows. If the data can contain a cycle, add a depth limit or PostgreSQL's `CYCLE` clause.

### 40.8 Reading EXPLAIN

```
Limit  (cost=0.43..12.20 rows=20) (actual time=0.05..0.11 rows=20 loops=1)
  ->  Index Scan using orders_cust_time on orders  (cost=0.43..5021.10 rows=8540)
                                                   (actual time=0.05..0.10 rows=20 loops=1)
        Index Cond: (customer_id = 42)
        Filter: (status = 'PAID')
        Rows Removed by Filter: 3
read from the inside out: the most indented line runs first
```

Use `EXPLAIN (ANALYZE, BUFFERS)`. ⚠️ `ANALYZE` really runs the statement: wrap an `UPDATE` in `BEGIN … ROLLBACK`.

1. **The DB expected a very different number of rows?** Its statistics are old, or two columns belong together and the DB does not know it. Run `ANALYZE`, and think about `CREATE STATISTICS`.
2. **`Rows Removed by Filter` is large?** The index finds too much. Add the filtered column to the index.
3. **A `Nested Loop` with very many `loops`?** The time you see is for **one loop**, so multiply it. The reason is often a wrong guess.
4. **`Sort Method: external merge Disk`?** There was not enough memory (`work_mem`), so it sorted on disk. With an index in the right order it does not have to sort at all.

### 40.9 Why is my index not used?

| You wrote | Problem | Write this |
| --- | --- | --- |
| `WHERE lower(email) = ?` | The index is on `email`, not on the expression | An index on `(lower(email))` |
| `WHERE date(created_at) = ?` | Same | `created_at >= ? AND created_at < ?` |
| `WHERE phone = 84901234567` in MySQL, `phone` is text | The column is converted to a number row by row | Send a string |
| `WHERE status = 'PAID'`, 90% of rows | Reading the whole table is cheaper | Nothing to fix. For a rare value use a **partial index**: `… WHERE status = 'PENDING'` |
| `WHERE a = ? OR b = ?` | One index cannot serve both | Two indexes (bitmap OR), or `UNION` |

### 40.10 Choosing column types

| Data | Use | Avoid |
| --- | --- | --- |
| Money | `numeric(19,4)`, or `bigint` in the smallest unit, plus a currency column | `float`, `double` |
| A moment in time | `timestamptz` | `timestamp` without a zone |
| A birthday, a hotel night | `date` | `timestamptz` |
| Primary key | `bigint GENERATED ALWAYS AS IDENTITY`, or `uuidv7()` when ids are created in several places | random UUID v4 on very large tables |
| Status | `text` + `CHECK`, or a lookup table | numbers nobody can read |
| Flexible attributes | `jsonb` | `jsonb` for columns you filter on every day |

💡 `timestamptz` does **not** store the time zone. It saves the moment in UTC and shows it in your own zone. Do you need "9:00 in Tokyo" for a day in the future? Then store the name of the zone in another column.

### 40.11 Changing a live schema

In a rolling deploy, the old and the new code run **at the same time**. Every change of a table must work for both.

```
Rename  phone  →  phone_number
 release 1  EXPAND    add phone_number (NULL allowed); code writes both, reads phone
            MIGRATE   copy old rows in batches of a few thousand, committing each batch
 release 2            code reads phone_number, still writes both
 release 3  CONTRACT  code stops using phone; then drop the column
```

- `ALTER TABLE` needs a strong lock. Even a quick one must **wait** behind a long query, and then every new query waits behind it. Set `lock_timeout` (for example 2 seconds) and try again.
- Adding a column with a **constant** default is instant since PostgreSQL 11. A volatile default such as `random()` rewrites the table.
- Add constraints in two steps, so that the slow check does not block writes:

```sql
ALTER TABLE orders ADD CONSTRAINT total_positive CHECK (total >= 0) NOT VALID;
ALTER TABLE orders VALIDATE CONSTRAINT total_positive;
```

- Keep migrations as numbered files in Git and run them with **Flyway** or **Liquibase**. Never edit a file that has already run: add a new one.

### 40.12 VACUUM and long transactions

When you `UPDATE` a row, PostgreSQL writes a new version and leaves the old one there (12.8). **Autovacuum** cleans up the old ones. But it may not clean what an open transaction could still need.

- One transaction left open for hours makes **all** busy tables grow. Set `idle_in_transaction_session_timeout` and look for old transactions in `pg_stat_activity`.
- Plain `VACUUM` lets the table reuse the space but normally does not shrink the file. `VACUUM FULL` does, and blocks reads and writes while it runs.
- Vacuum also updates the visibility map, which index-only scans need (12.16).

🎤 **"A query is slow since last night. What do you do?"** "I find it in `pg_stat_statements` and run `EXPLAIN (ANALYZE, BUFFERS)`. I compare the expected rows with the real ones. Then I ask: what has changed? More data, old statistics, a deploy, a missing index, or a long transaction that holds locks? I try my fix on a copy of the data first, and compare before and after."
