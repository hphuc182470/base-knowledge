---
number: 10
title: JDBC / ORM / JPA, N+1, Lock
part: B
core: ORM tiết kiệm công viết SQL nhưng không miễn cho bạn việc biết nó đang chạy câu SQL nào.
ideas:
- '**N+1**: 1 query lấy danh sách, thêm N query cho từng phần tử. Chữa bằng `LEFT JOIN FETCH`, `@EntityGraph`, batch size hoặc DTO projection.'
- '**Optimistic lock** khi ít xung đột, **pessimistic lock** khi tranh chấp cao, **một câu UPDATE có điều kiện** khi diễn đạt được.'
- '**Connection pool nhỏ** thường nhanh hơn pool lớn. Công thức khởi điểm: `core × 2 + số đĩa`.'
- Mặc định đặt mọi quan hệ là `LAZY` rồi fetch rõ ràng theo từng use case.
quiz:
- q: JOIN FETCH và LEFT JOIN FETCH khác gì?
  a: JOIN FETCH là inner join, bỏ mất bản ghi cha không có con. LEFT JOIN FETCH giữ lại tất cả.
- q: Vì sao không JOIN FETCH collection cùng Pageable?
  a: LIMIT áp lên row đã nhân chéo nên Hibernate phải kéo hết về và phân trang trong RAM.
- q: UPDATE … WHERE id=? AND stock >= ? khác gì optimistic lock?
  a: Cả hai đều kiểm tra số row bị ảnh hưởng. Câu này kiểm tra đúng điều kiện nghiệp vụ nên ít bị từ chối oan hơn version.
- q: Retry khi gặp lỗi version phải đặt ở đâu?
  a: Bên ngoài transaction, ở một bean khác. Mỗi lần thử phải là transaction mới, đọc lại dữ liệu mới.
sources:
- title: Hibernate 6 Migration Guide
  url: https://docs.hibernate.org/orm/6.0/migration-guide/
- title: 'HikariCP: About Pool Sizing'
  url: https://github.com/brettwooldridge/HikariCP/wiki/About-Pool-Sizing
- title: 'PostgreSQL: Explicit Locking'
  url: https://www.postgresql.org/docs/current/explicit-locking.html
---

### 10.1 JDBC – ORM – JPA – Hibernate

| Khái niệm | Là gì |
| --- | --- |
| **JDBC** | Chuẩn kết nối DB **tầng thấp** (`Connection`, `PreparedStatement`, `ResultSet`). Tự viết SQL và **map từng cột** → mệt, dễ sai (*object-relational impedance mismatch*: lệch giữa thế giới object và thế giới bảng) |
| **ORM** | **Kỹ thuật** ánh xạ object ↔ table |
| **JPA** | **Đặc tả (spec)** cho ORM Java: `@Entity`, `EntityManager`… chỉ là interface/quy ước |
| **Hibernate** | **Implementation** phổ biến nhất của JPA (EclipseLink, OpenJPA là implementation khác) |

**Luồng:** `Service → JPA → Hibernate (sinh SQL, map object) → JDBC → Driver (PostgreSQL/MySQL)`.

🧪 **Cùng 1 việc, hai cách:**

```java
// JDBC thuần
PreparedStatement ps = c.prepareStatement("SELECT id,name FROM users WHERE id=?");
ps.setLong(1, id); ResultSet rs = ps.executeQuery();
User u = rs.next() ? new User(rs.getLong("id"), rs.getString("name")) : null;
// JPA
User u = entityManager.find(User.class, id);
```

### 10.2 N+1 Problem

**Định nghĩa:** query **N** entity (**1** query) + lazy-load association của **từng** entity (**N** query) = **N+1** query.

🧪 **Ví dụ:** 100 đơn hàng, mỗi đơn có danh sách item.

```java
List<Order> orders = orderRepo.findAll();            // 1 query: SELECT * FROM orders
for (Order o : orders) o.getItems().size();           // +100 query: SELECT * FROM items WHERE order_id=?
// Tổng: 101 query
```

**⚠️ EAGER không cứu được:**

- EAGER chỉ quyết định **khi nào** load, **không quyết định** gộp thành 1 query hay N query.
- `findAll()` + EAGER `@ManyToOne` → **vẫn tới N query phụ**, mỗi bản ghi cha khác nhau một query (thậm chí **tệ hơn LAZY** vì luôn trả giá dù không cần dùng).
- `@ManyToOne` / `@OneToOne` **mặc định là EAGER** → nên **override thành LAZY**.

**4 giải pháp:**

**1) `JOIN FETCH`** trong JPQL → **1 query**:

```java
@Query("SELECT o FROM Order o LEFT JOIN FETCH o.items")
List<Order> findAllWithItems();
```

- Ghi đè fetch type của entity **cho đúng query đó** (hiệu lực như nhau với EAGER/LAZY).
- Dùng `LEFT` để giữ cả order **không có item**; `JOIN FETCH` trơn là inner join, sẽ bỏ mất chúng.
- Hibernate 5 cần thêm `DISTINCT` để khỏi lặp order; Hibernate 6 tự khử trùng.
- ⚠️ **Đừng ghép với `Pageable`:** Hibernate phải kéo **toàn bộ** về rồi phân trang trong RAM (cảnh báo `HHH000104`/`HHH90003004`). Cách đúng: query 1 lấy trang ID, query 2 fetch theo ID.
- ⚠️ Fetch **2 collection kiểu `List`** cùng lúc → `MultipleBagFetchException` (tách query; đổi sang `Set` chỉ hết lỗi, tích Đề-các bên dưới vẫn còn).

**2) `@EntityGraph`** trên method repository (opt-in theo use case; sinh LEFT JOIN):

```java
@EntityGraph(attributePaths = {"items"})
List<Order> findAll();
```

**3) `@BatchSize(size=20)`** trên association → gộp thành `IN (...)`: 100 order → **5 query** (không về 1 nhưng vẫn giữ lazy).
**4) DTO projection:** `SELECT new com.x.OrderDto(o.id, o.total) FROM Order o` — chỉ lấy cột cần.

**Duplicate rows (Cartesian product) khi join nhiều collection:**

- 💡 Order có **3 item** và **2 payment** → join cả hai ra **3 × 2 = 6 row** trong result set trả từ DB (không phải bảng tạm). Hibernate gộp lại theo PK ở tầng object, **nhưng DB vẫn truyền 6 row** qua network.
- **Fix:** tách thành **nhiều query / EntityGraph riêng** (first-level cache sẽ merge các entity trùng) hoặc viết query tuỳ chỉnh.

✅ **Best practice:**

- Mặc định **LAZY**; dùng EntityGraph/JOIN FETCH **theo từng use case**; `BatchSize` làm **lớp phòng thủ**.
- Bật `generate_statistics` / log SQL; dùng APM (Datadog…) để **phát hiện**.
- Viết **test đếm số query** (thư viện `datasource-proxy`) để CI báo khi có N+1.
- Dùng **DTO projection** cho API chỉ đọc.

🎤 **Câu trả lời mẫu:** "N+1 là 1 query lấy danh sách rồi N query lazy-load. EAGER không giải quyết vì nó chỉ đổi thời điểm load. Em để mặc định LAZY, dùng EntityGraph hoặc JOIN FETCH cho use case cần, BatchSize làm lớp phòng thủ, và có test đếm query."

### 10.3 Optimistic vs Pessimistic Lock

#### Pessimistic (bi quan — khoá ngay khi đọc)

```java
@Lock(LockModeType.PESSIMISTIC_WRITE)
@Query("select a from Account a where a.id=:id")
Optional<Account> findByIdForUpdate(Long id);   // SELECT ... FOR UPDATE
```

- **`PESSIMISTIC_WRITE`** (`FOR UPDATE`): chặn các giao dịch khác muốn *read-for-update* và *write* — họ **chờ** (không fail ngay, trừ khi lock timeout).
- **`PESSIMISTIC_READ`** (`FOR SHARE`): nhiều người cùng đọc, **chặn ghi**.
- `SELECT` thường vẫn đọc bình thường (nhờ MVCC snapshot).
- Lock chỉ có hiệu lực **trong transaction** → bắt buộc có `@Transactional`; `@Lock` đặt trên method repository, **chỉ method đó** mới sinh `FOR UPDATE`.

**Ưu:** không xung đột, **không cần retry**.
**Nhược:** giảm concurrency; rủi ro **deadlock** (A lock row 1 rồi chờ row 2, B lock row 2 rồi chờ row 1). Gộp `WHERE id IN (...) ORDER BY id FOR UPDATE` giúp lock theo **thứ tự nhất quán** (thiếu `ORDER BY` thì thứ tự khoá tuỳ execution plan).

🧪 Chuyển tiền: lock cả 2 account **theo thứ tự id tăng dần** để tránh deadlock.

#### Optimistic (lạc quan — không khoá, kiểm tra lúc ghi)

```java
@Version private Long version;   // cột THẬT trong bảng
// Hibernate sinh: UPDATE ... SET version=version+1 WHERE id=? AND version=?
// Nếu 0 row bị ảnh hưởng → ném OptimisticLockException
```

**Ví dụ:** T1 và T2 cùng đọc `version=5`. T1 ghi trước → version thành 6. T2 ghi với `WHERE version=5` → **0 row** → lỗi → T2 phải **đọc lại và thử lại**.

- `version` lưu **trong chính bảng DB** → **bắt buộc đổi schema**.
- Hibernate **không tự retry** → tự viết retry loop:

```java
// gọi TỪ BÊN NGOÀI: doUpdate() nằm ở bean khác và có @Transactional, mỗi lần thử là 1 transaction mới
for (int i = 0; i < 3; i++) {
    try { return accountTx.doUpdate(id, amount); }
    catch (ObjectOptimisticLockingFailureException e) { /* đọc lại dữ liệu mới rồi thử lại */ }
}
throw new ConflictException();     // hết lượt thì báo lỗi, đừng im lặng
```

- `@Lock(OPTIMISTIC)` **vẫn bắt buộc có `@Version`**; khác ở chỗ nó **verify version ngay cuối transaction** kể cả khi chỉ đọc.

**Không muốn thêm cột?**

- Dùng cột sẵn có (`updated_at` kiểu Timestamp làm `@Version`; sai số theo độ phân giải thời gian).
- Tự chế optimistic: `UPDATE ... WHERE id=? AND balance=:old` rồi kiểm tra `rowsAffected`.
- Lưu version ở Redis (kém tin cậy).

#### Mặc định & cách chọn

- **Không `@Lock` và không `@Version` → `NONE`** (không lock ở tầng app). **Optimistic không phải là default.**
- **Chọn:**
  - Xung đột **hiếm** + retry **rẻ** → **Optimistic** (nghĩ tới trước).
  - Xung đột **cao**, hoặc retry phức tạp / có side-effect khó hoàn tác → **Pessimistic**.
- 🧪 **Ví dụ:** Flight (hàng trăm ghế/chuyến, hiếm khi 2 người chọn đúng 1 ghế) → Optimistic; Parking giờ cao điểm hoặc tài chính → Pessimistic.
- **Khác biệt phản ứng:** Pessimistic **chờ** rồi tự chạy tiếp; Optimistic **không chờ**, ném lỗi, bạn tự retry.

### 10.4 📊 Sơ đồ các tầng: JPA / Hibernate / JDBC

```
 Code của bạn:   orderRepo.save(order)                         (Spring Data JPA)
                         │
                         ▼
 JPA API:        EntityManager.persist(order)                  (spec: interface)
                         │
                         ▼
 Hibernate:      Persistence Context (cache cấp 1) ─▶ sinh SQL ─▶ map object↔row
                         │
                         ▼
 JDBC:           PreparedStatement.execute()
                         │
                         ▼
 Connection Pool (HikariCP) ─▶ Driver ─▶ 🗄 PostgreSQL / MySQL
```

### 10.5 📊 Vòng đời của một Entity (4 trạng thái)

```
              new Order()                          em.find / query
 TRANSIENT ──────────────▶ (chưa gắn với DB)  ┌──────────────────────┐
     │ persist()/save()                        │                      ▼
     ▼                                         │              ┌────────────┐
 MANAGED  ◀────────────────────────────────────┘              │  MANAGED   │ ← đang nằm trong Persistence Context
 (thay đổi field → Hibernate TỰ phát hiện (dirty checking) và UPDATE khi flush/commit)
     │ detach / đóng session / hết transaction          │ remove()
     ▼                                                   ▼
 DETACHED (còn dữ liệu nhưng không còn được theo dõi)   REMOVED ──(commit)──▶ bị DELETE
     │ merge()  ─▶ trả về MỘT BẢN SAO managed; object cũ vẫn DETACHED
```

🧪 **Dirty checking:** trong `@Transactional`, `order.setStatus("PAID")` **không cần gọi `save()`** — tới lúc commit Hibernate so sánh trạng thái và tự `UPDATE`.

### 10.6 📊 Sequence: N+1 và cách sửa

```
N+1 (LAZY, không fetch):
 App ──SELECT * FROM orders────────────────────▶ DB     (1 query)  → 100 order
 App ──SELECT * FROM items WHERE order_id=1────▶ DB     ┐
 App ──SELECT * FROM items WHERE order_id=2────▶ DB     │ 100 query nữa
 ...                                                    ┘            Tổng: 101

JOIN FETCH / EntityGraph:
 App ──SELECT o.*, i.* FROM orders o LEFT JOIN items i ON ...──▶ DB    Tổng: 1 query

@BatchSize(20):
 App ──SELECT * FROM orders──▶ DB                            (1)
 App ──SELECT * FROM items WHERE order_id IN (1..20)──▶ DB   ┐ 5 query
 App ──... IN (21..40) ...                                   ┘ Tổng: 6
```

### 10.7 📊 Timeline: Optimistic vs Pessimistic với 2 người cùng sửa

```
PESSIMISTIC (khoá khi đọc, người sau CHỜ)
 T1: BEGIN; SELECT .. FOR UPDATE ─▶ giữ khoá ──── UPDATE; COMMIT ┐ nhả khoá
 T2:        BEGIN; SELECT .. FOR UPDATE ─▶ ⏳ chờ ⏳ ... ... ... ┘▶ lấy được khoá, đọc giá trị MỚI, tiếp tục
 Kết quả: cả 2 đều thành công, tuần tự. Không cần retry.

OPTIMISTIC (không khoá, người sau THẤT BẠI rồi tự thử lại)
 T1: đọc (v=5) ───────────────────────── UPDATE ... WHERE v=5 → OK, v=6
 T2: đọc (v=5) ───────────────────────── UPDATE ... WHERE v=5 → 0 row ✖ OptimisticLockException
 T2: (retry) đọc lại (v=6) ─▶ sửa ─▶ UPDATE ... WHERE v=6 → OK, v=7
```

### 10.8 Mở rộng: lỗi `LazyInitializationException` và OSIV

```
 Controller ─▶ Service(@Transactional) ─▶ load Order (items LAZY chưa nạp) ─▶ transaction KẾT THÚC
                                                              │
 Controller / JSON serializer gọi order.getItems() ───────────┘ session đã đóng ✖ LazyInitializationException
```

- Cách sửa đúng: nạp sẵn trong service bằng **JOIN FETCH/EntityGraph** hoặc trả **DTO**.
- **Open Session In View (OSIV)** (Spring Boot bật mặc định) giữ session mở suốt request nên lỗi "biến mất" — nhưng đổi lại **giữ connection lâu**, che giấu N+1. Nhiều team tắt: `spring.jpa.open-in-view=false`.

### 10.9 Mở rộng: Connection pool (HikariCP) và công thức cỡ pool

```
 Request threads (200) ─▶ [ Hikari pool: 10–20 connection ] ─▶ DB
                              ▲ hết connection → thread CHỜ (connectionTimeout) → lỗi nếu quá hạn
```

- Pool **lớn không phải lúc nào cũng tốt**: DB chỉ xử lý song song tốt khi số connection ≈ vài lần số core của DB.
- Quy tắc tham khảo: `pool ≈ (số core DB × 2) + số ổ đĩa`. Bắt đầu nhỏ (10–20), **đo** rồi mới tăng.
- Cascade, orphan:
  - `cascade = ALL`: thao tác trên cha lan xuống con (persist/remove).
  - `orphanRemoval = true`: bỏ con khỏi danh sách của cha thì **xoá luôn** con khỏi DB.

### 10.10 Cập nhật và mở rộng

**Chọn cách chữa N+1**

| Tình huống | Cách phù hợp |
| --- | --- |
| Một quan hệ, không phân trang | `LEFT JOIN FETCH` hoặc `@EntityGraph` |
| Có phân trang | Lấy trang ID trước, rồi fetch theo ID; hoặc `hibernate.default_batch_fetch_size` |
| Nhiều collection | Batch fetch; tránh nhiều JOIN FETCH vì nhân chéo số row |
| Chỉ hiển thị | **DTO projection**: lấy đúng cột cần, không tạo entity |

**Tắt OSIV.** `spring.jpa.open-in-view` mặc định là `true`: session mở tới lúc trả response, khiến lazy loading âm thầm chạy ngoài service. Đặt `false` để lỗi lộ ra sớm.

**Bắt N+1 trong test:** bật `hibernate.generate_statistics` rồi kiểm tra số câu SQL đã chạy, để lỗi không quay lại.

**`save()` không phải lúc nào cũng là INSERT.** Entity mới thì Spring Data gọi `persist()`; entity đã có id thì gọi `merge()`, tức là `SELECT` trước rồi mới ghi. Luôn dùng object mà `save()` **trả về**.

**Ghi nhiều dòng một lúc:** đặt `hibernate.jdbc.batch_size` (10–50), và `flush()` + `clear()` sau mỗi lô để persistence context không phình. ⚠️ `GenerationType.IDENTITY` làm Hibernate **tắt batch INSERT**; muốn batch thì dùng `SEQUENCE`.
