---
number: 8
title: IoC, DI, Bean, Scope, Lifecycle
core: "Spring tạo object và nối chúng lại cho bạn. Hiểu bean sinh ra thế nào và proxy làm gì, thì phần lớn \"phép thuật\" của Spring không còn là phép thuật."
ideas:
- "**IoC** là ý tưởng: framework nắm quyền điều khiển. **DI** là cách làm. **Bean** là object được Spring trông coi."
- "Hãy dùng **constructor injection**. Field đặt `final` được, test dễ, và phụ thuộc vòng lộ ra ngay lúc khởi động."
- "Bean mặc định là **singleton**: một object cho mọi request. Vì vậy **đừng bao giờ giữ dữ liệu của một request trong đó**."
- "`@Transactional`, `@Async` và `@Cacheable` chạy nhờ **proxy**: một lớp vỏ Spring bọc quanh bean ở bước cuối."
quiz:
- q: App Spring Boot 3 có vòng A ↔ B bằng field injection thì sao?
  a: "App không khởi động. Từ Boot 2.6, phụ thuộc vòng bị cấm. Hãy chuyển phần code chung sang bean thứ ba. Đừng chỉ bật lại cách cũ."
- q: Tiêm prototype bean vào singleton thì có được instance mới mỗi lần gọi không?
  a: "Không. Spring chỉ inject một lần. Dùng ObjectProvider.getObject() hoặc @Lookup."
- q: '@Component và @Bean khác nhau thế nào?'
  a: "@Component đặt trên class của bạn, Spring tự tìm ra. @Bean đặt trên một hàm trong class @Configuration. Dùng @Bean cho class của thư viện, hoặc khi cần viết code để dựng."
- q: Filter và Interceptor khác nhau ở đâu?
  a: "Filter chạy trước, trước cả Spring MVC, và thấy mọi request. Interceptor chạy bên trong Spring MVC, quanh controller, và biết hàm nào sắp được gọi."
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

**IoC (Inversion of Control):** bình thường code của bạn tự gọi `new` và quản lý object. Với IoC, bạn **giao việc đó cho container** (Spring).
**DI (Dependency Injection):** **cách làm** việc đó. Spring đưa cho object của bạn những thứ nó cần, qua constructor, setter hoặc field.

💡 **Hãy nghĩ tới bữa tối.** Bạn có thể tự đi chợ và nấu (gọi `new`). Hoặc bạn đặt món, và nhà hàng (container) giao tận cửa (injection).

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

- Field đặt được **`final`**. Chúng không bao giờ đổi, và object **đầy đủ** ngay từ đầu.
- **Dễ test:** `new OrderService(mockRepo)`. Không cần Spring.
- **Phụ thuộc vòng lộ ra ngay khi app khởi động** (xem 8.2).

❌ **Field injection:** field không đặt `final` được. Có một lúc nó là `null`. Và khi test bạn phải dùng reflection hoặc Spring để gán.

### 8.2 Circular dependency (A → B → C → A)

**Là gì:** A cần B, B cần C, C lại cần A. Thành một vòng tròn, nên không ai được tạo trước.

**Nhớ:** mặc định Spring tạo mọi **singleton lúc app khởi động**, **không phải** lúc dùng lần đầu. Đúng với cả constructor lẫn field injection.

**Chuyện gì xảy ra tuỳ vào cách inject:**

- **Constructor:** muốn tạo A phải có B hoàn chỉnh, rồi cứ thế. Không ai bắt đầu được. Bạn gặp `BeanCurrentlyInCreationException` **ngay lúc khởi động**. Sớm và rõ ràng. ✅
- **Field hoặc setter:** Spring tạo object rỗng trước, cho người khác thấy sớm (**early reference**, cất trong **cache ba tầng**), rồi điền sau. Nên vòng tròn **vẫn chạy được**, nhưng nó **che đi một thiết kế dở**. ❌
- ⚠️ **Từ Spring Boot 2.6, chuyện này bị cấm:** có vòng tròn là app **không khởi động**, kể cả với field injection. Chỉ chạy khi bạn đặt `spring.main.allow-circular-references=true`.

⚠️ **Giấu vòng tròn bằng field injection thì gặp các bug này:**

1. **NullPointerException trong `@PostConstruct`:** bean kia có thể chưa được điền xong.
2. **Với bean prototype thì không bao giờ chạy.** Early reference chỉ có cho singleton, nên luôn gặp `BeanCurrentlyInCreationException`.
3. **Khó test:** phải mock cả chuỗi.
4. **Khó bảo trì:** một ngày nào đó A gọi B, B gọi C, C gọi A, và không bao giờ dừng.

**Cách chữa nhanh, `@Lazy`:**

```java
public ServiceC(@Lazy ServiceA a) { this.a = a; }
```

Cách chạy: Spring đưa cho C một **người đóng thế** của A, là proxy rỗng (tạo bằng CGLIB, hoặc JDK proxy nếu là interface). Nhờ vậy C hoàn thành được, và **vòng tròn bị phá**. Lần **đầu** bạn gọi hàm, proxy lấy A **thật**, lúc này đã xong, rồi chuyển lời gọi tới đó.
Đường đi của lời gọi: **C → proxy của A → A thật**.

⚠️ Đây chỉ là **sơ cứu**. **Chữa tận gốc là đổi thiết kế:**

- gộp 2 bean lại, nếu thật ra chúng làm một việc;
- chuyển phần dùng chung sang **service thứ tư**;
- dùng **sự kiện**: A phát sự kiện, B lắng nghe. Vậy là hai bên không cần nhau nữa.

🎤 **Trả lời mẫu:** "Với constructor injection, tôi thấy phụ thuộc vòng ngay lúc app khởi động. @Lazy giúp được tạm thời. Nhưng tôi muốn sửa thiết kế hơn: tách phần chung ra service riêng, hoặc dùng sự kiện."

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

- Ở **bước 1 (constructor)**, các field vẫn còn **trống**. Đừng dùng chúng ở đó. Đưa phần code ấy vào `@PostConstruct` (bước 5).
- Bước 6 cho thấy proxy (`@Transactional`, `@Async`…) được tạo **sau khi** bean đã xong. Vì vậy bean bạn nhận được thường là **proxy**, không phải object gốc.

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
| **singleton** (mặc định) | 1 object cho cả app | **Đừng giữ dữ liệu thay đổi** trong đó, không thì các thread làm lẫn lộn (**race condition**) |
| **prototype** | Mỗi lần xin là một object **mới** | Spring **không** gọi `@PreDestroy` |
| **request** (web) | 1 instance mỗi HTTP request | |
| **session** (web) | 1 instance mỗi HTTP session | |
| **application** | Gần như singleton, nhưng mỗi `ServletContext` một cái | Hiếm khi cần (chỉ khi có nhiều ApplicationContext trong 1 ServletContext) |

🧪 **Singleton mà ghi nhớ dữ liệu là bug:**

```java
@Service class ReportService {
    private List<String> rows = new ArrayList<>();     // ❌ dùng chung cho mọi request!
    List<String> build() { rows.clear(); ...; return rows; }   // request này xoá dữ liệu request kia
}
```

**Muốn đưa bean request hoặc session vào singleton**, cần `proxyMode = TARGET_CLASS`:

```java
@Component @Scope(value="request", proxyMode = ScopedProxyMode.TARGET_CLASS)
class RequestContext {...}
```

Vì sao? Singleton chỉ tạo một lần, còn mỗi request lại có một bean mới. Vì vậy Spring đặt **proxy** vào singleton. Mỗi lần gọi, proxy **tìm đúng bean của request hiện tại** (qua `RequestContextHolder`, dùng ThreadLocal).

⚠️ **Đừng nhầm khi phỏng vấn:** `@ApplicationScoped` là của **CDI/Quarkus**, tương đương singleton của Spring. CDI còn có `@RequestScoped`, `@SessionScoped` và `@Dependent` (giống prototype, nhưng sống theo bean cha).
🎤 Phỏng vấn về Spring thì nói đúng tên của Spring: `@Scope("singleton")`.

### 8.5 Auto-configuration

**Cách chạy:** `@SpringBootApplication` đã gồm `@EnableAutoConfiguration`. Spring đọc danh sách class cấu hình có sẵn trong `META-INF/spring/...AutoConfiguration.imports` (bản cũ: `spring.factories`). Mỗi class có điều kiện (`@Conditional*`) nói khi nào thì dùng:

| Annotation | Bật khi |
| --- | --- |
| `@ConditionalOnClass` | Thư viện có trong project |
| `@ConditionalOnMissingBean` | **Bạn chưa tự viết** bean đó. Nên muốn thay thì **chỉ cần tự viết** |
| `@ConditionalOnProperty` | Property cấu hình có giá trị yêu cầu |
| `@ConditionalOnBean` | Một bean khác **đã có sẵn** |

🧪 **Ví dụ, `DataSourceAutoConfiguration`:** có `HikariCP` không? Có thì dùng Hikari. Không thì thử Tomcat pool, rồi DBCP2, rồi Oracle UCP. Còn nếu **bạn tự viết `@Bean DataSource`**, Spring Boot **lùi lại** và dùng cái của bạn (`@ConditionalOnMissingBean`).

**Tự viết auto-config (cho thư viện dùng chung của team):**

1. Tạo class `@AutoConfiguration` với các `@Bean` có điều kiện.
2. Đăng ký tên class trong file `META-INF/spring/org.springframework.boot.autoconfigure.AutoConfiguration.imports`.

### 8.6 Nhiều implementation của 1 interface

Hai bean cùng implement `PaymentGateway`, và bạn xin một `PaymentGateway`. Spring không biết bạn muốn cái nào: `NoUniqueBeanDefinitionException`.

**5 cách chọn:**

1. **`@Primary`** trên một cái: "mặc định dùng cái này". Chỉ một cái được gắn.
2. **`@Qualifier("name")`** tại chỗ inject. Nó **mạnh hơn** `@Primary`.
3. **Đặt tên biến trùng tên bean.** Ai đó đổi tên là hỏng. (Còn cần tuỳ chọn biên dịch `-parameters`, Spring Boot đã bật sẵn.)
4. Xin **tất cả**: `List<I>` hoặc `Map<String,I>`. Rồi chọn lúc app đang chạy.
5. Dùng cách 4 để làm **Strategy pattern**. Spring bỏ mọi class vào một `Map`, và code **của bạn** chọn một cái theo giá trị trong request. Thêm loại mới chỉ cần viết class mới. Không phải sửa `if-else` hay `switch`.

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

Cả 3 đều là `@Component`. Khác nhau ở chỗ:

- **`@Repository`** còn **dịch lỗi**. Mỗi công nghệ database có lỗi riêng (`SQLException`, lỗi của Hibernate). Spring đổi tất cả về **một** họ, `DataAccessException`. Nhờ vậy service không cần biết bạn dùng database nào.
- **`@Service`** chỉ **nói cho người đọc** biết "đây là nghiệp vụ". Hiện nó không làm gì thêm.
- (`@Controller` / `@RestController` cũng là `@Component` với vai trò web.)

### 8.8 📊 Sơ đồ Spring IoC Container

**Ba khái niệm IoC, DI và Bean liên quan thế nào?**

| Khái niệm | Là gì | Vai trò |
| --- | --- | --- |
| **IoC** (Inversion of Control) | Ý tưởng | Framework tạo và quản lý object, không phải bạn |
| **DI** (Dependency Injection) | Cách thực hiện ý tưởng | Framework đưa cho mỗi object thứ nó cần |
| **Bean** | Object do Spring quản lý | Thứ có thật được tạo ra, giữ lại và phát đi |

Ngắn gọn: IoC là ý tưởng, DI là cách làm, bean là món đồ. Tất cả nằm trong IoC Container (ApplicationContext).

**Khi app khởi động:** Spring đi tìm các bean và ghi lại thông tin từng cái (`BeanDefinition`). Rồi nó tạo ra chúng, và đặt mỗi cái vào nơi cần. Nhờ vậy một class không cần biết class khác được tạo thế nào.

**Vì sao mọi người dùng chung một object (singleton)?** Đa số bean chỉ giữ **các bean khác**, không giữ dữ liệu của một request. Nên mọi thread dùng chung một object là an toàn. Tạo object mới cho mỗi request chỉ ra những bản y hệt nhau, tốn CPU, bộ nhớ và GC mà không được gì.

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

- **Filter** chạy trước DispatcherServlet và thấy mọi request. **Interceptor** chạy trong Spring MVC và biết Controller nào sắp chạy.

🧪 **Xử lý mọi lỗi ở một chỗ:**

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
| `@Configuration` + `@Bean` | Tự tạo bean (class của thư viện) |
| `@ConfigurationProperties(prefix="app")` | Gom cấu hình vào một object có kiểu, kiểm tra được |
| `@Profile("prod")` / `application-prod.yml` | Cấu hình riêng cho từng môi trường |
| `@Value("${x}")` | Lấy 1 giá trị đơn lẻ |
| `@Valid` + `@NotNull`/`@Size`… | Kiểm tra request body |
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

**Spring Boot 4 và Spring Framework 7 (tháng 11/2025).** Những thay đổi hay được hỏi:

- **Jackson 3** là mặc định. Tên package đổi từ `com.fasterxml.jackson` sang `tools.jackson`. Annotation vẫn ở chỗ cũ.
- `@Retryable` và `@ConcurrencyLimit` giờ có sẵn trong Spring. Không cần thêm Spring Retry nữa. Bật bằng `@EnableResilientMethods` trên class `@Configuration`. Không có nó thì hai annotation này không làm gì cả.
- Hỗ trợ **API versioning** qua `spring.mvc.apiversion.*` (MVC) hoặc `spring.webflux.apiversion.*` (WebFlux).
- **HTTP Service Clients:** bạn chỉ viết interface, Spring viết client giúp.
- `RestTemplate` bị đánh dấu **deprecated** từ Spring Framework **7.1** và dự kiến bỏ ở 8.0. Code mới dùng `RestClient`.

**Thứ tự callback khi khởi tạo:** `@PostConstruct` → `afterPropertiesSet()` → `initMethod`.

**`@Fallback` (Spring 6.2)** ngược với `@Primary`: chỉ dùng bean này khi không còn bean nào khác.
