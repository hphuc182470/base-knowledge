---
number: 35
title: Testing
core: Test tồn tại để bạn dám sửa code. Test hành vi thì bền, test cách cài đặt thì vỡ mỗi lần refactor.
ideas:
- Nhiều unit test nhanh, vừa đủ integration test, rất ít end-to-end.
- '**Mock** thứ bạn không kiểm soát (API ngoài), dùng **DB thật** qua Testcontainers thay cho H2.'
- '**Contract test** để hai service không âm thầm lệch nhau.'
- Độ phủ cho biết chỗ nào **chưa** test, không chứng minh chỗ đã phủ là đúng.
quiz:
- q: Vì sao không dùng H2 thay PostgreSQL trong test?
  a: Khác cú pháp, khoá và isolation. Test qua H2 mà production vẫn lỗi.
- q: Mock và stub khác nhau thế nào?
  a: Stub trả dữ liệu dựng sẵn. Mock còn kiểm tra nó được gọi như mong đợi.
- q: '@Transactional trên test che giấu lỗi gì?'
  a: 'Test tự rollback nên không bao giờ commit: lỗi constraint hoãn, listener AFTER_COMMIT và lazy loading ngoài transaction không lộ ra.'
sources:
- title: Testcontainers for Java
  url: https://java.testcontainers.org/
- title: 'Spring Boot: Testcontainers'
  url: https://docs.spring.io/spring-boot/reference/testing/testcontainers.html
- title: 'Martin Fowler: Practical Test Pyramid'
  url: https://martinfowler.com/articles/practical-test-pyramid.html
---

### 35.1 📊 Kim tự tháp kiểm thử

```
            ╱╲        E2E / UI test       (ít, chậm, mong manh, đắt)       ← vài chục
           ╱  ╲
          ╱────╲      Integration test    (vừa; có DB/Kafka thật bằng Testcontainers)  ← vài trăm
         ╱      ╲
        ╱────────╲    Unit test           (nhiều, nhanh ~ms, cô lập)        ← hàng nghìn
       ╱__________╲
 Nhiều test rẻ ở đáy, ít test đắt ở đỉnh. Tránh "kim tự tháp ngược" (chỉ toàn E2E): chậm và hay lỗi vặt.
```

### 35.2 Các loại test double

| Loại | Là gì | Ví dụ |
| --- | --- | --- |
| **Dummy** | Chỉ để đủ tham số | `null`/object rỗng |
| **Stub** | Trả giá trị cố định | `when(repo.find(1)).thenReturn(user)` |
| **Mock** | Kiểm tra **tương tác** (đã được gọi chưa?) | `verify(email).send(...)` |
| **Fake** | Cài đặt đơn giản chạy thật | H2/in-memory repository |
| **Spy** | Object thật nhưng theo dõi lời gọi | |

🧪 **Unit test với Mockito (constructor injection giúp việc này dễ):**

```java
@Test void placeOrder_savesAndCharges() {
    var repo = mock(OrderRepository.class); var gw = mock(PaymentGateway.class);
    when(gw.charge(any(), any())).thenReturn(PaymentResult.ok());
    new OrderService(repo, gw).place(new Order(100));
    verify(repo).save(any());               // kiểm tương tác
}
```

### 35.3 📊 Integration test với Testcontainers

```
 @SpringBootTest + Testcontainers
   ┌─ Test JVM ──────────────────┐        ┌── Docker (khởi động tự động) ──┐
   │ Ứng dụng Spring thật        │ ─────▶ │ PostgreSQL / Redis / Kafka THẬT │ ← giống production, xoá sau khi test
   └─────────────────────────────┘        └─────────────────────────────────┘
 Bắt được lỗi SQL, migration, serialization mà mock/H2 không thấy. Chậm hơn unit test nên dùng vừa đủ.
```

- Test **concurrency** (2 request cùng đặt ghế cuối): chạy N thread song song bằng `ExecutorService` + `CountDownLatch`, khẳng định **đúng 1 request thành công**.
- Test **đếm số query** để bắt N+1 (xem mục 10.2).

### 35.4 📊 Contract testing (microservice)

```
 Consumer (Booking) ──▶ định nghĩa "hợp đồng": tôi gọi POST /payments {amount} và mong nhận {id, status}
            │ publish contract
            ▼
 Provider (Payment) ──▶ CI chạy lại contract trên code thật: nếu đổi API làm vỡ hợp đồng ⇒ build ĐỎ trước khi deploy
 Công cụ: Pact, Spring Cloud Contract.  Thay cho việc dựng cả hệ thống để test end-to-end.
```

### 35.5 Các loại test phi chức năng

| Loại | Mục đích | Công cụ |
| --- | --- | --- |
| **Load test** | Chịu được tải dự kiến không? | JMeter, Gatling, k6 |
| **Stress test** | Điểm gãy ở đâu? | |
| **Soak test** | Chạy lâu có leak không? | (kết hợp JFR, mục 28) |
| **Chaos test** | Giết Redis/Kafka thử xem fallback có chạy | Chaos Monkey |

### 35.6 Cập nhật và mở rộng

**Testcontainers gọn hơn với `@ServiceConnection`** (Spring Boot 3.1+), không cần tự khai `@DynamicPropertySource`:

```java
@SpringBootTest
@Testcontainers
class OrderRepositoryTest {
    @Container
    @ServiceConnection
    static PostgreSQLContainer db = new PostgreSQLContainer("postgres:18");
    // Testcontainers 2 (Spring Boot 4); bản 1.x viết PostgreSQLContainer<?>
}
```

**`@MockBean` đã được thay** bằng `@MockitoBean` (Spring Framework 6.2). `@MockBean` bị deprecated từ Spring Boot 3.4 và đã gỡ ở Spring Boot 4.

**Test đồng thời thật sự:** cho nhiều thread cùng đặt một ghế, đợi nhau ở `CountDownLatch`, rồi kiểm tra chỉ đúng một người thành công. Đây là test đáng giá nhất cho các bài booking.
