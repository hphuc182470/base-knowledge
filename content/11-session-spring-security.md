---
number: 11
title: Session & Spring Security
part: B
core: Authentication hỏi "bạn là ai", authorization hỏi "bạn được làm gì"; Spring Security trả lời cả hai bằng một chuỗi filter trước controller.
ideas:
- '**Session** giữ trạng thái ở server nên thu hồi được ngay; **JWT** tự chứa thông tin nên dễ scale nhưng khó thu hồi.'
- Cookie phiên cần `HttpOnly`, `Secure`, `SameSite`, và đổi session ID sau khi đăng nhập.
- '**CSRF** chỉ là vấn đề khi trình duyệt **tự gửi** thông tin xác thực (cookie). **CORS** không bảo vệ server.'
- 'Kiểm tra quyền ở **cả URL lẫn từng object**: user A không được xem đơn của user B.'
quiz:
- q: 401 và 403 khác nhau thế nào?
  a: 401 là chưa xác thực được bạn là ai. 403 là biết bạn là ai nhưng bạn không có quyền.
- q: JWT bị lộ thì thu hồi thế nào?
  a: Cho access token sống ngắn, thu hồi refresh token; cần ngay thì giữ danh sách chặn theo jti hoặc dùng opaque token.
- q: Khi nào được tắt CSRF?
  a: Khi API không dựa vào cookie để xác thực, ví dụ token nằm trong header Authorization.
- q: Session fixation là gì?
  a: Kẻ tấn công gài sẵn session ID trước khi nạn nhân đăng nhập. Chống bằng cách đổi ID khi đăng nhập; Spring Security làm sẵn.
sources:
- title: 'Spring Security: Architecture'
  url: https://docs.spring.io/spring-security/reference/servlet/architecture.html
- title: 'Spring Security: CSRF'
  url: https://docs.spring.io/spring-security/reference/servlet/exploits/csrf.html
- title: OWASP Session Management Cheat Sheet
  url: https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html
---

### 11.1 Session

- **`JSESSIONID`** do servlet container (Tomcat) tự tạo, gửi qua header `Set-Cookie` khi code gọi `request.getSession()` **lần đầu**. Browser tự gửi lại ở các request sau; server tra `HttpSession` theo ID đó.
- Nơi lưu session: **bộ nhớ** server, hoặc **Redis** nếu dùng **Spring Session**. ⚠️ **Nhiều instance cần session tập trung** (nếu không, request sau rơi vào instance khác sẽ không thấy session).
- ⚠️ **Có session ≠ đã login.** Sau khi xác thực phải **lưu thông tin đăng nhập** vào session. Với form login có sẵn, Spring Security tự lưu `SecurityContext` vào session. ⚠️ Từ **Spring Security 6**, nếu bạn **tự viết endpoint login** thì phải tự gọi `securityContextRepository.saveContext(...)`; chỉ set `SecurityContextHolder` thì request sau sẽ mất đăng nhập. Đọc bằng:

```java
Authentication auth = SecurityContextHolder.getContext().getAuthentication();   // dựa trên ThreadLocal
```

### 11.2 Spring Security

**Filter chain** (`FilterChainProxy`) — mỗi request đi qua chuỗi filter:

```
SecurityContextHolderFilter       (Spring Security 5: SecurityContextPersistenceFilter)
  → CsrfFilter
  → UsernamePasswordAuthenticationFilter / BasicAuthenticationFilter / BearerTokenAuthenticationFilter (JWT)
  → ExceptionTranslationFilter   (đổi lỗi thành 401/403)
  → AuthorizationFilter          (authorization: được làm gì; bản 5: FilterSecurityInterceptor)
```

- **Authentication** = **bạn là ai** (xác thực). **Authorization** = **được làm gì** (phân quyền).

**Các annotation phân quyền:**

- `@Secured("ROLE_X")` — cũ, chỉ role.
- `@RolesAllowed("X")` — chuẩn JSR-250.
- `@PreAuthorize` / `@PostAuthorize` — dùng **SpEL**, mạnh nhất; `@PostAuthorize` dựa trên **kết quả trả về**.

```java
@PreAuthorize("hasAuthority('ACCOUNT:VIEW')")
Account get(Long id);
@PostAuthorize("returnObject.owner == authentication.name")   // kiểm sau khi có kết quả
Account find(Long id);
```

**Prefix `ROLE_`:** `hasRole('ADMIN')` ≡ `hasAuthority('ROLE_ADMIN')` (tự thêm prefix). `hasAuthority('X')` khớp **chính xác**.
✅ Chọn **1 convention**: `hasAuthority` cho permission chi tiết (`ACCOUNT:VIEW`), `hasRole` cho vai trò chung.

**Nguồn authorities:** `UserDetailsService.loadUserByUsername()` trả `UserDetails` + `GrantedAuthority`.

- Với **Keycloak / OAuth2 Resource Server:** validate JWT bằng **JWKS** (bộ khoá công khai); **`JwtAuthenticationConverter`** map claim trong token → authority (thay cho `UserDetailsService`).

**CSRF:** bảo vệ khỏi request giả mạo **dựa trên cookie tự động gửi** của browser. API dùng **JWT trong header** thường **tắt CSRF** vì header không tự gửi như cookie. ⚠️ Nếu cất JWT trong **cookie** thì vẫn phải bật CSRF.
**CORS:** nới lỏng same-origin policy, cho biết **origin nào** được JavaScript trên browser đọc response. Do **browser** thực thi, nên không phải lớp bảo mật của server (Postman/curl bỏ qua nó).

### 11.3 📊 Sơ đồ Spring Security filter chain

```
Request
  │
  ▼
┌───────────────────── FilterChainProxy ─────────────────────┐
│ 1. SecurityContextHolderFilter       (nạp SecurityContext từ session)       │
│ 2. [Xác thực] một trong:                                                    │
│      UsernamePasswordAuthenticationFilter  (form login)                     │
│      BasicAuthenticationFilter             (Authorization: Basic ...)       │
│      BearerTokenAuthenticationFilter       (Authorization: Bearer <JWT>)    │
│ 3. ExceptionTranslationFilter  (chưa đăng nhập→401, thiếu quyền→403)        │
│ 4. AuthorizationFilter         (kiểm tra có được vào URL/method này không)  │
└─────────────────────────────────────────────────────────────────────────────┘
  │ qua hết
  ▼
DispatcherServlet ─▶ Controller   (@PreAuthorize kiểm lại ở mức method)
```

### 11.4 📊 Sơ đồ: Session-based vs Token-based (JWT)

```
SESSION (stateful)                               JWT (stateless)
Client ──login──▶ Server                          Client ──login──▶ Auth Server
Client ◀─ Set-Cookie: JSESSIONID=abc ─ Server     Client ◀─ access_token (JWT) ─ Auth Server
        (server lưu session abc trong RAM/Redis)
Client ──Cookie: JSESSIONID=abc──▶ Server         Client ──Authorization: Bearer <JWT>──▶ API
Server tra session ─▶ biết bạn là ai              API tự VERIFY chữ ký JWT (khoá công khai/JWKS)
                                                  ─▶ KHÔNG cần tra DB/session
+ Thu hồi (logout) dễ                             + Scale ngang dễ, không cần session tập trung
- Cần session tập trung khi nhiều instance        - Thu hồi khó (phải chờ hết hạn hoặc blacklist)
```

### 11.5 📊 Sơ đồ luồng JWT Resource Server + Keycloak

```
 Client ──(1) đăng nhập──▶ Keycloak (IdP)
 Client ◀─(2) JWT: {sub, roles, exp, ...} + chữ ký ─ Keycloak
 Client ──(3) GET /accounts  Authorization: Bearer <JWT>──▶ Spring API (Resource Server)
                                  │ (4) lấy JWKS (khoá công khai) của Keycloak — cache lại
                                  │ (5) verify chữ ký + exp + issuer
                                  │ (6) JwtAuthenticationConverter: claim roles ─▶ GrantedAuthority
                                  │ (7) @PreAuthorize("hasAuthority('ACCOUNT:VIEW')") ─▶ cho phép / 403
 Client ◀─(8) 200 / 401 / 403 ───┘
```

### 11.6 Cập nhật và mở rộng

**Cấu hình chuẩn hiện nay** (Spring Security 6 trở lên):

```java
@Configuration
@EnableMethodSecurity                       // thay @EnableGlobalMethodSecurity
class SecurityConfig {
    @Bean
    SecurityFilterChain api(HttpSecurity http) throws Exception {
        return http
            .authorizeHttpRequests(a -> a
                .requestMatchers("/public/**").permitAll()
                .anyRequest().authenticated())
            .oauth2ResourceServer(o -> o.jwt(Customizer.withDefaults()))
            .sessionManagement(s -> s.sessionCreationPolicy(SessionCreationPolicy.STATELESS))
            .csrf(c -> c.disable())         // chỉ tắt khi token nằm trong header Authorization
            .build();
    }
}
```

`WebSecurityConfigurerAdapter` đã bị gỡ từ Spring Security 6.

**JWT phải kiểm tra đủ bốn thứ:** chữ ký, `exp`, `iss`, và `aud`. Spring tự kiểm tra `iss` khi đặt `issuer-uri`; `aud` phải tự cấu hình qua `spring.security.oauth2.resourceserver.jwt.audiences`.
