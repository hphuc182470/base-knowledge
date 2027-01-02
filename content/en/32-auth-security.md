---
number: 32
title: "Modern authentication, authorisation & application security"
core: "OAuth2 says what an app may do. OIDC says who the user is. And the most common hole: nobody checks whose data it is."
ideas:
- "With a user: **Authorization Code + PKCE**. Between two services: **Client Credentials**."
- "The **access token** is for the API. The **ID token** tells your app who the user is. Never send the ID token to an API."
- "Passwords: **Argon2id** or bcrypt. Keys and secrets: in a safe store, never in the code."
- "**Broken Access Control** is number one in the OWASP Top 10, since 2021 and also in the 2025 list. It means: somebody can do what they should not."
quiz:
- q: "How do an access token and an ID token differ?"
  a: "The access token is for the API: what may you do? The ID token is for your app: who is the user?"
- q: "What does PKCE protect against?"
  a: "Somebody steals the code. But without the code_verifier, which only the real app has, they cannot get a token for it."
- q: "GET /orders/123 already checks that the user is logged in. What is missing?"
  a: "Does order 123 belong to this user? If you do not check this, anybody can read all orders. That is called an IDOR (category A01)."
- q: "Is a K8s Secret secure?"
  a: "Not by default. It is only written in base64, and everybody can read that. Turn on encryption at rest, and let only a few people read it (RBAC)."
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

- **OAuth2**: you allow an app to do something **for you**. **OIDC** stands on top of it and adds the **login**: the `id_token` says who you are.
- **PKCE** makes a stolen `code` worthless. You must use it in a browser app or a phone app, and you should use it everywhere (RFC 9700, January 2025).
- **`state`** protects the login against CSRF.

| Flow | Use it for |
| --- | --- |
| **Authorization Code (+PKCE)** | Apps with users (web, SPA, mobile), **the default choice** |
| **Client Credentials** | Service to service (no user) |
| **Refresh Token** | Getting a new access token when the old one expires |
| ~~Implicit, Password~~ | RFC 9700: Password **must not be used**, Implicit **should not be used** |

### 32.2 📊 The structure of a JWT

```
 eyJhbGciOiJSUzI1NiJ9 . eyJzdWIiOiI0MiIsInJvbGVzIjpbIkFETUlOIl0sImV4cCI6MTcwMDAwMDAwMH0 . Xk3vQw...
 └──── HEADER ────────┘ └────────────────────── PAYLOAD (claims) ──────────────────────┘ └ SIGNATURE ┘
 {"alg":"RS256"}         {"sub":"42","roles":["ADMIN"],"exp":1700000000}
 Signature = (Header.Payload) signed with the Authorization Server's PRIVATE KEY.
 The Resource Server verifies with the PUBLIC KEY (from the JWKS), with no call back to the token server.
```

- ⚠️ **A normal JWT (JWS) is SIGNED, not SECRET.** Everybody can read what is inside. So **never put private data in it**.
- Always check four things: **the signature, `exp`, `iss`, `aud`**. An access token lives **5–15 minutes**. A refresh token lives longer, and you can cancel it.
- **HS256**: both sides know the same secret. **RS256**: one side signs with a private key, and everybody can check with the public key. With many services, take RS256.

### 32.3 📊 mTLS: both services show their papers

```
 Ordinary TLS:  Client checks the Server's certificate    (only the client verifies)
 mTLS:          Client ◀──── certificate ────▶ Server         (BOTH sides present & check certificates)
 ⇒ service A proves "I really am A" to service B      ⇒ used in service meshes, Kafka (mTLS), sensitive internal connections.
```

### 32.4 Common web attacks (OWASP) and how to stop them

| Attack | How it works | Defence |
| --- | --- | --- |
| **SQL Injection** | The attacker types SQL into a form: `' OR '1'='1` | **PreparedStatement with parameters**. Never build SQL from text |
| **XSS** | The attacker puts a script into your page, and it runs in other people's browsers | Escape the output, CSP, `HttpOnly` cookies |
| **CSRF** | Another page makes your browser send a request, with your cookies | CSRF token, `SameSite` cookies. With a Bearer token there is less danger |
| **SSRF** | The attacker makes **your server** open an address inside your network (for example the cloud metadata) | Allow only known addresses, block internal IPs |
| **Broken access control / IDOR** | Change `/orders/5` to `/orders/6`, and see the order of somebody else | **Always ask: is it yours?** (the user_id in the JWT) |
| **Brute force** | Try very many passwords | Rate limit, block for a while, a second factor (MFA) |
| **Mass assignment** | The client sends one more field (`isAdmin:true`), and your code saves it | Use a separate DTO with only the allowed fields |

🧪 **SQL injection, wrong and right:**

```java
// ❌ string concatenation
stmt.executeQuery("SELECT * FROM users WHERE name='" + name + "'");     // name = "x' OR '1'='1" → returns every user
// ✅ parameterised
PreparedStatement ps = c.prepareStatement("SELECT * FROM users WHERE name=?"); ps.setString(1, name);
```

### 32.5 Managing secrets

- ❌ No passwords or API keys in the code or in Git. ✅ Keep them in **AWS Secrets Manager or Vault**, and read them from a file. (That is better than environment variables, which often end up in logs.)
- ⚠️ **A Kubernetes Secret is only base64, and it is stored WITHOUT encryption in etcd by default.** Turn on encryption at rest, and limit who can read it (RBAC).
- **Change the keys** from time to time. Give each password **only the rights it needs**. **Never write** tokens, card numbers or passwords into a log.
- Passwords of users: store only a **salted hash**, made with a slow algorithm. OWASP says: **Argon2id** first, then scrypt. **bcrypt** is fine for older systems (cost ≥ 10, it uses only the first **72 bytes**). PBKDF2 if you need FIPS. Never plain MD5, SHA-1 or SHA-256.

### 32.6 Updates and further notes

**OWASP Top 10:2025**

| Code | Risk category | What the backend must do |
| --- | --- | --- |
| A01 | Broken Access Control (includes SSRF) | Ask whose object it is. Say no by default |
| A02 | Security Misconfiguration | Close the actuator, show no detailed errors |
| A03 | **Software Supply Chain Failures** (new, bigger) | Check your libraries, fix their versions, keep a list (SBOM) |
| A04 | Cryptographic Failures | TLS everywhere, hash passwords properly |
| A05 | Injection | Parameterised statements |
| A06 | Insecure Design | While you design, ask: how could somebody misuse this? |
| A07 | Authentication Failures | MFA, limit attempts |
| A08 | Software or Data Integrity Failures | Sign what you build. Never deserialize data you do not trust |
| A09 | Security Logging and Alerting Failures | Log security events and alert on them |
| A10 | **Mishandling of Exceptional Conditions** (new) | If something goes wrong, say no. Do not let it through |

**RFC 9700 (January 2025)** collects the safety rules for OAuth 2.0. Browser and phone apps must use PKCE, and everybody should. The `redirect_uri` must be exactly the same, letter by letter. No Password grant any more. And refresh tokens in such apps must change at every use, or work only for this one client.
