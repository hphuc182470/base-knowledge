---
number: 8
title: IoC, DI, Bean, Scope, Lifecycle
core: "Spring creates your objects and connects them for you. Learn how a bean is born and what a proxy does, and most of Spring's \"magic\" is no longer magic."
ideas:
- "**IoC** is the idea: the framework is in control. **DI** is how it is done. A **bean** is an object that Spring looks after."
- "Use **constructor injection**. Your fields can be `final`, tests are easy, and a circle of dependencies shows up at startup."
- "A bean is a **singleton** by default: one object for all requests. So **never keep the data of one request in it**."
- "`@Transactional`, `@Async` and `@Cacheable` work through a **proxy**: a wrapper that Spring puts around your bean at the end."
quiz:
- q: "What happens in a Spring Boot 3 app with an A ↔ B cycle through field injection?"
  a: "The app does not start. Since Boot 2.6 such circles are not allowed. Move the shared code into a third bean. Do not just switch the old behaviour back on."
- q: "If you inject a prototype bean into a singleton, do you get a new instance on every call?"
  a: "No. Spring injects it only once. Use ObjectProvider.getObject() or @Lookup."
- q: "How do @Component and @Bean differ?"
  a: "You put @Component on your own class, and Spring finds it. You put @Bean on a method in a @Configuration class. Use @Bean for classes from a library, or when the setup needs some code."
- q: "How do a Filter and an Interceptor differ?"
  a: "A Filter runs first, before Spring MVC, and sees every request. An Interceptor runs inside Spring MVC, around the controller, and knows which method will be called."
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

**IoC (Inversion of Control):** normally your code calls `new` and manages its objects. With IoC you **give this job to the container** (Spring).
**DI (Dependency Injection):** **how** it is done. Spring hands your object the things it needs, through the constructor, a setter or a field.

💡 **Think of dinner.** You can go shopping and cook (call `new`). Or you order, and the restaurant (the container) brings the food to your door (injection).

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

- Your fields can be **`final`**. They never change, and the object is **complete** from the first moment.
- **Easy to test:** `new OrderService(mockRepo)`. No Spring needed.
- **A circle of dependencies shows up when the app starts** (see 8.2).

❌ **Field injection:** the field cannot be `final`. For a moment it is `null`. And in a test you need reflection or Spring to fill it.

### 8.2 Circular dependency (A → B → C → A)

**What it is:** A needs B, B needs C, and C needs A. It is a circle, so nobody can be created first.

**Remember:** by default Spring creates every **singleton when the app starts**, **not** when you first use it. This is true for constructor and for field injection.

**What happens then depends on how you inject:**

- **Constructor:** to create A you need a finished B, and so on. Nobody can start. You get `BeanCurrentlyInCreationException` **when the app starts**. Early and clear. ✅
- **Field or setter:** Spring can create an empty object first, show it to the others early (**early reference**, kept in a **three-level cache**), and fill it later. So the circle **can work**, but it **hides a bad design**. ❌
- ⚠️ **Since Spring Boot 2.6 this is not allowed:** with a circle the app **does not start**, even with field injection. It starts only if you set `spring.main.allow-circular-references=true`.

⚠️ **If you hide the circle with field injection, you get these bugs:**

1. **A NullPointerException in `@PostConstruct`:** the other bean may not be filled yet.
2. **It never works for prototype beans.** Early references exist only for singletons, so you always get `BeanCurrentlyInCreationException`.
3. **Hard to test:** you must mock the whole chain.
4. **Hard to maintain:** one day A calls B, B calls C, C calls A, and it never ends.

**The quick fix, `@Lazy`:**

```java
public ServiceC(@Lazy ServiceA a) { this.a = a; }
```

How it works: Spring gives C a **stand-in** for A, an empty proxy (made by CGLIB, or a JDK proxy for an interface). Now C can be finished, and **the circle is broken**. The **first** time you call a method, the proxy gets the **real** A, which is ready by then, and passes the call on.
So the call goes: **C → proxy of A → real A**.

⚠️ This is only **first aid**. **The real cure is to change the design:**

- join the 2 beans, if they really do one job;
- move the shared part into a **fourth service**;
- use **events**: A sends an event, B listens. Now they do not need each other.

🎤 **Sample answer:** "With constructor injection I see a circular dependency when the app starts. @Lazy helps for a short time. But I prefer to fix the design: I move the shared part into its own service, or I use an event."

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

- At **step 1 (constructor)** the fields are still **empty**. Do not use them there. Put that code in `@PostConstruct` (step 5).
- Step 6 shows that a proxy (`@Transactional`, `@Async`…) is made **after** the bean is finished. So the bean you get is often the **proxy**, not your own object.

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
| **singleton** (default) | 1 object for the whole app | Keep **no changing data** in it, or threads will mix it up (**race condition**) |
| **prototype** | A **new** object each time you ask | Spring does **not** call `@PreDestroy` |
| **request** (web) | 1 instance per HTTP request |  |
| **session** (web) | 1 instance per HTTP session |  |
| **application** | Almost the same as singleton, but one per `ServletContext` | You rarely need it (only with several ApplicationContexts in 1 ServletContext) |

🧪 **A singleton that remembers something is a bug:**

```java
@Service class ReportService {
    private List<String> rows = new ArrayList<>();     // ❌ shared by every request!
    List<String> build() { rows.clear(); ...; return rows; }   // one request wipes another's data
}
```

**To put a request or session bean into a singleton**, you need `proxyMode = TARGET_CLASS`:

```java
@Component @Scope(value="request", proxyMode = ScopedProxyMode.TARGET_CLASS)
class RequestContext {...}
```

Why? The singleton is created once, but there is a new request bean for each request. So Spring puts a **proxy** into the singleton. On each call, the proxy **finds the bean of the current request** (through `RequestContextHolder`, which uses a ThreadLocal).

⚠️ **Do not mix these up in an interview:** `@ApplicationScoped` is from **CDI/Quarkus**, and it is like Spring's singleton. CDI also has `@RequestScoped`, `@SessionScoped` and `@Dependent` (like prototype, but it lives as long as its parent bean).
🎤 In a Spring interview, say the Spring name: `@Scope("singleton")`.

### 8.5 Auto-configuration

**How it works:** `@SpringBootApplication` includes `@EnableAutoConfiguration`. Spring reads a list of ready-made configuration classes from `META-INF/spring/...AutoConfiguration.imports` (older versions: `spring.factories`). Each class has conditions (`@Conditional*`) that say when to use it:

| Annotation | Active when |
| --- | --- |
| `@ConditionalOnClass` | The library is in your project |
| `@ConditionalOnMissingBean` | **You did not write** this bean yourself. So to replace it, **just write your own** |
| `@ConditionalOnProperty` | A configuration property has the required value |
| `@ConditionalOnBean` | Another bean **is already there** |

🧪 **Example, `DataSourceAutoConfiguration`:** does it find `HikariCP`? Then it uses Hikari. If not, it tries the Tomcat pool, then DBCP2, then Oracle UCP. And if **you write your own `@Bean DataSource`**, Spring Boot **steps back** and uses yours (`@ConditionalOnMissingBean`).

**Writing your own auto-configuration (for a library your team shares):**

1. Create an `@AutoConfiguration` class with conditional `@Bean`s.
2. Register the class name in `META-INF/spring/org.springframework.boot.autoconfigure.AutoConfiguration.imports`.

### 8.6 Several implementations of one interface

Two beans implement `PaymentGateway`, and you ask for a `PaymentGateway`. Spring does not know which one you want: `NoUniqueBeanDefinitionException`.

**5 ways to choose:**

1. **`@Primary`** on one of them: "use this one by default". Only one may have it.
2. **`@Qualifier("name")`** where you inject it. It is **stronger** than `@Primary`.
3. **Give the variable the same name as the bean.** It breaks when somebody renames it. (It also needs the compiler option `-parameters`, which Spring Boot already turns on.)
4. Ask for **all of them**: `List<I>` or `Map<String,I>`. Then choose while the app runs.
5. Use number 4 to build a **Strategy pattern**. Spring puts every class into a `Map`, and **your** code picks one by a value in the request. For a new type you only write a new class. No `if-else` or `switch` to edit.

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

All 3 are `@Component`. The differences:

- **`@Repository`** also **translates errors**. Every database has its own errors (`SQLException`, Hibernate's errors). Spring turns them all into **one** family, `DataAccessException`. So your service does not need to know which database you use.
- **`@Service`** only **tells the reader** "this is business logic". It does nothing extra today.
- (`@Controller` / `@RestController` are also `@Component`s, with a web role.)

### 8.8 📊 The Spring IoC Container

**How are IoC, DI and Bean related?**

| Concept | What it is | Role |
| --- | --- | --- |
| **IoC** (Inversion of Control) | The idea | The framework creates and manages your objects, not you |
| **DI** (Dependency Injection) | How the idea is done | The framework gives each object the things it needs |
| **Bean** | An object that Spring manages | The real thing that is created, kept and handed out |

In short: IoC is the idea, DI is the way, a bean is the thing. They all live in the IoC Container (ApplicationContext).

**When the app starts:** Spring looks for your beans and writes a note about each one (`BeanDefinition`). Then it creates them, and puts each one where it is needed. So a class does not have to know how the others are made.

**Why one object for everybody (singleton)?** Most beans only hold **other beans**, not the data of one request. So all threads can share one object safely. A new object for each request would be the same copy again and again, and cost CPU, memory and GC for nothing.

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

- A **Filter** runs before DispatcherServlet and sees every request. An **Interceptor** runs inside Spring MVC and knows which Controller comes next.

🧪 **Handle all errors in one place:**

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
| `@Configuration` + `@Bean` | Creating beans yourself (classes from libraries) |
| `@ConfigurationProperties(prefix="app")` | Putting settings into one typed object that can be checked |
| `@Profile("prod")` / `application-prod.yml` | Different settings for each environment |
| `@Value("${x}")` | Reading a single value |
| `@Valid` + `@NotNull`/`@Size`… | Checking the request body |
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

**Spring Boot 4 and Spring Framework 7 (November 2025).** People often ask about these changes:

- **Jackson 3** is the default. The package name changes from `com.fasterxml.jackson` to `tools.jackson`. The annotations stay where they were.
- `@Retryable` and `@ConcurrencyLimit` are now inside Spring. You do not need Spring Retry any more. Turn them on with `@EnableResilientMethods` on a `@Configuration` class. Without it they do nothing.
- **API versioning** through `spring.mvc.apiversion.*` (MVC) or `spring.webflux.apiversion.*` (WebFlux).
- **HTTP Service Clients:** you write only an interface, and Spring writes the client.
- `RestTemplate` is **deprecated** since Spring Framework **7.1** and should go away in 8.0. Use `RestClient` in new code.

**Order of initialisation callbacks:** `@PostConstruct` → `afterPropertiesSet()` → `initMethod`.

**`@Fallback` (Spring 6.2)** is the opposite of `@Primary`: use this bean only when there is no other.
