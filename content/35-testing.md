---
number: 35
title: Testing
core: "Viết test để không còn sợ sửa code. Hãy test code làm được gì, đừng test nó làm thế nào."
ideas:
- "Nhiều unit test chạy nhanh. Một ít integration test. Rất ít end-to-end test."
- "**Làm giả** thứ không phải của bạn (API của người khác). Nhưng dùng **database thật**, bằng Testcontainers, đừng dùng H2."
- "**Contract test** báo cho bạn khi hai service không còn hiểu nhau."
- "Coverage cho thấy chỗ nào **chưa** có test. Nó không nói phần còn lại là đúng."
quiz:
- q: Vì sao không dùng H2 thay PostgreSQL trong test?
  a: "H2 khác hẳn: SQL khác, khoá khác, isolation khác. Test trên H2 xanh mà production vẫn hỏng."
- q: Mock và stub khác nhau thế nào?
  a: "Stub chỉ trả về câu trả lời bạn chuẩn bị sẵn. Mock còn kiểm tra nó có được gọi đúng cách không."
- q: '@Transactional trên test che giấu lỗi gì?'
  a: "Test rollback nên không bao giờ commit. Vì vậy bạn không thấy lỗi chỉ xảy ra lúc commit, listener AFTER_COMMIT không chạy, và lazy loading vẫn chạy dù ngoài đời sẽ lỗi."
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

### 35.2 Năm loại đồ giả

| Loại | Là gì | Ví dụ |
| --- | --- | --- |
| **Dummy** | Chỉ để điền cho đủ tham số | `null` hoặc object rỗng |
| **Stub** | Luôn trả lời một kiểu | `when(repo.find(1)).thenReturn(user)` |
| **Mock** | Kiểm tra: **có được gọi không?** | `verify(email).send(...)` |
| **Fake** | Đơn giản, nhưng chạy thật | Repository trong bộ nhớ, H2 |
| **Spy** | Object thật, và bạn thấy được ai gọi nó |  |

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

- **Hai người cùng muốn ghế cuối.** Chạy N thread cùng lúc (`ExecutorService` + `CountDownLatch`) và kiểm tra **đúng 1 người được**.
- **Đếm số query** trong test, và bạn sẽ thấy N+1 (mục 10.2).

### 35.4 📊 Contract testing (microservice)

```
 Consumer (Booking) ──▶ định nghĩa "hợp đồng": tôi gọi POST /payments {amount} và mong nhận {id, status}
            │ publish contract
            ▼
 Provider (Payment) ──▶ CI chạy lại contract trên code thật: nếu đổi API làm vỡ hợp đồng ⇒ build ĐỎ trước khi deploy
 Công cụ: Pact, Spring Cloud Contract.  Thay cho việc dựng cả hệ thống để test end-to-end.
```

### 35.5 Có đủ nhanh và đủ bền không?

| Loại | Mục đích | Công cụ |
| --- | --- | --- |
| **Load test** | Chịu được tải dự kiến không? | JMeter, Gatling, k6 |
| **Stress test** | Điểm gãy ở đâu? | |
| **Soak test** | Chạy lâu có leak không? | (kết hợp JFR, mục 28) |
| **Chaos test** | Giết Redis/Kafka thử xem fallback có chạy | Chaos Monkey |

### 35.6 Cập nhật và mở rộng

**Testcontainers ngắn hơn với `@ServiceConnection`** (Spring Boot 3.1+). Không cần `@DynamicPropertySource` nữa:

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

**`@MockBean` giờ là `@MockitoBean`** (Spring Framework 6.2). Cái cũ bị đánh dấu deprecated ở Spring Boot 3.4 và bị xoá ở Spring Boot 4.

**Test đúng chỗ nguy hiểm:** nhiều thread cùng muốn một ghế. Cho chúng chờ ở `CountDownLatch`, thả ra cùng lúc, rồi kiểm tra đúng một cái được. Với hệ thống đặt chỗ, đây là test đáng giá nhất.
