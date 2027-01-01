---
number: 28
title: 'Debug production: JFR & memory leak'
part: F
core: Thu bằng chứng trước, restart sau. Heap dump và JFR cho biết ai giữ bộ nhớ và CPU đi đâu.
ideas:
- '**JFR** chạy được trên production với chi phí thấp, hợp để bật liên tục.'
- '**Heap dump** dừng app và chứa dữ liệu thật của người dùng: lấy pod ra khỏi tải trước, cất giữ cẩn thận.'
- So **hai** heap dump cách nhau một thời gian, rồi lần theo **dominator tree** tới GC Root.
- Leak thường là cache không giới hạn, `ThreadLocal` không dọn, listener không gỡ.
quiz:
- q: RAM tăng đều sau mỗi Full GC. Nghĩa là gì?
  a: 'Lượng object sống sót tăng dần: dấu hiệu memory leak. Lấy hai heap dump để so.'
- q: Shallow size và retained size khác nhau thế nào?
  a: Shallow là bản thân object. Retained là tổng bộ nhớ được giải phóng nếu object đó biến mất; đây mới là số cần nhìn.
- q: Container dùng image distroless, không có jcmd. Làm sao?
  a: Dùng kubectl debug gắn ephemeral container có JDK vào cùng process namespace, chạy cùng UID.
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

### 28.1 Tạo file JFR

**Khi khởi động app:**

```bash
java -XX:StartFlightRecording=filename=app.jfr,maxsize=250MB,maxage=1d,dumponexit=true -jar app.jar
```

- Thêm `duration=60s` nếu muốn tự dừng.
- `maxsize`/`maxage` → **circular buffer** chạy 24/7 (ghi đè dữ liệu cũ).

**Attach khi app đang chạy (không restart):**

```bash
jcmd -l                                   # 1. lấy PID
jcmd <PID> JFR.start name=x settings=profile duration=5m filename=/tmp/x.jfr   # 2. bắt đầu
jcmd <PID> JFR.check                      # 3. kiểm tra
jcmd <PID> JFR.stop name=x                # dừng
jcmd <PID> JFR.dump filename=snap.jfr     # dump snapshot
```

- `settings=default`: ~**1%** overhead, chạy liên tục. `settings=profile`: ~**2%**, chi tiết hơn để điều tra.

**Trong Kubernetes:**

```bash
kubectl exec -it <pod> -- bash
jps -l && jcmd ...                        # chạy JFR như trên
kubectl cp <pod>:/tmp/x.jfr ./x.jfr       # kéo file về máy
```

- ⚠️ Image cần **JDK đầy đủ** (không phải distroless/JRE) mới có `jcmd`. Không muốn đổi image thì dùng ephemeral container: `kubectl debug -it <pod> --image=eclipse-temurin:25-jdk --target=<container>` (cùng UID với app mới attach được).
- `kubectl cp` cần có `tar` trong container.
- Nếu dùng **distroless**: bật JFR **ngay từ lúc start** và **mount volume** để lấy file.

**Phân tích:** **JDK Mission Control (JMC)**; CLI: `jfr summary`, `jfr print --events jdk.GCHeapSummary`.

### 28.2 Trigger bằng API

- **`jdk.jfr` API (Java 9+, và 8u262+):**

```java
Recording r = new Recording(Configuration.getConfiguration("profile"));
r.start();  /* ...chờ... */  r.stop();  r.dump(Path.of("/tmp/x.jfr"));
```

Bọc thành REST: `/admin/jfr/start`, `/admin/jfr/stop/{id}`, `/admin/jfr/list`.
⚠️ **Phải bảo vệ** (internal + role admin) vì JFR có thể chứa **dữ liệu nhạy cảm** và có overhead.

- **JMX:** `FlightRecorderMXBean` (`newRecording`, `startRecording`, `stopRecording`, `copyTo`); bật `-Dcom.sun.management.jmxremote.port=9010` (production cần **auth/SSL**). Hoặc dùng **jconsole/VisualVM** bằng GUI.
- **Tự động:** `@Scheduled` check heap **> 85%** rồi **tự bắt đầu recording** để **bắt đúng thời điểm sự cố**.

### 28.3 📊 Quy trình xử lý sự cố memory trong production

```
 Cảnh báo memory pod tăng ─▶ ① Xem trend (CloudWatch/APM): tăng dần hay có răng cưa?
                                 │
                                 ▼
                          ② Bắt JFR (jcmd JFR.start ...) lúc sự cố  ─▶ JMC: Allocation by Class, Old Object Sample, GC pause
                                 │ vẫn nghi leak
                                 ▼
                          ③ Heap dump (jmap / HeapDumpOnOutOfMemoryError) ─▶ Eclipse MAT: Dominator Tree, Leak Suspects, GC Roots
                                 │
                                 ▼
                          ④ Tìm "ai giữ object" ─▶ sửa (cache eviction, ThreadLocal.remove, close resource...)
                                 │
                                 ▼
                          ⑤ Deploy ─▶ theo dõi lại đồ thị ─▶ thêm test/cảnh báo phòng ngừa
```

### 28.4 📊 Lấy JFR trong Kubernetes

```
 Dev ─kubectl exec─▶ Pod (JDK đầy đủ) ─▶ jcmd <PID> JFR.start ... filename=/tmp/x.jfr
 Dev ◀─kubectl cp pod:/tmp/x.jfr ./x.jfr
 Dev ─▶ mở bằng JDK Mission Control
 Distroless (không có jcmd): bật sẵn -XX:StartFlightRecording lúc start, ghi ra volume được mount, rồi lấy file từ volume.
```

### 28.5 Cập nhật và mở rộng

**Bật sẵn trước khi có sự cố**

```bash
java -XX:+HeapDumpOnOutOfMemoryError -XX:HeapDumpPath=/dumps \
     -XX:StartFlightRecording=maxage=6h,maxsize=250m,filename=/dumps/app.jfr \
     -jar app.jar
```

**Lấy dump khi app đang chạy.** `jcmd` là công cụ nên dùng; mặc định chỉ lấy object còn sống (có chạy Full GC trước).

```bash
jcmd <pid> GC.heap_dump /dumps/heap.hprof
jcmd <pid> Thread.dump_to_file -format=json /dumps/threads.json   # Java 21+, có cả virtual thread
```

**JFR mới hơn.** Java 25 thêm đo thời gian CPU chính xác hơn trên Linux (JEP 509, thử nghiệm) và đo thời gian method không cần sửa code (JEP 520). Java 27 tự che dữ liệu nhạy cảm như biến môi trường trong bản ghi (JEP 536).
