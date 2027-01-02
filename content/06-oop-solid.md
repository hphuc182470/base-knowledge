---
number: 6
title: OOP, SOLID, Exception, Generics, String
core: 'OOP và SOLID nhắm tới một việc: thay đổi yêu cầu thì chỉ phải sửa ít chỗ và không làm hỏng chỗ khác.'
ideas:
- '**Ưu tiên composition hơn inheritance**; kế thừa chỉ khi đúng quan hệ "là một".'
- '**SOLID** không phải luật. Dùng khi code có lý do để thay đổi, đừng tạo interface cho thứ chỉ có một cách làm.'
- '**Checked exception** cho lỗi người gọi xử lý được; **unchecked** cho lỗi lập trình và lỗi hạ tầng.'
- 'Generics giúp bắt lỗi kiểu lúc compile; nhớ **PECS**: lấy ra dùng `extends`, đưa vào dùng `super`.'
quiz:
- q: Abstract class và interface chọn cái nào?
  a: Interface cho một khả năng mà nhiều lớp không liên quan cùng có. Abstract class khi các lớp con cùng họ cần dùng chung state hoặc code.
- q: PECS nghĩa là gì?
  a: Producer Extends, Consumer Super. Danh sách để đọc ra T thì List<? extends T>; danh sách để ghi T vào thì List<? super T>.
- q: Vì sao String bất biến?
  a: Để dùng chung trong String Pool, cache được hashCode, an toàn giữa các thread, và giá trị đã kiểm tra không bị đổi sau lưng.
- q: try-with-resources đóng tài nguyên theo thứ tự nào?
  a: Ngược thứ tự khai báo. Lỗi lúc đóng được gắn vào lỗi chính dưới dạng suppressed exception.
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
| Bản chất | Khung chung có một phần cài đặt | **Hợp đồng (contract)** |
| State (field) | **Có** | Không có instance state |
| Constructor | Có | Không |
| Quan hệ | **is-a** ("Dog is an Animal") | **can-do** ("Duck can Fly") |
| Số lượng kế thừa | **1** | **Nhiều** |

- Java 8 cho interface có `default` / `static` method nhưng vẫn **không có instance state**.

**Lợi ích thật của interface:**

1. **Loose coupling** (lỏng lẻo): code phụ thuộc vào abstraction, không phụ thuộc cài đặt cụ thể.
2. **Dễ test:** thay bằng **mock**.
3. **Đa hình**.
4. **Hoán đổi implementation** dễ dàng.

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

🧪 **Ví dụ Open Banking:** nhiều ngân hàng cùng tuân theo **1 chuẩn CDR** → code client chỉ làm việc với 1 interface chung, mỗi ngân hàng là 1 implementation.

💡 Ví von "menu nhà hàng" thực ra mô tả tầng **API/Controller** hơn là interface Java — đừng dùng ví dụ này khi trả lời về interface.

### 6.2 Composition vs Inheritance ("favor composition over inheritance")

- **Inheritance** = **is-a** (kế thừa).
- **Composition** = **has-a** (chứa object khác và **uỷ quyền** cho nó).

**Vấn đề của inheritance:**

- **Fragile Base Class:** sửa lớp cha có thể làm vỡ các lớp con mà bạn không ngờ.
- **Lộ implementation của cha:** như `Stack extends Vector` (xem 5.6).
- Chỉ **đơn kế thừa**.
- Coupling chặt **ngay lúc compile**.

**Composition:** linh hoạt, **đổi được implementation lúc runtime**. Đây chính là nền tảng của **DI trong Spring**.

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

Mỗi class chỉ có **1 lý do để thay đổi**.
🧪 ❌ `UserService` vừa validate, vừa lưu DB, vừa gửi email, vừa xuất PDF → mỗi yêu cầu đổi đều sửa 1 class. ✅ Tách `UserValidator`, `UserRepository`, `EmailSender`.

#### O — Open/Closed (Mở/Đóng)

**Mở để mở rộng, đóng để sửa** — thêm tính năng bằng cách **thêm class mới**, không sửa code đã test.
🧪 ❌ `if (type == "VISA") ... else if (type == "MOMO") ...` (mỗi cổng mới lại sửa). ✅ Interface `PaymentMethod`, thêm `ZaloPayMethod implements PaymentMethod`.

#### L — Liskov Substitution (Thay thế Liskov)

**Subtype phải thay được supertype mà không phá hành vi.**

- Vi phạm kinh điển: `Square extends Rectangle` — `setWidth(5)` trên Square lại đổi luôn `height` → code dùng Rectangle bị bất ngờ.
- Vi phạm trong thực tế: một implementation của `PaymentGateway` **ném exception** mà contract của interface **không công bố**.

#### I — Interface Segregation (Tách nhỏ interface)

**Nhiều interface nhỏ tốt hơn 1 interface to.**
🧪 ❌ `interface Worker { work(); eat(); }` → `Robot implements Worker` bị ép cài `eat()`. ✅ Tách `Workable`, `Eatable`.
🧪 Ví dụ trong Spring Data: `CrudRepository` (CRUD) và `PagingAndSortingRepository` (phân trang) là **hai interface tách rời**, cần cái nào kế thừa cái đó; `JpaRepository` gộp cả hai (qua bản `List…`) rồi thêm phần riêng của JPA.

#### D — Dependency Inversion (Đảo ngược phụ thuộc)

**Module cấp cao và cấp thấp cùng phụ thuộc vào abstraction.**

- 💡 **DIP là "lý do" (nguyên tắc), DI là "cách làm" (kỹ thuật tiêm).**
- 🧪 `OrderService` (cấp cao) không `new MySqlOrderRepo()` trực tiếp, mà phụ thuộc interface `OrderRepository`; cài đặt cụ thể được tiêm vào.

### 6.4 Exception

| | Checked | Unchecked |
| --- | --- | --- |
| Kế thừa | `Exception` (không phải `RuntimeException`) | `RuntimeException` |
| Trình biên dịch | **Bắt buộc** `try/catch` hoặc `throws` | Không bắt buộc |
| Ý nghĩa | Lỗi **lường trước, có thể phục hồi** (`IOException`) | **Bug lập trình / lỗi logic** (`NPE`, `IllegalArgumentException`) |

⚠️ **Spring `@Transactional` mặc định chỉ rollback với unchecked** (+ `Error`). Checked exception **không** rollback trừ khi khai báo:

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

- Resource phải implement `AutoCloseable`.
- Nếu **cả body và `close()` đều ném exception**, exception của `close()` bị **suppressed** (đính kèm vào exception chính; đọc bằng `e.getSuppressed()`), **không** ghi đè mất lỗi gốc.

### 6.5 Generics & Type Erasure

- Generic **chỉ tồn tại lúc compile** để kiểm tra kiểu. Khi biên dịch, type param bị **xoá** (`List<String>` thành `List`) — để **tương thích với code có trước Java 5** (bản đầu tiên có generics). Gọi là **type erasure**. Khai báo generic trên class/field/method vẫn còn trong metadata nên reflection đọc được; thứ mất đi là kiểu của **từng object** lúc chạy.

**Hệ quả:**

- ❌ `new T[10]` không được: array là **reified** (cần biết kiểu **lúc runtime**), mà `T` đã bị xoá.
- ❌ `x instanceof T` không được: `T` không còn là kiểu cụ thể.

**Workaround:** truyền `Class<T>` (**type token**):

```java
static <T> T[] makeArray(Class<T> type, int n) {
    return (T[]) java.lang.reflect.Array.newInstance(type, n);
}
String[] arr = makeArray(String.class, 5);
```

**Wildcard — PECS (Producer Extends, Consumer Super):**

```java
void copy(List<? extends Number> src,    // src PRODUCES (ta chỉ đọc ra)  → extends
          List<? super Integer> dst) {   // dst CONSUMES (ta chỉ ghi vào) → super
    for (Number n : src) dst.add(n.intValue());
}
```

### 6.6 String

- **Immutable là thiết kế có trước; String Pool là hệ quả** tận dụng được nhờ đó. Lợi ích của immutable: **an toàn khi chia sẻ**, **thread-safe**, **bảo mật** (tên file/URL đã kiểm tra thì không bị đổi giữa chừng; riêng **mật khẩu** thì ngược lại, nên dùng `char[]` để xoá được khỏi RAM, vì String bất biến sẽ nằm trong heap tới khi GC dọn), **cache được `hashCode`** (hợp làm key của HashMap).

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

✅ **Mặc định dùng `StringBuilder` khi nối nhiều trong vòng lặp.** `StringBuffer` hiếm khi cần.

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

- Luôn so sánh String bằng **`equals`**, không dùng `==`. `c.intern()` đưa về pool.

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

- `equals` phải: **phản xạ** (`a.equals(a)`), **đối xứng**, **bắc cầu**, **nhất quán**, `a.equals(null)=false`.
- Nếu `a.equals(b)` thì **`a.hashCode() == b.hashCode()`** (chiều ngược lại không bắt buộc).
- Không dùng field **mutable** trong `hashCode` của object làm key HashMap (đổi field → hash đổi → không tìm lại được).

### 6.14 Cập nhật và mở rộng

**LSP kiểm tra bằng hành vi, không chỉ kiểu.** Lớp con không được đòi điều kiện đầu vào chặt hơn, không được trả kết quả yếu hơn lời hứa của lớp cha. Một lớp con ném `UnsupportedOperationException` ở method của cha là dấu hiệu vi phạm.

**Cộng chuỗi ngày nay.** Từ Java 9, `a + b + c` trong **một biểu thức** được biên dịch bằng `invokedynamic`, không cần thay bằng `StringBuilder`. `StringBuilder` chỉ cần khi cộng dồn **trong vòng lặp**.

**Spring và rollback.** Mặc định Spring chỉ rollback với unchecked exception. Từ Spring 6.2 có thể đổi cho toàn app bằng `@EnableTransactionManagement(rollbackOn = RollbackOn.ALL_EXCEPTIONS)`.
