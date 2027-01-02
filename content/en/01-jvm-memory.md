---
number: 1
title: "JVM, JRE, JDK & memory"
core: "The JVM runs your program and looks after its memory. Most Java incidents come down to one question: which part of the memory is full?"
ideas:
- "You write code with the **JDK**. You run it with the **JRE**. The **JVM** is the engine inside that runs the bytecode."
- "The **heap** holds objects, and all threads share it. A **stack** holds local variables, and each thread has its own."
- "The heap is only **one part** of the RAM. Metaspace, thread stacks, direct buffers and the code cache are outside it. So a pod can be OOMKilled while the heap still has room."
- "Read the **error message** before you add RAM. Each message names a different part of the memory."
quiz:
- q: "A Java pod is OOMKilled but the log shows no OutOfMemoryError. Why?"
  a: "All the RAM together (heap, metaspace, stacks, direct buffers, code cache) was more than the container limit, so Linux killed the process. The heap itself was not full, so the JVM had no error to report."
- q: "Where does a local variable of an object type live?"
  a: "The reference is on the thread's stack. The object it points to is on the heap."
- q: "Why doesn't raising -Xmx fix \"unable to create native thread\"?"
  a: "The error says the system cannot give you more threads, or the memory outside the heap is used up. A bigger heap leaves even less room outside it."
- q: "What is -Xms?"
  a: "The heap size when the app starts. It is also the floor: the JVM never makes the heap smaller than this."
sources:
- title: 'JEP 519: Compact Object Headers'
  url: https://openjdk.org/jeps/519
- title: 'JEP 534: Compact Object Headers by Default'
  url: https://openjdk.org/jeps/534
- title: "The java command and JVM flags"
  url: https://docs.oracle.com/en/java/javase/25/docs/specs/man/java.html
---

### 1.1 JDK ⊃ JRE ⊃ JVM

**In short:** the JDK contains the JRE, and the JRE contains the JVM, like three Russian dolls.

| Component | What it is | What it is for |
| --- | --- | --- |
| **JVM** | A virtual machine that runs bytecode | Runs programs, manages memory, GC, JIT |
| **JRE** | JVM + standard library | Only for **running** applications |
| **JDK** | JRE + developer tools | For **writing, building and debugging** programs, and for finding problems |

**The JVM in detail:**

- The JVM is a virtual machine that runs **bytecode** (`.class` files). You write a `.java` file. `javac` turns it into a `.class` file. The JVM reads and runs the `.class` file.
- That is why Java can say "**write once, run anywhere**". The same `.class` file runs on Windows, Linux and Mac. Each system has its own JVM, and that JVM turns the bytecode into the right machine code.
- "JVM" is really the name of a **specification**: a document that says how a JVM must behave. Several products follow it:
  - **HotSpot:** the default in Oracle JDK and OpenJDK. Almost everybody uses it.
  - **GraalVM:** can compile your app **before** it runs (**AOT**) into a native program. It starts very fast, so it suits cloud and serverless.
  - **OpenJ9** (IBM): made to **use less RAM**.

**The JRE in detail:** the JVM plus the standard library, such as `java.lang`, `java.util` and `java.io`. It is enough to run an app, but it has **no compiler**.

**The JDK in detail:** it adds these tools:

- `javac` compiles, `jar` packs files together, `javadoc` makes the documentation, `jdb` is the debugger.
- `jcmd`, `jconsole` and JMC (**JDK Mission Control**) let you look inside a JVM that is running.

🧪 **Example: the life of a program:**

```bash
javac Hello.java      # JDK: compiles to Hello.class (bytecode)
java Hello            # JVM: loads Hello.class and runs it
jcmd <pid> Thread.print   # JDK: shows the process's running threads
```

**Facts worth remembering:**

- Since **Java 11**, Oracle does not give a separate JRE any more. Want a small runtime? Use `jlink` to build one with only the modules you need.
- ✅ **In production, people usually install the full JDK**, not only the JRE. When something goes wrong, you need `jcmd` and **JFR** to look at the running app. Small "distroless" or JRE Docker images **have no `jcmd`**, so they are hard to debug (see section 28).

🎤 **Common question: "What is the difference between the JDK, JRE and JVM?"**

> "The JVM runs the bytecode and manages the memory. The JRE is the JVM plus the standard library, so it can run an app. The JDK is the JRE plus tools for developers, such as javac and jcmd. In production I usually install the JDK, because I need jcmd and JFR when there is a problem."

### 1.2 Memory areas

| Area | What it holds | Shared or private | Notes |
| --- | --- | --- | --- |
| **Heap** | Every **object** (`new ...`) | Shared by all threads | The GC works here. It has two parts: **Young** (Eden + 2 Survivors, S0/S1) and **Old/Tenured** |
| **Stack** | One **frame** for each method call: its parameters and local variables | **Each thread has its own** | About 512KB–1MB by default (`-Xss`). When the method returns, its frame is gone |
| **Metaspace** (Java 8+, replaces PermGen) | **Information about classes**: names, methods, constants | Shared | **Outside the heap** (native memory). It grows by itself |
| **PC register** | Which instruction the thread is running now | One per thread | Tiny. You almost never think about it |
| **Native memory** | Everything else outside the heap: direct buffers, thread stacks, JIT code cache |  | `-Xmx` does not limit it |

🧪 **Example: where does each variable live?**

```java
void process() {
    int count = 5;                       // count: on the STACK (local primitive)
    User u = new User("An");             // u (the reference): STACK;  the User object: HEAP
    String s = "hello";                  // reference: STACK; the "hello" string: String Pool (in the heap)
}   // method exits: the frame is removed → count, u and s are gone. The User object stays on the heap
    // until nothing references it any more and the GC cleans it up.
```

💡 **Think of an office:** a stack is the **scratch paper** on your own desk. You throw it away when the work is done. The heap is the **warehouse** that everyone shares, so someone has to clean it. That someone is the GC.

⚠️ **Three common memory errors.** The first two are `OutOfMemoryError`. The last one, `StackOverflowError`, is a different kind:

- `OutOfMemoryError: Java heap space`: the heap is full.
- `OutOfMemoryError: Metaspace`: too many classes were loaded. Often the app keeps creating or reloading classes.
- `StackOverflowError`: a method called itself too many times, and one thread's stack is full.

### 1.3 Thread & OS thread

A **platform thread** (`new Thread()`) is **one** real **operating system thread**. They go in pairs, **1–1**:

- Each thread **reserves** about **1MB of address space** for its stack (Linux x64). Real RAM is used only for the part of the stack that is really touched.
- Changing from one thread to another (a **context switch**) costs CPU time.
- If you create tens of thousands of threads, you run out of RAM or get the error `unable to create new native thread`.

🧪 **Example (do not do this in production):**

```java
for (int i = 0; i < 100_000; i++) {
    new Thread(() -> sleep(60_000)).start();   // ~100GB of virtual address space for stacks if it succeeds → OOM / native thread error
}
```

**Two kinds of thread are different. They are not 1–1 with an OS thread:**

- **Green threads** (Java 1.0–1.1): the JVM ran them itself, but they could use only one core. Java **dropped** them.
- **Virtual threads** (Java 21): see section 4.6.

**This is why we use thread pools.** You create a fixed number of threads once and use them again and again. Extra tasks wait in a queue (see section 7.1).

### 1.4 `-Xms` / `-Xmx` (clearing up a common misunderstanding)

- `-Xms`: the heap size the JVM **asks for when it starts**.
- `-Xmx`: the **biggest** the heap may become. Need more than that? You get `OutOfMemoryError: Java heap space`.

⚠️ **A common mistake:** "The GC tries to bring the **used** heap back down to Xms." **Wrong.** `-Xms` is the size at the start, and it is also the **floor**. After a GC the JVM may make the heap smaller (`MinHeapFreeRatio`/`MaxHeapFreeRatio` decide when), but never smaller than `-Xms`.

**When does the GC run?** Mostly when an area is **full, or nearly full**:

- **Eden is full:** Minor GC.
- **Old is full or nearly full:** Major / Full GC.
- Some GCs start earlier. G1 starts marking when Old reaches a limit called IHOP (section 2.2). ZGC watches how fast you create objects and starts by itself. And `System.gc()` asks for a GC directly.

🧪 **Example:** you set `-Xms512m -Xmx2g` and the heap uses 1.5GB. This is **normal**. The JVM let the heap grow from 512MB and had no reason to clean yet. 1.5GB does not mean you have a leak.

✅ **In a container (Docker/K8s):** set **`Xms = Xmx`**. Then the JVM asks for all its RAM once. Asking for more while the app is running is slow and can cause short stops.

⚠️ In a container, keep `Xmx` **smaller** than the memory limit. Metaspace, thread stacks and native memory need room too. If you forget this, the container is killed even though the heap is not full.

### 1.5 📊 Overview: from a `.java` file to a running program

```
┌───────────┐  javac   ┌────────────┐          ┌─────────────────────── JVM ───────────────────────┐
│ Hello.java│ ───────▶ │ Hello.class│ ───────▶ │ 1. ClassLoader  : loads .class into memory         │
│ (source)  │          │ (bytecode) │          │ 2. Runtime Data Areas (memory areas, see below)    │
└───────────┘          └────────────┘          │ 3. Execution Engine:                               │
                                               │      Interpreter ─ runs each instruction           │
                                               │      JIT (C1/C2) ─ compiles hot code               │
                                               │      GC           ─ cleans dead objects            │
                                               │ 4. Native interface (JNI) ─ calls C/C++ code       │
                                               └────────────────────────────────────────────────────┘
```

### 1.6 📊 The memory areas (which are shared, which are private)

```
┌─────────────────────── 1 JVM process    ──────────────────────────┐
│                                                                    │
│   SHARED by all threads                                            │
│   ┌───────────────────────────────┐  ┌─────────────────────────┐   │
│   │ HEAP  (-Xms .. -Xmx)          │  │ METASPACE (native mem)  │   │
│   │ ┌───────── Young ──────────┐  │  │ class metadata,         │   │
│   │ │ Eden │ S0 │ S1           │  │  │ methods, constants      │   │
│   │ └──────────────────────────┘  │  └─────────────────────────┘   │
│   │ ┌───────── Old / Tenured ──┐  │  ┌─────────────────────────┐   │
│   │ │ long-lived objects       │  │  │ CODE CACHE (JIT code)   │   │
│   │ └──────────────────────────┘  │  └─────────────────────────┘   │
│   └───────────────────────────────┘                                │
│                                                                    │
│   PRIVATE to each thread                                           │
│   ┌── Thread-1 ──┐ ┌── Thread-2 ──┐ ┌── Thread-3 ──┐               │
│   │ Stack (-Xss) │ │ Stack        │ │ Stack        │               │
│   │ ┌──────────┐ │ │ ┌──────────┐ │ │ ┌──────────┐ │               │
│   │ │ frame C()│ │ │ │ frame B()│ │ │ │ frame A()│ │               │
│   │ │ frame B()│ │ │ │ frame A()│ │ │ └──────────┘ │               │
│   │ │ frame A()│ │ │ └──────────┘ │ │ PC register  │               │
│   │ └──────────┘ │ │ PC register  │ └──────────────┘               │
│   │ PC register  │ └──────────────┘                                │
│   └──────────────┘                                                 │
└────────────────────────────────────────────────────────────────────┘
```

**How to read it:** `A()` calls `B()`, and `B()` calls `C()`. Now the stack has 3 frames, with C on top. When `C()` ends, its frame is gone. If a method calls itself and never stops, the stack fills up and you get `StackOverflowError`.

### 1.7 📊 Memory of a Java container (often asked about for K8s)

```
Container limit (e.g. 2 GiB)       ── exceed it → OOM-killed by Kubernetes
┌───────────────────────────────────────────────────────────────┐
│  Heap (-Xmx)        │ Metaspace │ Thread stacks │ Native/JIT/GC │
│  ~ 60–75% of limit  │ ~100–300MB│ N thread × 1MB│ direct buffer │
└───────────────────────────────────────────────────────────────┘
```

- ✅ Use `-XX:MaxRAMPercentage=70` instead of a fixed `-Xmx`. The JVM then works out the heap size from the container's RAM.
- ⚠️ The heap is not full, but the pod is `OOMKilled`? Look at **native memory**: too many threads, direct buffers, or metaspace.

### 1.8 Common JVM flags

| Flag | Meaning |
| --- | --- |
| `-Xms` / `-Xmx` | Heap size at the start / the biggest it may be |
| `-Xss` | Stack size of each thread |
| `-XX:MaxMetaspaceSize` | Metaspace limit (unlimited by default) |
| `-XX:MaxRAMPercentage` | Maximum heap as a % of container RAM |
| `-XX:+UseG1GC` / `-XX:+UseZGC` | Choose the GC |
| `-XX:MaxGCPauseMillis` | How long a pause you can accept (G1 tries to keep to it) |
| `-XX:+HeapDumpOnOutOfMemoryError` | Save a picture of the heap when memory runs out |
| `-XX:HeapDumpPath=/dumps` | Where heap dumps are saved |
| `-Xlog:gc*` | Write a GC log (Java 9+) |

### 1.9 Kinds of `OutOfMemoryError` and how to recognise them

| Message | Meaning | What to do |
| --- | --- | --- |
| `Java heap space` | The heap is full | Look for a leak, or raise Xmx |
| `GC overhead limit exceeded` | The GC works all the time but frees almost nothing | Usually a leak |
| `Metaspace` | Too many classes | Find what keeps creating or reloading classes |
| `unable to create native thread` (older JDKs: `unable to create new native thread`) | The system refuses to give more threads, or there is no RAM for them | Use fewer threads, a pool, or virtual threads |
| `Direct buffer memory` | No direct memory left (Netty, NIO) | Set `-XX:MaxDirectMemorySize` and check that buffers are given back |

### 1.10 Updates and further notes

**How big should the heap be in a container?** If you set nothing, the JVM uses at most **25%** of the container's RAM (the default of `MaxRAMPercentage`). When the container runs only one Java app, people usually set `-XX:MaxRAMPercentage=70` to `75`. The rest is for the memory outside the heap.

**Smaller object headers.** Every object has a small header. On a 64-bit JVM it can now be **8 bytes** instead of 12. Java 25 made this an official feature (`-XX:+UseCompactObjectHeaders`), and it is **on by default since Java 27**. An app with many small objects uses less heap, with no code change.

**The JRE today.** Since JDK 11, Oracle does not give a separate JRE. Use `jlink` to pack only the modules you need, or take a JRE image from another maker such as Eclipse Temurin.
