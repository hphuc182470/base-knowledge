---
number: 51
title: "Làm việc nhóm: Git, build, phát hành, sự cố, dữ liệu cá nhân"
core: "Sửa từng chút nhỏ, phát hành thường xuyên, và luôn có đường lùi. Gần như thói quen tốt nào cũng giúp một trong ba điều này."
ideas:
- "Đưa code lên server (**deploy**) và cho người dùng thấy tính năng (**release**) là hai việc khác nhau. Feature flag đứng ở giữa."
- "Khi có sự cố: giảm thiệt hại trước, tìm nguyên nhân sau."
- "Không rebase những commit người khác đang dùng."
- "Bảng nào chứa dữ liệu của nhiều khách hàng cũng cần bộ lọc tenant mà không ai quên được."
quiz:
- q: "Merge hay rebase?"
  a: "Rebase nhánh riêng của mình để lịch sử thẳng. Không bao giờ rebase commit mà người khác đã làm tiếp lên, vì nó thay chúng bằng commit mới. Đưa nhánh đã xong vào main thì theo quy ước của đội (thường là squash and merge)."
- q: "Một commit lỗi đã lên main và đã deploy. Làm gì?"
  a: "`git revert` tạo commit mới để huỷ nó mà không viết lại lịch sử chung. Nếu người dùng đang bị ảnh hưởng thì rollback bản deploy hoặc tắt flag trước."
- q: "Một postmortem tốt gồm những gì?"
  a: "Dòng thời gian, ảnh hưởng tới người dùng, vì sao xảy ra, vì sao không phát hiện sớm hơn, và vài việc cần làm có người phụ trách và hạn. Nó tìm điểm yếu của hệ thống, không tìm người có lỗi."
- q: "Làm sao để tenant này không thấy dữ liệu của tenant khác?"
  a: "Lấy tenant từ token đã xác thực, không bao giờ từ request. Đặt bộ lọc ở một chỗ chung, và dùng row-level security của PostgreSQL làm chốt thứ hai. Viết một test cố đọc chéo tenant."
sources:
- title: 'Pro Git: Rebasing'
  url: https://git-scm.com/book/en/v2/Git-Branching-Rebasing
- title: 'Maven: Dependency Mechanism'
  url: https://maven.apache.org/guides/introduction/introduction-to-dependency-mechanism.html
- title: 'Google SRE Book: Postmortem Culture'
  url: https://sre.google/sre-book/postmortem-culture/
- title: 'PostgreSQL: Row Security Policies'
  url: https://www.postgresql.org/docs/current/ddl-rowsecurity.html
- title: 'GDPR, Article 17: Right to erasure'
  url: https://gdpr-info.eu/art-17-gdpr/
---

### 51.1 Git dùng hằng ngày

```
merge                                   rebase
 main   A──B──────M                      main   A──B
            \    /                                  \
 feature     C──D                        feature     C'──D'     (commit mới, id mới)
```

| Tình huống | Lệnh |
| --- | --- |
| Cập nhật nhánh của tôi theo main | `git fetch`, rồi `git rebase origin/main` (chỉ khi không ai khác dùng nhánh này) |
| Push sau khi rebase | `git push --force-with-lease` (từ chối nếu người khác vừa push) |
| Huỷ một commit đã chia sẻ | `git revert <commit>` |
| "Mất hết commit rồi!" | `git reflog`, rồi `git switch -c rescue <id>` |
| Commit nào làm hỏng? | `git bisect start`, đánh dấu `good` và `bad`: 1.000 commit mất khoảng 10 bước |
| Cất việc đang làm dở | `git stash -u`, sau đó `git stash pop` |

⚠️ Mật khẩu đã commit thì vẫn nằm trong lịch sử dù bạn xoá file. Đổi mật khẩu trước, rồi mới dọn lịch sử.

### 51.2 Nhánh và pull request

- **Trunk-based:** nhánh ngắn (một hai ngày), nhập vào `main` thường xuyên, phần chưa xong giấu sau flag. Cách này hợp với continuous delivery.
- **Nhánh sống lâu** (Git Flow) hợp với phần mềm phải hỗ trợ nhiều phiên bản. Với một web service, nó chủ yếu chỉ dời cái đau khi merge lại sau.

**Pull request tốt** chỉ làm một việc, nhỏ (vài trăm dòng), và nói rõ *vì sao*, đã kiểm thử thế nào, quay lui ra sao.

**Review tốt** nhìn theo thứ tự: Có đúng không (lỗi, concurrency, trường hợp biên)? Có an toàn không (phân quyền, đầu vào, dữ liệu)? Có kiểm thử và quay lui được không? Có dễ hiểu không? Định dạng code để công cụ lo. Nói bạn sẽ làm khác thế nào, và ghi rõ góp ý nhỏ là không bắt buộc.

### 51.3 Maven và Gradle

- **Hai phiên bản của cùng thư viện:** Maven lấy bản **gần nhất** trong cây phụ thuộc (gần bằng nhau thì lấy bản khai báo trước), dù nó cũ hơn. Gradle lấy bản **cao nhất**. `NoSuchMethodError` bất ngờ thường từ đây mà ra.
- Cách xem: `mvn dependency:tree` hoặc `./gradlew dependencyInsight --dependency jackson-databind`.
- Chốt phiên bản ở một chỗ: một **BOM** (`spring-boot-dependencies`) trong `dependencyManagement`.
- Commit cả wrapper (`mvnw`, `gradlew`) để ai cũng build bằng cùng phiên bản.
- Scope: `compile`, `provided` (server có sẵn), `runtime` (JDBC driver), `test`.

### 51.4 Pipeline

```
push ─▶ biên dịch + unit test ─▶ test tích hợp ─▶ quét thư viện ─▶ build MỘT image ─▶ deploy lên test
        (dưới 10 phút)          (Testcontainers)      và bí mật        (tag = commit)        │
 production ◀── canary 5% → 50% → 100% ◀── người duyệt hoặc kiểm tra tự động ◀── smoke test ◀───────┘
```

- Build image **một lần** rồi đưa đúng image đó qua mọi môi trường. Chỉ cấu hình là thay đổi.
- Test lúc qua lúc không sẽ dạy mọi người bỏ qua build đỏ. Sửa nó, hoặc gỡ khỏi cổng chặn ngay trong ngày.
- Rollback phải là một thao tác, và phải thử trước khi cần tới. Vì vậy database phải chấp nhận được phiên bản trước đó (40.11).

### 51.5 Feature flag

```java
if (flags.isOn("new-pricing", userId)) return newPricing.quote(trip);
return oldPricing.quote(trip);
```

- Bật cho đội mình trước, rồi 1%, 10%, 100%. Tắt trong vài giây mà không cần deploy.
- Chọn người dùng theo **hash của user id**, để một người luôn thấy cùng một phiên bản.
- Mỗi flag có người phụ trách và ngày hết hạn. Flag cũ làm số đường chạy cần kiểm thử tăng gấp đôi.

### 51.6 Khi production hỏng

1. **Nói ra:** mở một kênh chung, chỉ định một người điều phối.
2. **Giảm thiệt hại:** rollback, tắt flag, thêm máy, chặn client gây lỗi.
3. **Thông báo** đều đặn cho người dùng và bộ phận hỗ trợ, kể cả khi tin chỉ là "vẫn đang xử lý".
4. **Tìm nguyên nhân** khi người dùng đã ổn. Lưu bằng chứng trước: thread dump, heap dump, log (28.3).
5. **Viết postmortem** trong vài ngày, không đổ lỗi. "Có người làm sai" không bao giờ là câu trả lời cuối: hãy hỏi vì sao hệ thống để điều đó xảy ra.

Các con số hay dùng để mô tả việc giao hàng: bao lâu deploy một lần, từ commit tới production mất bao lâu, bao nhiêu lần deploy gây lỗi, và khôi phục mất bao lâu (**DORA metrics**).

### 51.7 Dữ liệu cá nhân

- Thu thập ít lại. Dữ liệu không có thì không lộ được.
- Biết dữ liệu cá nhân nằm **ở đâu**: bảng, log, backup, Kafka topic, hệ thống phân tích, index tìm kiếm.
- Mã hoá khi truyền và khi lưu. Trường rất nhạy cảm thì mã hoá thêm ở tầng ứng dụng, khoá để trong KMS. Che dữ liệu trong log và môi trường test.
- Người dùng có thể yêu cầu **xoá** dữ liệu (ở châu Âu là Điều 17 GDPR, có ngoại lệ như hoá đơn mà luật bắt giữ). Kafka không xoá được một message ở giữa: gửi tombstone vào topic có compaction, hoặc mã hoá riêng theo từng người rồi xoá khoá.
- Nhiều nước có luật riêng, Việt Nam cũng vậy. Hãy hỏi bộ phận pháp lý xem quy định nào áp dụng, đừng tự đoán.

### 51.8 Nhiều khách hàng trong một hệ thống (multi-tenancy)

| | Chung bảng + `tenant_id` | Mỗi tenant một schema | Mỗi tenant một database |
| --- | --- | --- | --- |
| Chi phí | Thấp nhất | Vừa | Cao nhất |
| Mức cách ly | Yếu nhất: quên một bộ lọc là lộ dữ liệu | Vừa | Mạnh nhất |
| Migration | Một lần | Mỗi tenant một lần | Mỗi tenant một lần |
| Hợp với | Rất nhiều khách nhỏ | Vài chục tới vài trăm | Ít khách lớn, quy định chặt |

Dùng chung bảng thì để PostgreSQL ép bộ lọc này luôn:

```sql
CREATE TABLE bookings (id bigint PRIMARY KEY, tenant_id bigint NOT NULL, seat text NOT NULL);
ALTER TABLE bookings ENABLE ROW LEVEL SECURITY;
ALTER TABLE bookings FORCE ROW LEVEL SECURITY;              -- áp dụng cả với chủ bảng
CREATE POLICY only_my_tenant ON bookings
  USING (tenant_id = current_setting('app.tenant_id')::bigint);

-- đầu mỗi transaction, lấy từ token đã xác thực:
BEGIN;
SELECT set_config('app.tenant_id', '7', true);              -- true = chỉ trong transaction này
SELECT * FROM bookings;                                     -- chỉ các dòng của tenant 7
COMMIT;
```

⚠️ Superuser và role có `BYPASSRLS` bỏ qua các luật này, nên ứng dụng phải dùng một role bình thường. Nếu quên đặt tenant thì câu query báo lỗi hoặc không trả về gì, tức là sai theo hướng an toàn. Hãy đặt giá trị chỉ trong transaction: với connection pool, giá trị đặt theo phiên sẽ còn lại cho người dùng **kế tiếp**.

Cũng phải đưa tenant vào key của cache, đường dẫn file, message Kafka và rate limit. Một khách lớn không được làm chậm những khách khác (noisy neighbour, 15.1).
