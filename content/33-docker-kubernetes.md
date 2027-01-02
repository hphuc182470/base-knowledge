---
number: 33
title: Docker, Kubernetes & triển khai
core: Container đóng gói app cùng môi trường; Kubernetes giữ cho số bản chạy thực tế luôn khớp với số bạn khai báo.
ideas:
- Image nhỏ, chạy bằng user thường, và **layer ít đổi đặt trước** để tận dụng cache.
- '**Readiness** hỏi nhận tải được chưa; **liveness** hỏi có cần restart không; **startup** che cho app khởi động chậm.'
- Luôn đặt **memory request = limit** cho app Java; CPU limit quá thấp gây nghẽn (throttling) và chậm khởi động.
- Rolling update không rớt request cần **graceful shutdown** và thời gian chờ để pod rời khỏi Service.
quiz:
- q: Liveness probe thất bại thì gì xảy ra? Readiness thì sao?
  a: 'Liveness: container bị restart. Readiness: pod bị gỡ khỏi Service nhưng không restart.'
- q: Vì sao app Java không đặt JAVA_OPTS mà vẫn chỉ dùng 1/4 RAM container?
  a: MaxRAMPercentage mặc định 25%. Đặt 70–75 cho container chỉ chạy app đó.
- q: Requests và limits khác nhau thế nào?
  a: 'Requests để scheduler chọn node và giữ chỗ. Limits là trần: vượt CPU thì bị bóp, vượt RAM thì bị giết.'
- q: Blue-green và canary khác nhau ra sao?
  a: Blue-green chuyển toàn bộ tải giữa hai môi trường. Canary chuyển dần từng phần và theo dõi số liệu.
sources:
- title: 'Kubernetes: Ingress'
  url: https://kubernetes.io/docs/concepts/services-networking/ingress/
- title: 'Kubernetes: Probes'
  url: https://kubernetes.io/docs/concepts/configuration/liveness-readiness-startup-probes/
- title: 'Kubernetes: Secrets'
  url: https://kubernetes.io/docs/concepts/configuration/secret/
- title: Gateway API
  url: https://gateway-api.sigs.k8s.io/
---

### 33.1 📊 Docker: image, layer, container

```
 Dockerfile ──build──▶ IMAGE (bất biến, gồm nhiều layer chỉ-đọc xếp chồng) ──run──▶ CONTAINER (image + 1 lớp ghi mỏng)
   FROM eclipse-temurin:25-jre        ┌──────────────────────────┐
   COPY app.jar /app.jar              │ layer 3: app.jar         │ ← đổi code thường xuyên: để GẦN CUỐI Dockerfile
   ENTRYPOINT ["java","-jar",...]     │ layer 2: dependencies    │   (Docker cache các layer không đổi ⇒ build nhanh)
                                      │ layer 1: JRE + OS base   │
                                      └──────────────────────────┘
 Container ≠ VM: dùng chung kernel của host, cách ly bằng namespace + cgroup (giới hạn CPU/RAM) ⇒ nhẹ, khởi động tính bằng giây.
```

- **Multi-stage build:** stage 1 có JDK + Maven để build, stage 2 chỉ chép `app.jar` vào image JRE nhỏ → image gọn, ít bề mặt tấn công.

### 33.2 📊 Kiến trúc Kubernetes

```
 ┌──────────────── CONTROL PLANE ────────────────┐         ┌─────────── WORKER NODE ───────────┐
 │ API Server ◀── kubectl / CI-CD                │         │ kubelet (chạy & giám sát pod)     │
 │ etcd (lưu trạng thái cluster, dùng Raft)      │ ◀─────▶ │ kube-proxy (mạng/Service)         │
 │ Scheduler (xếp pod lên node phù hợp)          │         │ container runtime                 │
 │ Controller Manager (kéo thực tế về "mong muốn")│        │  ┌─Pod─┐ ┌─Pod─┐ ┌─Pod─┐          │
 └───────────────────────────────────────────────┘         │  └─────┘ └─────┘ └─────┘          │
 Bạn khai báo TRẠNG THÁI MONG MUỐN (3 replica) ─▶ K8s liên tục so sánh với thực tế và sửa cho khớp.
```

### 33.3 📊 Các đối tượng K8s và quan hệ

```
 Deployment (quản lý bản sao + rolling update)
     └─▶ ReplicaSet (giữ đúng N pod)
            └─▶ Pod (1+ container, chung IP/volume — đơn vị nhỏ nhất, có thể chết bất cứ lúc nào)
 Service (IP/DNS ổn định) ─▶ chọn các Pod theo label ─▶ load-balance      ◀── Client gọi "payment-service", không gọi IP pod
 Ingress / Gateway API ─▶ định tuyến HTTP từ ngoài vào Service        ConfigMap/Secret ─▶ cấu hình/bí mật mount vào Pod
 HPA (Horizontal Pod Autoscaler): tự tăng/giảm số pod theo CPU/metric
```

### 33.4 📊 Probe: liveness, readiness, startup

```
 Pod khởi động ──▶ startupProbe (đợi app khởi động xong, tránh bị kill oan)
                       │ OK
                       ▼
        ┌───────────────────────────────────────────────┐
        │ readinessProbe  FAIL ⇒ rút pod khỏi Service (KHÔNG nhận traffic), KHÔNG restart
        │ livenessProbe   FAIL ⇒ K8s KILL & restart container                     
        └───────────────────────────────────────────────┘
 Spring Boot: /actuator/health/liveness và /actuator/health/readiness.
 ⚠️ Đừng cho liveness phụ thuộc DB/Redis: DB chậm ⇒ restart hàng loạt pod ⇒ càng tệ. 
    Readiness cũng phải cân nhắc: DB dùng chung mà chậm ⇒ MỌI pod rời Service cùng lúc. Spring Boot mặc định không đưa DB vào.
```

- **Graceful shutdown:** nhận `SIGTERM` → ngừng nhận request mới → xử lý nốt request đang chạy → thoát (`server.shutdown=graceful`, **mặc định từ Spring Boot 3.4**, cùng `terminationGracePeriodSeconds`). Tránh mất request khi deploy.

### 33.5 📊 Chiến lược triển khai

```
 ROLLING UPDATE (mặc định)            BLUE-GREEN                          CANARY
 v1 v1 v1 v1                           [BLUE v1] ◀── 100% traffic          v1 v1 v1 v1 v1 v1 v1 v1 v1  (90%)
 v2 v1 v1 v1  thay dần từng pod        [GREEN v2] chạy sẵn, test xong        v2                          (10%)  ← thử với ít user
 v2 v2 v1 v1                           ──chuyển router──▶ GREEN 100%         ổn ─▶ tăng dần 10→50→100%; lỗi ─▶ rollback
 v2 v2 v2 v2                           lỗi? chuyển ngược về BLUE ngay    
 Ưu: ít tài nguyên thêm                Ưu: rollback tức thì                  Ưu: rủi ro nhỏ nhất, đo được trên traffic thật
 Nhược: rollback chậm hơn              Nhược: tốn gấp đôi tài nguyên         Nhược: cần routing + giám sát tốt
```

- **DB migration an toàn khi rolling:** làm **tương thích ngược** theo từng bước (thêm cột nullable → deploy code ghi cả hai → backfill → deploy code đọc cột mới → xoá cột cũ ở đợt sau).

### 33.6 📊 Pipeline CI/CD

```
 git push ─▶ [CI] build ─▶ unit test ─▶ static analysis (lint, SAST) ─▶ build image ─▶ push registry
                                                                                           │
 ┌─────────────────────────────────────────────────────────────────────────────────────────┘
 ▼
 [CD] deploy staging ─▶ integration/contract test ─▶ (duyệt) ─▶ deploy production (canary/rolling) ─▶ smoke test ─▶ giám sát
 Mỗi bước thất bại ⇒ dừng pipeline. Mọi thứ là code (Dockerfile, manifest, pipeline) để lặp lại được.
```

### 33.7 The Twelve-Factor App (rút gọn)

| Nguyên tắc | Ý nghĩa thực tế |
| --- | --- |
| Config ở môi trường | Không hardcode cấu hình; dùng biến môi trường/ConfigMap |
| Stateless process | Không giữ session trong RAM của instance → scale ngang dễ |
| Backing services là tài nguyên gắn kèm | DB, Redis, Kafka thay thế được bằng đổi URL |
| Logs là stream | Ghi ra `stdout`; hạ tầng gom log (không tự ghi file) |
| Dev/Prod giống nhau | Dùng cùng loại DB/Docker ở local (Testcontainers) |
| Disposability | Khởi động nhanh, tắt êm (graceful) |

### 33.8 Cập nhật và mở rộng

**Ingress và Gateway API.** API Ingress vẫn dùng được nhưng đã **đóng băng**, Kubernetes khuyên dùng **Gateway API** cho hệ mới. Riêng **ingress-nginx** (controller phổ biến nhất của cộng đồng) đã **ngừng bảo trì từ tháng 3/2026**: không còn bản vá bảo mật, cần lên kế hoạch chuyển.

**Vì sao cần `preStop`?** K8s gửi SIGTERM và gỡ pod khỏi Service **song song**. Trong khoảnh khắc đó vẫn có request tới pod đang tắt. Một `preStop` ngủ 5–10 giây cho hệ thống kịp cập nhật:

```yaml
lifecycle:
  preStop:
    sleep: { seconds: 5 }
terminationGracePeriodSeconds: 45    # preStop + thời gian graceful shutdown + dự phòng
```

**Dockerfile nhiều layer cho Spring Boot** (3.3 trở lên) dùng `java -Djarmode=tools -jar app.jar extract --layers`. Cách cũ `-Djarmode=layertools` đã bị thay.
