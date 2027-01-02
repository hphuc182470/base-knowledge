---
number: 8
title: IoC, DI, Bean, Scope, Lifecycle
core: Spring tạo và nối các object hộ bạn. Hiểu được vòng đời bean và proxy thì giải thích được gần hết "phép màu" của Spring.
ideas:
- '**IoC** là nguyên lý, **DI** là cách làm, **bean** là object do container quản lý.'
- '**Constructor injection** là mặc định nên dùng: field `final`, dễ test, lộ sớm vòng phụ thuộc.'
- Bean mặc định là **singleton** dùng chung cho mọi request, nên **không được giữ state** của request.
- '`@Transactional`, `@Async`, `@Cacheable` chạy nhờ **proxy**, gắn vào ở cuối quá trình tạo bean.'
quiz:
- q: App Spring Boot 3 có vòng A ↔ B bằng field injection thì sao?
  a: Không start được. Từ Boot 2.6, circular reference bị cấm mặc định. Nên tách logic chung ra bean thứ ba thay vì bật lại cờ cho phép.
- q: Tiêm prototype bean vào singleton thì có được instance mới mỗi lần gọi không?
  a: Không. Tiêm chỉ diễn ra một lần. Dùng ObjectProvider.getObject() hoặc @Lookup.
- q: '@Component và @Bean khác nhau thế nào?'
  a: '@Component đặt lên class của bạn để Spring tự quét. @Bean đặt lên method trong @Configuration, hợp với class của thư viện hoặc cần logic khởi tạo.'
- q: Filter và Interceptor khác nhau ở đâu?
  a: Filter thuộc Servlet, chạy trước DispatcherServlet và thấy mọi request. Interceptor thuộc Spring MVC, chạy quanh controller và biết handler nào được gọi.
sources:
- title: 'Spring Framework: Bean lifecycle'
  url: https://docs.spring.io/spring-framework/reference/core/beans/factory-nature.html
- title: Spring Boot 4.0 Release Notes
  url: https://github.com/spring-projects/spring-boot/wiki/Spring-Boot-4.0-Release-Notes
- title: 'Spring Framework: Resilience'
  url: https://docs.spring.io/spring-framework/reference/core/resilience.html
- title: 'Spring Framework: REST Clients'
  url: https://docs.spring.io/spring-framework/reference/integration/rest-clients.html
---

### 8.1 IoC & DI

**IoC (Inversion of Control – Đảo ngược quyền điều khiển):** thay vì code của bạn tự `new` và quản lý object, bạn **giao quyền đó cho container** (Spring).
**DI (Dependency Injection – Tiêm phụ thuộc):** là **kỹ thuật** để IoC hiện thực: container **tiêm** các dependency vào object (qua constructor / field / setter).

💡 **Ví von:** thay vì tự đi chợ, nấu cơm (tự `new`), bạn đặt cơm hộp — nhà hàng (container) giao tận nơi (tiêm).

🧪 **Không dùng DI vs dùng DI:**

```java
// ❌ Tự new → gắn chặt, khó test
class OrderService { private final OrderRepo repo = new MySqlOrderRepo(); }

// ✅ Constructor injection
@Service
class OrderService {
    private final OrderRepo repo;
    OrderService(OrderRepo repo) { this.repo = repo; }   // Spring tự tiêm
}
```

**Ba cách tiêm:**

| Cách | Cú pháp | Đánh giá |
| --- | --- | --- |
| **Constructor** | tham số constructor | ✅**Khuyến nghị** |
| Setter | `@Autowired` trên setter | dùng cho dependency tuỳ chọn |
| Field | `@Autowired` trên field | ❌ nên tránh |

✅ **Vì sao constructor injection tốt nhất:**

- Field có thể **`final`** → bất biến, object luôn **hoàn chỉnh** sau khi tạo.
- **Dễ mock khi test**: `new OrderService(mockRepo)`, không cần Spring.
- **Phát hiện circular dependency ngay lúc start** (xem 8.2).

❌ **Field injection:** không `final`; có khoảnh khắc dependency là `null`; khó test (phải dùng reflection / Spring để set).

### 8.2 Circular dependency (A → B → C → A)

**Là gì:** A cần B, B cần C, C lại cần A → vòng tròn, không ai tạo được trước.

**Sự thật cần nhớ:** mặc định mọi **singleton** được khởi tạo **eager lúc startup** (cả constructor lẫn field injection) — **không phải** "tới khi dùng mới tạo".

**Hành vi theo cách tiêm:**

- **Constructor injection:** không có điểm bắt đầu hợp lệ (muốn tạo A phải có B có sẵn…) → `BeanCurrentlyInCreationException` **ngay lúc start**. → Lỗi lộ sớm, rõ ràng. ✅
- **Field/setter injection:** Spring Framework có **three-level cache (early reference)**: tạo object trống trước, lưu "tham chiếu sớm" rồi mới tiêm field sau → về kỹ thuật vòng lặp **gỡ được**, nhưng **che giấu thiết kế xấu**. ❌
- ⚠️ **Spring Boot 2.6+ cấm mặc định:** dù dùng field injection, app vẫn **không start được** khi có vòng. Chỉ chạy lại nếu cố ý bật `spring.main.allow-circular-references=true`.

⚠️ **Bug khi "né" bằng field injection:**

1. **NPE ẩn trong `@PostConstruct`:** lúc đó dependency kia có thể chưa được tiêm xong.
2. **Prototype bean thì không cứu được:** early reference chỉ có cho singleton, vòng giữa các prototype luôn ném `BeanCurrentlyInCreationException`.
3. **Khó unit test:** phải mock cả chuỗi.
4. **Khó maintain**, dễ thành vòng gọi vô hạn thật (A gọi B gọi C gọi A…).

**Fix bằng `@Lazy`:**

```java
public ServiceC(@Lazy ServiceA a) { this.a = a; }
```

Cơ chế: Spring tạo một **proxy rỗng** của A (CGLIB, hoặc JDK proxy nếu kiểu tiêm là interface) và tiêm vào C. C được tạo xong với proxy → **vòng lặp bị phá**. Khi method được gọi **lần đầu**, proxy mới đi lấy bean A **thật** (lúc này đã hoàn chỉnh) rồi forward.
Chuỗi gọi: **C → proxy A → A thật**.

⚠️ Đây chỉ là **chữa cháy**. **Giải pháp đúng là refactor:**

- gộp lại nếu 2 bean thực chất là 1 trách nhiệm;
- tách **service chung thứ 4** chứa phần cả hai cùng cần;
- dùng **event-driven** (A phát event, B lắng nghe) để bỏ phụ thuộc trực tiếp.

🎤 **Câu trả lời mẫu:** "Constructor injection phát hiện circular dependency ngay lúc start. Em dùng @Lazy để tạm xử lý nhưng ưu tiên refactor: tách service chung hoặc dùng event để loại bỏ vòng phụ thuộc."

### 8.3 Bean Lifecycle

```
1. Instantiation            (gọi constructor)
2. Populate properties      (field/setter injection)
3. *Aware callbacks         (BeanNameAware, ApplicationContextAware…)
4. BeanPostProcessor.before
5. @PostConstruct / afterPropertiesSet / init-method   ← dependency đã đủ
6. BeanPostProcessor.after  ← NƠI AOP TẠO PROXY
7. Sẵn sàng sử dụng
8. Shutdown: @PreDestroy / destroy()
```

**Điểm cần nhớ:**

- Ở **bước 1 (constructor)**, dependency kiểu field **chưa** được tiêm → đừng dùng chúng trong constructor; hãy dùng `@PostConstruct` (bước 5) nếu cần khởi tạo dựa trên dependency.
- Bước 6 là lý do proxy (`@Transactional`, `@Async`…) được tạo **sau** khi bean hoàn chỉnh — bean bạn nhận được từ container thường là **proxy**, không phải object gốc.

🧪 **Ví dụ:**

```java
@Component
class CacheWarmer {
    @Autowired Repo repo;
    CacheWarmer() { repo.findAll(); }        // ❌ NPE: repo chưa được tiêm
    @PostConstruct void init() { repo.findAll(); }   // ✅ lúc này repo đã có
    @PreDestroy void cleanup() { /* đóng tài nguyên */ }
}
```

### 8.4 Scope

| Scope | Ý nghĩa | Ghi chú |
| --- | --- | --- |
| **singleton** (mặc định) | 1 instance cho toàn container | Nên **stateless/immutable**; có mutable state → **race condition** |
| **prototype** | Mỗi lần yêu cầu tạo 1 instance **mới** | Spring **không** gọi `@PreDestroy` |
| **request** (web) | 1 instance mỗi HTTP request | |
| **session** (web) | 1 instance mỗi HTTP session | |
| **application** | Gần như singleton nhưng gắn với `ServletContext` | Hiếm dùng (chỉ khi nhiều ApplicationContext trong 1 ServletContext) |

🧪 **Singleton có state → bug:**

```java
@Service class ReportService {
    private List<String> rows = new ArrayList<>();     // ❌ dùng chung cho mọi request!
    List<String> build() { rows.clear(); ...; return rows; }   // request này xoá dữ liệu request kia
}
```

**Inject request/session scope vào singleton** phải dùng `proxyMode = TARGET_CLASS`:

```java
@Component @Scope(value="request", proxyMode = ScopedProxyMode.TARGET_CLASS)
class RequestContext {...}
```

Lý do: singleton chỉ được tạo 1 lần nhưng request-scope thì mỗi request 1 cái. **Proxy** được tiêm vào singleton và mỗi lần gọi sẽ **tự resolve đúng instance** của request hiện tại thông qua `RequestContextHolder` (dựa trên ThreadLocal).

⚠️ **Nhầm lẫn khi phỏng vấn:** `@ApplicationScoped` là của **CDI/Quarkus** (≈ singleton của Spring). CDI còn có `@RequestScoped`, `@SessionScoped`, `@Dependent` (≈ prototype nhưng gắn vòng đời với bean cha).
🎤 Khi phỏng vấn Spring, phải nói rõ tương đương `@Scope("singleton")`.

### 8.5 Auto-configuration

**Cơ chế:** `@SpringBootApplication` gồm `@EnableAutoConfiguration`. Spring đọc file `META-INF/spring/...AutoConfiguration.imports` (bản cũ: `spring.factories`) liệt kê các class cấu hình sẵn; mỗi class có các điều kiện `@Conditional*`:

| Annotation | Bật khi |
| --- | --- |
| `@ConditionalOnClass` | Có thư viện trong classpath |
| `@ConditionalOnMissingBean` | **Bạn chưa tự định nghĩa** bean đó → đây là **cơ chế để bạn override** |
| `@ConditionalOnProperty` | Property cấu hình có giá trị yêu cầu |
| `@ConditionalOnBean` | (ngược lại) chỉ tạo nếu **đã có** bean khác |

🧪 **Ví dụ `DataSourceAutoConfiguration`:** thấy `HikariCP` trong classpath → dùng Hikari; không có thì thử Tomcat pool → rồi DBCP2 → rồi Oracle UCP (**fallback chain**). Nếu **bạn tự khai báo `@Bean DataSource`** thì nhờ `@ConditionalOnMissingBean`, Spring Boot **tự lùi** và dùng của bạn.

**Tự viết auto-config (cho thư viện dùng chung của team):**

1. Tạo class `@AutoConfiguration` với các `@Bean` có điều kiện.
2. Đăng ký tên class trong file `META-INF/spring/org.springframework.boot.autoconfigure.AutoConfiguration.imports`.

### 8.6 Nhiều implementation của 1 interface

Nếu có 2 bean cùng implement `PaymentGateway` mà bạn chỉ inject `PaymentGateway` → `NoUniqueBeanDefinitionException`.

**5 cách chọn:**

1. **`@Primary`** trên 1 implementation → ưu tiên mặc định (chỉ 1 cái được đánh dấu).
2. **`@Qualifier("tên")`** tại điểm inject → **ghi đè** `@Primary`.
3. Đặt **tên biến trùng tên bean** (dễ vỡ khi refactor đổi tên; cần compile với cờ `-parameters`, plugin của Spring Boot đã bật sẵn).
4. Inject **`List<I>` / `Map<String,I>`** để chọn động theo runtime.
5. Dùng cách 4 để làm **Strategy pattern** (đúng tinh thần Open/Closed): tạo một interface chung, Spring tiêm mọi implementation vào `Map`, code **của bạn** chọn implementation theo giá trị trong request. Thêm loại mới chỉ cần thêm class, không phải sửa `if-else`/`switch`.

🧪 **Ví dụ chọn động (strategy):**

```java
@Service("stripe") class StripeGateway implements PaymentGateway {...}
@Service("paypal") class PaypalGateway implements PaymentGateway {...}

@Service class PaymentRouter {
    private final Map<String, PaymentGateway> gateways;       // Spring tiêm: {"stripe": ..., "paypal": ...}
    PaymentRouter(Map<String, PaymentGateway> gateways) { this.gateways = gateways; }
    PaymentResult pay(String provider, ...) { return gateways.get(provider).charge(...); }
}
```

### 8.7 `@Component` / `@Service` / `@Repository`

Cả 3 đều là `@Component` (meta-annotation). Khác biệt:

- **`@Repository`:** có **exception translation** — đổi `SQLException` / exception riêng của Hibernate thành `DataAccessException` **thống nhất**, để tầng trên không phụ thuộc công nghệ DB.
- **`@Service`:** chỉ mang ý nghĩa **semantic** (gợi ý "đây là tầng nghiệp vụ"), hiện chưa có hành vi riêng.
- (`@Controller` / `@RestController` cũng là `@Component` với vai trò web.)

### 8.8 📊 Sơ đồ Spring IoC Container

**Ba khái niệm IoC, DI và Bean liên quan thế nào?**

| Khái niệm | Là gì | Vai trò |
| --- | --- | --- |
| **IoC** (Inversion of Control) | Một nguyên lý thiết kế | Đảo ngược quyền kiểm soát: framework tạo và quản lý object thay cho bạn |
| **DI** (Dependency Injection) | Một kỹ thuật để hiện thực IoC | Framework "tiêm" (inject) dependency vào object cần nó |
| **Bean** | Một object do Spring container quản lý | Đối tượng cụ thể được IoC/DI tạo, lưu giữ và cấp phát |

Gói gọn: IoC là ý tưởng, DI là cách làm, Bean là thứ được quản lý. Nơi chứa và quản lý các bean gọi là IoC Container (ApplicationContext).

**Khi ứng dụng khởi động:** Spring quét các bean được khai báo → đăng ký một `BeanDefinition` cho mỗi bean → tạo bean trong container → tiêm (DI) chúng vào những class cần dùng. Các class nhờ vậy không phụ thuộc vào cách tạo ra nhau.

**Vì sao mặc định là singleton?** Phần lớn bean (service, repository, controller, config) chỉ giữ **dependency**, không giữ dữ liệu riêng của từng request, nên một instance dùng chung cho mọi thread là an toàn và đủ. Tạo mới cho mỗi request chỉ sinh ra nhiều bản giống hệt nhau, tốn CPU, bộ nhớ và GC mà không được lợi gì.

```
                   ┌──────────────── ApplicationContext (container) ────────────────┐
 Cấu hình          │  BeanDefinition: "OrderService cần OrderRepo, scope singleton" │
 @Component        │          │                                                     │
 @Bean      ─────▶ │          ▼  tạo + tiêm                                         │
 @Configuration    │  ┌─────────────┐   ┌─────────────┐   ┌──────────────┐          │
                   │  │ OrderService│──▶│ OrderRepo   │──▶│ DataSource   │          │
                   │  └─────────────┘   └─────────────┘   └──────────────┘          │
                   │       (các bean singleton nằm trong "kho" của container)       │
                   └────────────────────────────────────────────────────────────────┘
 Code của bạn KHÔNG new; chỉ khai báo "tôi cần gì", container lo phần còn lại.
```

### 8.9 📊 Sơ đồ vòng đời bean (flowchart)

```
 constructor ─▶ tiêm dependency ─▶ *Aware ─▶ BPP.before ─▶ @PostConstruct/init
                                                                │
                                   ┌────────────────────────────┘
                                   ▼
                     BPP.after  (AOP tạo PROXY ở đây ─▶ bean "thật" bị bọc)
                                   │
                                   ▼
                          ✅ SẴN SÀNG SỬ DỤNG  (app chạy...)
                                   │  (tắt app)
                                   ▼
                       @PreDestroy / destroy()  ─▶  bean bị huỷ
```

### 8.10 📊 Sơ đồ three-level cache (vì sao field injection "né" được vòng tròn)

```
Tạo A (cần B), tạo B (cần A):
 1. new A (chưa tiêm gì)  ─▶ đặt "tham chiếu sớm" của A vào cache cấp 3
 2. tiêm B vào A  ─▶ phải tạo B
 3.   new B ─▶ tiêm A vào B: lấy "tham chiếu sớm" của A từ cache ✔ (A chưa hoàn chỉnh!)
 4.   B hoàn chỉnh
 5. A nhận B, hoàn chỉnh
 → chạy được nhưng B đang giữ một A DỞ DANG  ⇒ nguồn gốc của NPE/bug khó đoán
Constructor injection: không "new A rỗng" được trước ⇒ ném BeanCurrentlyInCreationException ngay.
```

### 8.11 📊 Spring MVC: một request đi qua những gì

```
Client ─▶ [Servlet Filter chain (Security, CORS, logging)]
            ─▶ DispatcherServlet
                  ─▶ HandlerMapping       (URL nào → Controller method nào?)
                  ─▶ [Interceptor.preHandle]
                  ─▶ Controller method    (gọi Service → Repository → DB)
                  ─▶ HttpMessageConverter (object → JSON, với @ResponseBody / ResponseEntity)
                  ─▶ [Interceptor.postHandle]   ← lúc này JSON ĐÃ ghi ra response
                  ─▶ [Interceptor.afterCompletion]
            ◀─ Response
Lỗi ném ra ở Controller/Service ─▶ @ControllerAdvice + @ExceptionHandler ─▶ response lỗi chuẩn hoá
```

- **Filter** (tầng Servlet, chạy trước DispatcherServlet, thấy mọi request) vs **Interceptor** (tầng Spring MVC, biết Controller nào sắp chạy).

🧪 **Xử lý lỗi tập trung:**

```java
@RestControllerAdvice
class GlobalHandler {
    @ExceptionHandler(OutOfStockException.class)
    ResponseEntity<ProblemDetail> handle(OutOfStockException e) {
        return ResponseEntity.status(409).body(ProblemDetail.forStatusAndDetail(HttpStatus.CONFLICT, e.getMessage()));
    }
}
```

### 8.12 Mở rộng: cấu hình hay dùng trong Spring Boot

| Công cụ | Dùng để |
| --- | --- |
| `@Configuration` + `@Bean` | Khai báo bean thủ công (thư viện bên thứ 3) |
| `@ConfigurationProperties(prefix="app")` | Gom property thành object có kiểu, validate được |
| `@Profile("prod")` / `application-prod.yml` | Cấu hình theo môi trường |
| `@Value("${x}")` | Lấy 1 giá trị đơn lẻ |
| `@Valid` + `@NotNull`/`@Size`… | Validate request body |
| Actuator (`/actuator/health`) | Health check, metrics |

### 8.13 📊 Thứ tự ưu tiên khi chọn bean (khi có nhiều implementation)

```
inject PaymentGateway ?
   ├─ có @Qualifier("x") tại điểm inject? ─▶ dùng bean "x"        (cao nhất)
   ├─ có đúng 1 bean @Primary?          ─▶ dùng bean đó
   ├─ tên biến trùng tên bean?          ─▶ dùng bean đó
   └─ không gì cả                       ─▶ NoUniqueBeanDefinitionException
```

### 8.14 Cập nhật và mở rộng

**Spring Boot 4 và Spring Framework 7 (11/2025)**, những điểm hay được hỏi khi nâng cấp:

- **Jackson 3** là mặc định: package đổi từ `com.fasterxml.jackson` sang `tools.jackson` (riêng annotation giữ chỗ cũ).
- Có sẵn `@Retryable` và `@ConcurrencyLimit` trong lõi Spring, không bắt buộc thêm Spring Retry. Phải bật bằng `@EnableResilientMethods` trên class `@Configuration`, quên là annotation không có tác dụng.
- Hỗ trợ **API versioning** qua `spring.mvc.apiversion.*` (MVC) hoặc `spring.webflux.apiversion.*` (WebFlux).
- **HTTP Service Clients**: khai báo interface, Spring tự tạo client.
- `RestTemplate` bị đánh dấu **deprecated** từ Spring Framework **7.1** và dự kiến gỡ ở 8.0; code mới dùng `RestClient`.

**Thứ tự callback khi khởi tạo:** `@PostConstruct` → `afterPropertiesSet()` → `initMethod`.

**`@Fallback` (Spring 6.2)** ngược với `@Primary`: bean chỉ được chọn khi không còn ứng viên nào khác.
