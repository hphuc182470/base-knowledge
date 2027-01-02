---
number: 8
title: IoC, DI, Bean, Scope, Lifecycle
core: "Spring creates and wires objects for you. Understand the bean lifecycle and proxies, and you can explain nearly all of Spring's \"magic\"."
ideas:
- "**IoC** is the principle, **DI** is the technique, and a **bean** is an object managed by the container."
- "**Constructor injection** should be your default: `final` fields, easy testing, and dependency cycles exposed early."
- "Beans are **singletons** by default, shared by every request, so they **must not hold request state**."
- "`@Transactional`, `@Async` and `@Cacheable` work through a **proxy** added at the end of bean creation."
quiz:
- q: "What happens in a Spring Boot 3 app with an A ↔ B cycle through field injection?"
  a: "It does not start. Circular references have been prohibited by default since Boot 2.6. Move the shared logic into a third bean rather than switching the flag back on."
- q: "If you inject a prototype bean into a singleton, do you get a new instance on every call?"
  a: "No. Injection happens only once. Use ObjectProvider.getObject() or @Lookup."
- q: "How do @Component and @Bean differ?"
  a: "@Component goes on your own class so Spring finds it by scanning. @Bean goes on a method in a @Configuration class; it suits library classes or beans that need setup logic."
- q: "How do a Filter and an Interceptor differ?"
  a: "A Filter belongs to the Servlet layer, runs before DispatcherServlet and sees every request. An Interceptor belongs to Spring MVC, runs around the controller and knows which handler is called."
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

**IoC (Inversion of Control):** instead of your code calling `new` and managing objects, you **hand that control to the container** (Spring).
**DI (Dependency Injection):** the **technique** that makes IoC happen: the container **injects** dependencies into an object (through its constructor / fields / setters).

💡 **An analogy:** instead of shopping and cooking yourself (calling `new`), you order a meal and the restaurant (the container) delivers it to your door (injection).

🧪 **Without DI vs with DI:**

```java
// ❌ Calling new yourself → tightly coupled, hard to test
class OrderService { private final OrderRepo repo = new MySqlOrderRepo(); }

// ✅ Constructor injection
@Service
class OrderService {
    private final OrderRepo repo;
    OrderService(OrderRepo repo) { this.repo = repo; }   // injected by Spring
}
```

**Three ways to inject:**

| Way | Syntax | Verdict |
| --- | --- | --- |
| **Constructor** | constructor parameters | ✅ **Recommended** |
| Setter | `@Autowired` on a setter | for optional dependencies |
| Field | `@Autowired` on a field | ❌ best avoided |

✅ **Why constructor injection is best:**

- Fields can be **`final`** → immutable, and the object is always **complete** once created.
- **Easy to mock in tests**: `new OrderService(mockRepo)`, no Spring needed.
- **Circular dependencies are caught at startup** (see 8.2).

❌ **Field injection:** not `final`; there is a moment when the dependency is `null`; hard to test (needs reflection / Spring to set it).

### 8.2 Circular dependency (A → B → C → A)

**What it is:** A needs B, B needs C, and C needs A → a circle in which nothing can be created first.

**Worth remembering:** by default every **singleton** is created **eagerly at startup** (with either constructor or field injection), **not** "when first used".

**Behaviour by injection style:**

- **Constructor injection:** there is no valid starting point (creating A needs an existing B…) → `BeanCurrentlyInCreationException` **right at startup**. → The error shows early and clearly. ✅
- **Field/setter injection:** Spring Framework has a **three-level cache (early references)**: it creates an empty object, stores an "early reference", then injects the fields → technically the cycle **can be resolved**, but it **hides a bad design**. ❌
- ⚠️ **Spring Boot 2.6+ prohibits this by default:** even with field injection, the app **does not start** if there is a cycle. It only runs again if you deliberately set `spring.main.allow-circular-references=true`.

⚠️ **Bugs you get by "dodging" the problem with field injection:**

1. **A hidden NPE in `@PostConstruct`:** the other dependency may not be fully injected yet.
2. **Prototype beans cannot be rescued:** early references exist only for singletons, so a cycle between prototypes always throws `BeanCurrentlyInCreationException`.
3. **Hard to unit test:** you must mock the whole chain.
4. **Hard to maintain**, and it easily becomes a truly endless call loop (A calls B calls C calls A…).

**The `@Lazy` fix:**

```java
public ServiceC(@Lazy ServiceA a) { this.a = a; }
```

How it works: Spring creates an **empty proxy** of A (CGLIB, or a JDK proxy when the injected type is an interface) and injects it into C. C is completed with the proxy → **the cycle is broken**. The **first** time a method is called, the proxy fetches the **real** bean A (complete by then) and forwards the call.
The call chain: **C → proxy of A → real A**.

⚠️ This is only **first aid**. **The right solution is to refactor:**

- merge the 2 beans if they are really one responsibility;
- extract a **shared fourth service** with the part both need;
- go **event-driven** (A publishes an event, B listens) to drop the direct dependency.

🎤 **Sample answer:** "Constructor injection catches circular dependencies at startup. I use @Lazy as a temporary fix, but I prefer to refactor: extract a shared service or use events to remove the cycle."

### 8.3 Bean Lifecycle

```
1. Instantiation            (constructor is called)
2. Populate properties      (field/setter injection)
3. *Aware callbacks         (BeanNameAware, ApplicationContextAware…)
4. BeanPostProcessor.before
5. @PostConstruct / afterPropertiesSet / init-method   ← dependencies are ready
6. BeanPostProcessor.after  ← WHERE AOP CREATES THE PROXY
7. Ready to use
8. Shutdown: @PreDestroy / destroy()
```

**Points to remember:**

- At **step 1 (constructor)**, field dependencies are **not** injected yet → do not use them in the constructor; use `@PostConstruct` (step 5) for setup that needs them.
- Step 6 is why proxies (`@Transactional`, `@Async`…) are created **after** the bean is complete. The bean you get from the container is often a **proxy**, not the original object.

🧪 **Example:**

```java
@Component
class CacheWarmer {
    @Autowired Repo repo;
    CacheWarmer() { repo.findAll(); }        // ❌ NPE: repo is not injected yet
    @PostConstruct void init() { repo.findAll(); }   // ✅ repo is available now
    @PreDestroy void cleanup() { /* close resources */ }
}
```

### 8.4 Scope

| Scope | Meaning | Notes |
| --- | --- | --- |
| **singleton** (default) | 1 instance for the whole container | Should be **stateless/immutable**; mutable state → **race conditions** |
| **prototype** | A **new** instance on every request for the bean | Spring does **not** call `@PreDestroy` |
| **request** (web) | 1 instance per HTTP request |  |
| **session** (web) | 1 instance per HTTP session |  |
| **application** | Almost a singleton, but tied to the `ServletContext` | Rarely used (only with several ApplicationContexts in 1 ServletContext) |

🧪 **A singleton with state → a bug:**

```java
@Service class ReportService {
    private List<String> rows = new ArrayList<>();     // ❌ shared by every request!
    List<String> build() { rows.clear(); ...; return rows; }   // one request wipes another's data
}
```

**Injecting a request/session-scoped bean into a singleton** requires `proxyMode = TARGET_CLASS`:

```java
@Component @Scope(value="request", proxyMode = ScopedProxyMode.TARGET_CLASS)
class RequestContext {...}
```

The reason: a singleton is created only once, while a request-scoped bean exists once per request. A **proxy** is injected into the singleton, and on each call it **resolves the right instance** for the current request through `RequestContextHolder` (based on ThreadLocal).

⚠️ **An interview mix-up:** `@ApplicationScoped` belongs to **CDI/Quarkus** (≈ Spring's singleton). CDI also has `@RequestScoped`, `@SessionScoped`, `@Dependent` (≈ prototype, but tied to the parent bean's lifecycle).
🎤 In a Spring interview, name the equivalent explicitly: `@Scope("singleton")`.

### 8.5 Auto-configuration

**How it works:** `@SpringBootApplication` includes `@EnableAutoConfiguration`. Spring reads `META-INF/spring/...AutoConfiguration.imports` (older versions: `spring.factories`), which lists ready-made configuration classes; each has `@Conditional*` conditions:

| Annotation | Active when |
| --- | --- |
| `@ConditionalOnClass` | The library is on the classpath |
| `@ConditionalOnMissingBean` | **You have not defined** that bean → this is **how you override it** |
| `@ConditionalOnProperty` | A configuration property has the required value |
| `@ConditionalOnBean` | (the opposite) created only if another bean **already exists** |

🧪 **Example, `DataSourceAutoConfiguration`:** it sees `HikariCP` on the classpath → uses Hikari; otherwise it tries the Tomcat pool → then DBCP2 → then Oracle UCP (a **fallback chain**). If **you declare your own `@Bean DataSource`**, `@ConditionalOnMissingBean` makes Spring Boot **back off** and use yours.

**Writing your own auto-configuration (for a library your team shares):**

1. Create an `@AutoConfiguration` class with conditional `@Bean`s.
2. Register the class name in `META-INF/spring/org.springframework.boot.autoconfigure.AutoConfiguration.imports`.

### 8.6 Several implementations of one interface

If 2 beans implement `PaymentGateway` and you simply inject `PaymentGateway` → `NoUniqueBeanDefinitionException`.

**5 ways to choose:**

1. **`@Primary`** on one implementation → the default choice (only one may be marked).
2. **`@Qualifier("name")`** at the injection point → **overrides** `@Primary`.
3. **Name the variable after the bean** (breaks easily when a refactor renames it; needs compiling with `-parameters`, which Spring Boot's plugin already turns on).
4. Inject a **`List<I>` / `Map<String,I>`** to choose dynamically at run time.
5. Use option 4 to build a **Strategy pattern** (true to Open/Closed): create a common interface, let Spring inject every implementation into a `Map`, and have **your** code pick one from a value in the request. A new type only needs a new class, with no `if-else`/`switch` to edit.

🧪 **Choosing dynamically (strategy):**

```java
@Service("stripe") class StripeGateway implements PaymentGateway {...}
@Service("paypal") class PaypalGateway implements PaymentGateway {...}

@Service class PaymentRouter {
    private final Map<String, PaymentGateway> gateways;       // injected by Spring: {"stripe": ..., "paypal": ...}
    PaymentRouter(Map<String, PaymentGateway> gateways) { this.gateways = gateways; }
    PaymentResult pay(String provider, ...) { return gateways.get(provider).charge(...); }
}
```

### 8.7 `@Component` / `@Service` / `@Repository`

All 3 are `@Component`s (meta-annotation). The differences:

- **`@Repository`:** adds **exception translation**, turning `SQLException` / Hibernate's own exceptions into a **uniform** `DataAccessException`, so upper layers do not depend on the DB technology.
- **`@Service`:** purely **semantic** (a hint that "this is the business layer"); it currently has no special behaviour.
- (`@Controller` / `@RestController` are also `@Component`s, with a web role.)

### 8.8 📊 The Spring IoC Container

**How are IoC, DI and Bean related?**

| Concept | What it is | Role |
| --- | --- | --- |
| **IoC** (Inversion of Control) | A design principle | Inverts control: the framework creates and manages objects for you |
| **DI** (Dependency Injection) | A technique for implementing IoC | The framework injects dependencies into the objects that need them |
| **Bean** | An object managed by the Spring container | The concrete object that IoC/DI creates, keeps and hands out |

In short: IoC is the idea, DI is the technique, and a bean is the thing being managed. The place that holds and manages beans is the IoC Container (ApplicationContext).

**When the application starts:** Spring scans the declared beans → registers a `BeanDefinition` for each → creates the beans in the container → injects (DI) them into the classes that need them. Classes therefore do not depend on how the others are created.

**Why singleton by default?** Most beans (services, repositories, controllers, configs) hold only **dependencies**, not per-request data, so one instance shared by all threads is safe and sufficient. Creating a new one per request only produces identical copies, costing CPU, memory and GC for no gain.

```
                   ┌──────────────── ApplicationContext (container) ──────────────────┐
 Configuration     │  BeanDefinition: "OrderService needs OrderRepo, scope singleton" │
 @Component        │          │                                                       │
 @Bean      ─────▶ │          ▼  create + inject                                      │
 @Configuration    │  ┌─────────────┐   ┌─────────────┐   ┌──────────────┐            │
                   │  │ OrderService│──▶│ OrderRepo   │──▶│ DataSource   │            │
                   │  └─────────────┘   └─────────────┘   └──────────────┘            │
                   │       (singleton beans live in the container's "store")          │
                   └──────────────────────────────────────────────────────────────────┘
 Your code does NOT call new; it only declares "what I need", and the container does the rest.
```

### 8.9 📊 The bean lifecycle (flowchart)

```
 constructor ─▶ inject dependencies ─▶ *Aware ─▶ BPP.before ────────▶ @PostConstruct/init
                                                                           │
                                       ┌───────────────────────────────────┘
                                       ▼
                     BPP.after      (AOP creates the PROXY here ─▶ the "real" bean is wrapped)
                                       │
                                       ▼
                          ✅ READY TO USE                 (app running...)
                                       │  (app shuts down)
                                       ▼
                       @PreDestroy / destroy()      ─▶         bean is destroyed
```

### 8.10 📊 The three-level cache (how field injection can get around a cycle)

```
Create A (needs B), create B (needs A):
 1. new A (nothing injected)     ────────▶ put an "early reference" to A in the level-3 cache
 2. inject B into A  ─────▶ B must be created
 3.   new B ───────────────▶ inject A into B: take A's "early reference" from the cache ✔ (A is not complete!)
 4.      B is complete
 5. A receives B and is complete
 → it runs, but B was holding a HALF-BUILT A               ⇒ the source of NPEs/unpredictable bugs
Constructor injection: an "empty A" cannot be created first ⇒ throws BeanCurrentlyInCreationException at once.
```

### 8.11 📊 Spring MVC: what a request passes through

```
Client ─────────▶ [Servlet Filter chain (Security, CORS, logging)]
            ─▶ DispatcherServlet
                  ─▶ HandlerMapping             (which URL → which Controller method?)
                  ─▶ [Interceptor.preHandle]
                  ─▶ Controller method          (calls Service → Repository → DB)
                  ─▶ HttpMessageConverter (object → JSON, with @ResponseBody / ResponseEntity)
                  ─▶ [Interceptor.postHandle]           ← by now the JSON is ALREADY written to the response
                  ─▶ [Interceptor.afterCompletion]
            ◀─ Response
Errors thrown in Controller/Service ───▶ @ControllerAdvice + @ExceptionHandler ───▶ standard error response
```

- **Filter** (Servlet layer, runs before DispatcherServlet, sees every request) vs **Interceptor** (Spring MVC layer, knows which Controller is about to run).

🧪 **Centralised error handling:**

```java
@RestControllerAdvice
class GlobalHandler {
    @ExceptionHandler(OutOfStockException.class)
    ResponseEntity<ProblemDetail> handle(OutOfStockException e) {
        return ResponseEntity.status(409).body(ProblemDetail.forStatusAndDetail(HttpStatus.CONFLICT, e.getMessage()));
    }
}
```

### 8.12 Going further: configuration commonly used in Spring Boot

| Tool | Used for |
| --- | --- |
| `@Configuration` + `@Bean` | Declaring beans by hand (third-party libraries) |
| `@ConfigurationProperties(prefix="app")` | Grouping properties into a typed object that can be validated |
| `@Profile("prod")` / `application-prod.yml` | Per-environment configuration |
| `@Value("${x}")` | Reading a single value |
| `@Valid` + `@NotNull`/`@Size`… | Validate request body |
| Actuator (`/actuator/health`) | Health check, metrics |

### 8.13 📊 Order of precedence when choosing a bean (several implementations)

```
inject PaymentGateway ?
   ├─ @Qualifier("x") at the injection point? ───▶ use bean "x"         (highest)
   ├─ exactly 1 @Primary bean?            ─────▶ use that bean
   ├─ variable name matches a bean name?  ─────▶ use that bean
   └─ none of these                       ─────▶ NoUniqueBeanDefinitionException
```

### 8.14 Updates and further notes

**Spring Boot 4 and Spring Framework 7 (November 2025)**, points often asked about upgrades:

- **Jackson 3** is the default: the package moves from `com.fasterxml.jackson` to `tools.jackson` (annotations stay where they were).
- `@Retryable` and `@ConcurrencyLimit` are built into core Spring, so adding Spring Retry is no longer required. Turn them on with `@EnableResilientMethods` on a `@Configuration` class; without it the annotations do nothing.
- **API versioning** through `spring.mvc.apiversion.*` (MVC) or `spring.webflux.apiversion.*` (WebFlux).
- **HTTP Service Clients**: declare an interface and Spring creates the client.
- `RestTemplate` is marked **deprecated** since Spring Framework **7.1**, with removal planned for 8.0; new code uses `RestClient`.

**Order of initialisation callbacks:** `@PostConstruct` → `afterPropertiesSet()` → `initMethod`.

**`@Fallback` (Spring 6.2)** is the opposite of `@Primary`: the bean is chosen only when there is no other candidate.
