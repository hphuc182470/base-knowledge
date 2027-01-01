---
number: 32
title: Xác thực & phân quyền hiện đại, bảo mật ứng dụng
part: G
core: OAuth2 cấp quyền truy cập, OIDC nói người dùng là ai. Phần lớn lỗ hổng thật là quên kiểm tra quyền trên từng đối tượng.
ideas:
- 'Ứng dụng có người dùng: **Authorization Code + PKCE**. Giữa các service: **Client Credentials**.'
- '**Access token** để gọi API, **ID token** để client biết người dùng. Đừng gửi ID token cho API.'
- 'Mật khẩu: **Argon2id** hoặc bcrypt. Bí mật: kho chuyên dụng, không nằm trong code.'
- '**Broken Access Control** đứng đầu OWASP Top 10 từ 2021 và vẫn đứng đầu ở bản 2025.'
quiz:
- q: Access token và ID token khác nhau thế nào?
  a: Access token dành cho API, nói được làm gì. ID token dành cho client, nói người dùng là ai.
- q: PKCE chống được gì?
  a: Kẻ đánh cắp authorization code không đổi được token, vì thiếu code_verifier mà chỉ client gốc có.
- q: GET /orders/123 đã kiểm tra đăng nhập. Còn thiếu gì?
  a: Kiểm tra đơn 123 có thuộc về người này không. Thiếu bước đó là IDOR, thuộc nhóm A01.
- q: K8s Secret có an toàn không?
  a: Mặc định chỉ là base64, không mã hoá trong etcd. Cần bật encryption at rest và giới hạn RBAC.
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

- **OAuth2** = *ủy quyền* (cho app truy cập tài nguyên thay user). **OIDC** = lớp **xác thực** đặt trên OAuth2 (thêm `id_token` cho biết user là ai).
- **PKCE** chống đánh cắp `code`: bắt buộc cho SPA/mobile, khuyến nghị cho cả web có backend (RFC 9700, chuẩn bảo mật OAuth 2.0 từ 1/2025).
- **`state`** chống CSRF trong flow đăng nhập.

| Flow | Dùng khi |
| --- | --- |
| **Authorization Code (+PKCE)** | App có người dùng (web, SPA, mobile) —**mặc định nên dùng** |
| **Client Credentials** | Service gọi service (không có user) |
| **Refresh Token** | Lấy access token mới khi cái cũ hết hạn |
| ~~Implicit, Password~~ | RFC 9700: Password **cấm dùng**, Implicit **không nên dùng** |

### 32.2 📊 Cấu trúc JWT

```
 eyJhbGciOiJSUzI1NiJ9 . eyJzdWIiOiI0MiIsInJvbGVzIjpbIkFETUlOIl0sImV4cCI6MTcwMDAwMDAwMH0 . MEUCIQ...
 └──── HEADER ────────┘ └────────────────────── PAYLOAD (claims) ──────────────────────┘ └ SIGNATURE ┘
 {"alg":"RS256"}         {"sub":"42","roles":["ADMIN"],"exp":1700000000,"iss":"https://kc/realm"}
 Signature = ký (Header.Payload) bằng KHOÁ RIÊNG của Authorization Server.
 Resource Server verify bằng KHOÁ CÔNG KHAI (lấy từ JWKS) — không cần gọi lại server cấp token.
```

- ⚠️ **JWT thường dùng (JWS) chỉ được KÝ, không được MÃ HOÁ** (ai cũng đọc được payload) → **không đưa dữ liệu nhạy cảm** vào claim.
- Luôn kiểm: **chữ ký, `exp`, `iss`, `aud`**. Access token **sống ngắn** (5–15 phút), refresh token sống dài hơn và có thể thu hồi.
- **HS256** (khoá đối xứng, cả hai bên giữ bí mật) vs **RS256** (bất đối xứng: ký bằng khoá riêng, verify bằng khoá công khai → hợp microservice).

### 32.3 📊 mTLS (xác thực 2 chiều giữa service)

```
 TLS thường:  Client kiểm tra chứng chỉ Server  (chỉ client tin server)
 mTLS:        Client ◀──── chứng chỉ ────▶ Server   (CẢ HAI cùng xuất trình & kiểm tra chứng chỉ)
 ⇒ service A chứng minh "tôi đúng là A" cho service B ⇒ dùng trong service mesh, Kafka (mTLS), kết nối nội bộ nhạy cảm.
```

### 32.4 Các tấn công web phổ biến (OWASP) và cách chặn

| Tấn công | Cơ chế | Cách phòng |
| --- | --- | --- |
| **SQL Injection** | Chèn SQL qua input: `' OR '1'='1` | **PreparedStatement / tham số hoá**, không nối chuỗi SQL |
| **XSS** | Chèn script vào trang → chạy ở browser nạn nhân | Escape output, CSP, `HttpOnly` cookie |
| **CSRF** | Lừa browser nạn nhân gửi request kèm cookie | CSRF token, `SameSite` cookie; API dùng Bearer token thì ít bị |
| **SSRF** | Lừa server gọi tới URL nội bộ (VD metadata cloud) | Whitelist URL/host, chặn dải IP nội bộ |
| **Broken access control / IDOR** | Đổi `/orders/5` → `/orders/6` xem đơn người khác | **Luôn kiểm quyền sở hữu** (user_id khớp JWT) |
| **Brute force** | Thử mật khẩu hàng loạt | Rate limit, khoá tạm, MFA |
| **Mass assignment** | Client gửi thêm field (`isAdmin:true`) bị bind vào entity | Dùng DTO riêng, whitelist field |

🧪 **SQL injection — sai và đúng:**

```java
// ❌ nối chuỗi
stmt.executeQuery("SELECT * FROM users WHERE name='" + name + "'");     // name = "x' OR '1'='1" → trả hết user
// ✅ tham số hoá
PreparedStatement ps = c.prepareStatement("SELECT * FROM users WHERE name=?"); ps.setString(1, name);
```

### 32.5 Quản lý bí mật (secrets)

- ❌ Không để mật khẩu/khoá API trong code hoặc Git. ✅ Dùng **AWS Secrets Manager / Vault**, nạp qua file mount (tốt hơn biến môi trường, vì env dễ lộ qua log và crash dump).
- ⚠️ **K8s Secret chỉ là base64, mặc định lưu KHÔNG mã hoá trong etcd.** Phải bật encryption at rest + giới hạn RBAC.
- **Xoay vòng khoá** định kỳ; **least privilege** cho mọi credential; **không log** dữ liệu nhạy cảm (token, số thẻ, mật khẩu).
- Mật khẩu người dùng: lưu **hash có salt** bằng thuật toán chậm chuyên dụng. OWASP khuyên **Argon2id** trước, rồi scrypt; **bcrypt** cho hệ cũ (cost ≥ 10, chỉ tính **72 byte** đầu); PBKDF2 khi cần chuẩn FIPS. Không dùng MD5/SHA-1/SHA-256 trần.

### 32.6 Cập nhật và mở rộng

**OWASP Top 10:2025**

| Mã | Nhóm rủi ro | Backend cần làm |
| --- | --- | --- |
| A01 | Broken Access Control (gồm cả SSRF) | Kiểm tra chủ sở hữu từng object, mặc định từ chối |
| A02 | Security Misconfiguration | Khoá actuator, tắt trang lỗi chi tiết |
| A03 | **Software Supply Chain Failures** (mới, mở rộng) | Quét dependency, khoá phiên bản, SBOM |
| A04 | Cryptographic Failures | TLS mọi nơi, băm mật khẩu đúng cách |
| A05 | Injection | Câu lệnh có tham số |
| A06 | Insecure Design | Nghĩ tới lạm dụng ngay lúc thiết kế |
| A07 | Authentication Failures | MFA, giới hạn số lần thử |
| A08 | Software or Data Integrity Failures | Ký artifact, không deserialize dữ liệu lạ |
| A09 | Security Logging and Alerting Failures | Log sự kiện bảo mật và có cảnh báo |
| A10 | **Mishandling of Exceptional Conditions** (mới) | Lỗi thì từ chối, không cho qua |

**RFC 9700 (1/2025)** gom các khuyến nghị bảo mật OAuth 2.0: PKCE bắt buộc với client công khai và khuyên dùng với mọi client, khớp `redirect_uri` chính xác từng ký tự, không dùng Password grant, refresh token của client công khai phải xoay vòng hoặc gắn với người gửi.
