---
number: 10
title: JDBC / ORM / JPA, N+1, Lock
core: "ORM viết SQL thay bạn. Nhưng bạn vẫn phải biết nó đang chạy câu SQL nào."
ideas:
- "**N+1**: 1 query lấy danh sách, rồi thêm N query, mỗi dòng một cái. Chữa bằng `LEFT JOIN FETCH`, `@EntityGraph`, batch size, hoặc DTO chỉ lấy đúng cột cần."
- "Hai người hiếm khi đụng cùng một dòng? **Optimistic lock**. Hay đụng nhau? **Pessimistic lock**. Viết được luật ngay trong câu UPDATE? Vậy dùng **một câu UPDATE có điều kiện**."
- "**Connection pool nhỏ** thường nhanh hơn pool lớn. Bắt đầu với `core × 2 + số đĩa`."
- "Đặt mọi quan hệ là `LAZY`. Rồi mỗi chức năng tự lấy đúng thứ nó cần."
quiz:
- q: JOIN FETCH và LEFT JOIN FETCH khác gì?
  a: "JOIN FETCH bỏ mất cha không có con (nó là inner join). LEFT JOIN FETCH giữ lại mọi cha."
- q: Vì sao không JOIN FETCH collection cùng Pageable?
  a: "Sau khi join, một cha chiếm nhiều dòng, nên LIMIT sẽ cắt sai chỗ. Hibernate đành kéo hết về rồi chia trang trong RAM."
- q: UPDATE … WHERE id=? AND stock >= ? khác gì optimistic lock?
  a: "Cả hai đều nhìn xem bao nhiêu dòng đã đổi. Câu này kiểm tra đúng luật thật (còn đủ hàng không?). Còn kiểm tra version thì từ chối cả khi chỉ có thứ không quan trọng bị đổi."
- q: Retry khi gặp lỗi version phải đặt ở đâu?
  a: "Bên ngoài transaction, ở bean khác. Mỗi lần thử phải là một transaction mới, đọc lại dữ liệu mới."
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
| **JDBC** | Cách **cơ bản** để nói chuyện với DB (`Connection`, `PreparedStatement`, `ResultSet`). Bạn tự viết SQL và **tự chép từng cột vào object**. Vừa chán vừa dễ sai. (Object và bảng vốn không khớp nhau. Khoảng lệch này có tên: *object-relational impedance mismatch*) |
| **ORM** | **Ý tưởng**: tự động đổi qua lại giữa object và bảng |
| **JPA** | **Cuốn luật** của ORM trong Java: `@Entity`, `EntityManager`… Chỉ có interface, không có code chạy thật |
| **Hibernate** | Thư viện **làm việc thật** theo luật JPA. Đa số người dùng nó (ngoài ra có EclipseLink, OpenJPA) |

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

**Là gì:** **1** query lấy về **N** dòng. Rồi với **mỗi** dòng lại thêm một query lấy con của nó. Tổng cộng: **N+1** query.

🧪 **Ví dụ:** 100 đơn hàng, mỗi đơn có một danh sách món.

```java
List<Order> orders = orderRepo.findAll();            // 1 query: SELECT * FROM orders
for (Order o : orders) o.getItems().size();           // +100 query: SELECT * FROM items WHERE order_id=?
// Tổng: 101 query
```

**⚠️ EAGER không giúp được:**

- EAGER chỉ nói **khi nào** nạp. Nó **không nói** mất bao nhiêu query.
- `findAll()` với `@ManyToOne` EAGER **vẫn bắn thêm tới N query**, mỗi cha khác nhau một cái. Còn **tệ hơn LAZY**: lần nào bạn cũng trả giá, kể cả khi không cần dữ liệu.
- `@ManyToOne` và `@OneToOne` **mặc định là EAGER**. **Hãy đổi sang LAZY.**

**4 cách chữa:**

**1) `JOIN FETCH`** trong JPQL cho bạn **1 query**:

```java
@Query("SELECT o FROM Order o LEFT JOIN FETCH o.items")
List<Order> findAllWithItems();
```

- Nó chỉ có tác dụng **cho câu query này**. Phần còn lại của app vẫn LAZY hay EAGER như cũ.
- Viết `LEFT` để giữ cả đơn **không có món nào**. `JOIN FETCH` trơn là inner join, sẽ làm mất chúng.
- Ở Hibernate 5, thêm `DISTINCT`, không thì một đơn hiện ra nhiều lần. Hibernate 6 tự làm việc này.
- ⚠️ **Đừng dùng chung với `Pageable`.** Hibernate sẽ kéo **tất cả** về rồi cắt trang trong RAM (bạn thấy cảnh báo `HHH000104`/`HHH90003004`). Hãy làm hai bước: query 1 lấy ID của trang, query 2 nạp đơn theo các ID đó.
- ⚠️ Fetch hai `List` cùng lúc thì gặp `MultipleBagFetchException`. Hãy dùng 2 query. Đổi sang `Set` chỉ giấu lỗi đi: database vẫn nhân số dòng lên (xem bên dưới).

**2) `@EntityGraph`** trên một hàm repository. Spring viết LEFT JOIN giúp bạn, chỉ cho hàm này:

```java
@EntityGraph(attributePaths = {"items"})
List<Order> findAll();
```

**3) `@BatchSize(size=20)`** nạp con theo từng nhóm, bằng `IN (...)`. 100 đơn cần **5 query**. Không phải 1, nhưng hơn hẳn 100.
**4) DTO:** `SELECT new com.x.OrderDto(o.id, o.total) FROM Order o` chỉ đọc đúng cột bạn cần.

**Vì sao số dòng bị nhân lên khi join nhiều danh sách (Cartesian product):**

- 💡 Một đơn có **3 món** và **2 lần thanh toán**. Join cả hai thì ra **3 × 2 = 6 dòng**. Hibernate ghép lại thành một đơn. **Nhưng database vẫn gửi đủ 6 dòng** qua mạng.
- **Chữa:** dùng **nhiều query hoặc nhiều EntityGraph**. Hibernate nhớ các object đã có (first-level cache) và tự ghép. Hoặc tự viết query.

✅ **Best practice:**

- Mọi thứ **LAZY**. Thêm EntityGraph hoặc JOIN FETCH **ở chỗ cần**. Giữ `BatchSize` làm **lưới đỡ**.
- Bật `generate_statistics` hoặc log SQL, hoặc dùng công cụ APM (Datadog…), để **nhìn thấy** vấn đề.
- Viết **test đếm số query** (thư viện `datasource-proxy`). Khi N+1 quay lại, CI sẽ báo cho bạn.
- API chỉ đọc thì dùng **DTO**.

🎤 **Trả lời mẫu:** "N+1 là 1 query lấy danh sách, rồi mỗi dòng lại thêm một query nữa. EAGER không chữa được, vì nó chỉ đổi lúc nạp dữ liệu. Tôi để mọi thứ LAZY. Chỗ nào cần con thì dùng EntityGraph hoặc JOIN FETCH. BatchSize làm lưới đỡ, và tôi có test đếm số query."

### 10.3 Optimistic vs Pessimistic Lock

#### Pessimistic (khoá dòng ngay lúc đọc)

```java
@Lock(LockModeType.PESSIMISTIC_WRITE)
@Query("select a from Account a where a.id=:id")
Optional<Account> findByIdForUpdate(Long id);   // SELECT ... FOR UPDATE
```

- **`PESSIMISTIC_WRITE`** (`FOR UPDATE`): ai muốn sửa dòng này, hoặc cũng đọc *for update*, **phải chờ**. Họ không lỗi ngay, trừ khi có lock timeout.
- **`PESSIMISTIC_READ`** (`FOR SHARE`): nhiều người đọc cùng lúc được, nhưng **không ai ghi được**.
- `SELECT` bình thường không bị chặn. Nó đọc bản đã commit gần nhất (MVCC).
- Khoá **chỉ sống trong transaction**, nên bắt buộc có `@Transactional`. Đặt `@Lock` trên hàm repository. **Chỉ hàm đó** gửi `FOR UPDATE`.

**Lợi:** không xung đột, **không bao giờ phải thử lại**.
**Hại:** mọi người phải chờ nhau, và có thể **deadlock**: A giữ dòng 1 chờ dòng 2, B giữ dòng 2 chờ dòng 1. Để tránh, hãy khoá mọi dòng **theo cùng thứ tự**: `WHERE id IN (...) ORDER BY id FOR UPDATE`. Không có `ORDER BY` thì database tự chọn thứ tự.

🧪 Chuyển tiền: luôn khoá tài khoản có **id nhỏ hơn trước**. Vậy là không deadlock.

#### Optimistic (không khoá, tới lúc ghi mới kiểm tra)

```java
@Version private Long version;   // cột THẬT trong bảng
// Hibernate sinh: UPDATE ... SET version=version+1 WHERE id=? AND version=?
// Nếu 0 row bị ảnh hưởng → ném OptimisticLockException
```

**Ví dụ:** T1 và T2 cùng đọc `version=5`. T1 ghi trước, version thành 6. T2 ghi với `WHERE version=5` và đổi được **0 dòng**. Vậy là lỗi. T2 phải **đọc lại và thử lại**.

- `version` là một cột thật trong bảng, nên **bạn phải thêm cột đó**.
- Hibernate **không tự thử lại**. Bạn tự viết vòng lặp:

```java
// gọi TỪ BÊN NGOÀI: doUpdate() nằm ở bean khác và có @Transactional, mỗi lần thử là 1 transaction mới
for (int i = 0; i < 3; i++) {
    try { return accountTx.doUpdate(id, amount); }
    catch (ObjectOptimisticLockingFailureException e) { /* đọc lại dữ liệu mới rồi thử lại */ }
}
throw new ConflictException();     // hết lượt thì báo lỗi, đừng im lặng
```

- `@Lock(OPTIMISTIC)` **vẫn cần `@Version`**. Khác ở chỗ: nó kiểm tra version **lúc kết thúc transaction**, kể cả khi bạn chỉ đọc.

**Không muốn thêm cột?**

- Dùng cột có sẵn: thời gian trong `updated_at` làm `@Version` được. (Hai lần sửa trong cùng một khoảnh khắc thì trông như nhau.)
- Tự kiểm tra giá trị cũ: `UPDATE ... WHERE id=? AND balance=:old`, rồi xem `rowsAffected`.
- Giữ version trong Redis (kém chắc chắn hơn).

#### Mặc định là gì, và chọn thế nào

- **Không `@Lock`, không `@Version` nghĩa là `NONE`:** app không khoá gì cả. **Optimistic không phải mặc định.**
- **Cách chọn:**
  - **Hiếm khi** đụng nhau, và thử lại **rẻ**: **Optimistic**. Hãy nghĩ tới nó trước.
  - **Hay** đụng nhau, hoặc khó làm lại (đã gửi email, đã chuyển tiền): **Pessimistic**.
- 🧪 **Ví dụ:** chuyến bay có hàng trăm ghế, hai người hiếm khi bấm cùng một ghế: Optimistic. Bãi xe giờ cao điểm, hoặc tiền bạc: Pessimistic.
- **Cảm giác khi dùng:** Pessimistic bắt bạn **chờ**, rồi chạy tiếp. Optimistic **không chờ**: nó báo lỗi, và bạn thử lại.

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

🧪 **Dirty checking:** trong `@Transactional`, bạn viết `order.setStatus("PAID")` và **không cần `save()`**. Lúc commit, Hibernate thấy có thay đổi và tự gửi `UPDATE`.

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

- Cách đúng: nạp đủ thứ cần ngay trong service, bằng **JOIN FETCH/EntityGraph**, hoặc trả về **DTO**.
- **Open Session In View (OSIV)** được Spring Boot bật sẵn. Nó giữ session mở suốt request, nên bạn không thấy lỗi. Nhưng nó **giữ connection lâu hơn**, và che mất N+1. Nhiều team tắt nó đi: `spring.jpa.open-in-view=false`.

### 10.9 Mở rộng: Connection pool (HikariCP) và công thức cỡ pool

```
 Request threads (200) ─▶ [ Hikari pool: 10–20 connection ] ─▶ DB
                              ▲ hết connection → thread CHỜ (connectionTimeout) → lỗi nếu quá hạn
```

- **Pool lớn hơn chưa chắc tốt hơn.** Database chỉ làm được vài việc cùng lúc: khoảng vài lần số core của nó. Phần còn lại chỉ đứng chờ.
- Con số khởi đầu: `pool ≈ (core của DB × 2) + số đĩa`. Bắt đầu nhỏ (10–20), **đo**, rồi tăng nếu cần.
- Cascade, orphan:
  - `cascade = ALL`: bạn làm gì với cha thì con cũng bị như vậy (lưu, xoá).
  - `orphanRemoval = true`: bỏ con ra khỏi danh sách của cha thì nó cũng bị **xoá** khỏi DB.

### 10.10 Cập nhật và mở rộng

**Chọn cách chữa N+1**

| Tình huống | Cách phù hợp |
| --- | --- |
| Một quan hệ, không phân trang | `LEFT JOIN FETCH` hoặc `@EntityGraph` |
| Có phân trang | Lấy ID của trang trước, rồi nạp theo ID. Hoặc đặt `hibernate.default_batch_fetch_size` |
| Nhiều danh sách | Nạp theo batch. Nhiều JOIN FETCH sẽ nhân số dòng lên |
| Chỉ để hiển thị | **DTO**: đúng cột cần, không tạo entity |

**Hãy tắt OSIV.** `spring.jpa.open-in-view` mặc định là `true`. Khi đó session mở tới lúc gửi xong câu trả lời, và có query chạy lén bên ngoài service mà bạn không biết. Đặt `false` để thấy lỗi sớm.

**Bắt N+1 bằng test:** bật `hibernate.generate_statistics` và kiểm tra đã chạy bao nhiêu câu SQL. Vậy là lỗi không thể lén quay lại.

**`save()` không phải lúc nào cũng là INSERT.** Với entity mới, Spring Data gọi `persist()`. Nếu entity đã có id, nó gọi `merge()`, và merge gửi một câu `SELECT` trước. Luôn dùng tiếp object mà `save()` **trả về**.

**Ghi nhiều dòng:** đặt `hibernate.jdbc.batch_size` (10–50). Sau mỗi lô gọi `flush()` và `clear()`, không thì Hibernate giữ hết object trong bộ nhớ. ⚠️ Với `GenerationType.IDENTITY`, Hibernate **không gộp INSERT được**. Hãy dùng `SEQUENCE`.
