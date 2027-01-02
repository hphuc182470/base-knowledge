---
number: 32
title: Xác thực & phân quyền hiện đại, bảo mật ứng dụng
core: "OAuth2 nói app được làm gì. OIDC nói người dùng là ai. Còn lỗ hổng hay gặp nhất: không ai kiểm tra dữ liệu đó của ai."
ideas:
- "Có người dùng: **Authorization Code + PKCE**. Giữa hai service: **Client Credentials**."
- "**Access token** dành cho API. **ID token** cho app biết người dùng là ai. Đừng bao giờ gửi ID token cho API."
- "Mật khẩu: **Argon2id** hoặc bcrypt. Key và bí mật: để trong kho riêng, không bao giờ để trong code."
- "**Broken Access Control** đứng đầu OWASP Top 10, từ 2021 và cả trong bản 2025. Nghĩa là: có người làm được điều họ không được phép."
quiz:
- q: Access token và ID token khác nhau thế nào?
  a: "Access token dành cho API: được làm gì? ID token dành cho app: người dùng là ai?"
- q: PKCE chống được gì?
  a: "Có kẻ lấy trộm code. Nhưng không có code_verifier, thứ chỉ app thật mới có, thì không đổi được token."
- q: GET /orders/123 đã kiểm tra đăng nhập. Còn thiếu gì?
  a: "Đơn 123 có phải của người này không? Không kiểm tra thì ai cũng đọc được mọi đơn. Lỗi này gọi là IDOR (nhóm A01)."
- q: K8s Secret có an toàn không?
  a: "Mặc định thì không. Nó chỉ viết dạng base64, ai cũng đọc được. Hãy bật mã hoá khi lưu (encryption at rest), và chỉ cho vài người đọc (RBAC)."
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
 User(Browser)        Client App (SPA/Mobile/Web)        Authorization Server (Keycloak)      Resource Server (API)
      │ ① bấm "Login"            │                                  │                                   │
      │──────────────────────────▶│ tạo code_verifier (ngẫu nhiên), code_challenge = SHA256(verifier)    │
      │◀─ ② redirect tới /authorize?client_id&redirect_uri&scope&code_challenge&state ──│               │
      │ ③ user nhập mật khẩu (+MFA) ở trang của Authorization Server                    │               │
      │──────────────────────────────────────────────────────────▶│                       │               │
      │◀─ ④ redirect về redirect_uri?code=XYZ&state=... ───────────│  (code dùng 1 lần, sống ngắn)         │
      │──────────────────────────▶│ ⑤ POST /token {code, code_verifier}                    │               │
      │                           │──────────────────────────────▶│ kiểm: SHA256(verifier)==challenge     │
      │                           │◀── ⑥ access_token (JWT) + id_token (OIDC) + refresh_token ──│          │
      │                           │ ⑦ GET /api  Authorization: Bearer <access_token> ─────────────────────▶│
      │                           │◀──────────────────────────────── 200 / 401 / 403 ──────────────────────│
```

- **OAuth2**: bạn cho phép một app làm việc gì đó **thay bạn**. **OIDC** nằm bên trên và thêm phần **đăng nhập**: `id_token` nói bạn là ai.
- **PKCE** làm cho `code` bị trộm trở nên vô dụng. App trên trình duyệt và điện thoại bắt buộc dùng, còn lại thì nên dùng (RFC 9700, tháng 1/2025).
- **`state`** bảo vệ lúc đăng nhập khỏi CSRF.

| Flow | Dùng khi |
| --- | --- |
| **Authorization Code (+PKCE)** | App có người dùng (web, SPA, mobile) —**mặc định nên dùng** |
| **Client Credentials** | Service gọi service (không có user) |
| **Refresh Token** | Lấy access token mới khi cái cũ hết hạn |
| ~~Implicit, Password~~ | RFC 9700: Password **cấm dùng**, Implicit **không nên dùng** |

### 32.2 📊 Cấu trúc JWT

```
 eyJhbGciOiJSUzI1NiJ9 . eyJzdWIiOiI0MiIsInJvbGVzIjpbIkFETUlOIl0sImV4cCI6MTcwMDAwMDAwMH0 . Xk3vQw...
 └──── HEADER ────────┘ └────────────────────── PAYLOAD (claims) ──────────────────────┘ └ SIGNATURE ┘
 {"alg":"RS256"}         {"sub":"42","roles":["ADMIN"],"exp":1700000000}
 Signature = ký (Header.Payload) bằng KHOÁ RIÊNG của Authorization Server.
 Resource Server verify bằng KHOÁ CÔNG KHAI (lấy từ JWKS) — không cần gọi lại server cấp token.
```

- ⚠️ **JWT thông thường (JWS) chỉ được KÝ, không được GIẤU.** Ai cũng đọc được bên trong. Nên **đừng bao giờ để dữ liệu riêng tư trong đó**.
- Luôn kiểm tra bốn thứ: **chữ ký, `exp`, `iss`, `aud`**. Access token sống **5–15 phút**. Refresh token sống lâu hơn, và huỷ được.
- **HS256**: hai bên cùng biết một bí mật. **RS256**: một bên ký bằng private key, ai cũng kiểm tra được bằng public key. Có nhiều service thì chọn RS256.

### 32.3 📊 mTLS: cả hai service cùng đưa giấy tờ

```
 TLS thường:  Client kiểm tra chứng chỉ Server  (chỉ client tin server)
 mTLS:        Client ◀──── chứng chỉ ────▶ Server   (CẢ HAI cùng xuất trình & kiểm tra chứng chỉ)
 ⇒ service A chứng minh "tôi đúng là A" cho service B ⇒ dùng trong service mesh, Kafka (mTLS), kết nối nội bộ nhạy cảm.
```

### 32.4 Các tấn công web phổ biến (OWASP) và cách chặn

| Tấn công | Cơ chế | Cách phòng |
| --- | --- | --- |
| **SQL Injection** | Kẻ tấn công gõ SQL vào ô nhập: `' OR '1'='1` | **PreparedStatement có tham số**. Đừng bao giờ ghép chuỗi thành SQL |
| **XSS** | Kẻ tấn công nhét script vào trang của bạn, và nó chạy trong trình duyệt người khác | Escape đầu ra, CSP, cookie `HttpOnly` |
| **CSRF** | Trang khác khiến trình duyệt của bạn gửi request, kèm cookie của bạn | CSRF token, cookie `SameSite`. Dùng Bearer token thì ít nguy hiểm hơn |
| **SSRF** | Kẻ tấn công khiến **server của bạn** mở địa chỉ bên trong mạng (ví dụ metadata của cloud) | Chỉ cho phép địa chỉ đã biết, chặn IP nội bộ |
| **Broken access control / IDOR** | Đổi `/orders/5` thành `/orders/6`, và thấy đơn của người khác | **Luôn hỏi: có phải của bạn không?** (user_id trong JWT) |
| **Brute force** | Thử thật nhiều mật khẩu | Rate limit, khoá tạm, xác thực hai lớp (MFA) |
| **Mass assignment** | Client gửi thêm một field (`isAdmin:true`), và code lưu luôn | Dùng DTO riêng, chỉ có field được phép |

🧪 **SQL injection — sai và đúng:**

```java
// ❌ nối chuỗi
stmt.executeQuery("SELECT * FROM users WHERE name='" + name + "'");     // name = "x' OR '1'='1" → trả hết user
// ✅ tham số hoá
PreparedStatement ps = c.prepareStatement("SELECT * FROM users WHERE name=?"); ps.setString(1, name);
```

### 32.5 Quản lý bí mật (secrets)

- ❌ Không để mật khẩu hay API key trong code hoặc Git. ✅ Để trong **AWS Secrets Manager hoặc Vault**, rồi đọc từ file. (Tốt hơn biến môi trường, thứ hay lọt vào log.)
- ⚠️ **Secret của Kubernetes chỉ là base64, và mặc định lưu KHÔNG mã hoá trong etcd.** Bật encryption at rest, và giới hạn người đọc (RBAC).
- **Đổi key** định kỳ. Mỗi tài khoản chỉ có **quyền vừa đủ**. **Đừng bao giờ ghi** token, số thẻ, mật khẩu vào log.
- Mật khẩu người dùng: chỉ lưu **hash có salt**, tạo bằng thuật toán chậm. OWASP khuyên: **Argon2id** trước, rồi scrypt. **bcrypt** ổn cho hệ thống cũ (cost ≥ 10, chỉ dùng **72 byte** đầu). PBKDF2 nếu cần FIPS. Không bao giờ dùng MD5, SHA-1, SHA-256 trần.

### 32.6 Cập nhật và mở rộng

**OWASP Top 10:2025**

| Mã | Nhóm rủi ro | Backend cần làm |
| --- | --- | --- |
| A01 | Broken Access Control (gồm cả SSRF) | Hỏi xem đối tượng của ai. Mặc định là từ chối |
| A02 | Security Misconfiguration | Đóng actuator, đừng hiện lỗi chi tiết |
| A03 | **Software Supply Chain Failures** (mới, mở rộng) | Kiểm tra thư viện, khoá phiên bản, giữ danh sách (SBOM) |
| A04 | Cryptographic Failures | TLS mọi nơi, băm mật khẩu đúng cách |
| A05 | Injection | Câu lệnh có tham số |
| A06 | Insecure Design | Lúc thiết kế, hãy hỏi: người ta có thể lạm dụng thế nào? |
| A07 | Authentication Failures | MFA, giới hạn số lần thử |
| A08 | Software or Data Integrity Failures | Ký sản phẩm build ra. Đừng deserialize dữ liệu không tin được |
| A09 | Security Logging and Alerting Failures | Log sự kiện bảo mật và có cảnh báo |
| A10 | **Mishandling of Exceptional Conditions** (mới) | Có lỗi thì từ chối. Đừng cho qua |

**RFC 9700 (tháng 1/2025)** gom các quy tắc an toàn cho OAuth 2.0. App trên trình duyệt và điện thoại phải dùng PKCE, còn lại thì nên dùng. `redirect_uri` phải giống hệt, từng chữ một. Không dùng Password grant nữa. Và refresh token trong các app này phải đổi mỗi lần dùng, hoặc chỉ dùng được cho đúng client đó.
