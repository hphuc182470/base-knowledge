---
number: 36
title: Design Patterns thường gặp
part: G
core: Pattern là tên gọi chung cho lời giải quen thuộc. Giá trị nằm ở chỗ nhận ra vấn đề, không phải ở chỗ dùng cho nhiều.
ideas:
- '**Strategy** thay chuỗi `if-else` theo loại. Trong Spring, tiêm `Map<String, Interface>` là xong.'
- '**Decorator** thêm hành vi, **Proxy** kiểm soát truy cập, **Adapter** đổi giao diện. Cấu trúc giống nhau, mục đích khác nhau.'
- '**Singleton** để Spring lo; tự viết thì dùng `enum`.'
- Lambda thay được nhiều class nhỏ của Strategy và Template Method.
quiz:
- q: Decorator và Proxy khác nhau thế nào?
  a: Decorator thêm hành vi và client thường chủ động bọc. Proxy kiểm soát truy cập và client thường không biết, như @Transactional.
- q: Vì sao Singleton bằng enum an toàn nhất?
  a: JVM bảo đảm chỉ tạo một lần, an toàn đa luồng, và không bị phá bằng serialization hay reflection.
- q: Khi nào không nên dùng pattern?
  a: Khi chỉ có một cách làm và chưa có dấu hiệu thay đổi. Thêm tầng trừu tượng là thêm thứ phải đọc.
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

### 36.2 📊 Strategy (đổi thuật toán lúc runtime) — nền của DI và `PaymentGateway`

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

Giấu việc `new` cụ thể sau một hàm; trong Spring, container **chính là factory khổng lồ**.

### 36.4 📊 Builder (object nhiều tham số tuỳ chọn)

```java
Order o = Order.builder().userId(1).items(items).coupon("SALE").build();   // rõ nghĩa hơn constructor 8 tham số
```

(Lombok `@Builder` sinh sẵn.) Kết hợp với **immutable** để object an toàn.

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
| Tập loại **cố định**, hay thêm **thao tác** mới | `sealed interface` + pattern `switch`: thêm loại mới thì compiler báo chỗ thiếu |
| Tập thao tác cố định, hay thêm **loại** mới | Strategy: thêm một class, không sửa code cũ |

**`RestTemplate` là ví dụ kinh điển của Template Method** trong tài liệu cũ, nhưng nó đã deprecated từ Spring Framework 7. Code mới dùng `RestClient`.
