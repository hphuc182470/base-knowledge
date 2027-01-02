---
number: 6
title: OOP, SOLID, Exception, Generics, String
core: "OOP và SOLID có chung một mục tiêu: khi cần thay đổi, bạn chỉ sửa ít chỗ và không làm hỏng chỗ khác."
ideas:
- "**Chọn composition trước inheritance.** Chỉ kế thừa khi thứ này thật sự **là** thứ kia (\"chó là động vật\")."
- "**SOLID** không phải luật. Dùng nó khi code thật sự cần thay đổi. Đừng viết interface khi chỉ có một cách làm."
- "**Checked exception**: người gọi xử lý được. **Unchecked**: bug trong code, hoặc hệ thống hỏng."
- "Generics tìm ra lỗi kiểu ngay lúc biên dịch. Nhớ **PECS**: `extends` để lấy ra, `super` để bỏ vào."
quiz:
- q: Abstract class và interface chọn cái nào?
  a: "Dùng interface cho một khả năng mà nhiều class khác nhau có thể có. Dùng abstract class khi các class giống nhau cần chung field hoặc code."
- q: PECS nghĩa là gì?
  a: "Producer Extends, Consumer Super. Lấy T ra khỏi list: List<? extends T>. Bỏ T vào list: List<? super T>."
- q: Vì sao String bất biến?
  a: "Vì không ai sửa được nó, nhiều nơi dùng chung được (String Pool), hashCode lưu lại được, thread dùng an toàn, và giá trị đã kiểm tra rồi thì không thể bị đổi sau đó."
- q: try-with-resources đóng tài nguyên theo thứ tự nào?
  a: "Mở sau thì đóng trước. Nếu lúc đóng cũng lỗi, lỗi đó được gắn vào lỗi chính dưới dạng suppressed exception."
sources:
- title: 'Spring Data: repository core concepts'
  url: https://docs.spring.io/spring-data/jpa/reference/repositories/core-concepts.html
- title: 'Java Tutorial: Type Erasure'
  url: https://docs.oracle.com/javase/tutorial/java/generics/erasure.html
- title: 'JEP 280: Indify String Concatenation'
  url: https://openjdk.org/jeps/280
---

### 6.1 Abstract class vs Interface

| | Abstract class | Interface |
| --- | --- | --- |
| Là gì | Class làm dở, class khác hoàn thiện nốt | **Hợp đồng**: làm được gì, không nói làm thế nào |
| State (field) | **Có** | Không có instance state |
| Constructor | Có | Không |
| Quan hệ | **is-a** ("Dog is an Animal") | **can-do** ("Duck can Fly") |
| Số lượng kế thừa | **1** | **Nhiều** |

- Java 8 cho interface có `default` / `static` method nhưng vẫn **không có instance state**.

**Lợi ích thật của interface:**

1. **Ít phụ thuộc (loose coupling):** code của bạn chỉ biết hợp đồng, không biết class phía sau.
2. **Dễ test:** trong test, bạn thay bằng đồ giả (**mock**).
3. **Đa hình (polymorphism):** cùng một lời gọi, mỗi class làm theo cách riêng.
4. **Dễ thay:** đổi class này bằng class khác.

🧪 **Ví dụ — cổng thanh toán:**

```java
interface PaymentGateway { PaymentResult charge(Money amount, String token); }
class StripeGateway implements PaymentGateway {...}
class PaypalGateway implements PaymentGateway {...}

class CheckoutService {
    private final PaymentGateway gateway;                       // chỉ biết interface
    CheckoutService(PaymentGateway gateway) { this.gateway = gateway; }  // Spring tiêm vào
}
// Test: new CheckoutService(mockGateway). Đổi từ Stripe sang Paypal: không sửa CheckoutService.
```

🧪 **Ví dụ, Open Banking:** nhiều ngân hàng theo **một chuẩn chung (CDR)**. Code của bạn nói chuyện với một interface, mỗi ngân hàng là một class phía sau.

💡 Nhiều người ví interface như thực đơn nhà hàng. Hình ảnh đó hợp với **API hay Controller** hơn, nên đừng dùng để giải thích interface trong Java.

### 6.2 Composition vs Inheritance (ưu tiên composition)

- **Inheritance** = **is-a** (kế thừa).
- **Composition** = **has-a**: object của bạn giữ một object khác và **nhờ nó làm việc**.

**Vấn đề của inheritance:**

- **Class cha dễ vỡ (Fragile Base Class):** sửa class cha, và một class con bạn quên mất bị hỏng.
- **Bạn thừa hưởng tất cả**, kể cả thứ không muốn. Xem `Stack extends Vector` (mục 5.6).
- Chỉ được có **một class cha**.
- Cha và con bị buộc vào nhau **từ lúc biên dịch**. Sau đó không đổi được.

**Composition** linh hoạt: bạn **đổi được object bên trong khi app đang chạy**. **DI trong Spring** dựa trên cách này.

🧪 **Ví dụ:**

```java
// ❌ Inheritance: Logger kế thừa FileWriter → bị gắn chặt với file
class Logger extends FileWriter {...}

// ✅ Composition: Logger "có một" Writer, bên ngoài quyết định kiểu Writer
class Logger { private final Writer out; Logger(Writer out){this.out=out;} void log(String m){ out.write(m);} }
new Logger(new ConsoleWriter());  new Logger(new FileWriter("a.log"));
```

### 6.3 SOLID

#### S — Single Responsibility (Đơn trách nhiệm)

Một class chỉ nên có **1 lý do để thay đổi**.
🧪 ❌ `UserService` vừa kiểm tra dữ liệu, vừa lưu DB, vừa gửi email, vừa xuất PDF. Yêu cầu nào cũng phải sửa class này. ✅ Tách ra: `UserValidator`, `UserRepository`, `EmailSender`.

#### O — Open/Closed (Mở/Đóng)

**Mở để thêm, đóng để sửa.** Muốn có tính năng mới, **viết class mới**. Đừng đụng vào code đang chạy tốt.
🧪 ❌ `if (type == "VISA") ... else if (type == "MOMO") ...`: thêm loại thanh toán nào cũng phải sửa lại chỗ này. ✅ Tạo interface `PaymentMethod`, rồi thêm `ZaloPayMethod implements PaymentMethod`.

#### L — Liskov Substitution (Thay thế Liskov)

**Chỗ nào cần class cha thì đưa class con vào cũng được, và không có gì bất ngờ xảy ra.**

- Ví dụ sai kinh điển: `Square extends Rectangle`. Gọi `setWidth(5)` trên Square thì `height` cũng đổi theo. Code viết cho Rectangle không ngờ tới điều đó.
- Ví dụ ngoài đời: một class `PaymentGateway` **ném ra exception** mà interface **chưa từng nhắc tới**.

#### I — Interface Segregation (Tách nhỏ interface)

**Nhiều interface nhỏ tốt hơn 1 interface to.**
🧪 ❌ `interface Worker { work(); eat(); }` → `Robot implements Worker` bị ép cài `eat()`. ✅ Tách `Workable`, `Eatable`.
🧪 Trong Spring Data, `CrudRepository` (lưu, đọc, xoá) và `PagingAndSortingRepository` (phân trang) là **hai interface nhỏ**. Cần gì lấy nấy. `JpaRepository` có cả hai, cộng thêm vài hàm của JPA.

#### D — Dependency Inversion (Đảo ngược phụ thuộc)

**Code quan trọng không được phụ thuộc vào chi tiết. Cả hai cùng phụ thuộc vào interface.**

- 💡 **DIP là "vì sao" (ý tưởng). DI là "làm thế nào" (cách làm).**
- 🧪 `OrderService` không tự viết `new MySqlOrderRepo()`. Nó chỉ xin một `OrderRepository`. Người khác sẽ đưa cho nó cái thật.

### 6.4 Exception

| | Checked | Unchecked |
| --- | --- | --- |
| Kế thừa | `Exception` (không phải `RuntimeException`) | `RuntimeException` |
| Trình biên dịch | **Bắt buộc** `try/catch` hoặc `throws` | Không bắt buộc |
| Ý nghĩa | **Lường trước và cứu được** (`IOException`) | **Bug trong code** (`NPE`, `IllegalArgumentException`) |

⚠️ **`@Transactional` của Spring chỉ rollback với unchecked exception** (và `Error`). Gặp checked exception nó **không** rollback, trừ khi bạn khai báo:

```java
@Transactional(rollbackFor = Exception.class)
public void pay() throws IOException { ... }
```

**try-with-resources:**

```java
try (Connection c = ds.getConnection(); PreparedStatement ps = c.prepareStatement(sql)) {
    ...
}   // tự close() theo THỨ TỰ NGƯỢC: ps trước, c sau
```

- Dùng được với mọi class implement `AutoCloseable`.
- Nếu **cả phần thân lẫn `close()` đều lỗi** thì sao? Bạn nhận được lỗi đầu tiên. Lỗi của `close()` được gắn kèm vào đó (đọc bằng `e.getSuppressed()`). Nhờ vậy nguyên nhân thật **không** bị che mất.

### 6.5 Generics & Type Erasure

- Generics **chỉ tồn tại lúc biên dịch**. Trình biên dịch kiểm tra kiểu rồi **xoá đi**: `List<String>` thành `List`. Đó là **type erasure**. Java làm vậy để code có từ trước Java 5 vẫn chạy được. Reflection vẫn đọc được kiểu bạn viết trên class, field và hàm. Nhưng **bản thân object** thì không còn biết kiểu của mình nữa.

**Vì vậy bạn không làm được:**

- ❌ `new T[10]`. Mảng phải biết kiểu của mình **lúc app chạy**, mà `T` đã bị xoá rồi.
- ❌ `x instanceof T`. Lúc app chạy, không ai còn biết `T` là gì.

**Cách đi vòng:** tự truyền class vào, dưới dạng `Class<T>` (**type token**):

```java
static <T> T[] makeArray(Class<T> type, int n) {
    return (T[]) java.lang.reflect.Array.newInstance(type, n);
}
String[] arr = makeArray(String.class, 5);
```

**Wildcard: PECS (Producer Extends, Consumer Super):**

```java
void copy(List<? extends Number> src,    // src PRODUCES (ta chỉ đọc ra)  → extends
          List<? super Integer> dst) {   // dst CONSUMES (ta chỉ ghi vào) → super
    for (Number n : src) dst.add(n.intValue());
}
```

### 6.6 String

- String **không bao giờ đổi**, và đó là chủ ý của người thiết kế. Nhờ vậy được bốn cái lợi. Nhiều nơi **dùng chung** một String (String Pool). Thread dùng **an toàn**. Tên file hay URL đã kiểm tra thì **không thể bị đổi** sau đó. Và `hashCode` **lưu lại được**, nên làm key của HashMap rất hợp. **Mật khẩu** là ngoại lệ: dùng `char[]`, vì bạn xoá được nó khỏi RAM. String thì nằm trên heap tới khi GC dọn.

🧪 **String Pool:**

```java
String a = "abc";            // trỏ vào pool (tạo nếu chưa có)
String b = "abc";            // trỏ cùng chỗ → a == b là true
String c = new String("abc");// tạo object RIÊNG trong heap → a == c là false (nhưng a.equals(c) true)
a = "changed";               // KHÔNG sửa vùng "abc", chỉ cho a trỏ sang vùng khác
```

| | String | StringBuilder | StringBuffer |
| --- | --- | --- | --- |
| Mutable | ❌ immutable | ✅ | ✅ |
| Thread-safe | ✅ (do immutable) | ❌ | ✅ (synchronized) |
| Tốc độ nối chuỗi | chậm (mỗi lần tạo object mới) | **nhanh nhất** | chậm hơn StringBuilder |

✅ **Nối chuỗi nhiều lần trong vòng lặp? Dùng `StringBuilder`.** Gần như không bao giờ cần `StringBuffer`.

```java
String s = ""; for (...) s += x;            // ❌ mỗi vòng tạo 1 String mới → O(n²)
StringBuilder sb = new StringBuilder(); for (...) sb.append(x);   // ✅
```

### 6.7 📊 Sơ đồ SOLID: Dependency Inversion (trước và sau)

```
TRƯỚC (cấp cao phụ thuộc cấp thấp)          SAU (cùng phụ thuộc abstraction)
┌──────────────┐                              ┌──────────────┐
│ OrderService │                              │ OrderService │
└──────┬───────┘                              └──────┬───────┘
       │ new                                         │ dùng
       ▼                                             ▼
┌──────────────────┐                         ┌────────────────────┐
│ MySqlOrderRepo   │                         │ «interface»        │
└──────────────────┘                         │ OrderRepository    │
 Đổi DB = sửa OrderService                   └─────────▲──────────┘
                                                       │ implements
                                          ┌────────────┴───────────┐
                                  ┌───────┴────────┐       ┌───────┴────────┐
                                  │ MySqlOrderRepo │       │ MongoOrderRepo │
                                  └────────────────┘       └────────────────┘
                                          Đổi DB = chỉ đổi implementation được tiêm vào
```

### 6.8 📊 Sơ đồ Composition vs Inheritance

```
INHERITANCE (is-a, gắn cứng lúc compile)      COMPOSITION (has-a, đổi được lúc runtime)
       ┌────────┐                              ┌────────┐   có   ┌───────────┐
       │ Animal │                              │ Logger │───────▶│ «Writer»  │
       └───▲────┘                              └────────┘        └─────▲─────┘
           │ extends                                           ┌───────┴───────┐
       ┌───┴───┐                                          ConsoleWriter     FileWriter
       │  Dog  │                                    new Logger(new ConsoleWriter());
       └───────┘                                    new Logger(new FileWriter("a.log"));
```

### 6.9 📊 Cây Exception

```
Throwable
 ├─ Error                       (lỗi hệ thống nặng, thường không bắt)
 │    ├─ OutOfMemoryError
 │    └─ StackOverflowError
 └─ Exception                   ◀── CHECKED (phải try/catch hoặc throws)
      ├─ IOException, SQLException, ...
      └─ RuntimeException       ◀── UNCHECKED (không bắt buộc)
           ├─ NullPointerException
           ├─ IllegalArgumentException
           └─ IllegalStateException
@Transactional mặc định rollback với: RuntimeException + Error.   Checked → cần rollbackFor.
```

### 6.10 📊 Sơ đồ String Pool

```
STACK                          HEAP
┌───────────┐                  ┌──────────────────────────┐
│ a ────────┼──────┐           │  String Pool             │
│ b ────────┼──────┼─────────▶ │   "abc"  ◀── a và b cùng trỏ vào đây (a == b)
│ c ────────┼──┐   │           │                          │
└───────────┘  │   │           │  (ngoài pool)            │
               │   └─ a = "abc"; b = "abc";               │
               └────────────▶  │   String("abc")  ◀── c = new String("abc")  (a != c)
                               └──────────────────────────┘
a.equals(c) → true (cùng nội dung),  a == c → false (khác object)
```

- So sánh String bằng **`equals`**, đừng bao giờ dùng `==`. `c.intern()` trả về bản nằm trong pool.

### 6.11 📊 Type erasure: trước và sau khi compile

```
Source:     List<String> list = new ArrayList<>();      String s = list.get(0);
               │  compile (xoá type, chèn cast)
               ▼
Bytecode:   List list = new ArrayList();                String s = (String) list.get(0);
→ lúc runtime không còn biết là List<String> hay List<Integer>  (vì thế không new T[], không instanceof T)
```

### 6.12 Mở rộng: công thức viết class bất biến (immutable)

```java
public final class Money {                         // 1. final class (không cho kế thừa)
    private final long amount;                     // 2. mọi field private final
    private final String currency;
    public Money(long amount, String currency) {   // 3. gán qua constructor
        this.amount = amount; this.currency = Objects.requireNonNull(currency);
    }
    public Money add(Money o) {                    // 4. "sửa" = tạo bản mới
        if (!currency.equals(o.currency)) throw new IllegalArgumentException("currency mismatch");
        return new Money(Math.addExact(amount, o.amount), currency);
    }
    // 5. không setter; nếu có field kiểu mutable (List) → copy phòng thủ khi nhận vào / trả ra
}
// Java 16+: record Money(long amount, String currency) {}  — gọn hơn nhiều
```

### 6.13 Mở rộng: hợp đồng `equals` / `hashCode`

- `equals` phải theo năm luật. Object bằng chính nó: `a.equals(a)` (**reflexive**). a bằng b thì b bằng a (**symmetric**). a bằng b, b bằng c thì a bằng c (**transitive**). Không có gì đổi thì câu trả lời không đổi (**consistent**). Và `a.equals(null)=false`.
- Nếu `a.equals(b)` thì **`a.hashCode() == b.hashCode()`**. Chiều ngược lại không bắt buộc: hai object khác nhau có thể trùng hash.
- Object dùng làm key của HashMap? Vậy đừng đưa field **có thể đổi** vào `hashCode`. Field đổi thì hash đổi, và bạn không tìm lại được object nữa.

### 6.14 Cập nhật và mở rộng

**Liskov nói về cách class hành xử, không chỉ về kiểu.** Class con không được đòi nhiều hơn cha, và không được trả ít hơn điều cha đã hứa. Class con ném `UnsupportedOperationException` từ hàm của cha? Đó là dấu hiệu vi phạm.

**Nối String ngày nay.** Từ Java 9, `a + b + c` trong **một biểu thức** đã nhanh sẵn (dùng `invokedynamic`). Không cần thay. Chỉ cần `StringBuilder` khi cộng dồn **trong vòng lặp**.

**Spring và rollback.** Mặc định Spring chỉ rollback với unchecked exception. Từ Spring 6.2, một dòng là đổi được cho cả app: `@EnableTransactionManagement(rollbackOn = RollbackOn.ALL_EXCEPTIONS)`.
