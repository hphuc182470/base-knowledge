---
number: 11
title: Session & Spring Security
core: "Spring Security hỏi hai câu trước khi controller chạy. Bạn là ai? (authentication) Và bạn được làm gì? (authorization)"
ideas:
- "Với **session**, server nhớ bạn là ai, nên đuổi bạn ra được ngay. **JWT** tự mang thông tin theo. Server nào cũng đọc được, nhưng khó huỷ."
- "Cookie session cần `HttpOnly`, `Secure` và `SameSite`. Và sau khi đăng nhập, session phải đổi ID mới."
- "**CSRF** chỉ nguy hiểm khi trình duyệt **tự gửi thông tin đăng nhập**, như với cookie. **CORS** không bảo vệ server của bạn."
- "Kiểm tra **cả URL lẫn từng đối tượng**. User A được mở /orders, nhưng không được xem đơn của user B."
quiz:
- q: 401 và 403 khác nhau thế nào?
  a: "401: không biết bạn là ai. 403: biết bạn rồi, nhưng bạn không được phép."
- q: JWT bị lộ thì thu hồi thế nào?
  a: "Cho access token sống vài phút thôi, và huỷ refresh token. Phải chặn ngay lập tức? Giữ một danh sách token bị chặn (theo jti), hoặc dùng opaque token."
- q: Khi nào được tắt CSRF?
  a: "Khi thông tin đăng nhập không nằm trong cookie. Ví dụ token nằm trong header Authorization."
- q: Session fixation là gì?
  a: "Kẻ xấu đưa cho bạn một session ID mà hắn đã biết, rồi bạn đăng nhập bằng ID đó. Vì vậy phải đổi ID lúc đăng nhập. Spring Security tự làm việc này."
sources:
- title: 'Spring Security: Architecture'
  url: https://docs.spring.io/spring-security/reference/servlet/architecture.html
- title: 'Spring Security: CSRF'
  url: https://docs.spring.io/spring-security/reference/servlet/exploits/csrf.html
- title: OWASP Session Management Cheat Sheet
  url: https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html
---

### 11.1 Session

- Tomcat tạo **`JSESSIONID`** ở **lần đầu** code gọi `request.getSession()`, và gửi cho trình duyệt trong header `Set-Cookie`. Trình duyệt gửi lại nó trong mỗi request. Server dùng nó để tìm `HttpSession` của bạn.
- Session nằm trong **bộ nhớ** của server, hoặc trong **Redis** với **Spring Session**. ⚠️ **Có nhiều server thì chúng phải dùng chung session.** Không thì request sau có thể tới một server không biết bạn.
- ⚠️ **Có session chưa phải là đã đăng nhập.** Thông tin đăng nhập **phải được lưu** vào session. Với form đăng nhập có sẵn, Spring Security tự lưu `SecurityContext`. ⚠️ Nhưng từ **Spring Security 6**, nếu bạn **tự viết endpoint đăng nhập**, bạn phải tự gọi `securityContextRepository.saveContext(...)`. Chỉ đặt `SecurityContextHolder` thì request sau không còn đăng nhập nữa. Đọc ra như sau:

```java
Authentication auth = SecurityContextHolder.getContext().getAuthentication();   // dựa trên ThreadLocal
```

### 11.2 Spring Security

**Chuỗi filter** (`FilterChainProxy`): request nào cũng đi qua một dãy filter, từng cái một:

```
SecurityContextHolderFilter       (Spring Security 5: SecurityContextPersistenceFilter)
  → CsrfFilter
  → UsernamePasswordAuthenticationFilter / BasicAuthenticationFilter / BearerTokenAuthenticationFilter (JWT)
  → ExceptionTranslationFilter   (đổi lỗi thành 401/403)
  → AuthorizationFilter          (authorization: được làm gì; bản 5: FilterSecurityInterceptor)
```

- **Authentication** = **bạn là ai** (xác thực). **Authorization** = **được làm gì** (phân quyền).

**Annotation kiểm tra quyền:**

- `@Secured("ROLE_X")` — cũ, chỉ role.
- `@RolesAllowed("X")` — chuẩn JSR-250.
- `@PreAuthorize` / `@PostAuthorize`: làm được nhiều nhất, vì bạn viết được điều kiện (**SpEL**). `@PostAuthorize` nhìn vào **kết quả** của hàm.

```java
@PreAuthorize("hasAuthority('ACCOUNT:VIEW')")
Account get(Long id);
@PostAuthorize("returnObject.owner == authentication.name")   // kiểm sau khi có kết quả
Account find(Long id);
```

**Tiền tố `ROLE_`:** `hasRole('ADMIN')` giống hệt `hasAuthority('ROLE_ADMIN')`. Spring tự thêm `ROLE_`. Còn `hasAuthority('X')` thì tìm **đúng** chữ X.
✅ Chọn **một cách** rồi giữ nguyên. `hasAuthority` cho quyền nhỏ (`ACCOUNT:VIEW`), `hasRole` cho vai trò lớn.

**Quyền lấy từ đâu?** `UserDetailsService.loadUserByUsername()` trả về `UserDetails` kèm danh sách `GrantedAuthority`.

- Với **Keycloak (OAuth2 Resource Server)**, Spring kiểm tra JWT bằng public key của Keycloak (**JWKS**). Rồi **`JwtAuthenticationConverter`** đổi dữ liệu trong token thành quyền. Không cần `UserDetailsService`.

**CSRF:** một trang web khác khiến trình duyệt của bạn gửi request, và **trình duyệt tự đính kèm cookie**. Nếu **JWT nằm trong header**, trình duyệt không tự thêm, nên các API này thường **tắt CSRF**. ⚠️ Nếu JWT nằm trong **cookie**, phải giữ bảo vệ CSRF.
**CORS** nói cho trình duyệt biết **trang web nào** được dùng JavaScript đọc câu trả lời của bạn. Chỉ **trình duyệt** mới tuân theo. Postman và curl không quan tâm, nên nó không bảo vệ server.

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

**Cách cấu hình ngày nay** (Spring Security 6 trở đi):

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

**Kiểm tra bốn thứ trong JWT:** chữ ký, hạn dùng (`exp`), ai phát hành (`iss`), và phát cho ai (`aud`). Spring tự kiểm tra `iss` khi có `issuer-uri`. Còn `aud` thì bạn phải đặt `spring.security.oauth2.resourceserver.jwt.audiences`.
