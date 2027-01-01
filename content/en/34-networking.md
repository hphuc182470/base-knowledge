---
number: 34
title: "Networking & protocols"
part: G
core: "Every round trip on the network costs real time. Most protocol optimisation is about fewer round trips."
ideas:
- "**TCP** is reliable and ordered; **UDP** is fast and promises nothing. HTTP/3 rebuilds reliability on top of UDP (QUIC)."
- "**TLS 1.3** shakes hands in 1 RTT. Reusing connections (keep-alive, pools) is the cheapest optimisation."
- "**HTTP/2** multiplexes requests over one connection; **HTTP/3** also removes head-of-line blocking at the TCP layer."
- "**REST** for public APIs, **gRPC** between services, **GraphQL** when clients need to choose their own data."
quiz:
- q: "Why does TIME_WAIT exist?"
  a: "So the final ACK can be sent again if lost, and so late packets from the old connection do not mix into a new one on the same port."
- q: "Does HTTP/2 still have head-of-line blocking?"
  a: "Yes, at the TCP layer: lose one packet and every stream on that connection waits. HTTP/3 solves it with QUIC."
- q: "SSE or WebSocket?"
  a: "If only the server pushes, SSE: simple and reconnects by itself. For frequent two-way traffic, WebSocket."
- q: "How do 502, 503 and 504 differ?"
  a: "502: the upstream gave an invalid response. 503: the service cannot serve right now. 504: waited too long for the upstream."
sources:
- title: 'RFC 9110: HTTP Semantics'
  url: https://www.rfc-editor.org/rfc/rfc9110
- title: 'RFC 9114: HTTP/3'
  url: https://www.rfc-editor.org/rfc/rfc9114
- title: 'JEP 517: HTTP/3 for the HTTP Client API'
  url: https://openjdk.org/jeps/517
- title: 'JEP 527: Post-Quantum Hybrid Key Exchange for TLS 1.3'
  url: https://openjdk.org/jeps/527
---

### 34.1 📊 What happens when you type a URL?

```
 https://api.example.com/orders/5
   ① DNS: api.example.com ─▶ (cache) ─▶ resolver ─▶ ... ─▶ IP 203.0.113.10
   ② TCP: 3-way handshake  (SYN ─▶ SYN-ACK ─▶ ACK)
   ③ TLS: handshake (agree on a version, server sends certificate, client checks it, create session keys)
   ④ HTTP: GET /orders/5  Host: api.example.com  ─▶ Load Balancer ─▶ Gateway ─▶ Service ─▶ DB
   ⑤ Response: 200 + JSON  ─▶ browser processes it
```

### 34.2 📊 The TCP 3-way handshake and closing a connection

```
 Client                 Server                         Closing:  Client ─FIN─▶ ; ◀──────ACK─ ; ◀─FIN─ Server ; ─ACK─▶
   │──── SYN ─────────▶│  (asks to connect)                           (4 steps, with a TIME_WAIT state)
   │◀─── SYN-ACK ──────│  (agrees)
   │──── ACK ─────────▶│  (confirms) ⇒ connection ready
 The client can send data after 1 RTT (along with the final ACK), plus 1 RTT for TLS 1.3 ⇒ so use KEEP-ALIVE / connection pools to reuse connections.
```

### 34.3 📊 The TLS handshake (simplified, TLS 1.3)

```
 Client                                        Server
   │── ClientHello (versions, ciphers, key share) ─▶│
   │◀─ ServerHello + certificate + key share + Finished ─│             (client checks the certificate: signed by a trusted CA? right domain? not expired?)
   │── Finished ──────────────────────────────────▶│
   │══ from here all data is encrypted with the session key (symmetric, fast) ════│
 TLS 1.3 needs only 1 RTT (1.2 needs 2). Asymmetric crypto is for AGREEING on a key; symmetric is for ENCRYPTING data.
```

### 34.4 HTTP/1.1 vs HTTP/2 vs HTTP/3

| | HTTP/1.1 | HTTP/2 | HTTP/3 |
| --- | --- | --- | --- |
| Transport | Text, 1 request/connection at a time | **Binary, multiplexing** many requests over 1 connection | Like HTTP/2 but over **QUIC (UDP)** |
| Problem | Head-of-line blocking, many connections opened | HOL blocking at the TCP layer | Fixes TCP's HOL, connects faster (1 RTT including TLS, 0-RTT on reconnect) |
| Headers | Sent repeatedly | Compressed (HPACK) | Compressed (QPACK) |

### 34.5 📊 REST vs gRPC vs GraphQL

```
 REST (HTTP+JSON)                 gRPC (HTTP/2 + binary Protobuf)               GraphQL (1 endpoint, client picks fields)
 GET /users/1                      service UserService { rpc Get(Id) }           POST /graphql
 GET /users/1/orders  ─ many calls  ─ fast, good for INTERNAL CALLS between       { user(id:1){ name orders{ total } } }
                                       microservices, has streaming           ───── 1 call gets exactly the data needed
 Easy to use, cacheable, popular   Needs .proto files, poor browser support      Flexible for many kinds of client; hard to cache,
                                                                            queries get heavy ⇒ limit the depth
```

| | REST | gRPC | GraphQL |
| --- | --- | --- | --- |
| Good for | Public APIs | Service ↔ service | Frontends needing flexible data |
| Performance | Good | **Very good** | Depends on the query |
| Contract | OpenAPI (optional) | **.proto (required, generates code)** | Schema |

### 34.6 📊 Three ways to "push" real-time data to the client

```
 Short/Long POLLING           SSE (Server-Sent Events)               WEBSOCKET
 Client ─ask─▶ Server         Client ─1 request─▶ Server             Client ◀═══ 2-way, connection stays open ═══▶ Server
 (asks repeatedly, wasteful)  Server ──pushes continuously (1-way)──▶       Good for: chat, live prices, booking status
 Simple, fits changes that    Simple, auto-reconnect, over HTTP            The most powerful but more complex (scaling, sticky, heartbeat)
 are rare
```

🧪 **Payment status in the Booking problem:** WebSocket/SSE announces `CONFIRMED`; if the connection drops, the FE **polls** `GET /bookings/{id}` as a backup.

### 34.7 HTTP status codes you will use

| Group | Codes | Meaning |
| --- | --- | --- |
| 2xx | 200 OK · 201 Created · 202 Accepted (received, processed later) · 204 No Content | Success |
| 3xx | 301 permanent · 302 temporary · 304 Not Modified | Redirects/cache |
| 4xx | 400 bad request · 401 not authenticated · 403 not allowed · 404 · 409 conflict · 410 Gone · 422 · **429 too many requests** | Client errors |
| 5xx | 500 · 502 Bad Gateway · 503 Service Unavailable · 504 Gateway Timeout | Server errors |

### 34.8 Updates and further notes

**HTTP/3 in Java.** `java.net.http.HttpClient` supports HTTP/3 since **Java 26** (JEP 517), and you must choose it explicitly:

```java
HttpClient client = HttpClient.newBuilder().version(HttpClient.Version.HTTP_3).build();
```

**TLS connections prepared for quantum computers.** Java 27 adds hybrid key exchange (X25519 combined with ML-KEM) for TLS 1.3 (JEP 527), against "harvest now, decrypt later".

**Status codes people mix up:** `201` when something was created, `202` when the work was only accepted, `204` when there is no content to return, `409` for a state conflict, `422` when the syntax is right but the content is invalid.
