---
number: 11
title: Session & Spring Security
core: "Spring Security asks two questions before your controller runs. Who are you? (authentication) And what may you do? (authorization)"
ideas:
- "With a **session**, the server remembers you, so it can log you out at once. A **JWT** carries the information itself. Any server can read it, but it is hard to cancel."
- "A session cookie needs `HttpOnly`, `Secure` and `SameSite`. And after login, the session gets a new ID."
- "**CSRF** is a danger only when the browser **sends the login by itself**, as it does with cookies. **CORS** does not protect your server."
- "Check **the URL and also the object**. User A may open /orders, but not the order of user B."
quiz:
- q: "What is the difference between 401 and 403?"
  a: "401: we do not know who you are. 403: we know you, but you may not do this."
- q: "A JWT has leaked. How do you revoke it?"
  a: "Let access tokens live only a few minutes, and cancel the refresh token. Must it stop right now? Then keep a list of blocked tokens (by jti), or use opaque tokens."
- q: "When may you turn CSRF protection off?"
  a: "When the login is not in a cookie. For example, the token is in the Authorization header."
- q: "What is session fixation?"
  a: "The attacker gives you a session ID that they know, and then you log in with it. So change the ID at login. Spring Security does this for you."
sources:
- title: 'Spring Security: Architecture'
  url: https://docs.spring.io/spring-security/reference/servlet/architecture.html
- title: 'Spring Security: CSRF'
  url: https://docs.spring.io/spring-security/reference/servlet/exploits/csrf.html
- title: OWASP Session Management Cheat Sheet
  url: https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html
---

### 11.1 Session

- Tomcat creates **`JSESSIONID`** the **first time** your code calls `request.getSession()`, and sends it to the browser in a `Set-Cookie` header. The browser sends it back with every request. The server uses it to find your `HttpSession`.
- Sessions are in the server's **memory**, or in **Redis** with **Spring Session**. ⚠️ **If you have several servers, they must share the sessions.** If not, your next request may reach a server that does not know you.
- ⚠️ **A session does not mean you are logged in.** The login itself **must be saved** in the session. With the normal login form, Spring Security saves the `SecurityContext` for you. ⚠️ But since **Spring Security 6**, if you **write your own login endpoint**, you must call `securityContextRepository.saveContext(...)` yourself. If you only set `SecurityContextHolder`, the next request is not logged in any more. You read it like this:

```java
Authentication auth = SecurityContextHolder.getContext().getAuthentication();   // based on ThreadLocal
```

### 11.2 Spring Security

**The filter chain** (`FilterChainProxy`): every request goes through a row of filters, one after the other:

```
SecurityContextHolderFilter       (Spring Security 5: SecurityContextPersistenceFilter)
  → CsrfFilter
  → UsernamePasswordAuthenticationFilter / BasicAuthenticationFilter / BearerTokenAuthenticationFilter (JWT)
  → ExceptionTranslationFilter   (turns errors into 401/403)
  → AuthorizationFilter          (authorization: what you may do; in v5: FilterSecurityInterceptor)
```

- **Authentication** = **who you are**. **Authorization** = **what you may do**.

**Annotations that check permission:**

- `@Secured("ROLE_X")`: older, roles only.
- `@RolesAllowed("X")`: the JSR-250 standard.
- `@PreAuthorize` / `@PostAuthorize`: can do the most, because you write a condition (**SpEL**). `@PostAuthorize` looks at the **result** of the method.

```java
@PreAuthorize("hasAuthority('ACCOUNT:VIEW')")
Account get(Long id);
@PostAuthorize("returnObject.owner == authentication.name")   // checked once the result exists
Account find(Long id);
```

**The `ROLE_` prefix:** `hasRole('ADMIN')` is the same as `hasAuthority('ROLE_ADMIN')`. Spring adds `ROLE_` for you. `hasAuthority('X')` looks for **exactly** X.
✅ Choose **one way** and keep it. `hasAuthority` for small permissions (`ACCOUNT:VIEW`), `hasRole` for big roles.

**Where do the permissions come from?** `UserDetailsService.loadUserByUsername()` returns a `UserDetails` with a list of `GrantedAuthority`.

- With **Keycloak (an OAuth2 Resource Server)**, Spring checks the JWT with the public keys of Keycloak (**JWKS**). Then **`JwtAuthenticationConverter`** turns the data in the token into permissions. You do not need `UserDetailsService`.

**CSRF:** another website makes your browser send a request, and **the browser adds your cookie by itself**. If the **JWT is in a header**, the browser does not add it, so these APIs usually **turn CSRF protection off**. ⚠️ If the JWT is in a **cookie**, keep the protection on.
**CORS** tells the browser **which websites** may read your answers with JavaScript. Only the **browser** obeys it. Postman and curl do not care, so it is no protection for your server.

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

**How you configure it today** (Spring Security 6 and later):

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

**Check four things in a JWT:** the signature, the end time (`exp`), who made it (`iss`), and who it is for (`aud`). Spring checks `iss` when you set `issuer-uri`. For `aud` you must set `spring.security.oauth2.resourceserver.jwt.audiences`.
