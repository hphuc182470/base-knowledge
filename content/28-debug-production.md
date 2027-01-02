---
number: 28
title: 'Debug production: JFR & memory leak'
core: "Lưu bằng chứng trước, rồi mới khởi động lại. Heap dump cho biết ai giữ bộ nhớ. JFR cho biết CPU chạy vào đâu."
ideas:
- "**JFR** tốn rất ít, nên có thể bật suốt trên production."
- "**Heap dump** làm app dừng một lúc, và chứa dữ liệu người dùng thật. Nên trước hết ngừng gửi request vào pod đó, và giữ file cẩn thận."
- "Lấy **hai** heap dump cách nhau một lúc rồi so sánh. Cái gì đã tăng? Rồi lần theo **dominator tree** tới GC Root."
- "Nguyên nhân quen thuộc: cache không giới hạn, `ThreadLocal` không ai dọn, listener không ai gỡ."
quiz:
- q: RAM tăng đều sau mỗi Full GC. Nghĩa là gì?
  a: "Ngày càng nhiều object sống sót. Đó là dấu hiệu leak. Lấy hai heap dump rồi so sánh."
- q: Shallow size và retained size khác nhau thế nào?
  a: "Shallow size: chỉ bản thân object. Retained size: toàn bộ bộ nhớ được trả lại nếu object này biến mất. Hãy nhìn con số thứ hai."
- q: Container dùng image distroless, không có jcmd. Làm sao?
  a: "Dùng kubectl debug để gắn thêm một container có JDK bên cạnh. Nó thấy cùng các process. Nhớ dùng đúng user (UID)."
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

- Thêm `duration=60s` nếu muốn nó tự dừng.
- Với `maxsize`/`maxage` nó chạy được ngày đêm (24/7): dữ liệu mới **ghi đè lên dữ liệu cũ nhất**.

**Bật khi app đang chạy (không khởi động lại):**

```bash
jcmd -l                                   # 1. lấy PID
jcmd <PID> JFR.start name=x settings=profile duration=5m filename=/tmp/x.jfr   # 2. bắt đầu
jcmd <PID> JFR.check                      # 3. kiểm tra
jcmd <PID> JFR.stop name=x                # dừng
jcmd <PID> JFR.dump filename=snap.jfr     # dump snapshot
```

- `settings=default`: tốn ~**1%**, để bật suốt được. `settings=profile`: ~**2%**, chi tiết hơn khi đang tìm lỗi.

**Trong Kubernetes:**

```bash
kubectl exec -it <pod> -- bash
jps -l && jcmd ...                        # chạy JFR như trên
kubectl cp <pod>:/tmp/x.jfr ./x.jfr       # kéo file về máy
```

- ⚠️ Bạn cần `jcmd`, mà chỉ image có **đủ JDK** mới có (distroless và JRE thì không). Không muốn đổi image? Gắn thêm một container phụ: `kubectl debug -it <pod> --image=eclipse-temurin:25-jdk --target=<container>` (cùng UID với app).
- `kubectl cp` chỉ chạy khi trong container có `tar`.
- **Image distroless?** Bật JFR **ngay lúc app khởi động**, và ghi file ra **volume**.

**Phân tích:** **JDK Mission Control (JMC)**; CLI: `jfr summary`, `jfr print --events jdk.GCHeapSummary`.

### 28.2 Bật từ chính app

- **`jdk.jfr` API (Java 9+, và 8u262+):**

```java
Recording r = new Recording(Configuration.getConfiguration("profile"));
r.start();  /* ...chờ... */  r.stop();  r.dump(Path.of("/tmp/x.jfr"));
```

Làm endpoint REST cho nó: `/admin/jfr/start`, `/admin/jfr/stop/{id}`, `/admin/jfr/list`.
⚠️ **Chỉ admin trong mạng nội bộ được dùng.** Bản ghi có thể chứa **dữ liệu nhạy cảm**, và tốn chút CPU.

- **JMX:** `FlightRecorderMXBean` (`newRecording`, `startRecording`, `stopRecording`, `copyTo`); bật `-Dcom.sun.management.jmxremote.port=9010` (production cần **auth/SSL**). Hoặc dùng **jconsole/VisualVM** bằng GUI.
- **Tự động:** một job `@Scheduled` xem heap. **Quá 85%** chưa? Rồi thì nó bật ghi, và bạn **có được đúng lúc sự cố xảy ra**.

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

**Bật sẵn từ hôm nay, trước khi có chuyện**

```bash
java -XX:+HeapDumpOnOutOfMemoryError -XX:HeapDumpPath=/dumps \
     -XX:StartFlightRecording=maxage=6h,maxsize=250m,filename=/dumps/app.jfr \
     -jar app.jar
```

**Lấy heap dump khi app đang chạy.** Dùng `jcmd`. Nó chạy Full GC trước rồi chỉ lấy object còn sống.

```bash
jcmd <pid> GC.heap_dump /dumps/heap.hprof
jcmd <pid> Thread.dump_to_file -format=json /dumps/threads.json   # Java 21+, có cả virtual thread
```

**JFR mới có gì.** Java 25 đo thời gian CPU chính xác hơn trên Linux (JEP 509, thử nghiệm), và đo được một hàm mà không sửa code (JEP 520). Java 27 tự che dữ liệu nhạy cảm như biến môi trường trong bản ghi (JEP 536).
