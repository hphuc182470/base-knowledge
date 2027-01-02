---
number: 36
title: Design Patterns thường gặp
core: "Pattern là tên gọi ngắn cho một bài toán quen và cách giải của nó. Hãy học cách nhận ra bài toán. Đừng cố dùng thật nhiều pattern."
ideas:
- "**Strategy** thay cho chuỗi `if-else` dài. Trong Spring chỉ cần inject một `Map<String, Interface>`."
- "**Decorator** thêm một thứ. **Proxy** gác cửa. **Adapter** đổi đầu cắm. Nhìn code thì giống nhau, nhưng mục đích khác nhau."
- "Để Spring tạo **Singleton** cho bạn. Buộc phải tự viết thì dùng `enum`."
- "Với Strategy hay Template Method nhỏ, thường chỉ cần một lambda, không cần cả class."
quiz:
- q: Decorator và Proxy khác nhau thế nào?
  a: "Decorator thêm một thứ, và bạn cố ý tự bọc nó. Proxy kiểm soát ai được vào, và thường bạn còn không biết có nó, như với @Transactional."
- q: Vì sao Singleton bằng enum an toàn nhất?
  a: "JVM chỉ tạo nó một lần, nhiều thread cũng không sao, và serialization hay reflection cũng không tạo ra cái thứ hai được."
- q: Khi nào không nên dùng pattern?
  a: "Khi chỉ có một cách làm và không có gì sắp thay đổi. Mỗi lớp thêm vào là thêm code phải đọc."
sources:
- title: 'Refactoring.Guru: Design Patterns'
  url: https://refactoring.guru/design-patterns
- title: 'JEP 441: Pattern Matching for switch'
  url: https://openjdk.org/jeps/441
---

### 36.1 Ba nhóm pattern

| Nhóm | Mục đích | Ví dụ |
| --- | --- | --- |
| **Creational** (tạo object) | Kiểm soát cách tạo | Singleton, Factory, Builder |
| **Structural** (cấu trúc) | Ghép class/object | Adapter, Decorator, Proxy, Facade |
| **Behavioral** (hành vi) | Cách object phối hợp | Strategy, Observer, Template Method |

### 36.2 📊 Strategy: đổi cách làm ngay khi app đang chạy (`PaymentGateway` chạy kiểu này)

```
 ┌──────────────┐ dùng  ┌─────────────────────┐
 │ CheckoutSvc  │──────▶│ «interface» Payment │
 └──────────────┘       └─────────▲───────────┘
                        ┌─────────┴─────────┐
                  StripePayment       PaypalPayment        Chọn implementation theo ngữ cảnh (Map<String,Payment> ở mục 8.6)
```

### 36.3 📊 Factory

```java
interface Notifier { void send(String msg); }
class NotifierFactory {
    static Notifier of(String type) {
        return switch (type) { case "EMAIL" -> new EmailNotifier(); case "SMS" -> new SmsNotifier();
                               default -> throw new IllegalArgumentException(type); };
    }
}
```

Bạn xin một hàm đưa cho object, và không thấy `new` đâu. Bản thân Spring **là một nhà máy (factory) rất lớn**.

### 36.4 📊 Builder (object có nhiều phần không bắt buộc)

```java
Order o = Order.builder().userId(1).items(items).coupon("SALE").build();   // rõ nghĩa hơn constructor 8 tham số
```

(Lombok viết hộ đoạn này bằng `@Builder`.) Hợp nhất với object **không đổi** sau khi tạo.

### 36.5 📊 Singleton

```
 Chỉ 1 instance trong toàn JVM:   enum Singleton { INSTANCE; }   hoặc  holder idiom (khởi tạo lười, thread-safe)
 Trong Spring: bean scope singleton ≈ "1 instance mỗi container" (KHÔNG phải mỗi JVM) — và nên stateless.
 ⚠️ Singleton tự cài thường khó test (global state) — ưu tiên để container quản lý.
```

### 36.6 📊 Decorator (bọc để thêm hành vi) và Proxy

```
 Client ─▶ [Logging] ─▶ [Caching] ─▶ [Real Service]     mỗi lớp cùng interface, bọc lớp trong, thêm việc trước/sau
 Proxy (Spring AOP): cùng interface/class, KIỂM SOÁT truy cập: transaction, security, lazy-load — chính là cơ chế @Transactional (mục 9.1).
```

### 36.7 📊 Observer (publish/subscribe trong 1 tiến trình)

```
 Subject (OrderService) ──thông báo──▶ Listener 1 (gửi email)
                                    ├─▶ Listener 2 (cộng điểm loyalty)
                                    └─▶ Listener 3 (ghi audit)
 Spring: ApplicationEventPublisher + @EventListener (hoặc @TransactionalEventListener AFTER_COMMIT).
 Mở rộng ra nhiều service ⇒ chính là event-driven với Kafka.  Tránh vòng phụ thuộc bằng cách "A phát event, B lắng nghe".
```

### 36.8 📊 Template Method

```
 abstract class ReportJob { final void run(){ load(); process(); save(); }  // khung cố định
                            abstract void process(); }                      // phần thay đổi do class con cài
 Spring có sẵn nhiều Template: JdbcTemplate, TransactionTemplate, KafkaTemplate (lo "boilerplate", bạn chỉ đưa phần riêng).
```

### 36.9 Adapter & Facade

```
 ADAPTER: đổi giao diện này thành giao diện khác         FACADE: 1 cổng đơn giản che hệ thống phức tạp
 Code cũ ─▶ [Adapter] ─▶ Thư viện bên thứ 3                Client ─▶ [OrderFacade] ─┬▶ Inventory
 (VD StripeAdapter implements PaymentGateway)                                       ├▶ Payment
                                                                                    └▶ Notification
```

### 36.10 Cập nhật và mở rộng

**`sealed` + `switch` hay Strategy?**

| Tình huống | Nên dùng |
| --- | --- |
| Các **loại** cố định, nhưng hay thêm **hành động** mới | `sealed interface` + `switch`. Sau này thêm loại thì trình biên dịch chỉ ra mọi chỗ bạn quên |
| Các hành động cố định, nhưng hay thêm **loại** mới | Strategy: thêm một class, không đụng code cũ |

**`RestTemplate` là ví dụ kinh điển của Template Method** trong tài liệu cũ, nhưng nó đã deprecated từ Spring Framework 7.1. Code mới dùng `RestClient`.
