---
number: 6
title: OOP, SOLID, Exception, Generics, String
core: "OOP and SOLID aim at one thing: when requirements change, you edit few places and break nothing else."
ideas:
- "**Prefer composition over inheritance**; inherit only when it is genuinely an \"is-a\" relationship."
- "**SOLID** is not law. Apply it when the code has a reason to change; do not create an interface for something with only one way to do it."
- "**Checked exceptions** for errors the caller can handle; **unchecked** for programming and infrastructure errors."
- "Generics catch type errors at compile time; remember **PECS**: `extends` to take values out, `super` to put them in."
quiz:
- q: "Abstract class or interface: which one?"
  a: "An interface for a capability shared by many unrelated classes. An abstract class when related subclasses need to share state or code."
- q: "What does PECS mean?"
  a: "Producer Extends, Consumer Super. A list you read T from is List<? extends T>; a list you write T into is List<? super T>."
- q: "Why is String immutable?"
  a: "So it can be shared in the String Pool, cache its hashCode, stay safe across threads, and not change behind your back after being validated."
- q: "In what order does try-with-resources close resources?"
  a: "In reverse order of declaration. Errors during close are attached to the main one as suppressed exceptions."
sources:
- title: 'Spring Data: repository core concepts'
  url: https://docs.spring.io/spring-data/jpa/reference/repositories/core-concepts.html
- title: 'Java Tutorial: Type Erasure'
  url: https://docs.oracle.com/javase/tutorial/java/generics/erasure.html
- title: 'JEP 280: Indify String Concatenation'
  url: https://openjdk.org/jeps/280
---

### 6.1 Abstract class vs Interface

| | Abstract class | Interface |
| --- | --- | --- |
| Nature | A shared skeleton, partly implemented | A **contract** |
| State (fields) | **Yes** | No instance state |
| Constructor | Yes | No |
| Relationship | **is-a** ("Dog is an Animal") | **can-do** ("Duck can Fly") |
| How many you can inherit | **1** | **Many** |

- Java 8 lets interfaces have `default` / `static` methods, but there is still **no instance state**.

**The real benefits of an interface:**

1. **Loose coupling**: code depends on an abstraction, not on a concrete implementation.
2. **Easy to test:** swap in a **mock**.
3. **Polymorphism**.
4. **Implementations are easy to swap**.

🧪 **Example: a payment gateway:**

```java
interface PaymentGateway { PaymentResult charge(Money amount, String token); }
class StripeGateway implements PaymentGateway {...}
class PaypalGateway implements PaymentGateway {...}

class CheckoutService {
    private final PaymentGateway gateway;                       // knows only the interface
    CheckoutService(PaymentGateway gateway) { this.gateway = gateway; }  // injected by Spring
}
// Test: new CheckoutService(mockGateway). Switching from Stripe to Paypal: CheckoutService is unchanged.
```

🧪 **Example, Open Banking:** many banks follow **one CDR standard** → client code works with one shared interface, and each bank is an implementation.

💡 The "restaurant menu" analogy really describes the **API/Controller** layer rather than a Java interface, so do not use it when asked about interfaces.

### 6.2 Composition vs Inheritance ("favor composition over inheritance")

- **Inheritance** = **is-a**.
- **Composition** = **has-a** (contains another object and **delegates** to it).

**Problems with inheritance:**

- **Fragile Base Class:** changing the parent can break subclasses you did not expect.
- **Exposes the parent's implementation:** as in `Stack extends Vector` (see 5.6).
- Only **single inheritance**.
- Tight coupling **at compile time**.

**Composition:** flexible, and the **implementation can change at run time**. This is the foundation of **DI in Spring**.

🧪 **Example:**

```java
// ❌ Inheritance: Logger extends FileWriter → tied to files
class Logger extends FileWriter {...}

// ✅ Composition: Logger "has a" Writer; the outside decides which kind
class Logger { private final Writer out; Logger(Writer out){this.out=out;} void log(String m){ out.write(m);} }
new Logger(new ConsoleWriter());  new Logger(new FileWriter("a.log"));
```

### 6.3 SOLID

#### S: Single Responsibility

Each class has only **1 reason to change**.
🧪 ❌ A `UserService` that validates, saves to the DB, sends email and exports PDFs → every change request edits the same class. ✅ Split out `UserValidator`, `UserRepository`, `EmailSender`.

#### O: Open/Closed

**Open for extension, closed for modification**: add features by **adding a new class**, without editing tested code.
🧪 ❌ `if (type == "VISA") ... else if (type == "MOMO") ...` (edited again for every new gateway). ✅ A `PaymentMethod` interface, then add `ZaloPayMethod implements PaymentMethod`.

#### L: Liskov Substitution

**A subtype must be able to replace its supertype without breaking behaviour.**

- The classic violation: `Square extends Rectangle`, where `setWidth(5)` on a Square also changes `height` → code written for Rectangle gets a surprise.
- A real-world violation: a `PaymentGateway` implementation **throws an exception** that the interface's contract **never declared**.

#### I: Interface Segregation

**Several small interfaces are better than one big one.**
🧪 ❌ `interface Worker { work(); eat(); }` → `Robot implements Worker` is forced to implement `eat()`. ✅ Split into `Workable` and `Eatable`.
🧪 In Spring Data, `CrudRepository` (CRUD) and `PagingAndSortingRepository` (paging) are **two separate interfaces**; extend whichever you need. `JpaRepository` combines both (through the `List…` versions) and adds JPA-specific methods.

#### D: Dependency Inversion

**High-level and low-level modules both depend on an abstraction.**

- 💡 **DIP is the "why" (the principle); DI is the "how" (the injection technique).**
- 🧪 `OrderService` (high level) does not call `new MySqlOrderRepo()` directly; it depends on the `OrderRepository` interface, and the concrete implementation is injected.

### 6.4 Exception

| | Checked | Unchecked |
| --- | --- | --- |
| Extends | `Exception` (not `RuntimeException`) | `RuntimeException` |
| Compiler | **Requires** `try/catch` or `throws` | Not required |
| Meaning | **Expected, recoverable** errors (`IOException`) | **Programming bugs / logic errors** (`NPE`, `IllegalArgumentException`) |

⚠️ **By default Spring's `@Transactional` rolls back only for unchecked exceptions** (+ `Error`). Checked exceptions do **not** roll back unless you declare it:

```java
@Transactional(rollbackFor = Exception.class)
public void pay() throws IOException { ... }
```

**try-with-resources:**

```java
try (Connection c = ds.getConnection(); PreparedStatement ps = c.prepareStatement(sql)) {
    ...
}   // closed automatically in REVERSE ORDER: ps first, then c
```

- The resource must implement `AutoCloseable`.
- If **both the body and `close()` throw**, the exception from `close()` is **suppressed** (attached to the main one; read it with `e.getSuppressed()`), so it does **not** hide the original error.

### 6.5 Generics & Type Erasure

- Generics **exist only at compile time**, for type checking. During compilation the type parameter is **erased** (`List<String>` becomes `List`) to stay **compatible with code from before Java 5** (the first version with generics). This is **type erasure**. Generic declarations on classes/fields/methods stay in the metadata, so reflection can read them; what is lost is the type of **each individual object** at run time.

**Consequences:**

- ❌ `new T[10]` is not allowed: arrays are **reified** (they must know their type **at run time**), and `T` has been erased.
- ❌ `x instanceof T` is not allowed: `T` is no longer a concrete type.

**Workaround:** pass a `Class<T>` (**type token**):

```java
static <T> T[] makeArray(Class<T> type, int n) {
    return (T[]) java.lang.reflect.Array.newInstance(type, n);
}
String[] arr = makeArray(String.class, 5);
```

**Wildcard — PECS (Producer Extends, Consumer Super):**

```java
void copy(List<? extends Number> src,    // src PRODUCES (we only read)  → extends
          List<? super Integer> dst) {   // dst CONSUMES (we only write) → super
    for (Number n : src) dst.add(n.intValue());
}
```

### 6.6 String

- **Immutability was the design choice; the String Pool is a consequence** it makes possible. Benefits of immutability: **safe sharing**, **thread safety**, **security** (a validated file name/URL cannot change midway; **passwords** are the opposite case, where `char[]` is better because it can be wiped from RAM, while an immutable String stays on the heap until the GC cleans it), and a **cacheable `hashCode`** (ideal as a HashMap key).

🧪 **String Pool:**

```java
String a = "abc";            // points into the pool (created if absent)
String b = "abc";            // points to the same place → a == b is true
String c = new String("abc");// creates a SEPARATE object on the heap → a == c is false (but a.equals(c) is true)
a = "changed";               // does NOT modify "abc"; a simply points somewhere else
```

| | String | StringBuilder | StringBuffer |
| --- | --- | --- | --- |
| Mutable | ❌ immutable | ✅ | ✅ |
| Thread-safe | ✅ (because immutable) | ❌ | ✅ (synchronized) |
| Concatenation speed | slow (a new object each time) | **fastest** | slower than StringBuilder |

✅ **Use `StringBuilder` by default when concatenating many times in a loop.** `StringBuffer` is rarely needed.

```java
String s = ""; for (...) s += x;            // ❌ a new String on every iteration → O(n²)
StringBuilder sb = new StringBuilder(); for (...) sb.append(x);   // ✅
```

### 6.7 📊 SOLID: Dependency Inversion (before and after)

```
BEFORE (high level depends on low level)    AFTER (both depend on an abstraction)
┌──────────────┐                              ┌──────────────┐
│ OrderService │                              │ OrderService │
└──────┬───────┘                              └──────┬───────┘
       │ new                                         │ uses
       ▼                                             ▼
┌──────────────────┐                         ┌────────────────────┐
│ MySqlOrderRepo   │                         │ «interface»        │
└──────────────────┘                         │ OrderRepository    │
 Change DB = edit OrderService               └─────────▲──────────┘
                                                       │ implements
                                          ┌────────────┴───────────┐
                                  ┌───────┴────────┐       ┌───────┴────────┐
                                  │ MySqlOrderRepo │       │ MongoOrderRepo │
                                  └────────────────┘       └────────────────┘
                                          Change DB = only swap the injected implementation
```

### 6.8 📊 Composition vs Inheritance

```
INHERITANCE (is-a, fixed at compile time)     COMPOSITION (has-a, changeable at run time)
       ┌────────┐                              ┌────────┐   has  ┌───────────┐
       │ Animal │                              │ Logger │───────▶│ «Writer»  │
       └───▲────┘                              └────────┘        └─────▲─────┘
           │ extends                                           ┌───────┴───────┐
       ┌───┴───┐                                          ConsoleWriter     FileWriter
       │  Dog  │                                    new Logger(new ConsoleWriter());
       └───────┘                                    new Logger(new FileWriter("a.log"));
```

### 6.9 📊 The Exception hierarchy

```
Throwable
 ├─ Error                          (serious system errors, usually not caught)
 │    ├─ OutOfMemoryError
 │    └─ StackOverflowError
 └─ Exception                   ◀───── CHECKED (needs try/catch or throws)
      ├─ IOException, SQLException, ...
      └─ RuntimeException       ◀── UNCHECKED (not required)
           ├─ NullPointerException
           ├─ IllegalArgumentException
           └─ IllegalStateException
@Transactional rolls back by default for: RuntimeException + Error.  Checked → needs rollbackFor.
```

### 6.10 📊 The String Pool

```
STACK                          HEAP
┌───────────┐                  ┌──────────────────────────┐
│ a ────────┼──────┐           │  String Pool             │
│ b ────────┼──────┼─────────▶ │   "abc"  ◀── a and b both point here (a == b)
│ c ────────┼──┐   │           │                          │
└───────────┘  │   │           │  (outside the pool)      │
               │   └─ a = "abc"; b = "abc";               │
               └────────────▶  │   String("abc")  ◀── c = new String("abc")  (a != c)
                               └──────────────────────────┘
a.equals(c) → true (same content),   a == c → false (different objects)
```

- Always compare Strings with **`equals`**, never `==`. `c.intern()` returns the pooled one.

### 6.11 📊 Type erasure: before and after compiling

```
Source:     List<String> list = new ArrayList<>();              String s = list.get(0);
               │  compile (erases types, inserts casts)
               ▼
Bytecode:   List list = new ArrayList();                        String s = (String) list.get(0);
→ at run time nobody knows whether it is List<String> or List<Integer>  (hence no new T[], no instanceof T)
```

### 6.12 Going further: a recipe for immutable classes

```java
public final class Money {                         // 1. final class (no subclassing)
    private final long amount;                     // 2. every field private final
    private final String currency;
    public Money(long amount, String currency) {   // 3. assigned in the constructor
        this.amount = amount; this.currency = Objects.requireNonNull(currency);
    }
    public Money add(Money o) {                    // 4. "modify" = create a new one
        if (!currency.equals(o.currency)) throw new IllegalArgumentException("currency mismatch");
        return new Money(Math.addExact(amount, o.amount), currency);
    }
    // 5. no setters; for mutable fields (List) → defensive copies on the way in and out
}
// Java 16+: record Money(long amount, String currency) {}  (much shorter)
```

### 6.13 Going further: the `equals` / `hashCode` contract

- `equals` must be **reflexive** (`a.equals(a)`), **symmetric**, **transitive**, **consistent**, and `a.equals(null)=false`.
- If `a.equals(b)` then **`a.hashCode() == b.hashCode()`** (the reverse is not required).
- Do not use **mutable** fields in the `hashCode` of an object used as a HashMap key (change the field → the hash changes → you can no longer find it).

### 6.14 Updates and further notes

**LSP is about behaviour, not just types.** A subclass must not demand stricter inputs, nor return weaker results than its parent promises. A subclass that throws `UnsupportedOperationException` from a parent's method is a sign of a violation.

**String concatenation today.** Since Java 9, `a + b + c` in **a single expression** compiles to `invokedynamic`, so there is no need to replace it with `StringBuilder`. `StringBuilder` is only needed when accumulating **in a loop**.

**Spring and rollback.** By default Spring rolls back only for unchecked exceptions. Since Spring 6.2 you can change this for the whole app with `@EnableTransactionManagement(rollbackOn = RollbackOn.ALL_EXCEPTIONS)`.
