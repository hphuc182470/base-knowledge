---
number: 36
title: "Common design patterns"
core: "A pattern is a short name for a known problem and its solution. Learn to see the problem. Do not try to use as many patterns as you can."
ideas:
- "**Strategy** replaces a long `if-else`. In Spring you only need to inject a `Map<String, Interface>`."
- "**Decorator** adds something. **Proxy** guards the door. **Adapter** changes the plug. They look the same in code, but the reason is different."
- "Let Spring make your **Singletons**. If you must write one yourself, use an `enum`."
- "For a small Strategy or Template Method you often need only a lambda, not a class."
quiz:
- q: "How do Decorator and Proxy differ?"
  a: "A Decorator adds something, and you wrap it yourself on purpose. A Proxy controls who gets in, and you usually do not even know it is there, as with @Transactional."
- q: "Why is an enum Singleton the safest?"
  a: "The JVM creates it only once, threads are no problem, and neither serialization nor reflection can make a second one."
- q: "When should you not use a pattern?"
  a: "When there is only one way to do it and nothing will change. Every extra layer is more code that somebody must read."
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

### 36.2 📊 Strategy: change the way while the app runs (`PaymentGateway` works like this)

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

You ask a method for an object, and you do not see the `new`. Spring itself **is one very big factory**.

### 36.4 📊 Builder (an object with many optional parts)

```java
Order o = Order.builder().userId(1).items(items).coupon("SALE").build();   // clearer than a constructor with 8 parameters
```

(Lombok writes this code for you with `@Builder`.) Best with objects that **never change** afterwards.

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
| The **types** stay the same, but you often add new **actions** | `sealed interface` + `switch`. If you add a type later, the compiler shows every place you forgot |
| The actions stay the same, but you often add new **types** | Strategy: add a class, and do not touch the old code |

**`RestTemplate` is the classic Template Method example** in older material, but it has been deprecated since Spring Framework 7.1. New code uses `RestClient`.
