---
number: 33
title: "Docker, Kubernetes & deployment"
core: "A container packages the app with its environment; Kubernetes keeps the number of copies actually running equal to the number you declared."
ideas:
- "Small images, running as a normal user, with **rarely changed layers first** to make the most of the cache."
- "**Readiness** asks whether it can take traffic; **liveness** asks whether it needs a restart; **startup** shields slow-starting apps."
- "Always set **memory request = limit** for Java apps; a CPU limit that is too low causes throttling and slow startup."
- "A rolling update that drops no requests needs **graceful shutdown** and time for the pod to leave the Service."
quiz:
- q: "What happens when a liveness probe fails? And a readiness probe?"
  a: "Liveness: the container is restarted. Readiness: the pod is removed from the Service but not restarted."
- q: "Why does a Java app without JAVA_OPTS use only 1/4 of the container's RAM?"
  a: "MaxRAMPercentage defaults to 25%. Set 70–75 for a container that runs only that app."
- q: "How do requests and limits differ?"
  a: "Requests let the scheduler choose a node and reserve room. Limits are a ceiling: exceed CPU and you are throttled, exceed RAM and you are killed."
- q: "How do blue-green and canary differ?"
  a: "Blue-green switches all traffic between two environments. Canary shifts it gradually while watching the metrics."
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
 Dockerfile ──build──▶ IMAGE (immutable, several read-only layers stacked) ──run──▶ CONTAINER (image + 1 thin writable layer)
   FROM eclipse-temurin:25-jre        ┌──────────────────────────┐
   COPY app.jar /app.jar              │ layer 3: app.jar         │ ← code changes often: keep it NEAR THE END of the Dockerfile
   ENTRYPOINT ["java","-jar",...]     │ layer 2: dependencies    │   (Docker caches unchanged layers   ⇒ fast builds)
                                      │ layer 1: JRE + OS base   │
                                      └──────────────────────────┘
 Container ≠ VM: shares the host's kernel, isolated by namespaces + cgroups (CPU/RAM limits)    ⇒ light, starts in seconds.
```

- **Multi-stage build:** stage 1 has the JDK + Maven to build, stage 2 only copies `app.jar` into a small JRE image → a compact image with less attack surface.

### 33.2 📊 Kubernetes architecture

```
 ┌─────────────────── CONTROL PLANE ────────────────────┐        ┌───────── WORKER NODE ─────────┐
 │ API Server ◀── kubectl / CI-CD                       │        │ kubelet (runs & watches pods) │
 │ etcd (stores cluster state, uses Raft)               │  ◀──▶  │ kube-proxy (network/Service)  │
 │ Scheduler (places pods on suitable nodes)            │        │ container runtime             │
 │ Controller Manager (pulls reality towards "desired") │        │  ┌─Pod─┐ ┌─Pod─┐ ┌─Pod─┐      │
 └──────────────────────────────────────────────────────┘        │  └─────┘ └─────┘ └─────┘      │
                                                                 └───────────────────────────────┘
 You declare the DESIRED STATE (3 replicas) ─▶ K8s keeps comparing it with reality and corrects the difference.
```

### 33.3 📊 K8s objects and how they relate

```
 Deployment (manages copies + rolling updates)
     └─▶ ReplicaSet (keeps exactly N pods)
            └─▶ Pod (1+ containers sharing IP/volumes; the smallest unit, can die at any time)
 Service (stable IP/DNS)  ─▶ selects Pods by label   ─▶ load-balance      ◀── Clients call "payment-service", not pod IPs
 Ingress / Gateway API ─▶ routes HTTP from outside to a Service       ConfigMap/Secret ─▶ configuration/secrets mounted into the Pod
 HPA (Horizontal Pod Autoscaler): adds/removes pods by CPU/metrics
```

### 33.4 📊 Probe: liveness, readiness, startup

```
 Pod starts ──▶ startupProbe (waits for the app to start, avoids killing it unfairly)
                       │ OK
                       ▼
        ┌────────────────────────────────────────────────────────────────────────────────────────┐
        │ readinessProbe  FAIL ⇒ removes the pod from the Service (NO traffic), does NOT restart │
        │ livenessProbe   FAIL ⇒ K8s KILLs & restarts the container                              │
        └────────────────────────────────────────────────────────────────────────────────────────┘
 Spring Boot: /actuator/health/liveness and /actuator/health/readiness.
 ⚠️ Do not make liveness depend on DB/Redis: a slow DB ⇒ mass pod restarts ⇒ even worse.
    Think twice about readiness too: a slow SHARED DB ⇒ ALL pods leave the Service at once. Spring Boot leaves the DB out by default.
```

- **Graceful shutdown:** receive `SIGTERM` → stop accepting new requests → finish those in progress → exit (`server.shutdown=graceful`, **the default since Spring Boot 3.4**, with `terminationGracePeriodSeconds`). Avoids losing requests during a deploy.

### 33.5 📊 Deployment strategies

```
 ROLLING UPDATE (default)             BLUE-GREEN                            CANARY
 v1 v1 v1 v1                           [BLUE v1] ◀── 100% traffic            v1 v1 v1 v1 v1 v1 v1 v1 v1     (90%)
 v2 v1 v1 v1  replace pods gradually   [GREEN v2] running, tested            v2                               (10%)  ← try with a few users
 v2 v2 v1 v1                           ──switch router──▶ GREEN 100%         fine ─▶ increase 10→50→100%; errors ─▶ rollback
 v2 v2 v2 v2                           errors? switch back to BLUE at once
 Pro: few extra resources              Pro: instant rollback                      Pro: lowest risk, measured on real traffic
 Con: slower rollback                  Con: twice the resources                   Con: needs routing + good monitoring
```

- **Safe DB migrations during a rolling update:** stay **backward compatible** at each step (add a nullable column → deploy code that writes both → backfill → deploy code that reads the new column → drop the old column in a later release).

### 33.6 📊 Pipeline CI/CD

```
 git push ─▶ [CI] build ─▶ unit test ─▶ static analysis (lint, SAST) ────▶ build image ─▶ push registry
                                                                                              │
 ┌────────────────────────────────────────────────────────────────────────────────────────────┘
 ▼
 [CD] deploy staging ─▶ integration/contract test ─▶ (approval) ─▶ deploy production (canary/rolling) ─▶ smoke test ─▶ monitor
 Any step fails    ⇒ the pipeline stops. Everything is code (Dockerfile, manifests, pipeline), so it can be repeated.
```

### 33.7 The Twelve-Factor App (condensed)

| Principle | In practice |
| --- | --- |
| Config in the environment | No hardcoded configuration; use environment variables/ConfigMaps |
| Stateless processes | No sessions in an instance's RAM → easy to scale out |
| Backing services are attached resources | DB, Redis and Kafka can be swapped by changing a URL |
| Logs are streams | Write to `stdout`; the infrastructure collects logs (do not write files yourself) |
| Dev/Prod parity | Use the same kind of DB/Docker locally (Testcontainers) |
| Disposability | Start fast, stop gracefully |

### 33.8 Updates and further notes

**Ingress and the Gateway API.** The Ingress API still works but is **frozen**; Kubernetes recommends the **Gateway API** for new systems. **ingress-nginx** in particular (the most popular community controller) has been **unmaintained since March 2026**: no more security fixes, so plan to move.

**Why do you need `preStop`?** K8s sends SIGTERM and removes the pod from the Service **in parallel**. In that moment requests still reach a pod that is shutting down. A `preStop` that sleeps 5–10 seconds lets the system catch up:

```yaml
lifecycle:
  preStop:
    sleep: { seconds: 5 }
terminationGracePeriodSeconds: 45    # preStop + graceful shutdown time + a margin
```

**A layered Dockerfile for Spring Boot** (3.3 and later) uses `java -Djarmode=tools -jar app.jar extract --layers`. The old `-Djarmode=layertools` has been replaced.
