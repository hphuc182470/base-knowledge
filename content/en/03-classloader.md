---
number: 3
title: ClassLoader & JIT
part: A
core: "The ClassLoader decides which class is loaded and from where; the JIT turns frequently run code into optimised machine code."
ideas:
- "**Parent delegation**: ask the parent first, load it yourself second. This keeps core classes from being impersonated."
- "A class's identity = **fully qualified name + class loader**. The same name from different loaders means two different classes."
- "`ClassNotFoundException` means a lookup by name found nothing; `NoClassDefFoundError` means the class was there at compile time but is missing, or failed to initialise, at run time."
- "Java apps are **slow right after startup** because the JIT has not compiled anything yet. Performance measurements need a warm-up."
quiz:
- q: "Why can't you write your own java.lang.String to replace the real one?"
  a: "Parent delegation makes the Bootstrap loader load the real one first. The JVM also forbids other loaders from defining classes in java.* packages."
- q: "When does a class's static block run?"
  a: "In the Initialize step, the first time the class is actively used: creating an instance, calling a static method, or reading a static field that is not a compile-time constant."
- q: "How does Tomcat let two apps use two different versions of a library?"
  a: "Each app has its own WebappClassLoader, and that loader looks in WEB-INF before asking its parent."
sources:
- title: Tomcat 11 Class Loader How-To
  url: https://tomcat.apache.org/tomcat-11.0-doc/class-loader-howto.html
- title: 'JEP 514: Ahead-of-Time Command-Line Ergonomics'
  url: https://openjdk.org/jeps/514
- title: "JVM Specification, chapter 5: Loading, Linking, Initializing"
  url: https://docs.oracle.com/javase/specs/jvms/se25/html/jvms-5.html
---

### 3.1 ClassLoader & Parent Delegation

The **ClassLoader** loads `.class` files into the JVM when they are needed. There are **3 levels**:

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

**Parent delegation:** when class `X` must be loaded, a loader **asks its parent first**, the parent asks the grandparent… Only when **nobody above** can find it does the current loader load it itself.

**Why is it designed this way?**

1. **Security:** nobody can put a fake `java.lang.String` on the classpath to override the core class, because Bootstrap is always asked first and returns the real `String`.
2. **No duplicate loading:** if 2 different loaders load a class named `com.x.Foo`, the JVM treats them as **2 different types** → a very confusing `ClassCastException`: "`Foo cannot be cast to Foo`".

🧪 **A real case of the second problem:** an app server (Tomcat) hosts many web apps, each with its own ClassLoader. If a library is loaded twice by 2 different loaders and objects are passed between them, you see strange cast errors even though the class names are identical.

### 3.2 JIT – Tiered Compilation

**The problem:** bytecode run by the **interpreter** (one instruction at a time) **starts fast but runs slowly**. Machine code runs fast but takes time to compile.

**The JVM's solution:** watch the code as it runs and **compile only the "hot" parts** (those run many times) to machine code.

- **C1 compiler:** compiles **fast**, optimises **little**.
- **C2 compiler:** compiles **slowly**, optimises **deeply** (method inlining, *escape analysis*, removing array bounds checks…).

**The tiers:**

```
Tier 0: Interpreter
Tier 1,2,3: C1 (with/without profiling)
Tier 4: C2 (highest optimisation)
```

The JVM **counts method calls** and **loop iterations (loop back-edges)**; past a threshold, the code is promoted.

**Deoptimization:** C2 optimises based on **assumptions** (e.g. "this variable is always an `ArrayList`"). If an assumption later proves wrong → the JVM **drops the optimised code, goes back to the interpreter**, then recompiles.

**Practical consequences:**

- You need a **JIT warm-up**: an app that has just started is usually slower than it is a few minutes later. That is why load tests must warm up first.
- **Hand-written microbenchmarks** (a `for` loop of a few thousand runs timed with `System.nanoTime`) often give **misleading** results → use **JMH** (Java Microbenchmark Harness), which warms up by itself and prevents optimisations from spoiling the measurement.

💡 **An analogy:** it is like a new employee. At first they do everything by the manual (interpreter); for work that repeats often they find a shortcut (C1), and eventually become an expert who does it extremely fast (C2). But if the requirements change unexpectedly, it is back to the manual (deopt).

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

🧪 `static int x = 5;`: in **Prepare**, `x = 0`; only at **Initialization** does it become `5`.
A class is initialised the **first time it is used** (creating an object, calling a static method, accessing a static field), not when the JVM starts → which is why `ExceptionInInitializerError` can appear "out of nowhere" in the middle of a run.

### 3.5 Going further: Tomcat's ClassLoader tree (why each webapp has its own world)

```
Bootstrap
   └─ Platform
        └─ Application (Tomcat's JVM)
              └─ Common  (libraries shared by all webapps)
                    ├─ WebappClassLoader of app1   (app1's own libs)
                    └─ WebappClassLoader of app2   (app2's own libs)
```

- App1 and App2 can use **2 different versions** of the same library without clashing.
- ⚠️ To make that work, WebappClassLoader **reverses** parent delegation: it looks in `WEB-INF/classes` and `WEB-INF/lib` **first**, then asks its parent. The exceptions are JRE classes and the Servlet API (Jakarta EE), which still go to the parent first.
- The trade-off: an object created by one loader **cannot be cast** to the other loader's type ("`Foo cannot be cast to Foo`").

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

**Faster startup with the AOT cache (Project Leyden).** The JVM can save the results of class loading and linking from a trial run and reuse them:

```bash
# Java 25+: one step to create the cache, the next one to run with it
java -XX:AOTCacheOutput=app.aot -jar app.jar
java -XX:AOTCache=app.aot -jar app.jar
```

Unlike a GraalVM native image, this is **still a full JVM**: the JIT still runs and reflection still works; only startup gets shorter.

**Resolve may happen late.** The Resolve step in Linking does not have to finish before Initialize; the JVM may wait until a reference is first used.
