---
number: 28
title: 'Debug production: JFR & memory leak'
core: "First save the evidence, then restart. A heap dump shows who holds the memory. JFR shows where the CPU time goes."
ideas:
- "**JFR** costs very little, so it can run in production all the time."
- "A **heap dump** stops the app for a while, and it contains real user data. So first stop sending requests to this pod, and keep the file safe."
- "Take **two** heap dumps with some time in between and compare them. What grew? Then follow the **dominator tree** to the GC Root."
- "The usual causes: a cache without a limit, a `ThreadLocal` that nobody clears, a listener that nobody removes."
quiz:
- q: "RAM rises steadily after each Full GC. What does that mean?"
  a: "More and more objects stay alive. That is a sign of a leak. Take two heap dumps and compare them."
- q: "What is the difference between shallow size and retained size?"
  a: "Shallow size: only the object itself. Retained size: everything that would be free if this object were gone. Look at the second one."
- q: "The container uses a distroless image with no jcmd. What do you do?"
  a: "With kubectl debug you put a second container with a JDK next to it. It sees the same processes. Use the same user (UID)."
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

- Add `duration=60s` if it should stop by itself.
- With `maxsize`/`maxage` it can run day and night (24/7): new data **writes over the oldest**.

**Start it while the app runs (no restart):**

```bash
jcmd -l                                   # 1. get the PID
jcmd <PID> JFR.start name=x settings=profile duration=5m filename=/tmp/x.jfr   # 2. start
jcmd <PID> JFR.check                      # 3. check
jcmd <PID> JFR.stop name=x                # stop
jcmd <PID> JFR.dump filename=snap.jfr     # dump snapshot
```

- `settings=default`: costs ~**1%**, you can leave it on. `settings=profile`: ~**2%**, more details when you look for a problem.

**In Kubernetes:**

```bash
kubectl exec -it <pod> -- bash
jps -l && jcmd ...                        # run JFR as above
kubectl cp <pod>:/tmp/x.jfr ./x.jfr       # copy the file to your machine
```

- ⚠️ You need `jcmd`, and only an image with the **full JDK** has it (not distroless, not JRE). You do not want to change the image? Put a helper container next to it: `kubectl debug -it <pod> --image=eclipse-temurin:25-jdk --target=<container>` (with the same UID as the app).
- `kubectl cp` works only if `tar` is in the container.
- **Distroless image?** Turn JFR on **when the app starts**, and write the file to a **volume**.

**Analysis:** **JDK Mission Control (JMC)**; CLI: `jfr summary`, `jfr print --events jdk.GCHeapSummary`.

### 28.2 Start it from your app

- **The `jdk.jfr` API (Java 9+, and 8u262+):**

```java
Recording r = new Recording(Configuration.getConfiguration("profile"));
r.start();  /* ...wait... */  r.stop();  r.dump(Path.of("/tmp/x.jfr"));
```

Make REST endpoints for it: `/admin/jfr/start`, `/admin/jfr/stop/{id}`, `/admin/jfr/list`.
⚠️ **Only admins inside your network may use them.** A recording can contain **secret data**, and it costs some CPU.

- **JMX:** `FlightRecorderMXBean` (`newRecording`, `startRecording`, `stopRecording`, `copyTo`); enable `-Dcom.sun.management.jmxremote.port=9010` (production needs **auth/SSL**). Or use the **jconsole/VisualVM** GUI.
- **By itself:** a `@Scheduled` job looks at the heap. Is it **over 85%**? Then it starts a recording, and you **have the moment when it went wrong**.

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

**Turn these on today, before something goes wrong**

```bash
java -XX:+HeapDumpOnOutOfMemoryError -XX:HeapDumpPath=/dumps \
     -XX:StartFlightRecording=maxage=6h,maxsize=250m,filename=/dumps/app.jfr \
     -jar app.jar
```

**A heap dump while the app runs.** Use `jcmd`. It runs a Full GC first and then takes only the living objects.

```bash
jcmd <pid> GC.heap_dump /dumps/heap.hprof
jcmd <pid> Thread.dump_to_file -format=json /dumps/threads.json   # Java 21+, includes virtual threads
```

**New in JFR.** Java 25 measures CPU time better on Linux (JEP 509, experimental), and can measure a method without code changes (JEP 520). Java 27 hides secret data such as environment variables in the recording (JEP 536).
