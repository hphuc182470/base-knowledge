---
number: 28
title: 'Debug production: JFR & memory leak'
part: F
core: "Collect evidence first, restart second. Heap dumps and JFR show who holds the memory and where the CPU goes."
ideas:
- "**JFR** runs in production at low cost, so it can stay on all the time."
- "A **heap dump** pauses the app and contains real user data: take the pod out of traffic first, and store the file carefully."
- "Compare **two** heap dumps taken some time apart, then follow the **dominator tree** to the GC Root."
- "Leaks are usually unbounded caches, `ThreadLocal`s not cleaned up, or listeners never removed."
quiz:
- q: "RAM rises steadily after each Full GC. What does that mean?"
  a: "The set of surviving objects keeps growing: a sign of a memory leak. Take two heap dumps and compare."
- q: "What is the difference between shallow size and retained size?"
  a: "Shallow is the object itself. Retained is all the memory that would be freed if the object disappeared; that is the number to look at."
- q: "The container uses a distroless image with no jcmd. What do you do?"
  a: "Use kubectl debug to attach an ephemeral container with a JDK to the same process namespace, running as the same UID."
sources:
- title: jcmd
  url: https://docs.oracle.com/en/java/javase/25/docs/specs/man/jcmd.html
- title: 'JEP 520: JFR Method Timing & Tracing'
  url: https://openjdk.org/jeps/520
- title: 'Kubernetes: Ephemeral containers'
  url: https://kubernetes.io/docs/concepts/workloads/pods/ephemeral-containers/
- title: Eclipse Memory Analyzer
  url: https://eclipse.dev/mat/
---

### 28.1 Creating a JFR file

**When starting the app:**

```bash
java -XX:StartFlightRecording=filename=app.jfr,maxsize=250MB,maxage=1d,dumponexit=true -jar app.jar
```

- Add `duration=60s` if you want it to stop by itself.
- `maxsize`/`maxage` → a **circular buffer** running 24/7 (overwrites old data).

**Attaching while the app runs (no restart):**

```bash
jcmd -l                                   # 1. get the PID
jcmd <PID> JFR.start name=x settings=profile duration=5m filename=/tmp/x.jfr   # 2. start
jcmd <PID> JFR.check                      # 3. check
jcmd <PID> JFR.stop name=x                # stop
jcmd <PID> JFR.dump filename=snap.jfr     # dump snapshot
```

- `settings=default`: ~**1%** overhead, for continuous use. `settings=profile`: ~**2%**, more detail for investigations.

**In Kubernetes:**

```bash
kubectl exec -it <pod> -- bash
jps -l && jcmd ...                        # run JFR as above
kubectl cp <pod>:/tmp/x.jfr ./x.jfr       # copy the file to your machine
```

- ⚠️ The image needs a **full JDK** (not distroless/JRE) to have `jcmd`. To avoid changing the image, use an ephemeral container: `kubectl debug -it <pod> --image=eclipse-temurin:25-jdk --target=<container>` (attaching requires the same UID as the app).
- `kubectl cp` needs `tar` in the container.
- With **distroless**: turn JFR on **at startup** and **mount a volume** to get the file.

**Analysis:** **JDK Mission Control (JMC)**; CLI: `jfr summary`, `jfr print --events jdk.GCHeapSummary`.

### 28.2 Triggering through an API

- **The `jdk.jfr` API (Java 9+, and 8u262+):**

```java
Recording r = new Recording(Configuration.getConfiguration("profile"));
r.start();  /* ...wait... */  r.stop();  r.dump(Path.of("/tmp/x.jfr"));
```

Wrap it in REST: `/admin/jfr/start`, `/admin/jfr/stop/{id}`, `/admin/jfr/list`.
⚠️ **It must be protected** (internal + admin role), because JFR may contain **sensitive data** and adds overhead.

- **JMX:** `FlightRecorderMXBean` (`newRecording`, `startRecording`, `stopRecording`, `copyTo`); enable `-Dcom.sun.management.jmxremote.port=9010` (production needs **auth/SSL**). Or use the **jconsole/VisualVM** GUI.
- **Automatic:** a `@Scheduled` check for heap **> 85%** that **starts a recording by itself**, to **catch the moment of the incident**.

### 28.3 📊 Handling a memory incident in production

```
 Alert: pod memory rising ──────────────────────────▶ ① Look at the trend (CloudWatch/APM): steady rise or sawtooth?
                                 │
                                 ▼
                          ② Capture JFR (jcmd JFR.start ...) during the incident             ─▶ JMC: Allocation by Class, Old Object Sample, GC pause
                                 │ still suspect a leak
                                 ▼
                          ③ Heap dump (jmap / HeapDumpOnOutOfMemoryError) ──────────────────────────▶ Eclipse MAT: Dominator Tree, Leak Suspects, GC Roots
                                 │
                                 ▼
                          ④ Find "who holds the objects" ─────────────────▶ fix (cache eviction, ThreadLocal.remove, close resource...)
                                 │
                                 ▼
                          ⑤ Deploy ─▶ watch the graph again ────────────────────────▶ add tests/alerts as prevention
```

### 28.4 📊 Getting JFR out of Kubernetes

```
 Dev ─kubectl exec─▶ Pod (full JDK)   ─▶ jcmd <PID> JFR.start ... filename=/tmp/x.jfr
 Dev ◀─kubectl cp pod:/tmp/x.jfr ./x.jfr
 Dev ─▶ open in JDK Mission Control
 Distroless (no jcmd): enable -XX:StartFlightRecording at startup, write to a mounted volume, then take the file from the volume.
```

### 28.5 Updates and further notes

**Turn these on before an incident happens**

```bash
java -XX:+HeapDumpOnOutOfMemoryError -XX:HeapDumpPath=/dumps \
     -XX:StartFlightRecording=maxage=6h,maxsize=250m,filename=/dumps/app.jfr \
     -jar app.jar
```

**Taking a dump while the app runs.** `jcmd` is the recommended tool; by default it takes only live objects (it runs a Full GC first).

```bash
jcmd <pid> GC.heap_dump /dumps/heap.hprof
jcmd <pid> Thread.dump_to_file -format=json /dumps/threads.json   # Java 21+, includes virtual threads
```

**Newer JFR.** Java 25 adds more accurate CPU-time profiling on Linux (JEP 509, experimental) and method timing without code changes (JEP 520). Java 27 automatically redacts sensitive data such as environment variables in recordings (JEP 536).
