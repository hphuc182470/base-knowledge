---
number: 42
title: "Spring khi chạy production"
part: B
core: "Viết code là nửa dễ. Nửa còn lại là kiểm tra đầu vào, lỗi rõ ràng, timeout, cache biết hết hạn và job không chạy hai lần."
ideas:
- "Mọi lời gọi sang hệ thống khác đều cần connect timeout **và** read timeout."
- "Một `@RestControllerAdvice` đổi mọi exception thành cùng một dạng lỗi cho cả API."
- "`@Cacheable` và `@Scheduled` có những bẫy chỉ lộ ra khi chạy nhiều hơn một instance."
- "Có virtual thread rồi thì code blocking bình thường đủ cho phần lớn service. WebFlux dành cho streaming và backpressure."
quiz:
- q: "Spring Boot đọc cấu hình theo thứ tự nào?"
  a: "Từ yếu đến mạnh: `application.yml` trong jar, file theo profile, file nằm ngoài jar, biến môi trường, Java system property, tham số dòng lệnh. Cái sau thắng."
- q: "Ứng dụng 3 instance gửi cùng một báo cáo ba lần. Vì sao, sửa thế nào?"
  a: "`@Scheduled` chạy ở mọi instance. Dùng khoá chung (ShedLock), Kubernetes CronJob, hoặc bảng job với `FOR UPDATE SKIP LOCKED`. Job vẫn phải idempotent, vì khoá có thể hết hạn."
- q: "Vì sao lời gọi ra ngoài nào cũng phải có timeout?"
  a: "Không có timeout thì đối tác chậm sẽ giữ hết thread và connection của bạn, tới khi chính service của bạn cũng không trả lời nữa. Sự cố lan ra."
- q: "Khi nào WebFlux đáng dùng?"
  a: "Khi cần stream dữ liệu, cần backpressure, hoặc cả đường đi đã non-blocking. Với request–response thông thường và database qua JDBC, MVC cùng virtual thread đơn giản hơn và vẫn chịu tải tốt."
sources:
- title: 'Spring Framework: Error Responses'
  url: https://docs.spring.io/spring-framework/reference/web/webmvc/mvc-ann-rest-exceptions.html
- title: 'Spring Boot: Externalized Configuration'
  url: https://docs.spring.io/spring-boot/reference/features/external-config.html
- title: 'Spring Boot: Task Execution and Scheduling'
  url: https://docs.spring.io/spring-boot/reference/features/task-execution-and-scheduling.html
- title: 'Spring Framework: Caching annotations'
  url: https://docs.spring.io/spring-framework/reference/integration/cache/annotations.html
- title: 'ShedLock'
  url: https://github.com/lukas-krecan/ShedLock
---

### 42.1 Kiểm tra ngay ở cửa, trả lỗi theo một dạng duy nhất

```java
public record CreateBooking(
        @NotNull Long flightId,
        @NotBlank @Size(max = 4) String seat,
        @NotNull @Positive BigDecimal amount) {}

@RestController
class BookingController {
    @PostMapping("/bookings")
    @ResponseStatus(HttpStatus.CREATED)
    CreateBooking create(@Valid @RequestBody CreateBooking req) {
        return req;
    }
}
```

```java
class SeatTakenException extends RuntimeException {
    SeatTakenException(String seat) { super("Ghế " + seat + " đã có người giữ"); }
}

@RestControllerAdvice
class ApiErrors extends ResponseEntityExceptionHandler {       // lo luôn các exception của Spring

    @ExceptionHandler(SeatTakenException.class)
    ProblemDetail seatTaken(SeatTakenException e) {
        ProblemDetail p = ProblemDetail.forStatusAndDetail(HttpStatus.CONFLICT, e.getMessage());
        p.setTitle("Ghế đã bị giữ");
        p.setProperty("code", "SEAT_TAKEN");                   // client dựa vào mã này, không dựa vào câu chữ
        return p;
    }

    @ExceptionHandler(Exception.class)
    ProblemDetail unexpected(Exception e) {
        logger.error("Unexpected error", e);                   // chi tiết chỉ nằm trong log
        return ProblemDetail.forStatusAndDetail(HttpStatus.INTERNAL_SERVER_ERROR, "Có lỗi xảy ra");
    }
}
```

- Annotation validation chỉ kiểm tra **hình dạng** dữ liệu. Luật nghiệp vụ ("ghế còn trống") nằm trong service, và chốt chặn cuối là ràng buộc trong database.
- Object lồng bên trong thì phải đặt `@Valid` ở cả field đó, nếu không nội dung bên trong không được kiểm tra.
- Không bao giờ gửi stack trace hay SQL cho client.
- ⚠️ Handler cho `Exception` bắt luôn `AccessDeniedException` do `@PreAuthorize` ném ra, nên client nhận 500 thay vì 403. Thêm một handler ném lại lỗi đó để Spring Security trả lời đúng.

### 42.2 Cấu hình và bí mật

```
yếu ── ────────────────────────────────────────────────────────────▶ mạnh
application.yml → application-prod.yml → file ngoài jar → biến môi trường → -Dkey → --key=value
```

Biến môi trường `BOOKING_HOLD_MINUTES=15` sẽ đặt `booking.hold-minutes`.

```java
@Validated
@ConfigurationProperties("booking")
public record BookingProperties(
        @Positive int holdMinutes,
        @NotNull Duration paymentTimeout) {}
```

- Gom cấu hình vào một object có kiểu thì nó được kiểm tra **lúc khởi động**. Giá trị sai sẽ chặn lần deploy, thay vì hỏng lúc 2 giờ sáng.
- Không để bí mật trong Git, kể cả repo "riêng tư". Lấy từ Vault, AWS Secrets Manager hoặc Kubernetes Secret (32.5).
- Profile dùng cho **môi trường** (`prod`, `test`), không dùng cho tính năng nghiệp vụ.

### 42.3 Gọi service khác

```java
@Bean
RestClient paymentClient(RestClient.Builder builder) {
    var http = HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(1)).build();
    var factory = new JdkClientHttpRequestFactory(http);
    factory.setReadTimeout(Duration.ofSeconds(3));
    return builder.baseUrl("https://payment.internal").requestFactory(factory).build();
}
```

1. **Timeout** trước tiên. Đặt cả connect lẫn read.
2. **Retry** chỉ với lỗi có thể tự hết, chỉ với lời gọi an toàn hoặc idempotent, có backoff và jitter (15.14).
3. **Circuit breaker** khi bên kia hỏng lâu hơn (15.13).
4. Cộng trường hợp xấu nhất: 3 lần × 3 giây = 9 giây, lâu hơn mức phần lớn gateway chịu chờ.
5. Không bao giờ gọi bên trong transaction của database: connection bị giữ suốt thời gian đó (9.13).

### 42.4 `@Cacheable` và các bẫy

```java
@Cacheable(cacheNames = "airports", key = "#code", sync = true)
public Airport byCode(String code) { return repository.load(code); }

@CacheEvict(cacheNames = "airports", key = "#airport.code()")
public void update(Airport airport) { repository.save(airport); }
```

| Bẫy | Cách xử lý |
| --- | --- |
| Gọi trong cùng class thì không được cache | Chuyển method sang bean khác (9.1) |
| Map mặc định trong bộ nhớ không hết hạn, không giới hạn | Dùng Caffeine hoặc Redis, có TTL và kích thước tối đa |
| Mỗi instance có cache riêng | Chấp nhận TTL ngắn, hoặc dùng Redis |
| Cache trong bộ nhớ trả về object sửa được | Nơi khác có thể sửa mất. Trả về record |
| `@CacheEvict` chạy trước khi transaction commit | Request khác có thể đưa giá trị cũ vào lại. Xoá cache sau khi commit (9.13) |
| Nhiều thread cùng nạp một key | `sync = true` giới hạn còn một thread **mỗi instance**, nếu loại cache hỗ trợ (14.5) |

### 42.5 Job định kỳ khi có nhiều instance

`@Scheduled` chạy ở **mọi** instance, và mặc định mọi job dùng chung **một thread**, nên job chậm làm trễ job khác (`spring.task.scheduling.pool.size`).

```java
@Scheduled(cron = "0 */5 * * * *", zone = "Asia/Ho_Chi_Minh")
@SchedulerLock(name = "releaseExpiredSeats", lockAtMostFor = "4m", lockAtLeastFor = "30s")
public void releaseExpiredSeats() {
    // UPDATE seat SET status = 'AVAILABLE' WHERE status = 'RESERVED' AND expires_at < now()
}
```

- ShedLock đảm bảo mỗi lúc chỉ tối đa một instance chạy job. Các instance khác **bỏ qua** lượt đó, không đứng chờ.
- `lockAtMostFor` nhả khoá nếu máy chết. Đặt dài hơn thời gian job thường chạy: nếu job chạy quá mức đó, bản thứ hai có thể khởi động. Vì vậy job vẫn phải **idempotent**.
- Ghi rõ múi giờ trong `cron`.

### 42.6 Job xử lý số lượng lớn

Xử lý 5 triệu dòng trong một transaction sẽ giữ khoá, tốn bộ nhớ và gặp lỗi là làm lại từ đầu. Hãy làm theo **lô**:

```
đọc 1.000 dòng (id > id cuối) → xử lý → ghi → commit → nhớ id cuối
       ▲                                                            │
       └────────────────── lặp tới khi hết ────────────┘
lỗi ở dòng 3.200.500? → chạy tiếp từ lô đã commit gần nhất, không phải từ 0
```

**Spring Batch** cho sẵn những thứ này: reader, processor, writer, chạy tiếp, bỏ qua và thử lại, trạng thái lưu trong bảng. Chỉ một job nhỏ thì vòng lặp với keyset pagination (12.16) là đủ.

### 42.7 MVC với virtual thread hay WebFlux?

| | MVC + virtual thread | WebFlux |
| --- | --- | --- |
| Kiểu code | Bình thường, từ trên xuống | Chuỗi `Mono` / `Flux` |
| Lúc chờ I/O | Một virtual thread đứng chờ, rất rẻ | Không thread nào đứng chờ |
| JDBC / JPA | Dùng được | Chặn event loop; phải dùng R2DBC |
| Backpressure, streaming | Hạn chế | Có sẵn |
| Gỡ lỗi | Stack trace bình thường | Khó hơn |

⚠️ Không bao giờ blocking trong WebFlux (`Thread.sleep`, JDBC, `.block()`): chỉ vài thread event loop phục vụ tất cả, nên một thread bị chặn là nhiều người dùng bị dừng. Với virtual thread, giới hạn chuyển sang **connection pool**, nên vẫn phải chặn số lời gọi sang đối tác yếu (4.11).

### 42.8 Actuator

- `/actuator/health/liveness` và `/actuator/health/readiness` dành cho Kubernetes (33.4). **Không** đưa database vào liveness.
- Mặc định chỉ `health` được mở qua HTTP. Mở thêm theo tên (`management.endpoints.web.exposure.include=health,prometheus`), trên một cổng nội bộ riêng.
- ⚠️ `env`, `heapdump` và `loggers` có thể lộ bí mật hoặc thay đổi ứng dụng đang chạy. Không bao giờ để công khai.

### 42.9 Danh sách kiểm tra trước khi lên production

- Mọi lời gọi ra ngoài có timeout, mọi pool và hàng đợi có giới hạn
- Có health probe, graceful shutdown, giới hạn bộ nhớ (1.7, 33.4)
- Log dạng JSON có `traceId`, không có mật khẩu, token hay số thẻ
- Có metric và ít nhất một cảnh báo về điều người dùng cảm nhận được (49.5)
- Migration chạy được với cả phiên bản cũ (40.11)
- Có cách rollback đã thử
