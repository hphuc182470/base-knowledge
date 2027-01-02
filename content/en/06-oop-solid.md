---
number: 6
title: OOP, SOLID, Exception, Generics, String
core: "OOP and SOLID have one goal: when something has to change, you edit few places and nothing else breaks."
ideas:
- "**Choose composition before inheritance.** Inherit only when one thing really **is** the other thing (\"a dog is an animal\")."
- "**SOLID** is not a law. Use it when the code really has to change. Do not write an interface when there is only one way to do the thing."
- "**Checked exception**: the caller can do something about it. **Unchecked**: a bug in the code, or a broken system."
- "Generics find type mistakes when you compile. Remember **PECS**: `extends` to take things out, `super` to put things in."
quiz:
- q: "Abstract class or interface: which one?"
  a: "Use an interface for an ability that many different classes can have. Use an abstract class when similar classes share fields or code."
- q: "What does PECS mean?"
  a: "Producer Extends, Consumer Super. You take T out of the list: List<? extends T>. You put T into the list: List<? super T>."
- q: "Why is String immutable?"
  a: "Because nobody can change it, many places can share it (String Pool), its hashCode can be saved, threads can use it safely, and a value you have checked cannot change afterwards."
- q: "In what order does try-with-resources close resources?"
  a: "The last one opened is closed first. If closing fails too, that error is attached to the main one as a suppressed exception."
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
| What it is | A half-finished class that others complete | A **contract**: what you can do, not how |
| State (fields) | **Yes** | No instance state |
| Constructor | Yes | No |
| Relationship | **is-a** ("Dog is an Animal") | **can-do** ("Duck can Fly") |
| How many you can inherit | **1** | **Many** |

- Java 8 lets interfaces have `default` / `static` methods, but there is still **no instance state**.

**The real benefits of an interface:**

1. **Loose coupling:** your code knows only the contract, not the class behind it.
2. **Easy to test:** in a test you put in a fake one (a **mock**).
3. **Polymorphism:** one call, and each class does it in its own way.
4. **Easy to change:** swap one class for another.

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

🧪 **Example, Open Banking:** many banks follow **one standard (CDR)**. Your code talks to one interface, and each bank is one class behind it.

💡 People often compare an interface to a restaurant menu. That picture fits an **API or Controller** better, so do not use it for a Java interface.

### 6.2 Composition vs Inheritance (choose composition first)

- **Inheritance** = **is-a**.
- **Composition** = **has-a**: your object holds another object and **lets it do the work**.

**Problems with inheritance:**

- **The parent is fragile (Fragile Base Class):** you change the parent, and a child you forgot about breaks.
- **You inherit everything**, also the things you do not want. Look at `Stack extends Vector` (see 5.6).
- You can have only **one parent**.
- Parent and child are tied together **when you compile**. You cannot change it later.

**Composition** is flexible: you can **change the inner object while the app runs**. **DI in Spring** works this way.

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

A class should have only **1 reason to change**.
🧪 ❌ A `UserService` checks input, saves to the DB, sends email and makes PDFs. Every new wish changes this one class. ✅ Split it: `UserValidator`, `UserRepository`, `EmailSender`.

#### O: Open/Closed

**Open to add, closed to edit.** To get a new feature, **write a new class**. Do not touch code that already works.
🧪 ❌ `if (type == "VISA") ... else if (type == "MOMO") ...`: every new payment type means editing this again. ✅ Make a `PaymentMethod` interface, then add `ZaloPayMethod implements PaymentMethod`.

#### L: Liskov Substitution

**You can use a child anywhere the parent is expected, and nothing surprising happens.**

- The famous bad example: `Square extends Rectangle`. Call `setWidth(5)` on a Square and the `height` changes too. Code written for a Rectangle does not expect that.
- A real one: a `PaymentGateway` class **throws an exception** that the interface **never mentioned**.

#### I: Interface Segregation

**Several small interfaces are better than one big one.**
🧪 ❌ `interface Worker { work(); eat(); }` → `Robot implements Worker` is forced to implement `eat()`. ✅ Split into `Workable` and `Eatable`.
🧪 In Spring Data, `CrudRepository` (save, read, delete) and `PagingAndSortingRepository` (pages) are **two small interfaces**. Take only what you need. `JpaRepository` has both, plus some JPA methods.

#### D: Dependency Inversion

**Important code must not depend on details. Both depend on an interface.**

- 💡 **DIP is the "why" (the idea). DI is the "how" (the way to do it).**
- 🧪 `OrderService` does not write `new MySqlOrderRepo()`. It only asks for an `OrderRepository`. Somebody else gives it the real one.

### 6.4 Exception

| | Checked | Unchecked |
| --- | --- | --- |
| Extends | `Exception` (not `RuntimeException`) | `RuntimeException` |
| Compiler | **Requires** `try/catch` or `throws` | Not required |
| Meaning | You can **expect it and recover** (`IOException`) | A **bug in the code** (`NPE`, `IllegalArgumentException`) |

⚠️ **Spring's `@Transactional` rolls back only for unchecked exceptions** (and `Error`). For a checked exception it does **not** roll back, unless you say so:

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

- It works with any class that implements `AutoCloseable`.
- What if **the code fails and `close()` fails too**? You get the first error. The error from `close()` is attached to it (read it with `e.getSuppressed()`). So the real cause is **not** hidden.

### 6.5 Generics & Type Erasure

- Generics **exist only while you compile**. The compiler checks the types, then **erases** them: `List<String>` becomes `List`. This is **type erasure**. Java does it so that code from before Java 5 still works. Reflection can still read the types you wrote on classes, fields and methods. But **an object itself** no longer knows its type parameter.

**So you cannot do this:**

- ❌ `new T[10]`. An array must know its type **while the app runs**, and `T` is already erased.
- ❌ `x instanceof T`. When the app runs, nobody knows what `T` was.

**The way around it:** pass the class yourself, as a `Class<T>` (a **type token**):

```java
static <T> T[] makeArray(Class<T> type, int n) {
    return (T[]) java.lang.reflect.Array.newInstance(type, n);
}
String[] arr = makeArray(String.class, 5);
```

**Wildcards: PECS (Producer Extends, Consumer Super):**

```java
void copy(List<? extends Number> src,    // src PRODUCES (we only read)  → extends
          List<? super Integer> dst) {   // dst CONSUMES (we only write) → super
    for (Number n : src) dst.add(n.intValue());
}
```

### 6.6 String

- A String **never changes**, and that is a decision, not an accident. It brings four good things. Many places can **share** one String (the String Pool). Threads can use it **safely**. A file name or URL that you checked **cannot change** afterwards. And its `hashCode` **can be saved**, so it is a perfect HashMap key. **Passwords** are the exception: use `char[]`, because you can wipe it from RAM. A String stays on the heap until the GC comes.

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

✅ **Joining many times in a loop? Use `StringBuilder`.** You almost never need `StringBuffer`.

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

- Compare Strings with **`equals`**, never with `==`. `c.intern()` gives you the copy from the pool.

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

- `equals` must follow five rules. An object equals itself: `a.equals(a)` (**reflexive**). If a equals b, then b equals a (**symmetric**). If a equals b and b equals c, then a equals c (**transitive**). The answer stays the same when nothing changed (**consistent**). And `a.equals(null)=false`.
- If `a.equals(b)`, then **`a.hashCode() == b.hashCode()`**. The other way round is not needed: two different objects may have the same hash.
- Is the object a HashMap key? Then do not use fields that **can change** in `hashCode`. If the field changes, the hash changes, and you cannot find the object any more.

### 6.14 Updates and further notes

**Liskov is about how the class behaves, not only its type.** A child must not ask for more than the parent, and must not give less than the parent promised. Does a child throw `UnsupportedOperationException` from a parent method? That is a warning sign.

**Joining Strings today.** Since Java 9, `a + b + c` in **one line** is already fast (it uses `invokedynamic`). Do not replace it. You need `StringBuilder` only when you keep adding **in a loop**.

**Spring and rollback.** By default Spring rolls back only for unchecked exceptions. Since Spring 6.2 one line changes this for the whole app: `@EnableTransactionManagement(rollbackOn = RollbackOn.ALL_EXCEPTIONS)`.
