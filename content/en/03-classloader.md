---
number: 3
title: ClassLoader & JIT
core: "The ClassLoader finds classes and brings them into the JVM. The JIT takes the code that runs most often and turns it into fast machine code."
ideas:
- "**Parent delegation**: ask your parent first, and load the class yourself only if the parent cannot. So nobody can replace Java's own classes with fake ones."
- "For the JVM, a class is its **full name + the loader that loaded it**. The same name from two loaders is two different classes."
- "`ClassNotFoundException`: the code looked for a class by its name and did not find it. `NoClassDefFoundError`: the class was there when you compiled, but at run time it is missing or could not start."
- "A Java app is **slow in its first minutes**, because the JIT has not compiled anything yet. Warm the app up before you measure its speed."
quiz:
- q: "Why can't you write your own java.lang.String to replace the real one?"
  a: "Every loader asks its parent first, so the Bootstrap loader gives you the real String. The JVM also does not let other loaders create classes in java.* packages."
- q: "When does a class's static block run?"
  a: "In the Initialize step, the first time you really use the class: you create an object, call a static method, or read a static field that is not a compile-time constant."
- q: "How does Tomcat let two apps use two different versions of a library?"
  a: "Each app has its own WebappClassLoader, and this loader looks in WEB-INF first, before it asks its parent."
sources:
- title: Tomcat 11 Class Loader How-To
  url: https://tomcat.apache.org/tomcat-11.0-doc/class-loader-howto.html
- title: 'JEP 514: Ahead-of-Time Command-Line Ergonomics'
  url: https://openjdk.org/jeps/514
- title: "JVM Specification, chapter 5: Loading, Linking, Initializing"
  url: https://docs.oracle.com/javase/specs/jvms/se25/html/jvms-5.html
---

### 3.1 ClassLoader & Parent Delegation

The **ClassLoader** brings `.class` files into the JVM when the program needs them. There are **3 levels**:

```
Bootstrap  (core classes: java.lang.*, written in native code → getClassLoader() returns null)
   ↑ delegates
Extension / Platform
   ↑ delegates
Application (your app's classpath)
```

🧪 **Check it yourself:**

```java
System.out.println(String.class.getClassLoader());   // null  (Bootstrap, no Java object for it)
System.out.println(MyApp.class.getClassLoader());    // jdk.internal.loader.ClassLoaders$AppClassLoader@...
```

**Parent delegation:** to load class `X`, a loader **asks its parent first**, and the parent asks its own parent. Only when **nobody above** has the class does the loader load it itself.

**Why does Java do it this way?**

1. **Safety:** nobody can put a fake `java.lang.String` on the classpath. Bootstrap is always asked first, and it returns the real `String`.
2. **No class is loaded twice:** if 2 loaders load the same class `com.x.Foo`, the JVM sees **2 different types**. Then you get a very strange `ClassCastException`: "`Foo cannot be cast to Foo`".

🧪 **A real case:** one Tomcat server runs many web apps, and each app has its own ClassLoader. Two loaders load the same library. When one app passes an object to the other, you get a cast error, although the class names are the same.

### 3.2 JIT – Tiered Compilation

**The problem:** the **interpreter** runs bytecode one instruction at a time. It **starts at once but runs slowly**. Machine code runs fast, but it takes time to make.

**What the JVM does:** it watches the program and **compiles only the "hot" parts**, the code that runs many times.

- **C1 compiler:** compiles **quickly**, and makes the code a **little** faster.
- **C2 compiler:** compiles **slowly**, and makes the code **much** faster. It copies small methods into their caller (inlining), finds objects that never leave a method (*escape analysis*), and removes array checks it does not need.

**The tiers:**

```
Tier 0: Interpreter
Tier 1,2,3: C1 (with/without profiling)
Tier 4: C2 (highest optimisation)
```

The JVM **counts** how often each method is called and how often each **loop** goes round. When the number is high enough, the code moves up one level.

**Deoptimization:** C2 makes **guesses**, for example "this variable is always an `ArrayList`". When a guess turns out wrong, the JVM **throws the fast code away, goes back to the interpreter**, and compiles again later.

**What this means for you:**

- **Warm-up:** an app that has just started is slower than the same app a few minutes later. So a load test must warm it up first.
- Do not trust a **speed test you write by hand** (a `for` loop with `System.nanoTime`). The numbers are often **wrong**. Use **JMH** (Java Microbenchmark Harness): it warms up for you and stops the JIT from spoiling the test.

💡 **Think of a new employee.** At first they follow the manual line by line (interpreter). For work that comes back often, they find a shorter way (C1). After a long time they are an expert and do it very fast (C2). But when the work suddenly changes, they open the manual again (deopt).

### 3.3 📊 Parent delegation

```
Need to load  com.example.MyService
            │
            ▼
┌───────────────────────────┐              (1) ask parent first
│ Application ClassLoader   │ ─────────────────────────┐
└───────────────────────────┘                         ▼
            ▲                     ┌────────────────────────────────────────┐   (2) ask its parent
            │ (5) loads it itself │ Platform ClassLoader                   │ ────────────┐
            │ if no parent        └────────────────────────────────────────┘             ▼
            │ found it                                ▲                         ┌──────────────────┐
            │                                         │ (4) not found           │ Bootstrap Loader │
            └─────────────────────────────────────────┴─────────────────────────│ (java.lang.*)    │
                                                         (3) not found          └──────────────────┘
Loading java.lang.String: Bootstrap already has it → returned at once → your "fake" class is never used.
```

### 3.4 📊 The life of a class (3 phases)

```
 LOADING            LINKING                                  INITIALIZATION
 read .class  ──▶  Verify   ──▶  Prepare   ──▶  Resolve ──▶  run static block,
 create Class obj  (check it      (memory for    (names to     assign static values
                    bytecode       statics,       symbolic      real
                    is valid)      set to         addres-
                                   default 0/     ses)
                                   null)
```

🧪 Take `static int x = 5;`. In **Prepare**, `x = 0`. Only in **Initialization** does it become `5`.
A class starts up the **first time you use it** (create an object, call a static method, read a static field), not when the JVM starts. That is why `ExceptionInInitializerError` can suddenly appear in the middle of a run.

### 3.5 Going further: Tomcat's ClassLoader tree (why each webapp has its own world)

```
Bootstrap
   └─ Platform
        └─ Application (Tomcat's JVM)
              └─ Common  (libraries shared by all webapps)
                    ├─ WebappClassLoader of app1   (app1's own libs)
                    └─ WebappClassLoader of app2   (app2's own libs)
```

- App1 and App2 can use **2 versions** of the same library without any conflict.
- ⚠️ To make this work, WebappClassLoader **turns the rule around**. It looks in `WEB-INF/classes` and `WEB-INF/lib` **first**, then asks its parent. Only JRE classes and the Servlet API (Jakarta EE) still go to the parent first.
- The price: you **cannot cast** an object from one loader to the type of the other loader ("`Foo cannot be cast to Foo`").

### 3.6 📊 JIT tiered compilation

```
Start   ──────▶ Tier 0: Interpreter (slow, starts fast, COUNTS calls/loop iterations)
                   │ past the "hot" threshold
                   ▼
            Tier 1-3: C1 (compiles fast, optimises little; may add profiling)
                   │ hotter still
                   ▼
            Tier 4: C2 (compiles slowly, optimises deeply: inlining, escape analysis...)
                   │ wrong assumption (e.g. an unexpected object type)
                   ▼
            DEOPTIMIZE ──▶ back to the Interpreter ──▶ the cycle repeats

Speed:        ░ ▒▒ ▓▓▓ ████   (low  ───────────────────────▶ high)
Time:             0 ................ warm-up (seconds to minutes) ................ stable
```

### 3.7 Updates and further notes

**Start faster with the AOT cache (Project Leyden).** You run the app once as a trial. The JVM saves the classes it loaded, and uses them again next time:

```bash
# Java 25+: one step to create the cache, the next one to run with it
java -XX:AOTCacheOutput=app.aot -jar app.jar
java -XX:AOTCache=app.aot -jar app.jar
```

This is not a GraalVM native image. It is **still a normal JVM**: the JIT works, reflection works. Only the start gets shorter.

**Resolve may come late.** In Linking, the Resolve step does not have to finish before Initialize. The JVM may wait until the code first needs that reference.
