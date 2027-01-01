---
number: 1
title: "JVM, JRE, JDK & memory"
part: A
core: "The JVM turns bytecode into machine instructions and manages memory for you; most Java production incidents come down to one question: which memory area is running out?"
ideas:
- "The **JDK** is for writing code, the **JRE** is for running it, and the **JVM** is the engine inside that executes bytecode."
- "The **heap** holds objects and is shared by all threads; a **stack** holds local variables and belongs to a single thread."
- "The heap is only **part** of the process's RAM. Metaspace, thread stacks, direct buffers and the code cache live outside it, so a pod can be OOMKilled while the heap still has room."
- "Read the exact **error message** before adding RAM: each kind of OOM points to a different memory area."
quiz:
- q: "A Java pod is OOMKilled but the log shows no OutOfMemoryError. Why?"
  a: "The process's total RAM (heap + metaspace + stacks + direct buffers + code cache) exceeded the container limit, so the kernel killed the process. The JVM never got to throw an error because the heap itself was not full."
- q: "Where does a local variable of an object type live?"
  a: "The reference lives on the thread's stack; the object it points to lives on the heap."
- q: "Why doesn't raising -Xmx fix \"unable to create native thread\"?"
  a: "That error means the OS thread/process limit was reached or memory outside the heap ran out. A bigger heap leaves even less room outside the heap."
- q: "What is -Xms?"
  a: "The heap size at startup, and also the floor: the JVM will not shrink the heap below it."
sources:
- title: 'JEP 519: Compact Object Headers'
  url: https://openjdk.org/jeps/519
- title: 'JEP 534: Compact Object Headers by Default'
  url: https://openjdk.org/jeps/534
- title: "The java command and JVM flags"
  url: https://docs.oracle.com/en/java/javase/25/docs/specs/man/java.html
---

### 1.1 JDK ⊃ JRE ⊃ JVM

**In short:** the JDK contains the JRE, and the JRE contains the JVM, like three nested Russian dolls.

| Component | What it is | What it is for |
| --- | --- | --- |
| **JVM** | A virtual machine that runs bytecode | Runs programs, manages memory, GC, JIT |
| **JRE** | JVM + standard library | Only for **running** applications |
| **JDK** | JRE + development tools | For **writing, building, debugging and diagnosing** applications |

**The JVM in detail:**

- The JVM is a virtual machine that runs **bytecode** (`.class` files). You write `.java` → `javac` compiles it to `.class` → the JVM reads and runs the `.class`.
- That is what makes "**write once, run anywhere**" possible: the same `.class` file runs on Windows, Linux and Mac because each operating system has its own JVM that "translates" bytecode into the right machine instructions.
- The JVM is only a **specification**, a description of how a JVM must behave. There are several **implementations** of it:
  - **HotSpot:** the Oracle/OpenJDK default and the most widely used.
  - **GraalVM:** supports **AOT** (compiling ahead of time to a native executable) and starts very fast → a good fit for cloud-native and serverless.
  - **OpenJ9** (IBM): optimised to **use less RAM**.

**The JRE in detail:** the JVM plus the standard library, such as `java.lang`, `java.util`, `java.io`… Enough to run an app, but **without** a compiler.

**The JDK in detail:** adds these tools:

- `javac` (compile), `jar` (package), `javadoc` (generate docs), `jdb` (debugger);
- `jcmd`, `jconsole`, JMC (**JDK Mission Control**) to monitor and diagnose a running JVM.

🧪 **Example: the life of a program:**

```bash
javac Hello.java      # JDK: compiles to Hello.class (bytecode)
java Hello            # JVM: loads Hello.class and runs it
jcmd <pid> Thread.print   # JDK: shows the process's running threads
```

**Facts worth remembering:**

- Since **Java 11**, Oracle no longer ships a separate JRE. For a small runtime, use `jlink` to build your own minimal one with only the modules you need.
- ✅ **Production usually installs the full JDK** (not just the JRE), because in an incident you need `jcmd` and **JFR** to diagnose the live machine. "Distroless/JRE" Docker images are small but **have no `jcmd`** → hard to debug (see section 28).

🎤 **Common question: "What is the difference between the JDK, JRE and JVM?"**

> "The JVM runs bytecode and manages memory. The JRE is the JVM plus the standard library, enough to run an app. The JDK is the JRE plus developer tools such as javac and jcmd. In production I usually install the JDK so that jcmd and JFR are there when I need to diagnose something."

### 1.2 Memory areas

| Area | What it holds | Shared or private | Notes |
| --- | --- | --- | --- |
| **Heap** | All **objects** (`new ...`) | Shared by all threads | Where the GC works. Split into **Young** (Eden + 2 Survivors, S0/S1) and **Old/Tenured** |
| **Stack** | A **frame** per method call: local variables, parameters | **One stack per thread** | About 512KB–1MB by default (`-Xss`). The frame is dropped when the method returns |
| **Metaspace** (Java 8+, replaces PermGen) | **Class metadata** (class names, methods, constants…) | Shared | Lives **outside the heap** (native memory) and grows on its own |
| **PC register** | Address of the instruction being executed | One per thread | Tiny; rarely a concern |
| **Native memory** | Memory outside the heap (direct buffers, thread stacks, JIT code cache…) |  | Not limited by `-Xmx` |

🧪 **Example: where does each variable live?**

```java
void process() {
    int count = 5;                       // count: on the STACK (local primitive)
    User u = new User("An");             // u (the reference): STACK;  the User object: HEAP
    String s = "hello";                  // reference: STACK; the "hello" string: String Pool (in the heap)
}   // method exits: the frame is removed → count, u and s are gone. The User object stays on the heap
    // until nothing references it any more and the GC cleans it up.
```

💡 **An analogy:** the stack is each person's **scratch paper** (private, thrown away when the work is done). The heap is the company's **shared warehouse** (anyone can use it, and someone has to clean it = the GC).

⚠️ **Three common memory errors** (the first two are `OutOfMemoryError`; the last is `StackOverflowError`, a different kind of error):

- `OutOfMemoryError: Java heap space` → the heap is full.
- `OutOfMemoryError: Metaspace` → too many classes loaded (usually dynamic class loading or endless hot reloads).
- `StackOverflowError` → recursion went too deep and one thread's stack is full.

### 1.3 Thread & OS thread

A **platform thread** (`new Thread()`) maps **1–1** to an **operating system thread**:

- Each thread **reserves** about **1MB of virtual address space** for its stack (Linux x64); physical RAM is only consumed gradually, for the part of the stack actually used.
- Switching between threads (a **context switch**) costs CPU.
- Carelessly creating tens of thousands of threads → out of RAM, or the error `unable to create new native thread`.

🧪 **Example (do not do this in production):**

```java
for (int i = 0; i < 100_000; i++) {
    new Thread(() -> sleep(60_000)).start();   // ~100GB of virtual address space for stacks if it succeeds → OOM / native thread error
}
```

**Exceptions: two kinds of thread that do not map 1–1 to an OS thread:**

- **Green threads** (Java 1.0–1.1): scheduled by the JVM, but unable to use multiple cores → **dropped**.
- **Virtual threads** (Java 21): see section 4.6.

**That is why we use thread pools:** create a fixed number of threads up front and reuse them; extra tasks wait in a queue (see section 7.1).

### 1.4 `-Xms` / `-Xmx` (clearing up a common misunderstanding)

- `-Xms`: the heap size the JVM **requests up front** at startup (initial heap).
- `-Xmx`: the **maximum** heap size. Exceed it → `OutOfMemoryError: Java heap space`.

⚠️ **Common misconception:** "Xms is a baseline, and the GC tries to bring the **used** heap back to it". **Wrong.** `-Xms` is the heap size at startup and also the **floor**: the JVM may shrink the heap after a GC (following `MinHeapFreeRatio`/`MaxHeapFreeRatio`) but never below `-Xms`.

**When does the GC run?** Mostly when the area in question is **full or reaches a threshold**:

- **Eden full** → Minor GC.
- **Old full / nearly full** → Major / Full GC.
- In addition: G1 starts marking **early**, when Old reaches the IHOP threshold (section 2.2); ZGC runs proactively based on the allocation rate; and `System.gc()` requests a GC directly.

🧪 **Example:** `-Xms512m -Xmx2g`. The heap is using 1.5GB, which is **perfectly normal**: the JVM has grown the heap from 512MB and has had no reason to clean up yet. Using 1.5GB does not mean there is a leak.

✅ **Best practice in containers (Docker/K8s):** set **`Xms = Xmx`** so the JVM does not have to request RAM from the OS bit by bit (doing so at run time is costly and can cause stalls).

⚠️ In a container, keep `Xmx` **below** the container's memory limit (leaving room for metaspace, thread stacks and native memory). Otherwise the container is OOM-killed even though the heap is not full.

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
│   │ │ long-lived objects       │  │  │ CODE CACHE (code JIT)   │   │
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

**How to read it:** if `A()` calls `B()` and `B()` calls `C()`, the stack has 3 stacked frames (C on top). When `C()` finishes, C's frame is dropped. Recursion with no stopping point → the stack fills up → `StackOverflowError`.

### 1.7 📊 Memory of a Java container (often asked about for K8s)

```
Container limit (e.g. 2 GiB)       ── exceed it → OOM-killed by Kubernetes
┌───────────────────────────────────────────────────────────────┐
│  Heap (-Xmx)        │ Metaspace │ Thread stacks │ Native/JIT/GC │
│  ~ 60–75% of limit  │ ~100–300MB│ N thread × 1MB│ direct buffer │
└───────────────────────────────────────────────────────────────┘
```

- ✅ Set `-XX:MaxRAMPercentage=70` (the JVM computes Xmx as a % of container RAM) instead of hardcoding `-Xmx`.
- ⚠️ The heap is not full but the pod is still `OOMKilled` → usually **native memory** (too many threads, direct buffers, metaspace), not the heap.

### 1.8 Common JVM flags

| Flag | Meaning |
| --- | --- |
| `-Xms` / `-Xmx` | Initial / maximum heap |
| `-Xss` | Stack size per thread |
| `-XX:MaxMetaspaceSize` | Metaspace limit (unlimited by default) |
| `-XX:MaxRAMPercentage` | Maximum heap as a % of container RAM |
| `-XX:+UseG1GC` / `-XX:+UseZGC` | Choose the GC |
| `-XX:MaxGCPauseMillis` | G1's pause target |
| `-XX:+HeapDumpOnOutOfMemoryError` | Dump the heap automatically on OOM |
| `-XX:HeapDumpPath=/dumps` | Where heap dumps are saved |
| `-Xlog:gc*` | Write a GC log (Java 9+) |

### 1.9 Kinds of `OutOfMemoryError` and how to recognise them

| Message | Meaning | What to do |
| --- | --- | --- |
| `Java heap space` | The heap is full | Look for a leak / raise Xmx |
| `GC overhead limit exceeded` | The GC runs constantly but frees very little | Usually a leak |
| `Metaspace` | Too many classes | Check dynamic class loading and hot reloads |
| `unable to create native thread` (older JDKs: `unable to create new native thread`) | No permission/RAM left to create OS threads | Use fewer threads, a pool, or virtual threads |
| `Direct buffer memory` | Out of direct memory (Netty, NIO) | Limit with `-XX:MaxDirectMemorySize`; check that buffers are released |

### 1.10 Updates and further notes

**Sizing the heap in a container.** Without `-Xmx`, the JVM takes at most **25%** of the container's RAM (the `MaxRAMPercentage` default). If the container runs a single Java app, `-XX:MaxRAMPercentage=70` to `75` is typical, leaving the rest for memory outside the heap.

**Compact object headers.** On 64-bit JVMs the object header shrinks from 12 bytes to **8 bytes**. It became a product feature in Java 25 (enabled with `-XX:+UseCompactObjectHeaders`) and is **on by default since Java 27**. Apps with many small objects use less heap with no code changes.

**The JRE today.** Since JDK 11, Oracle no longer ships a separate JRE. For a small runtime, use `jlink` to package only the modules you need, or use a JRE image from a distribution such as Eclipse Temurin.
