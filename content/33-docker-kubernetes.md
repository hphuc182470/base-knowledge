---
number: 33
title: Docker, Kubernetes & triển khai
core: "Container đóng gói app cùng mọi thứ nó cần. Kubernetes lo cho số bản đang chạy luôn đúng bằng số bạn yêu cầu."
ideas:
- "Làm image nhỏ, chạy bằng user thường, và để **thứ ít thay đổi lên trước**, để build tận dụng cache."
- "**Readiness**: giờ nhận request được chưa? **Liveness**: có bị treo không, có phải khởi động lại không? **Startup**: cho app chậm đủ thời gian khởi động."
- "Với Java, đặt **memory request = limit**. CPU limit quá thấp thì app bị kìm lại và khởi động chậm."
- "Muốn không rơi request nào khi rolling update, pod phải **làm xong việc rồi mới dừng**, và cần chút thời gian để rời khỏi Service."
quiz:
- q: Liveness probe thất bại thì gì xảy ra? Readiness thì sao?
  a: "Liveness: container khởi động lại. Readiness: pod tạm thời không nhận request, nhưng không khởi động lại."
- q: Vì sao app Java không đặt JAVA_OPTS mà vẫn chỉ dùng 1/4 RAM container?
  a: "Mặc định MaxRAMPercentage là 25%. Đặt 70–75 nếu container chỉ chạy app này."
- q: Requests và limits khác nhau thế nào?
  a: "Request là phần pod chắc chắn có, và Kubernetes dựa vào đó để chọn máy. Limit là mức tối đa. Quá CPU: bị kìm lại. Quá RAM: bị giết."
- q: Blue-green và canary khác nhau ra sao?
  a: "Blue-green: hai bản đầy đủ, và mọi người dùng chuyển sang cùng lúc. Canary: cho vài người dùng trước, và bạn theo dõi con số."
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

- **Multi-stage build:** bước 1 có JDK và Maven để build app. Bước 2 chỉ lấy `app.jar` đặt vào image JRE nhỏ. Kết quả gọn nhẹ, và ít chỗ để tấn công.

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

### 33.3 📊 Các đối tượng trong Kubernetes và cách chúng ghép với nhau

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

- **Graceful shutdown:** pod nhận `SIGTERM`. Nó không nhận request mới, làm nốt request đang có, rồi mới dừng. Đặt `server.shutdown=graceful` (**mặc định từ Spring Boot 3.4**) và `terminationGracePeriodSeconds`. Nhờ vậy deploy không rơi request nào.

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

- **Sửa bảng khi rolling update:** bản cũ và bản mới của app chạy cùng nhau một lúc, nên **bước nào cũng phải chạy được với cả hai**. Thêm cột cho phép null. Deploy code ghi cả hai cột. Chép dòng cũ. Deploy code đọc cột mới. Xoá cột cũ ở lần phát hành sau.

### 33.6 📊 Pipeline CI/CD

```
 git push ─▶ [CI] build ─▶ unit test ─▶ static analysis (lint, SAST) ─▶ build image ─▶ push registry
                                                                                           │
 ┌─────────────────────────────────────────────────────────────────────────────────────────┘
 ▼
 [CD] deploy staging ─▶ integration/contract test ─▶ (duyệt) ─▶ deploy production (canary/rolling) ─▶ smoke test ─▶ giám sát
 Mỗi bước thất bại ⇒ dừng pipeline. Mọi thứ là code (Dockerfile, manifest, pipeline) để lặp lại được.
```

### 33.7 The Twelve-Factor App, nói ngắn gọn

| Nguyên tắc | Ý nghĩa thực tế |
| --- | --- |
| Cấu hình nằm ở môi trường | Không để cấu hình trong code. Dùng biến môi trường hoặc ConfigMap |
| Process không giữ trạng thái | Không để session trong RAM của một server. Nhờ vậy dễ thêm server |
| Dịch vụ ngoài là thứ cắm vào | DB, Redis, Kafka: đổi URL là dùng cái khác |
| Log là một dòng chảy | Ghi ra `stdout`. Hệ thống khác gom log |
| Máy dev giống production | Dùng cùng loại DB trên máy bạn (Docker, Testcontainers) |
| Bật tắt dễ dàng | Khởi động nhanh, dừng gọn gàng |

### 33.8 Cập nhật và mở rộng

**Ingress hay Gateway API?** Ingress vẫn chạy, nhưng **không có tính năng mới**. Kubernetes khuyên dùng **Gateway API** cho hệ thống mới. Và cẩn thận với **ingress-nginx**, controller phổ biến nhất: **từ tháng 3/2026 không còn ai bảo trì**, nên không có bản vá bảo mật nữa. Hãy lên kế hoạch chuyển đi.

**Vì sao cần `preStop`?** Kubernetes làm hai việc **cùng lúc**: bảo pod dừng, và đưa nó ra khỏi Service. Trong khoảnh khắc đó request vẫn tới cái pod đang dừng. Hãy cho nó ngủ 5–10 giây trước:

```yaml
lifecycle:
  preStop:
    sleep: { seconds: 5 }
terminationGracePeriodSeconds: 45    # preStop + thời gian graceful shutdown + dự phòng
```

**Dockerfile chia layer cho Spring Boot** (3.3 trở đi): `java -Djarmode=tools -jar app.jar extract --layers`. Cách cũ `-Djarmode=layertools` đã bị thay.
