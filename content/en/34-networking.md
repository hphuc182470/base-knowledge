---
number: 34
title: "Networking & protocols"
core: "Every trip over the network takes time. Most tricks in this chapter do one thing: fewer trips."
ideas:
- "**TCP**: everything arrives, in the right order. **UDP**: fast, but no promises. HTTP/3 uses UDP and adds the promises again (QUIC)."
- "**TLS 1.3** needs 1 trip (1 RTT) to make a secret line. The cheapest trick: keep the connection and use it again (keep-alive, pools)."
- "**HTTP/2** sends many requests over one connection. **HTTP/3** also makes sure that one lost packet does not stop all of them."
- "**REST** for the public, **gRPC** between your services, **GraphQL** when the client wants to choose its data."
quiz:
- q: "Why does TIME_WAIT exist?"
  a: "The last \"OK\" can get lost, and then it must be sent again. And late packets of the old connection must not land in a new one."
- q: "Does HTTP/2 still have head-of-line blocking?"
  a: "Yes, in TCP: one packet is lost, and every request on this connection waits. HTTP/3 solves this with QUIC."
- q: "SSE or WebSocket?"
  a: "Only the server talks? SSE: it is simple and connects again by itself. Both sides talk a lot? WebSocket."
- q: "How do 502, 503 and 504 differ?"
  a: "502: the server behind gave a wrong answer. 503: I cannot work right now. 504: the server behind took too long."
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
| How it sends | Text, 1 request at a time on one connection | **Binary, many requests together** on 1 connection (multiplexing) | Like HTTP/2, but over **QUIC (UDP)** |
| Weak point | One slow request stops the others, so browsers open many connections | One lost packet stops everything (TCP) | This is solved. And it connects faster: 1 RTT with TLS, 0-RTT the next time |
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

### 34.6 📊 The server wants to speak first: 3 ways

```
 Short/Long POLLING           SSE (Server-Sent Events)               WEBSOCKET
 Client ─ask─▶ Server         Client ─1 request─▶ Server             Client ◀═══ 2-way, connection stays open ═══▶ Server
 (asks repeatedly, wasteful)  Server ──pushes continuously (1-way)──▶       Good for: chat, live prices, booking status
 Simple, fits changes that    Simple, auto-reconnect, over HTTP            The most powerful but more complex (scaling, sticky, heartbeat)
 are rare
```

🧪 **In the booking problem:** the page hears `CONFIRMED` through WebSocket or SSE. If the connection is lost, it **asks again and again** with `GET /bookings/{id}`.

### 34.7 HTTP status codes you need

| Group | Codes | Meaning |
| --- | --- | --- |
| 2xx | 200 OK · 201 Created · 202 Accepted (received, processed later) · 204 No Content | Success |
| 3xx | 301 permanent · 302 temporary · 304 Not Modified | Redirects/cache |
| 4xx | 400 bad request · 401 who are you? · 403 you may not · 404 not found · 409 conflict · 410 gone for ever · 422 the content is wrong · **429 too many requests** | The client made a mistake |
| 5xx | 500 · 502 Bad Gateway · 503 Service Unavailable · 504 Gateway Timeout | Server errors |

### 34.8 Updates and further notes

**HTTP/3 in Java.** `java.net.http.HttpClient` supports HTTP/3 since **Java 26** (JEP 517), and you must choose it explicitly:

```java
HttpClient client = HttpClient.newBuilder().version(HttpClient.Version.HTTP_3).build();
```

**Ready for quantum computers.** An attacker could save your data today and open it in many years with a quantum computer. Java 27 protects against that in TLS 1.3: it mixes a new key exchange (ML-KEM) with the old one (X25519) (JEP 527).

**Codes people mix up:** `201`: something was created. `202`: I took the job, it is not done yet. `204`: done, nothing to show. `409`: it does not fit the current state. `422`: I can read it, but the content is wrong.
