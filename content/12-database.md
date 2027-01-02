---
number: 12
title: Database
core: "Index giúp đọc ít trang hơn. Transaction giữ dữ liệu đúng khi nhiều người cùng ghi. Muốn lớn hơn thì partition, nhân bản hoặc shard, và cách nào cũng có cái giá."
ideas:
- "**Index** giúp đọc nhanh, làm ghi chậm đi, và tốn đĩa. Index nhiều cột dùng được từ trái sang: quy tắc **leftmost prefix**."
- "Query chậm? Xem **`EXPLAIN (ANALYZE, BUFFERS)`** trước. Đừng đoán."
- "**MVCC**: người đọc không chặn người ghi, người ghi không chặn người đọc. Mỗi transaction nhìn một bức ảnh riêng của dữ liệu."
- "Mở rộng theo thứ tự: sửa query, thêm cache, thêm read replica, partition, và **shard chỉ để cuối cùng**."
quiz:
- q: Index (A, B, C). Query lọc theo B có dùng được không?
  a: "Thường là không, vì trong index A đứng đầu mà bạn không đưa A. Từ PostgreSQL 18, skip scan giúp được khi A chỉ có vài giá trị khác nhau."
- q: Vì sao có index mà DB vẫn full scan?
  a: "Query lấy gần hết bảng. Hoặc có hàm bọc quanh cột, có ép kiểu ngầm, hoặc LIKE bắt đầu bằng %. Hoặc thống kê đã cũ."
- q: WHERE và HAVING khác nhau thế nào?
  a: "WHERE bỏ bớt dòng trước khi gộp nhóm. HAVING bỏ bớt nhóm sau GROUP BY."
- q: Đọc ngay sau khi ghi mà thấy dữ liệu cũ. Vì sao và chữa thế nào?
  a: "Bạn đọc từ replica chưa kịp cập nhật. Cần thấy ngay thứ mình vừa ghi thì đọc từ primary. Hoặc sau mỗi lần ghi, cho user đó đọc primary vài giây."
- q: CREATE INDEX CONCURRENTLY lỗi giữa chừng thì sao?
  a: "Nó để lại một index INVALID. Không dùng để đọc được, nhưng vẫn làm chậm mọi lần ghi. Hãy DROP rồi tạo lại."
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
| **A** tomicity | Được hết hoặc không gì cả | Chuyển tiền: trừ A và cộng B. Cả hai cùng xong, hoặc không cái nào |
| **C** onsistency | Dữ liệu luôn đúng luật | Ràng buộc, luật nghiệp vụ (tổng số tiền không đổi) |
| **I** solation | Hai transaction không làm phiền nhau | Xem 9.7 |
| **D** urability | Đã commit thì **còn mãi**, kể cả khi server sập | Thay đổi được ghi vào log trên đĩa (**WAL**) trước khi báo "OK" (Redis AOF cũng cùng ý tưởng) |

**Liên hệ cần nhớ:**

- **Isolation** ↔ Optimistic/Pessimistic lock.
- **Atomicity** ↔ **Saga**. Các service không dùng chung một transaction được, nên Saga làm "được hết hoặc không gì cả" bằng các bước và các bước hoàn tác.

### 12.2 Index

**Là gì:** một cấu trúc nhỏ nằm cạnh bảng (thường là **B-Tree/B+Tree**, chỉ sâu 3–4 tầng). Nó giữ giá trị của cột **theo thứ tự**, và mỗi giá trị có **con trỏ tới dòng** trong bảng. Tìm một thứ mất **O(log n)** bước. Đi từ index sang bảng gọi là **heap fetch**.

💡 **Hãy nghĩ tới phần tra cứu cuối sách.** Bạn tra từ, được số trang, rồi mở đúng trang đó. Không có nó thì phải lật từng trang (full scan).

**Covering index:** index đã có đủ **mọi cột** bạn hỏi. Nên database **không cần mở bảng** (*Index Only Scan*).
🧪 `CREATE INDEX idx ON orders(user_id, status);` Sau đó `SELECT user_id, status FROM orders WHERE user_id=5` chỉ đọc index.

**Cái giá:**

- ✅ `SELECT`, `WHERE`, `JOIN` và `ORDER BY` nhanh hơn.
- ❌ `INSERT/UPDATE/DELETE` **chậm đi**, vì index nào cũng phải sửa theo. Và tốn chỗ. Nên chỉ đánh index cột bạn **hay dùng để tìm**.
- Đọc nhiều: nhiều index. Ghi nhiều (bảng log): ít index.

**Giúp được:** `=`, `>`, `<`, `>=`, `<=`, `BETWEEN`, `IN`, `ORDER BY`, `JOIN`.

**LIKE:**

- `LIKE 'John%'` (biết phần đầu): **dùng được** index. ⚠️ Với PostgreSQL, nếu DB không dùng locale `C`, tạo index với `text_pattern_ops`.
- `LIKE '%John'` hoặc `'%John%'` (không biết phần đầu): B-tree **không dùng được**. Muốn tìm một đoạn chữ, dùng **trigram index** (`pg_trgm` + GIN). Muốn tìm **từ**, dùng **full-text index** (GIN trên `tsvector`) hoặc **Elasticsearch**.

**Index trên (A,B,C) dùng được từ trái sang (leftmost prefix).** Nó giúp khi bạn tìm theo `A`, theo `A+B`, hoặc `A+B+C`. Thường **không** giúp khi chỉ tìm theo `B` hoặc `C`.

- Ngoại lệ mới hơn là **skip scan** (PostgreSQL 18+, MySQL 8.0.13+, Oracle). Nó nhảy qua được cột đầu khi cột đó có **rất ít giá trị khác nhau**. Đừng thiết kế index dựa vào nó.
- Cột nào đứng trước? Cột so sánh bằng `=` đứng trước. Cột tìm theo khoảng (`>`, `BETWEEN`) đứng sau.
💡 **Ví dụ `(last_name, first_name)`:** danh bạ xếp theo **họ trước, tên sau**. Tìm theo họ rất nhanh. Còn muốn tìm mọi người tên "Anna" thì phải đọc cả cuốn.

**EXPLAIN** (PostgreSQL): `EXPLAIN ANALYZE SELECT ...`

- `Index Scan` / `Index Only Scan`: có dùng index. `Seq Scan`: đọc cả bảng.
  - Đôi khi database **cố ý chọn Seq Scan**: bảng nhỏ, hoặc bạn lấy gần hết bảng.
- Xem `cost`, `actual time` và `rows`. **Con số dự đoán lệch xa con số thật**? Thống kê đã cũ. Chạy `ANALYZE`.
- MySQL: `EXPLAIN` xem cột `type` (ref/range/const = tốt, **ALL** = xấu) và `key`.

**Thêm index trên production:** ở PostgreSQL, việc này bình thường **chặn mọi lần ghi** vào bảng (đọc vẫn được). Hãy dùng `CREATE INDEX CONCURRENTLY`. Chậm hơn, nhưng mọi người vẫn ghi được. Nó **không chạy được trong transaction**. Nếu hỏng giữa chừng, nó để lại index `INVALID` mà bạn phải tự xoá. MySQL InnoDB thì không chặn ghi (Online DDL).

### 12.3 Partition

**Là gì:** cắt **1 bảng lớn thành nhiều bảng nhỏ** trên đĩa. Query vẫn chỉ thấy một bảng. Có **bảng cha** (**không chứa dữ liệu**) và các **bảng con** (chứa dữ liệu).

```sql
CREATE TABLE orders(id INT, order_date DATE, amount DECIMAL) PARTITION BY RANGE(order_date);
CREATE TABLE orders_2024 PARTITION OF orders FOR VALUES FROM ('2024-01-01') TO ('2025-01-01');
```

**Các loại:**

- **Range:** theo khoảng, thường là theo thời gian. Mỗi tháng một partition thì một năm có 12 bảng con.
- **Hash:** chia đều các dòng, theo hash của key.
- **List:** theo giá trị cố định, ví dụ quốc gia.

**Partition pruning:** nếu `WHERE` có dùng **partition key**, database **bỏ qua** mọi partition chắc chắn không khớp.
🧪 `SELECT * FROM orders WHERE order_date BETWEEN '2024-03-01' AND '2024-03-31'` → chỉ đọc partition tháng 3.
**Vì sao nhanh hơn:** **đọc đĩa ít hơn**, và **mỗi bảng con có index nhỏ hơn**. Kiểm tra bằng `EXPLAIN`.

**Nó còn giúp bạn:**

- bỏ dữ liệu cũ trong **chớp mắt**: xoá cả partition (PostgreSQL: `DROP TABLE` / `DETACH PARTITION`, MySQL: `ALTER TABLE … DROP PARTITION`). Còn `DELETE` lớn thì chậm và sinh rất nhiều log;
- để partition cũ trên **đĩa rẻ hơn**.

**Chia partition cho bảng đang có người dùng** là việc nguy hiểm. Tạo bảng mới. Chép dữ liệu **từng lô**. Trong lúc chép, **ghi vào cả hai bảng** (hoặc dùng trigger). Rồi **đổi tên hai bảng**. Làm lúc vắng người, và **có sẵn đường lùi**.

**Partition vs Sharding:**

| | Partition | Sharding |
| --- | --- | --- |
| Ở đâu | **Một server database** | **Nhiều server database riêng**: mỗi shard là một server |
| Để làm gì | Query nhanh hơn, dễ dọn dẹp | Một server **không đủ sức** nữa |
| Ai tìm đúng chỗ | Database | **App của bạn**, hoặc một lớp ở giữa (Vitess, Citus) |

### 12.4 Aurora (RDS) read/write

- Một cluster có **1 Writer và nhiều Reader**. Tất cả dùng **chung kho lưu trữ**. Reader thường chậm hơn chưa tới **100 ms**.
- Có hai địa chỉ: **writer endpoint** và **reader endpoint**. Reader endpoint chia đều **connection mới**, không chia theo query. Vì vậy pool giữ connection lâu có thể dồn việc vào một Reader.
- Trong Spring, bạn tạo **2 DataSource** (writer và reader) và chọn bằng `@Transactional(readOnly=true)` hoặc `@Qualifier`.
- `FOR UPDATE` chỉ khoá trên **Writer**. Reader **không phải chờ**. (Chuyện Reader chậm hơn một chút là vấn đề khác.)
- ⚠️ Cần **đọc ngay thứ vừa ghi**? Đọc từ Writer, vì Reader có thể chưa kịp cập nhật.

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

- `WHERE` chạy **trước** `SELECT`, nên **không dùng được tên đặt trong SELECT** ở đó. `HAVING` chạy **sau** khi gộp nhóm.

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
| **Gap lock** | **Khoảng trống giữa** các dòng (InnoDB) | Không ai chèn vào đó được, nên không có **phantom** ở REPEATABLE_READ |
| **Next-key lock** | Row + khoảng ngay trước nó | Gap + row |
| **Table lock** | Cả bảng | Khi sửa cấu trúc bảng (DDL). Ở InnoDB, `UPDATE` **không có index** sẽ khoá **mọi dòng nó đọc qua**, gần như cả bảng |
| **Advisory lock** | Một cái tên do app đặt | `pg_advisory_lock`. Dùng khi một việc chỉ được chạy từng cái một |

### 12.14 Mở rộng: chuẩn hoá (Normalization) tóm tắt

- **1NF:** mỗi ô một giá trị. Không nhét danh sách vào một cột.
- **2NF:** (1NF) và mọi cột thuộc về **cả** khoá chính, không phải một phần của nó.
- **3NF:** (2NF) và cột thường **không phụ thuộc cột thường khác**. Mã bưu điện đã cho biết thành phố thì đừng lưu thêm `zip_code→city` cạnh `city` ở mọi dòng.
- **Denormalisation:** bạn **cố ý** lưu trùng dữ liệu, để đọc nhanh và khỏi JOIN. Cái giá: bạn phải tự giữ các bản giống nhau. Hợp với báo cáo và read model.

### 12.15 Mở rộng: NoSQL — chọn loại nào?

| Loại | Ví dụ | Hợp với |
| --- | --- | --- |
| **Key-Value** | Redis, DynamoDB | Cache, session, counter |
| **Document** | MongoDB | Dữ liệu giống JSON, các field có thể khác nhau |
| **Wide-column** | Cassandra | Ghi cực nhiều, dữ liệu theo thời gian, rất nhiều server |
| **Graph** | Neo4j | Nhiều mối liên hệ (bạn của bạn, gợi ý) |
| **Search** | Elasticsearch | Full-text search, aggregation |

- Quy tắc: **bắt đầu với SQL**. Bạn có ACID và join. Chỉ đổi khi có lý do rõ ràng: ghi quá nhiều, dữ liệu quá tự do, hoặc query đặc biệt.

### 12.16 Cập nhật và mở rộng

**PostgreSQL 18 và 19.** Bản 18 (tháng 9/2025) mang tới **skip scan** cho B-tree, `uuidv7()`, và I/O bất đồng bộ. Bản 19 ra tháng 11/2026. Mỗi bản được hỗ trợ 5 năm.

**Covering index trong PostgreSQL.** `CREATE INDEX … ON orders(user_id) INCLUDE (status, total)` cho phép trả lời chỉ từ index. Nhưng database vẫn phải xem trang nào đã "sạch" (visibility map). Bảng ít được vacuum thì nó vẫn phải đọc bảng.

**InnoDB lưu dòng theo cách khác.** Nó giữ cả dòng bên trong index của khoá chính (**clustered index**). Vì vậy khoá ngẫu nhiên như UUID v4 làm dữ liệu lộn xộn trên đĩa, và index nào khác cũng phải tìm thêm một lần theo khoá chính. PostgreSQL giữ dòng ở chỗ riêng, gọi là heap.

**Trang thứ 10.000 rất chậm.** `OFFSET 100000` vẫn đọc 100.000 dòng rồi vứt đi. Thay vào đó, hãy nhớ dòng cuối của trang và đi tiếp từ đó (keyset pagination):

```sql
SELECT * FROM orders
WHERE (created_at, id) < (:last_created_at, :last_id)
ORDER BY created_at DESC, id DESC
LIMIT 20;
```

**Trong bảng có partition, khoá chính phải chứa partition key.** PostgreSQL và MySQL không có unique index trên mọi partition. Nên `PRIMARY KEY (id)` báo lỗi khi bạn chia theo `order_date`. Phải là `(id, order_date)`. Nghĩa là: database không còn kiểm tra riêng `id` là duy nhất trong cả bảng.

**JOIN có thể nhân số dòng lên.** Hình hai vòng tròn không cho thấy điều này. Một user có 3 đơn cho ra **3 dòng** trong `INNER JOIN`. Vì vậy `SUM` sau khi join hai bảng con hay bị sai. Hãy cộng từng bảng trước, rồi mới join.
