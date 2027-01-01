---
number: 40
title: "SQL thực hành"
part: C
core: "Phần lớn câu hỏi SQL khi phỏng vấn rơi vào năm dạng: top N mỗi nhóm, tổng cộng dồn, tìm cái không có, xoá trùng và đi theo cây."
ideas:
- "`ROW_NUMBER() OVER (PARTITION BY … ORDER BY …)` giải được mọi câu \"mới nhất / top N của mỗi nhóm\"."
- "`NOT IN` mà trong danh sách có `NULL` thì không trả về dòng nào. Dùng `NOT EXISTS`."
- "Đọc `EXPLAIN` thì so số dòng **ước lượng** với số dòng **thật** trước tiên."
- "Đổi schema đang chạy theo ba bước: mở rộng, chuyển dữ liệu, thu gọn."
quiz:
- q: "Lấy đơn hàng mới nhất của mỗi khách như thế nào?"
  a: "Đánh số đơn trong từng khách bằng `ROW_NUMBER() OVER (PARTITION BY customer_id ORDER BY created_at DESC, id DESC)` rồi giữ số 1. Cột sắp xếp thứ hai giúp kết quả ổn định khi hai đơn trùng giờ."
- q: "Vì sao `NOT IN (subquery)` có thể không trả về dòng nào?"
  a: "Nếu subquery có một `NULL` thì `x <> NULL` là không xác định, nên cả điều kiện không bao giờ đúng. `NOT EXISTS` không bị lỗi này."
- q: "Đổi tên một cột mà không dừng hệ thống thì làm sao?"
  a: "Thêm cột mới, ghi cả hai cột, chép dữ liệu cũ theo lô, chuyển sang đọc cột mới, rồi bản phát hành sau mới xoá cột cũ. Trong lúc deploy, bản cũ và bản mới chạy cùng lúc nên bước nào cũng phải hợp với cả hai."
- q: "Trong PostgreSQL, tiền và thời điểm nên dùng kiểu gì?"
  a: "Tiền dùng `numeric` (hoặc số nguyên tính theo đơn vị nhỏ nhất), không bao giờ dùng `float`. Thời điểm dùng `timestamptz`."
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

Chương 12 nói database chạy bên trong ra sao. Chương này nói về **viết** SQL. Mọi câu lệnh ở đây đã chạy thử trên PostgreSQL 19.

### 40.1 Các bảng dùng trong chương

```sql
CREATE TABLE customers (id int PRIMARY KEY, name text NOT NULL, email text);
CREATE TABLE orders (
  id int PRIMARY KEY,
  customer_id int REFERENCES customers(id),   -- NULL = khách vãng lai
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

Hãy tự viết thử từng câu trước khi đọc đáp án.

### 40.2 Dòng mới nhất của mỗi nhóm (top N mỗi nhóm)

**Đề:** đơn hàng mới nhất của mỗi khách.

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

- Window function **giữ nguyên mọi dòng** và thêm một cột. `GROUP BY` thì gộp nhiều dòng thành một.
- Không viết thẳng `WHERE rn = 1` được, vì `WHERE` chạy trước window function. Vì vậy mới cần subquery.

| Giá trị 300, 300, 200 | Kết quả | Dùng khi |
| --- | --- | --- |
| `ROW_NUMBER` | 1, 2, 3 | cần đúng N dòng |
| `RANK` | 1, 1, 3 | xếp hạng thi đấu, đồng hạng thì nhảy số |
| `DENSE_RANK` | 1, 1, 2 | "lương cao thứ 2" |

### 40.3 Tổng cộng dồn và dòng liền trước

```sql
SELECT id, total,
       SUM(total) OVER (PARTITION BY customer_id ORDER BY created_at, id) AS running_total,
       total - LAG(total) OVER (PARTITION BY customer_id ORDER BY created_at, id) AS change
FROM orders
WHERE customer_id = 1
ORDER BY created_at;
```

⚠️ Khi window có `ORDER BY`, khung mặc định kết thúc ở **dòng hiện tại**, không phải cuối nhóm. Vì thế `LAST_VALUE(...)` trả về giá trị của dòng hiện tại chứ không phải dòng cuối. Hãy sắp xếp ngược lại rồi dùng `FIRST_VALUE`, hoặc ghi rõ `ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING`.

### 40.4 Tìm cái không có

**Đề:** khách chưa từng đặt đơn nào.

```sql
SELECT c.name
FROM customers c
WHERE NOT EXISTS (SELECT 1 FROM orders o WHERE o.customer_id = c.id);
```

Câu dưới trông giống hệt nhưng **không trả về dòng nào**, vì có một đơn mang `customer_id = NULL`:

```sql
SELECT name FROM customers
WHERE id NOT IN (SELECT customer_id FROM orders);
```

💡 Các bẫy `NULL` khác: `NULL = NULL` không đúng (dùng `IS NULL`, hoặc `IS NOT DISTINCT FROM`); `COUNT(email)` bỏ qua `NULL` còn `COUNT(*)` thì không; `SUM` trên 0 dòng ra `NULL` chứ không phải 0, nên viết `COALESCE(SUM(total), 0)`.

### 40.5 Đếm nhiều thứ trong một lượt quét

```sql
SELECT date_trunc('month', created_at AT TIME ZONE 'Asia/Ho_Chi_Minh') AS month,
       COUNT(*)                                   AS orders,
       COUNT(*) FILTER (WHERE status = 'PAID')    AS paid,
       SUM(total) FILTER (WHERE status = 'PAID')  AS revenue
FROM orders
GROUP BY 1
ORDER BY 1;
```

MySQL không có `FILTER`: viết `SUM(CASE WHEN status = 'PAID' THEN total ELSE 0 END)`. Phải nói rõ "tháng" tính theo múi giờ nào, nếu không các đơn gần nửa đêm sẽ rơi sang tháng khác.

### 40.6 Xoá dòng trùng

Giữ `id` nhỏ nhất của mỗi email, rồi thêm ràng buộc để không bị trùng lại:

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

Có unique index rồi thì "có thì sửa, chưa có thì thêm" chỉ là một câu lệnh nguyên tử:

```sql
INSERT INTO customers (id, name, email) VALUES (5, 'An Nguyen', 'an@x.vn')
ON CONFLICT (lower(email)) DO UPDATE SET name = EXCLUDED.name;
```

### 40.7 Đi theo cây bằng CTE đệ quy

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

`SELECT` đầu là điểm xuất phát; `SELECT` thứ hai chạy lặp lại cho tới khi không thêm được dòng nào. Nếu dữ liệu có thể bị vòng lặp thì giới hạn độ sâu, hoặc dùng mệnh đề `CYCLE` của PostgreSQL.

### 40.8 Đọc EXPLAIN

```
Limit  (cost=0.43..12.20 rows=20) (actual time=0.05..0.11 rows=20 loops=1)
  ->  Index Scan using orders_cust_time on orders  (cost=0.43..5021.10 rows=8540)
                                                   (actual time=0.05..0.10 rows=20 loops=1)
        Index Cond: (customer_id = 42)
        Filter: (status = 'PAID')
        Rows Removed by Filter: 3
đọc từ trong ra ngoài: dòng thụt vào sâu nhất chạy trước
```

Dùng `EXPLAIN (ANALYZE, BUFFERS)`. ⚠️ `ANALYZE` chạy câu lệnh thật: với `UPDATE` thì bọc trong `BEGIN … ROLLBACK`.

1. **Số dòng ước lượng lệch xa số thật?** Thống kê đã cũ hoặc các cột liên quan nhau. Chạy `ANALYZE`, cân nhắc `CREATE STATISTICS`.
2. **`Rows Removed by Filter` lớn?** Index tìm ra quá nhiều dòng thừa. Thêm cột đang lọc vào index.
3. **`Nested Loop` có `loops` rất lớn?** Thời gian hiển thị là **của mỗi vòng**: phải nhân lên. Thường do ước lượng sai.
4. **`Sort Method: external merge Disk`?** Sắp xếp không vừa `work_mem`. Index đúng thứ tự sẽ bỏ được bước sắp xếp.

### 40.9 Vì sao index không được dùng?

| Bạn viết | Vấn đề | Nên viết |
| --- | --- | --- |
| `WHERE lower(email) = ?` | Index nằm trên `email`, không phải trên biểu thức | Index trên `(lower(email))` |
| `WHERE date(created_at) = ?` | Như trên | `created_at >= ? AND created_at < ?` |
| `WHERE phone = 84901234567` trong MySQL, `phone` là chữ | Cột bị đổi sang số ở từng dòng | Truyền chuỗi |
| `WHERE status = 'PAID'`, chiếm 90% số dòng | Đọc cả bảng còn rẻ hơn | Không cần sửa. Giá trị hiếm thì dùng **partial index**: `… WHERE status = 'PENDING'` |
| `WHERE a = ? OR b = ?` | Một index không phục vụ được cả hai | Hai index (bitmap OR), hoặc `UNION` |

### 40.10 Chọn kiểu cho cột

| Dữ liệu | Nên dùng | Tránh |
| --- | --- | --- |
| Tiền | `numeric(19,4)`, hoặc `bigint` theo đơn vị nhỏ nhất, kèm cột loại tiền | `float`, `double` |
| Một thời điểm | `timestamptz` | `timestamp` không có múi giờ |
| Ngày sinh, đêm khách sạn | `date` | `timestamptz` |
| Khoá chính | `bigint GENERATED ALWAYS AS IDENTITY`, hoặc `uuidv7()` khi id sinh ở nhiều nơi | UUID v4 ngẫu nhiên trên bảng rất lớn |
| Trạng thái | `text` + `CHECK`, hoặc bảng tra cứu | con số không ai hiểu |
| Thuộc tính linh hoạt | `jsonb` | `jsonb` cho cột ngày nào cũng lọc |

💡 `timestamptz` **không** lưu múi giờ. Nó đổi về UTC và hiển thị theo múi giờ của phiên làm việc. Cần nhớ "9 giờ sáng ở Tokyo" cho một sự kiện sắp tới thì lưu thêm tên múi giờ ở cột riêng.

### 40.11 Đổi schema khi hệ thống đang chạy

Lúc rolling deploy, code cũ và code mới chạy **cùng lúc**. Migration nào cũng phải hợp với cả hai.

```
Đổi tên  phone  →  phone_number
 bản 1  MỞ RỘNG   thêm phone_number (cho phép NULL); code ghi cả hai, đọc phone
        CHUYỂN    chép dòng cũ theo lô vài nghìn, commit từng lô
 bản 2            code đọc phone_number, vẫn ghi cả hai
 bản 3  THU GỌN   code bỏ hẳn phone; sau đó mới xoá cột
```

- `ALTER TABLE` cần một khoá mạnh. Lệnh nhanh vẫn phải **chờ** sau một query dài, và mọi query đến sau lại chờ nó. Đặt `lock_timeout` (ví dụ 2 giây) rồi thử lại.
- Từ PostgreSQL 11, thêm cột có default là **hằng số** thì xong ngay. Default thay đổi theo từng dòng như `random()` sẽ ghi lại cả bảng.
- Thêm ràng buộc theo hai bước để phần kiểm tra chậm không chặn việc ghi:

```sql
ALTER TABLE orders ADD CONSTRAINT total_positive CHECK (total >= 0) NOT VALID;
ALTER TABLE orders VALIDATE CONSTRAINT total_positive;
```

- Để migration thành các file đánh số trong Git, chạy bằng **Flyway** hoặc **Liquibase**. File đã chạy rồi thì không sửa: thêm file mới.

### 40.12 VACUUM và transaction kéo dài

`UPDATE` trong PostgreSQL ghi một phiên bản mới và để lại bản cũ (12.8). **Autovacuum** dọn chỗ đó để dùng lại. Nó không dọn được phiên bản mà một transaction đang mở còn có thể cần.

- Một transaction mở quên hàng giờ làm **mọi** bảng bận rộn phình ra. Đặt `idle_in_transaction_session_timeout` và tìm transaction cũ trong `pg_stat_activity`.
- `VACUUM` thường cho bảng dùng lại chỗ trống, nhưng bình thường không thu nhỏ file. `VACUUM FULL` thì có, và chặn cả đọc lẫn ghi trong lúc chạy.
- Vacuum còn cập nhật visibility map, thứ mà index-only scan cần (12.16).

🎤 **"Một query tự nhiên chậm sau một đêm, bạn làm gì?"** "Em tìm nó trong `pg_stat_statements`, chạy `EXPLAIN (ANALYZE, BUFFERS)` rồi so số dòng ước lượng với số thật. Sau đó em hỏi cái gì vừa đổi: lượng dữ liệu, thống kê, một lần deploy, thiếu index, hay khoá và transaction kéo dài. Em sửa nguyên nhân trên bản sao dữ liệu trước, rồi so plan trước và sau."
