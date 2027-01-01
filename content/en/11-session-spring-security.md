---
number: 11
title: Session & Spring Security
part: B
core: "Authentication asks \"who are you\", authorization asks \"what may you do\"; Spring Security answers both with a chain of filters in front of the controller."
ideas:
- "A **session** keeps state on the server, so it can be revoked at once; a **JWT** carries its own information, so it scales easily but is hard to revoke."
- "Session cookies need `HttpOnly`, `Secure` and `SameSite`, and the session ID must change after login."
- "**CSRF** only matters when the browser **sends credentials by itself** (cookies). **CORS** does not protect the server."
- "Check permissions on **both the URL and each object**: user A must not see user B's orders."
quiz:
- q: "What is the difference between 401 and 403?"
  a: "401: we do not know who you are. 403: we know who you are, but you are not allowed."
- q: "A JWT has leaked. How do you revoke it?"
  a: "Keep access tokens short-lived and revoke the refresh token; if it must take effect immediately, keep a denylist by jti or use opaque tokens."
- q: "When may you turn CSRF protection off?"
  a: "When the API does not rely on cookies for authentication, for example when the token is in the Authorization header."
- q: "What is session fixation?"
  a: "The attacker plants a session ID before the victim logs in. Prevent it by changing the ID at login; Spring Security does this for you."
sources:
- title: 'Spring Security: Architecture'
  url: https://docs.spring.io/spring-security/reference/servlet/architecture.html
- title: 'Spring Security: CSRF'
  url: https://docs.spring.io/spring-security/reference/servlet/exploits/csrf.html
- title: OWASP Session Management Cheat Sheet
  url: https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html
---

### 11.1 Session

- **`JSESSIONID`** is created by the servlet container (Tomcat) and sent in a `Set-Cookie` header the **first time** the code calls `request.getSession()`. The browser sends it back on later requests, and the server looks up the `HttpSession` by that ID.
- Where sessions are stored: server **memory**, or **Redis** with **Spring Session**. ⚠️ **Multiple instances need centralised sessions** (otherwise the next request may hit another instance that does not have the session).
- ⚠️ **Having a session ≠ being logged in.** After authentication, the **login information must be saved** in the session. With the built-in form login, Spring Security saves the `SecurityContext` to the session for you. ⚠️ Since **Spring Security 6**, if you **write your own login endpoint** you must call `securityContextRepository.saveContext(...)` yourself; setting only `SecurityContextHolder` means the next request is no longer logged in. Read it with:

```java
Authentication auth = SecurityContextHolder.getContext().getAuthentication();   // based on ThreadLocal
```

### 11.2 Spring Security

**The filter chain** (`FilterChainProxy`): every request passes through a chain of filters:

```
SecurityContextHolderFilter       (Spring Security 5: SecurityContextPersistenceFilter)
  → CsrfFilter
  → UsernamePasswordAuthenticationFilter / BasicAuthenticationFilter / BearerTokenAuthenticationFilter (JWT)
  → ExceptionTranslationFilter   (turns errors into 401/403)
  → AuthorizationFilter          (authorization: what you may do; in v5: FilterSecurityInterceptor)
```

- **Authentication** = **who you are**. **Authorization** = **what you may do**.

**Authorization annotations:**

- `@Secured("ROLE_X")`: older, roles only.
- `@RolesAllowed("X")`: the JSR-250 standard.
- `@PreAuthorize` / `@PostAuthorize`: use **SpEL** and are the most powerful; `@PostAuthorize` works on the **returned result**.

```java
@PreAuthorize("hasAuthority('ACCOUNT:VIEW')")
Account get(Long id);
@PostAuthorize("returnObject.owner == authentication.name")   // checked once the result exists
Account find(Long id);
```

**The `ROLE_` prefix:** `hasRole('ADMIN')` ≡ `hasAuthority('ROLE_ADMIN')` (the prefix is added for you). `hasAuthority('X')` matches **exactly**.
✅ Pick **one convention**: `hasAuthority` for fine-grained permissions (`ACCOUNT:VIEW`), `hasRole` for broad roles.

**Where authorities come from:** `UserDetailsService.loadUserByUsername()` returns `UserDetails` + `GrantedAuthority`.

- With **Keycloak / an OAuth2 Resource Server:** the JWT is validated with the **JWKS** (a set of public keys); **`JwtAuthenticationConverter`** maps token claims → authorities (in place of `UserDetailsService`).

**CSRF** protection guards against forged requests that **rely on cookies the browser sends automatically**. APIs using a **JWT in a header** usually **turn CSRF off**, because headers are not sent automatically the way cookies are. ⚠️ If the JWT is kept in a **cookie**, CSRF protection must stay on.
**CORS** relaxes the same-origin policy: it says **which origins** may have browser JavaScript read the response. The **browser** enforces it, so it is not a security layer for the server (Postman/curl ignore it).

### 11.3 📊 The Spring Security filter chain

```
Request
  │
  ▼
┌───────────────────────────── FilterChainProxy ────────────────────────────┐
│ 1. SecurityContextHolderFilter       (loads SecurityContext from session) │
│ 2. [Authentication] one of:                                               │
│      UsernamePasswordAuthenticationFilter  (form login)                   │
│      BasicAuthenticationFilter             (Authorization: Basic ...)     │
│      BearerTokenAuthenticationFilter       (Authorization: Bearer <JWT>)  │
│ 3. ExceptionTranslationFilter  (not logged in → 401, no permission → 403) │
│ 4. AuthorizationFilter         (may you access this URL/method?)          │
└───────────────────────────────────────────────────────────────────────────┘
  │ all passed
  ▼
DispatcherServlet ─▶ Controller   (@PreAuthorize checks again at method level)
```

### 11.4 📊 Session-based vs token-based (JWT)

```
SESSION (stateful)                               JWT (stateless)
Client ──login──▶ Server                          Client ──login──▶ Auth Server
Client ◀─ Set-Cookie: JSESSIONID=abc ─ Server     Client ◀─ access_token (JWT) ─ Auth Server
        (server keeps session abc in RAM/Redis)
Client ──Cookie: JSESSIONID=abc──▶ Server         Client ──Authorization: Bearer <JWT>──▶ API
Server looks up session ─▶ knows who you are      The API VERIFIES the JWT signature itself (public key/JWKS)
                                                  ─▶ NO need to query a DB/session
+ Easy to revoke (logout)                         + Easy to scale out, no central session store
- Needs central sessions for many instances       - Hard to revoke (wait for expiry, or a blacklist)
```

### 11.5 📊 JWT Resource Server + Keycloak flow

```
 Client ──(1) log in   ──▶ Keycloak (IdP)
 Client ◀─(2) JWT: {sub, roles, exp, ...} + signature ─ Keycloak
 Client ──(3) GET /accounts  Authorization: Bearer <JWT>─────▶ Spring API (Resource Server)
                                  │ (4) fetch Keycloak's JWKS (public keys), then cache it
                                  │ (5) verify signature + exp + issuer
                                  │ (6) JwtAuthenticationConverter: claim roles ────▶ GrantedAuthority
                                  │ (7) @PreAuthorize("hasAuthority('ACCOUNT:VIEW')") ────▶ allow / 403
 Client ◀─(8) 200 / 401 / 403 ───┘
```

### 11.6 Updates and further notes

**The standard configuration today** (Spring Security 6 and later):

```java
@Configuration
@EnableMethodSecurity                       // replaces @EnableGlobalMethodSecurity
class SecurityConfig {
    @Bean
    SecurityFilterChain api(HttpSecurity http) throws Exception {
        return http
            .authorizeHttpRequests(a -> a
                .requestMatchers("/public/**").permitAll()
                .anyRequest().authenticated())
            .oauth2ResourceServer(o -> o.jwt(Customizer.withDefaults()))
            .sessionManagement(s -> s.sessionCreationPolicy(SessionCreationPolicy.STATELESS))
            .csrf(c -> c.disable())         // only when the token is in the Authorization header
            .build();
    }
}
```

`WebSecurityConfigurerAdapter` was removed in Spring Security 6.

**A JWT needs four checks:** the signature, `exp`, `iss` and `aud`. Spring checks `iss` by itself when `issuer-uri` is set; `aud` must be configured through `spring.security.oauth2.resourceserver.jwt.audiences`.
