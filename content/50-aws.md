---
number: 50
title: "AWS cho người làm backend"
core: "Không cần biết cả 200 dịch vụ. Hãy biết ba điều: ai được làm gì (IAM), cái gì tới được cái gì (VPC), và dịch vụ nào đỡ việc cho bạn."
ideas:
- "Cấp **role** cho ứng dụng, không bao giờ dùng access key sống lâu."
- "Database nằm ở subnet **private**. Chỉ load balancer là công khai."
- "**Multi-AZ** để sống sót khi có hỏng hóc; **read replica** để đọc được nhiều hơn."
- "SQS và Lambda có thể giao hai lần, nên handler phải idempotent."
quiz:
- q: "Ứng dụng trên AWS truy cập S3 thế nào mà không cần mật khẩu?"
  a: "Nó chạy với một IAM role (instance profile của EC2, task role của ECS, Pod Identity hoặc IRSA của EKS, execution role của Lambda). SDK nhận thông tin đăng nhập tạm thời và tự làm mới."
- q: "Security group hay network ACL?"
  a: "Security group bảo vệ một tài nguyên, ví dụ một server hay một database. Request được vào thì câu trả lời được ra (stateful). Network ACL bảo vệ cả subnet, và phải cho phép cả hai chiều (stateless). Đa số trường hợp dùng security group."
- q: "Visibility timeout của SQS là gì?"
  a: "Sau khi một consumer nhận message, trong khoảng đó consumer khác không thấy nó (mặc định 30 giây). Không xoá kịp thì message hiện lại. Hãy đặt dài hơn thời gian xử lý và làm handler idempotent."
- q: "Khi nào Lambda không phải lựa chọn tốt?"
  a: "Job chạy lâu, tải cao và đều (thuê máy rẻ hơn), yêu cầu độ trễ rất chặt vì có cold start, và khi hàng nghìn function chạy song song làm cạn connection của database."
sources:
- title: 'AWS IAM: security best practices'
  url: https://docs.aws.amazon.com/IAM/latest/UserGuide/best-practices.html
- title: 'AWS IAM: policy evaluation logic'
  url: https://docs.aws.amazon.com/IAM/latest/UserGuide/reference_policies_evaluation-logic.html
- title: 'Amazon VPC: security groups'
  url: https://docs.aws.amazon.com/vpc/latest/userguide/vpc-security-groups.html
- title: 'Amazon SQS: visibility timeout'
  url: https://docs.aws.amazon.com/AWSSimpleQueueService/latest/SQSDeveloperGuide/sqs-visibility-timeout.html
- title: 'AWS Lambda: function timeout'
  url: https://docs.aws.amazon.com/lambda/latest/dg/configuration-timeout.html
- title: 'Amazon RDS: Multi-AZ'
  url: https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/Concepts.MultiAZ.html
---

Trên Google Cloud và Azure ý tưởng vẫn vậy, chỉ khác tên. Các giới hạn dưới đây đọc từ tài liệu AWS tháng 1/2027 và có thay đổi theo thời gian, nên kiểm tra lại trước khi trích dẫn.

### 50.1 Một hệ thống thông thường

```
 Region (ví dụ Singapore)
 ┌─ VPC 10.0.0.0/16 ───────────────────────────────────────────────┐
 │        Availability Zone A            Availability Zone B       │
 │ public   [ Load balancer ]              [ Load balancer ]       │ ◀── internet
 │ private  [ app ] [ app ]                [ app ] [ app ]         │
 │ private  [ DB primary ] ── đồng bộ ─────▶ [ DB standby ]        │
 └─────────────────────────────────────────────────────────────────┘
   S3, SQS, Secrets Manager: đi qua VPC endpoint, không đi qua internet
```

- **Region** là một địa điểm; **Availability Zone** là một hoặc vài trung tâm dữ liệu tách biệt trong đó. Hãy chạy ở ít nhất hai zone.
- Subnet là **public** khi route table của nó dẫn ra internet gateway. Subnet private đi ra ngoài qua NAT gateway, thứ tính tiền theo GB, nên với S3 hãy dùng VPC endpoint.
- Security group trỏ được vào nhau: "database chỉ nhận cổng 5432 từ group của ứng dụng". Không phải duy trì danh sách IP.

### 50.2 IAM: ai được làm gì

```json
{
  "Version": "2012-10-17",
  "Statement": [{
    "Effect": "Allow",
    "Action": ["s3:GetObject", "s3:PutObject"],
    "Resource": "arn:aws:s3:::tickets-prod/*"
  }]
}
```

Thứ tự quyết định: **deny tường minh** luôn thắng → nếu không thì phải có allow → không có thì bị từ chối.

- Con người đăng nhập qua single sign-on có MFA. Chương trình dùng **role**. CI/CD dùng OIDC để lấy một role trong vài phút, nên không có key nào nằm trong GitHub.
- Bắt đầu với ít quyền rồi thêm phần thiếu. `"Action": "*"` trên `"Resource": "*"` là cách một rò rỉ nhỏ thành thảm hoạ.
- Key đã lọt vào Git phải coi như đã bị lấy cắp: thu hồi nó, chứ không chỉ xoá commit.

### 50.3 Chạy code ở đâu

| Dịch vụ | Bạn phải lo | Chọn khi |
| --- | --- | --- |
| **EC2** | Hệ điều hành và mọi thứ bên trên | Cần toàn quyền hoặc phần mềm đặc biệt |
| **ECS trên Fargate** | Chỉ container | Vài service, đội nhỏ, chưa rành Kubernetes |
| **EKS** | Các object của Kubernetes và việc nâng cấp | Nhiều service, hoặc cần hệ sinh thái Kubernetes |
| **Lambda** | Chỉ function | Xử lý sự kiện, lưu lượng hiếm hoặc giật cục, code nối nhỏ |

**Lambda qua con số:** mỗi lần chạy tối đa **30 phút** (mặc định 3 giây; nhiều sách vẫn ghi 15 phút). Java khởi động chậm khi tạo instance mới (**cold start**): giữ ít thư viện, dùng SnapStart hoặc provisioned concurrency. Kết nối database quan hệ thì đi qua **RDS Proxy**, nếu không 1.000 function song song sẽ mở 1.000 connection.

### 50.4 Lưu trữ và database

- **S3** là kho object, không phải ổ đĩa: bạn thay cả object. Nó nhất quán mạnh: ghi thành công rồi thì lần đọc nào cũng thấy. Để bucket private, cấp quyền qua presigned URL (48.1), và dùng lifecycle rule để chuyển file cũ sang hạng rẻ hơn.
- **RDS** vận hành PostgreSQL hoặc MySQL thay bạn: backup, vá lỗi, failover. **Aurora** có kho lưu trữ chung riêng trải trên ba zone và nhiều reader (12.4).
- **Multi-AZ với một standby:** standby **không** phục vụ đọc; nó chỉ chờ thay thế. **Read replica:** phục vụ đọc, chép bất đồng bộ nên có thể trễ.
- Failover thường mất từ vài giây tới một hai phút. Connection pool phải bỏ được kết nối chết, và Java không được cache kết quả DNS quá lâu.
- **DynamoDB** cho truy cập theo key ở mọi quy mô (41.3). **ElastiCache** là Redis/Valkey được vận hành sẵn.

### 50.5 Gửi nhận message: chọn cái nào?

| | SQS | SNS | EventBridge | Kinesis / MSK |
| --- | --- | --- | --- | --- |
| Ý tưởng | Hàng đợi: một nhóm consumer làm việc | Gửi một message cho nhiều nơi | Định tuyến sự kiện theo nội dung | Một cuốn log đọc lại được |
| Thứ tự | Chỉ với FIFO queue, theo từng group | Chỉ với FIFO topic | Đừng dựa vào | Theo shard / partition |
| Dùng cho | Việc chạy nền | Toả ra nhiều SQS queue | Sự kiện giữa các đội hoặc từ dịch vụ AWS | Stream, CDC, phân tích |

**Chi tiết SQS hay bị hỏi:** queue thường giao **ít nhất một lần** và có thể đảo thứ tự. Visibility timeout mặc định 30 giây. Mỗi message tối đa 1 MiB. Nhận lỗi N lần thì message sang **dead letter queue**. Dùng **long polling** (20 giây) để khỏi trả tiền cho những lần hỏi mà không có gì.

```
 order service ─▶ SNS "order-paid" ─┬─▶ SQS ─▶ ticket service
                                    ├─▶ SQS ─▶ email service        mỗi bên tự thử lại và có DLQ riêng
                                    └─▶ SQS ─▶ analytics
```

### 50.6 Hạ tầng dưới dạng code

Máy chủ tạo bằng tay thì không review được, không lặp lại được, không khôi phục được. Hãy mô tả chúng trong file bằng **Terraform** / OpenTofu, CloudFormation hoặc CDK.

- `plan` cho biết cái gì sẽ đổi. Đọc nó trong pull request. Chữ "**replace**" ở một database nghĩa là nó sẽ bị huỷ rồi tạo lại.
- File **state** của Terraform nối các file với tài nguyên thật và có thể chứa bí mật. Để ở kho từ xa có mã hoá và có khoá, không bao giờ để trong Git.
- Đừng sửa tay trên console sau đó: lần `apply` sau sẽ xoá thay đổi ấy, hoặc báo lỗi.

### 50.7 Chi phí

1. Những khoản hay gây bất ngờ: NAT gateway và lưu lượng giữa các zone, database thử nghiệm bị bỏ quên, log giữ mãi, ổ đĩa và snapshot không dùng.
2. Gắn tag (đội, môi trường) cho mọi thứ, và đặt cảnh báo ngân sách **ngay ngày đầu**.
3. Tắt môi trường test vào ban đêm. Chọn cỡ máy theo số đo (49.7), rồi mới mua savings plan cho phần chạy đều.
4. Xoá log sau 30–90 ngày, trừ khi có quy định khác.

### 50.8 Một zone hoặc cả region hỏng thì sao?

Hai từ cần biết: **RPO** = được phép mất bao nhiêu dữ liệu (tính bằng thời gian), **RTO** = được phép dừng bao lâu.

| Phương án | RPO / RTO | Chi phí |
| --- | --- | --- |
| Backup ở region khác, cần thì khôi phục | tính bằng giờ | thấp nhất |
| Một bản nhỏ luôn chạy sẵn (pilot light, warm standby) | tính bằng phút | vừa |
| Chạy chính thức ở hai region | gần bằng 0 | cao nhất, và phải giải quyết xung đột khi ghi |

Phần lớn công ty cần nhiều zone và backup **đã thử khôi phục**, chứ không cần hai region cùng chạy. Backup chưa ai khôi phục thử thì mới chỉ là hy vọng.

🎤 **"Đưa hệ thống đặt vé này lên AWS."** "Load balancer ở subnet public, container chạy trên ECS Fargate ở subnet private trên hai zone, Aurora PostgreSQL có một reader, ElastiCache để giữ chỗ, SQS cho email kèm dead letter queue. Mỗi service có role riêng, bí mật lấy từ Secrets Manager, và tất cả nằm trong Terraform."
