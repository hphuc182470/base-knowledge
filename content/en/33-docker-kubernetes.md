---
number: 33
title: "Docker, Kubernetes & deployment"
core: "A container packs your app together with everything it needs. Kubernetes makes sure that as many copies are running as you asked for."
ideas:
- "Make the image small, run it as a normal user, and put **what rarely changes first**, so the build can use its cache."
- "**Readiness**: can it take requests now? **Liveness**: is it stuck, must it restart? **Startup**: give a slow app time to start."
- "For Java, set **memory request = limit**. If the CPU limit is too low, the app is slowed down and starts slowly."
- "To lose no request in a rolling update, the pod must **finish its work before it stops**, and it needs a moment to leave the Service."
quiz:
- q: "What happens when a liveness probe fails? And a readiness probe?"
  a: "Liveness: the container restarts. Readiness: the pod gets no requests for a while, but it does not restart."
- q: "Why does a Java app without JAVA_OPTS use only 1/4 of the container's RAM?"
  a: "By default MaxRAMPercentage is 25%. Set it to 70–75 if only this app runs in the container."
- q: "How do requests and limits differ?"
  a: "The request is what the pod gets for sure, and Kubernetes uses it to choose a machine. The limit is the most it may use. Too much CPU: it is slowed down. Too much RAM: it is killed."
- q: "How do blue-green and canary differ?"
  a: "Blue-green: two full copies, and all users move at once. Canary: a few users first, and you watch the numbers."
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

- **Multi-stage build:** step 1 has the JDK and Maven and builds the app. Step 2 takes only `app.jar` and puts it into a small JRE image. The result is small, and there is less to attack.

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

### 33.3 📊 The objects in Kubernetes and how they fit together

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

- **Graceful shutdown:** the pod gets `SIGTERM`. It takes no new requests, finishes the ones it has, and then stops. Set `server.shutdown=graceful` (**the default since Spring Boot 3.4**) and `terminationGracePeriodSeconds`. So you lose no request in a deploy.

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

- **Changing a table in a rolling update:** the old and the new version of the app run together for a while, so **every step must work for both**. Add a column that may be null. Deploy code that writes both columns. Copy the old rows. Deploy code that reads the new column. Drop the old column in a later release.

### 33.6 📊 Pipeline CI/CD

```
 git push ─▶ [CI] build ─▶ unit test ─▶ static analysis (lint, SAST) ────▶ build image ─▶ push registry
                                                                                              │
 ┌────────────────────────────────────────────────────────────────────────────────────────────┘
 ▼
 [CD] deploy staging ─▶ integration/contract test ─▶ (approval) ─▶ deploy production (canary/rolling) ─▶ smoke test ─▶ monitor
 Any step fails    ⇒ the pipeline stops. Everything is code (Dockerfile, manifests, pipeline), so it can be repeated.
```

### 33.7 The Twelve-Factor App, in short

| Principle | In practice |
| --- | --- |
| Config in the environment | No settings in the code. Use environment variables or a ConfigMap |
| Stateless processes | Keep no session in the RAM of one server. Then you can add more servers easily |
| Backing services are attached resources | DB, Redis and Kafka: change the URL, and you use another one |
| Logs are streams | Write to `stdout`. Somebody else collects the logs |
| Dev/Prod parity | Use the same kind of DB on your laptop (Docker, Testcontainers) |
| Disposability | Start fast, stop cleanly |

### 33.8 Updates and further notes

**Ingress or the Gateway API?** Ingress still works, but it gets **no new features**. Kubernetes says: use the **Gateway API** for new systems. And be careful with **ingress-nginx**, the most popular controller: **nobody maintains it since March 2026**, so there are no more security fixes. Plan to move.

**Why do you need `preStop`?** Kubernetes does two things **at the same time**: it tells the pod to stop, and it takes it out of the Service. For a moment requests still come to a pod that is stopping. Let it sleep 5–10 seconds first:

```yaml
lifecycle:
  preStop:
    sleep: { seconds: 5 }
terminationGracePeriodSeconds: 45    # preStop + graceful shutdown time + a margin
```

**Dockerfile with layers for Spring Boot** (3.3 and later): `java -Djarmode=tools -jar app.jar extract --layers`. The old `-Djarmode=layertools` is gone.
