---
number: 32
title: "Modern authentication, authorisation & application security"
part: G
core: "OAuth2 grants access; OIDC says who the user is. Most real vulnerabilities come from forgetting to check permissions on each object."
ideas:
- "Apps with users: **Authorization Code + PKCE**. Between services: **Client Credentials**."
- "The **access token** is for calling APIs, the **ID token** tells the client who the user is. Do not send ID tokens to APIs."
- "Passwords: **Argon2id** or bcrypt. Secrets: a dedicated store, never in code."
- "**Broken Access Control** has topped the OWASP Top 10 since 2021 and still does in the 2025 edition."
quiz:
- q: "How do an access token and an ID token differ?"
  a: "An access token is for the API and says what you may do. An ID token is for the client and says who the user is."
- q: "What does PKCE protect against?"
  a: "Someone who steals the authorization code cannot exchange it for a token, because they lack the code_verifier that only the original client has."
- q: "GET /orders/123 already checks that the user is logged in. What is missing?"
  a: "Checking that order 123 belongs to this person. Missing that step is an IDOR, in category A01."
- q: "Is a K8s Secret secure?"
  a: "By default it is only base64, not encrypted in etcd. Turn on encryption at rest and restrict RBAC."
sources:
- title: OWASP Top 10:2025
  url: https://top10.owasp.org/2025/
- title: 'RFC 9700: OAuth 2.0 Security BCP'
  url: https://www.rfc-editor.org/rfc/rfc9700
- title: OWASP Password Storage Cheat Sheet
  url: https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html
---

### 32.1 📊 OAuth 2.0 / OpenID Connect — Authorization Code Flow (+ PKCE)

```
 User (Browser)        Client App (SPA/Mobile/Web)     Authorization Server (Keycloak)     Resource Server (API)
      │ ① clicks "Login"         │                                  │                                │
      │─────────────────────────▶│ create code_verifier (random),   │                                │
      │                          │ code_challenge = SHA256(verifier)│                                │
      │◀─ ② redirect to /authorize?client_id&redirect_uri&scope&code_challenge&state                 │
      │ ③ user enters password (+MFA) on the Authorization Server's page                             │
      │────────────────────────────────────────────────────────────▶│                                │
      │◀─ ④ redirect to redirect_uri?code=XYZ&state=... ────────────│ (code is single-use,           │
      │                          │                                  │  short-lived)                  │
      │─────────────────────────▶│ ⑤ POST /token {code, code_verifier}                               │
      │                          │─────────────────────────────────▶│ check:                         │
      │                          │                                  │ SHA256(verifier)==challenge    │
      │                          │◀─ ⑥ access_token (JWT) + id_token (OIDC) + refresh_token          │
      │                          │ ⑦ GET /api  Authorization: Bearer <access_token>                  │
      │                          │──────────────────────────────────────────────────────────────────▶│
      │                          │◀───────────────────── 200 / 401 / 403 ────────────────────────────│
```

- **OAuth2** = *delegation* (letting an app access resources on the user's behalf). **OIDC** = an **authentication** layer on top of OAuth2 (adds an `id_token` saying who the user is).
- **PKCE** protects against a stolen `code`: required for SPAs/mobile, recommended for web apps with a backend too (RFC 9700, the OAuth 2.0 security best practice since January 2025).
- **`state`** protects the login flow against CSRF.

| Flow | Use it for |
| --- | --- |
| **Authorization Code (+PKCE)** | Apps with users (web, SPA, mobile), **the default choice** |
| **Client Credentials** | Service to service (no user) |
| **Refresh Token** | Getting a new access token when the old one expires |
| ~~Implicit, Password~~ | RFC 9700: Password **must not be used**, Implicit **should not be used** |

### 32.2 📊 The structure of a JWT

```
 eyJhbGciOiJSUzI1NiJ9 . eyJzdWIiOiI0MiIsInJvbGVzIjpbIkFETUlOIl0sImV4cCI6MTcwMDAwMDAwMH0 . MEUCIQ...
 └──── HEADER ────────┘ └────────────────────── PAYLOAD (claims) ──────────────────────┘ └ SIGNATURE ┘
 {"alg":"RS256"}         {"sub":"42","roles":["ADMIN"],"exp":1700000000,"iss":"https://kc/realm"}
 Signature = (Header.Payload) signed with the Authorization Server's PRIVATE KEY.
 The Resource Server verifies with the PUBLIC KEY (from the JWKS), with no call back to the token server.
```

- ⚠️ **The usual JWT (JWS) is only SIGNED, not ENCRYPTED** (anyone can read the payload) → **put no sensitive data** in claims.
- Always check: **the signature, `exp`, `iss`, `aud`**. Access tokens are **short-lived** (5–15 minutes); refresh tokens live longer and can be revoked.
- **HS256** (a symmetric key, both sides keep the secret) vs **RS256** (asymmetric: sign with the private key, verify with the public key → suits microservices).

### 32.3 📊 mTLS (two-way authentication between services)

```
 Ordinary TLS:  Client checks the Server's certificate    (only the client verifies)
 mTLS:          Client ◀──── certificate ────▶ Server         (BOTH sides present & check certificates)
 ⇒ service A proves "I really am A" to service B      ⇒ used in service meshes, Kafka (mTLS), sensitive internal connections.
```

### 32.4 Common web attacks (OWASP) and how to stop them

| Attack | How it works | Defence |
| --- | --- | --- |
| **SQL Injection** | SQL inserted through input: `' OR '1'='1` | **PreparedStatement / parameters**, never concatenate SQL |
| **XSS** | A script inserted into a page → runs in the victim's browser | Escape output, CSP, `HttpOnly` cookies |
| **CSRF** | Tricks the victim's browser into sending a request with its cookies | CSRF token, `SameSite` cookies; APIs with Bearer tokens are less exposed |
| **SSRF** | Tricks the server into calling internal URLs (e.g. cloud metadata) | Allowlist URLs/hosts, block internal IP ranges |
| **Broken access control / IDOR** | Changing `/orders/5` → `/orders/6` shows someone else's order | **Always check ownership** (user_id matches the JWT) |
| **Brute force** | Trying many passwords | Rate limits, temporary lockout, MFA |
| **Mass assignment** | The client sends an extra field (`isAdmin:true`) that is bound to the entity | Use separate DTOs, allowlist fields |

🧪 **SQL injection, wrong and right:**

```java
// ❌ string concatenation
stmt.executeQuery("SELECT * FROM users WHERE name='" + name + "'");     // name = "x' OR '1'='1" → returns every user
// ✅ parameterised
PreparedStatement ps = c.prepareStatement("SELECT * FROM users WHERE name=?"); ps.setString(1, name);
```

### 32.5 Managing secrets

- ❌ No passwords/API keys in code or Git. ✅ Use **AWS Secrets Manager / Vault**, loaded through a mounted file (better than environment variables, which leak easily through logs and crash dumps).
- ⚠️ **A K8s Secret is only base64 and is stored UNENCRYPTED in etcd by default.** Turn on encryption at rest + restrict RBAC.
- **Rotate keys** regularly; **least privilege** for every credential; **never log** sensitive data (tokens, card numbers, passwords).
- User passwords: store a **salted hash** from a dedicated slow algorithm. OWASP recommends **Argon2id** first, then scrypt; **bcrypt** for legacy systems (cost ≥ 10, only the first **72 bytes** count); PBKDF2 when FIPS compliance is needed. Never plain MD5/SHA-1/SHA-256.

### 32.6 Updates and further notes

**OWASP Top 10:2025**

| Code | Risk category | What the backend must do |
| --- | --- | --- |
| A01 | Broken Access Control (includes SSRF) | Check the owner of each object, deny by default |
| A02 | Security Misconfiguration | Lock down actuator, turn off detailed error pages |
| A03 | **Software Supply Chain Failures** (new, broadened) | Scan dependencies, pin versions, SBOM |
| A04 | Cryptographic Failures | TLS everywhere, hash passwords properly |
| A05 | Injection | Parameterised statements |
| A06 | Insecure Design | Think about abuse while designing |
| A07 | Authentication Failures | MFA, limit attempts |
| A08 | Software or Data Integrity Failures | Sign artifacts, never deserialize untrusted data |
| A09 | Security Logging and Alerting Failures | Log security events and alert on them |
| A10 | **Mishandling of Exceptional Conditions** (new) | On an error, deny; do not let it through |

**RFC 9700 (January 2025)** gathers the OAuth 2.0 security recommendations: PKCE is required for public clients and recommended for all, `redirect_uri` must match exactly character by character, no Password grant, and public clients' refresh tokens must rotate or be sender-constrained.
