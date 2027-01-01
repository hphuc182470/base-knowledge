---
number: 12
title: Database
part: C
core: Index giúp đọc ít trang hơn, transaction giữ dữ liệu đúng khi nhiều người cùng ghi, còn partition, replica và sharding là những bước mở rộng có giá.
ideas:
- '**Index** giúp đọc nhưng làm ghi chậm và tốn đĩa. Composite index theo quy tắc **tiền tố bên trái**.'
- Luôn xem **`EXPLAIN (ANALYZE, BUFFERS)`** trước khi kết luận câu query chậm vì đâu.
- '**MVCC**: đọc không chặn ghi và ghi không chặn đọc; mỗi transaction thấy một ảnh chụp.'
- 'Thứ tự mở rộng: tối ưu query → cache → read replica → partition → **sharding sau cùng**.'
quiz:
- q: Index (A, B, C). Query lọc theo B có dùng được không?
  a: Thường là không, vì thiếu tiền tố A. Skip scan (PostgreSQL 18+) giúp được khi A có rất ít giá trị khác nhau.
- q: Vì sao có index mà DB vẫn full scan?
  a: Điều kiện trả về phần lớn bảng, hàm bọc quanh cột, ép kiểu ngầm, LIKE bắt đầu bằng %, hoặc thống kê đã cũ.
- q: WHERE và HAVING khác nhau thế nào?
  a: WHERE lọc từng row trước khi gom nhóm. HAVING lọc nhóm sau GROUP BY.
- q: Đọc ngay sau khi ghi mà thấy dữ liệu cũ. Vì sao và chữa thế nào?
  a: Đọc từ replica chưa kịp đồng bộ. Đọc từ primary cho thao tác cần thấy ngay, hoặc ghim user vào primary vài giây sau khi ghi.
- q: CREATE INDEX CONCURRENTLY lỗi giữa chừng thì sao?
  a: 'Để lại một index INVALID: không được dùng để đọc nhưng vẫn làm chậm ghi. DROP nó rồi tạo lại.'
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

| Chữ | Ý nghĩa | Ví dụ |
| --- | --- | --- |
| **A** tomicity | Tất cả hoặc không gì cả | Chuyển tiền: trừ A + cộng B cùng thành công hoặc cùng thất bại |
| **C** onsistency | Từ trạng thái hợp lệ sang hợp lệ | Constraint, invariant nghiệp vụ (tổng số dư không đổi) |
| **I** solation | Giao dịch đồng thời không ảnh hưởng nhau ngoài ý muốn | Xem 9.7 |
| **D** urability | Commit xong là **bền**, kể cả crash | Ghi **WAL** xuống đĩa trước khi báo commit (Redis AOF cùng triết lý) |

**Liên hệ cần nhớ:**

- **Isolation** ↔ Optimistic/Pessimistic lock.
- **Atomicity** ↔ **Saga** (Saga giả lập atomic ở mức nghiệp vụ khi không có ACID xuyên service).

### 12.2 Index

**Là gì:** cấu trúc dữ liệu **phụ** (thường **B-Tree/B+Tree**, cây thấp 3–4 tầng) lưu giá trị cột **đã sort** + **con trỏ tới row** ở bảng chính (không phải "view"). Tìm kiếm **O(log n)**. Bước nhảy từ index sang bảng chính gọi là **heap fetch**.

💡 **Ví von:** như **mục lục cuối sách**: tra từ khoá → ra số trang → mở đúng trang, thay vì lật từng trang (full scan).

**Covering index:** index chứa **đủ mọi cột** query cần → trả thẳng từ index, **không đọc bảng** (*Index Only Scan*).
🧪 `CREATE INDEX idx ON orders(user_id, status);` rồi `SELECT user_id, status FROM orders WHERE user_id=5` → chỉ đọc index.

**Trade-off:**

- ✅ Tăng tốc `SELECT` / `WHERE` / `JOIN` / `ORDER BY`.
- ❌ Làm **chậm** `INSERT/UPDATE/DELETE` (mọi index phải cập nhật), tốn dung lượng → chỉ index cột **hay filter**.
- Hệ **đọc nhiều** → nhiều index; hệ **ghi nhiều** (logging) → hạn chế.

**Dùng được với:** `=`, `>`, `<`, `>=`, `<=`, `BETWEEN`, `IN`, `ORDER BY`, `JOIN`.

**LIKE:**

- `LIKE 'John%'` (prefix) → **dùng được** index. ⚠️ PostgreSQL: nếu DB không dùng locale `C` thì phải tạo index với `text_pattern_ops`.
- `LIKE '%John'` / `'%John%'` (wildcard đầu) → **không** dùng được B-tree → dùng **trigram index** (`pg_trgm` + GIN) cho tìm chuỗi con, **full-text index** (GIN trên `tsvector`) cho tìm theo **từ**, hoặc **Elasticsearch**.

**Composite index (A,B,C) — quy tắc leftmost prefix:** hiệu quả khi filter theo `A`, `A+B`, `A+B+C`; thường **không** hiệu quả nếu chỉ filter `B` hoặc `C`.

- Ngoại lệ mới: **skip scan** (PostgreSQL 18+, MySQL 8.0.13+, Oracle) có thể nhảy qua cột đầu nếu cột đó có **rất ít giá trị khác nhau**. Đừng dựa vào nó để thiết kế index.
- Thứ tự cột: cột lọc bằng `=` đặt trước, cột lọc khoảng (`>`, `BETWEEN`) đặt sau.
💡 **Ví dụ `(last_name, first_name)`:** như danh bạ in theo **Họ rồi mới đến Tên** — tìm theo Họ rất nhanh, nhưng tìm riêng Tên thì phải quét hết.

**EXPLAIN** (PostgreSQL): `EXPLAIN ANALYZE SELECT ...`

- `Index Scan` / `Index Only Scan` = có dùng index; `Seq Scan` = quét toàn bảng.
  - Optimizer có thể **chủ động chọn Seq Scan** nếu bảng nhỏ, hoặc điều kiện trả về gần hết bảng.
- Đọc `cost`, `actual time`, `rows`. Nếu **estimate lệch actual nhiều** → thống kê cũ → chạy `ANALYZE`.
- MySQL: `EXPLAIN` xem cột `type` (ref/range/const = tốt, **ALL** = xấu) và `key`.

**Tạo index trên production:** PostgreSQL mặc định **chặn ghi** (vẫn cho đọc) → dùng `CREATE INDEX CONCURRENTLY`: chậm hơn nhưng không chặn ghi, **không chạy được trong transaction**, và nếu lỗi giữa chừng sẽ để lại index `INVALID` phải xoá tay. MySQL InnoDB thì mặc định đã dùng Online DDL cho thao tác này.

### 12.3 Partition

**Là gì:** chia **1 bảng lớn thành nhiều bảng con vật lý** (file riêng) nhưng query vẫn như 1 bảng logic. Có **bảng cha** (logic, **không chứa data**) + các **bảng con** (chứa data).

```sql
CREATE TABLE orders(id INT, order_date DATE, amount DECIMAL) PARTITION BY RANGE(order_date);
CREATE TABLE orders_2024 PARTITION OF orders FOR VALUES FROM ('2024-01-01') TO ('2025-01-01');
```

**Các loại:**

- **Range:** theo khoảng, phổ biến nhất là theo thời gian (partition theo tháng → 12 bảng con/năm).
- **Hash:** rải đều theo hash của key.
- **List:** theo giá trị rời rạc (VD quốc gia).

**Partition pruning:** khi `WHERE` có điều kiện trên **partition key**, planner **loại bỏ** các partition không liên quan, chỉ mở file partition cần.
🧪 `SELECT * FROM orders WHERE order_date BETWEEN '2024-03-01' AND '2024-03-31'` → chỉ đọc partition tháng 3.
**Vì sao nhanh hơn:** **ít I/O** và **index trong mỗi partition nhỏ/thấp hơn**. Kiểm tra bằng `EXPLAIN`.

**Lợi ích khác:**

- Dọn dữ liệu cũ bằng cách bỏ cả partition (**gần như tức thời**; PostgreSQL: `DROP TABLE` / `DETACH PARTITION`, MySQL: `ALTER TABLE … DROP PARTITION`) thay vì `DELETE` chậm và sinh nhiều log.
- Đặt partition cũ lên **storage rẻ**.

**Chuyển bảng đang chạy sang partition** (rủi ro cao): tạo bảng partition mới → migrate **theo batch** → **double-write/trigger** để đồng bộ trong lúc chuyển → **swap tên**. Làm giờ thấp tải, có **rollback plan**.

**Partition vs Sharding:**

| | Partition | Sharding |
| --- | --- | --- |
| Vị trí | **Cùng 1 DB instance** | **Nhiều DB instance/server độc lập** (mỗi shard = 1 node riêng) |
| Mục đích | Tối ưu truy vấn / quản lý dữ liệu | Khi 1 server **không đủ tài nguyên** |
| Routing | DB tự lo | Ở **tầng ứng dụng**, hoặc lớp trung gian lo (Vitess, Citus) |

### 12.4 Aurora (RDS) read/write

- Cluster gồm **1 Writer + nhiều Reader**, dùng **shared storage**; replica lag thường **dưới 100 ms**.
- Có endpoint riêng: **writer endpoint**, **reader endpoint** (chia theo **kết nối mới**, không chia theo từng query → pool giữ kết nối lâu có thể lệch tải).
- Trong Spring: cấu hình **2 DataSource** (writer/reader), định tuyến bằng `@Transactional(readOnly=true)` hoặc `@Qualifier`.
- `FOR UPDATE` chỉ lock trên **Writer**; Reader **không bị block** (lag replication là vấn đề riêng, khác lock).
- ⚠️ Vì có lag, **đọc ngay sau ghi** (read-your-writes) nên đọc từ Writer.

### 12.5 📊 Sơ đồ B+Tree index (vì sao tìm O(log n))

```
                       [ 50 | 100 ]                      ← root
                      /      |      \
            [10|30]       [60|80]      [120|150]          ← nội bộ (chỉ chứa khoá để định hướng)
            /  |  \       /  |  \       /   |   \
 lá:  [1..9][10..29][30..49] [50..59]... ... [150..]       ← LÁ: chứa khoá + con trỏ tới row
        ◀──▶ ◀──▶ ◀──▶ ◀──▶ ◀──▶ ...                      ← các lá nối nhau thành danh sách (duyệt range nhanh)
Tìm 85: root (≥50,<100) → nhánh giữa → [60|80] (≥80) → lá chứa 85 → con trỏ → đọc row (heap fetch)
Chỉ 3–4 bước dù bảng có hàng chục triệu row.
```

### 12.6 📊 Sơ đồ index composite (leftmost prefix)

```
Index (last_name, first_name) — sắp theo last_name TRƯỚC, trong cùng last_name mới sắp theo first_name
 (An,  Minh)
 (An,  Tuan)
 (Binh,An)
 (Binh,Lan)
 WHERE last_name='Binh'                     ✔ nhảy thẳng tới nhóm "Binh"
 WHERE last_name='Binh' AND first_name='An' ✔ thu hẹp tiếp
 WHERE first_name='An'                      ✖ "An" nằm rải rác ở mọi nhóm → phải quét hết
```

### 12.7 📊 Sơ đồ ghi dữ liệu: WAL + crash recovery (Durability)

```
 COMMIT ──▶ (1) ghi log thay đổi vào WAL, fsync xuống đĩa  ◀── tới đây mới báo "thành công" cho client
            (2) (sau, bất đồng bộ) ghi trang dữ liệu thật xuống file dữ liệu
 Crash ở giữa (1) và (2)?  Khởi động lại: DB ĐỌC WAL và "replay" các giao dịch đã commit
                           → không mất dữ liệu đã commit; giao dịch chưa commit bị bỏ.
```

### 12.8 📊 Sơ đồ MVCC (đọc không chặn ghi)

```
 row "balance"  ─ phiên bản v1 (=100, tạo bởi tx10) ◀── T_old đọc (snapshot lúc tx10)
                └ phiên bản v2 (=50,  tạo bởi tx20)  ◀── T_new đọc (snapshot sau tx20)
 PostgreSQL: ghi mới tạo thêm phiên bản, KHÔNG sửa đè v1.
 InnoDB: sửa ngay tại chỗ, bản cũ dựng lại từ UNDO LOG. Kết quả với người đọc là như nhau:
 mỗi transaction thấy "ảnh chụp" nhất quán của nó.
 Phiên bản cũ không ai dùng nữa được dọn (VACUUM ở PostgreSQL, purge ở InnoDB).
```

### 12.9 📊 Sơ đồ Aurora / Primary-Replica và lag

```
 App ──ghi──▶ [ Writer ] ──(replicate, lag vài chục ms)──▶ [ Reader 1 ]
                  │                                  └──▶ [ Reader 2 ]
 App ──đọc──────────────────────▶ reader endpoint (load-balance Reader 1/2)
 Read-your-writes: vừa ghi xong cần đọc đúng dữ liệu đó → đọc từ WRITER (reader có thể chưa kịp nhận)
```

### 12.10 📊 Sơ đồ partition pruning & sharding routing

```
PARTITION (cùng 1 server):                     SHARDING (nhiều server):
orders (bảng cha, logic)                        App ─▶ Router: shard = hash(user_id) % 3
 ├─ orders_2024_01  ◀─┐                              ├─▶ [Shard 0: server A] user 0,3,6...
 ├─ orders_2024_02    │ WHERE order_date           ├─▶ [Shard 1: server B] user 1,4,7...
 └─ orders_2024_03    │ BETWEEN '2024-02-01'...    └─▶ [Shard 2: server C] user 2,5,8...
 chỉ đọc partition 02 ┘ (các partition khác bị "cắt tỉa")
                                                  ⚠️ query xuyên shard (JOIN, aggregate) khó; thêm shard phải "rebalance" dữ liệu
```

### 12.11 Mở rộng: thứ tự thực thi một câu SQL

```
Viết:     SELECT ... FROM ... JOIN ... WHERE ... GROUP BY ... HAVING ... ORDER BY ... LIMIT
Chạy:     FROM/JOIN ─▶ WHERE ─▶ GROUP BY ─▶ HAVING ─▶ SELECT ─▶ ORDER BY ─▶ LIMIT
```

- Vì `WHERE` chạy **trước** `SELECT`, bạn **không dùng được alias** của SELECT trong WHERE. `HAVING` lọc **sau** khi gom nhóm.

### 12.12 Mở rộng: các loại JOIN

```
 A ∩ B  : INNER JOIN       → chỉ row có ở CẢ HAI bảng
 A + (A∩B): LEFT JOIN       → mọi row của A; bên B không khớp thì NULL
 B + (A∩B): RIGHT JOIN
 A ∪ B  : FULL OUTER JOIN  → tất cả row của cả hai
 A × B  : CROSS JOIN       → tích Đề-các (m × n row) — cẩn thận bùng nổ
```

🧪 Tìm user **chưa có đơn nào:** `SELECT u.* FROM users u LEFT JOIN orders o ON o.user_id=u.id WHERE o.id IS NULL;`

### 12.13 Mở rộng: các loại khoá của DB (InnoDB / Postgres)

| Khoá | Khoá cái gì | Ghi chú |
| --- | --- | --- |
| **Row lock** | 1 row | `FOR UPDATE` |
| **Gap lock** | Khoảng **giữa** các row (InnoDB) | Chặn **phantom** ở REPEATABLE_READ |
| **Next-key lock** | Row + khoảng ngay trước nó | Gap + row |
| **Table lock** | Cả bảng | DDL. Riêng InnoDB: `UPDATE` **không có index** sẽ khoá **mọi row nó quét qua** (kết quả gần như khoá bảng) |
| **Advisory lock** | Khoá do app tự đặt tên | `pg_advisory_lock`; cho tác vụ tuần tự theo key |

### 12.14 Mở rộng: chuẩn hoá (Normalization) tóm tắt

- **1NF:** mỗi ô chỉ 1 giá trị (không nhét danh sách vào 1 cột).
- **2NF:** (1NF) + mọi cột phụ thuộc **toàn bộ** khoá chính (không phụ thuộc một phần khoá ghép).
- **3NF:** (2NF) + cột không-khoá **không phụ thuộc cột không-khoá khác** (VD không lưu cả `city` lẫn `zip_code→city` trong cùng bảng).
- **Denormalize có chủ đích** (lặp dữ liệu) để đọc nhanh / tránh JOIN — đổi lại phải tự giữ đồng bộ. Hợp với read model, báo cáo.

### 12.15 Mở rộng: NoSQL — chọn loại nào?

| Loại | Ví dụ | Hợp với |
| --- | --- | --- |
| **Key-Value** | Redis, DynamoDB | Cache, session, counter |
| **Document** | MongoDB | Dữ liệu dạng JSON, schema linh hoạt |
| **Wide-column** | Cassandra | Ghi cực nhiều, time-series, scale ngang lớn |
| **Graph** | Neo4j | Quan hệ phức tạp (mạng xã hội, gợi ý) |
| **Search** | Elasticsearch | Full-text search, aggregation |

- Quy tắc: **bắt đầu từ SQL** (ACID, join) trừ khi có lý do rõ (quy mô ghi, schema cực linh hoạt, truy vấn đặc thù).

### 12.16 Cập nhật và mở rộng

**PostgreSQL 18 và 19.** Bản 18 (9/2025) có **skip scan** cho B-tree, `uuidv7()` và I/O bất đồng bộ. Bản 19 phát hành tháng 11/2026. Mỗi bản được hỗ trợ 5 năm.

**Index bao phủ (covering).** `CREATE INDEX … ON orders(user_id) INCLUDE (status, total)` cho phép index-only scan. PostgreSQL vẫn phải xem visibility map, nên bảng ít được vacuum sẽ vẫn đọc heap.

**InnoDB khác PostgreSQL ở cách lưu row.** InnoDB lưu cả row trong index khoá chính (clustered index), nên khoá chính ngẫu nhiên như UUID v4 làm phân mảnh, và index phụ phải tra thêm một lần qua khoá chính. PostgreSQL lưu row ở heap riêng.

**Phân trang sâu:** `OFFSET 100000` vẫn phải đọc rồi bỏ 100.000 row. Dùng keyset:

```sql
SELECT * FROM orders
WHERE (created_at, id) < (:last_created_at, :last_id)
ORDER BY created_at DESC, id DESC
LIMIT 20;
```

**Khoá chính của bảng partition phải chứa partition key.** PostgreSQL (và MySQL) không có index unique trùm mọi partition, nên `PRIMARY KEY (id)` trên bảng chia theo `order_date` sẽ báo lỗi; phải là `(id, order_date)`. Hệ quả: DB không còn tự đảm bảo `id` là duy nhất trên toàn bảng.

**JOIN có thể nhân dòng.** Hình hai vòng tròn giao nhau chỉ để dễ nhớ: một user có 3 đơn thì `INNER JOIN` trả **3 dòng**. `SUM` sau khi JOIN hai bảng con thường ra sai vì lý do này; hãy cộng từng bảng trước rồi mới JOIN.
