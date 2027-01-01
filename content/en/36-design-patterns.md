---
number: 36
title: "Common design patterns"
part: G
core: "A pattern is a shared name for a familiar solution. Its value lies in recognising the problem, not in using many of them."
ideas:
- "**Strategy** replaces a chain of `if-else` by type. In Spring, injecting a `Map<String, Interface>` is all it takes."
- "**Decorator** adds behaviour, **Proxy** controls access, **Adapter** changes an interface. Same structure, different purposes."
- "Leave **Singleton** to Spring; if you write your own, use an `enum`."
- "Lambdas can replace many small Strategy and Template Method classes."
quiz:
- q: "How do Decorator and Proxy differ?"
  a: "A Decorator adds behaviour, and the client usually wraps it deliberately. A Proxy controls access, and the client usually does not know, as with @Transactional."
- q: "Why is an enum Singleton the safest?"
  a: "The JVM guarantees it is created only once, it is thread-safe, and neither serialization nor reflection can break it."
- q: "When should you not use a pattern?"
  a: "When there is only one way to do it and no sign of change. An extra layer of abstraction is one more thing to read."
sources:
- title: 'Refactoring.Guru: Design Patterns'
  url: https://refactoring.guru/design-patterns
- title: 'JEP 441: Pattern Matching for switch'
  url: https://openjdk.org/jeps/441
---

### 36.1 Three groups of patterns

| Group | Purpose | Examples |
| --- | --- | --- |
| **Creational** (making objects) | Control how objects are created | Singleton, Factory, Builder |
| **Structural** (structure) | Combine classes/objects | Adapter, Decorator, Proxy, Facade |
| **Behavioral** (behaviour) | How objects work together | Strategy, Observer, Template Method |

### 36.2 📊 Strategy (swap the algorithm at run time), the basis of DI and `PaymentGateway`

```
 ┌──────────────┐ uses  ┌─────────────────────┐
 │ CheckoutSvc  │──────▶│ «interface» Payment │
 └──────────────┘       └─────────▲───────────┘
                        ┌─────────┴─────────┐
                  StripePayment       PaypalPayment        Choose the implementation by context (Map<String,Payment> in section 8.6)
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

Hides the concrete `new` behind a function; in Spring, the container **is one giant factory**.

### 36.4 📊 Builder (objects with many optional parameters)

```java
Order o = Order.builder().userId(1).items(items).coupon("SALE").build();   // clearer than a constructor with 8 parameters
```

(Lombok's `@Builder` generates it.) Combine it with **immutability** for safe objects.

### 36.5 📊 Singleton

```
 Only 1 instance in the whole JVM:  enum Singleton { INSTANCE; }   or    holder idiom (lazy initialisation, thread-safe)
 In Spring: a singleton-scoped bean ≈ "1 instance per container" (NOT per JVM), and it should be stateless.
 ⚠️ Hand-written Singletons are often hard to test (global state); prefer letting the container manage them.
```

### 36.6 📊 Decorator (wrapping to add behaviour) and Proxy

```
 Client ─▶ [Logging] ─▶ [Caching] ─▶ [Real Service]     each layer has the same interface, wraps the inner one, adds work before/after
 Proxy (Spring AOP): same interface/class, CONTROLS access: transactions, security, lazy loading; exactly how @Transactional works (section 9.1).
```

### 36.7 📊 Observer (publish/subscribe within 1 process)

```
 Subject (OrderService) ──notifies ──▶ Listener 1 (sends email)
                                    ├─▶ Listener 2 (adds loyalty points)
                                    └─▶ Listener 3 (writes audit)
 Spring: ApplicationEventPublisher + @EventListener (or @TransactionalEventListener AFTER_COMMIT).
 Extended across services ⇒ this is event-driven with Kafka.  Avoids dependency cycles: "A publishes an event, B listens".
```

### 36.8 📊 Template Method

```
 abstract class ReportJob { final void run(){ load(); process(); save(); }  // the fixed skeleton
                            abstract void process(); }                      // the varying part, implemented by subclasses
 Spring has many Templates: JdbcTemplate, TransactionTemplate, KafkaTemplate (they handle the boilerplate, you supply only your part).
```

### 36.9 Adapter & Facade

```
 ADAPTER: turns one interface into another                FACADE: 1 simple door in front of a complex system
 Old code ─▶ [Adapter] ─▶ 3rd-party library                 Client ─▶ [OrderFacade] ─┬▶ Inventory
 (e.g. StripeAdapter implements PaymentGateway)                                      ├▶ Payment
                                                                                     └▶ Notification
```

### 36.10 Updates and further notes

**`sealed` + `switch`, or Strategy?**

| Situation | Use |
| --- | --- |
| A **fixed** set of types, with new **operations** added often | `sealed interface` + pattern `switch`: add a type and the compiler shows what is missing |
| A fixed set of operations, with new **types** added often | Strategy: add a class, leave old code alone |

**`RestTemplate` is the classic Template Method example** in older material, but it has been deprecated since Spring Framework 7. New code uses `RestClient`.
