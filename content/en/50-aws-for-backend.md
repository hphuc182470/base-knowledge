---
number: 50
title: "AWS for backend developers"
core: "You do not need all 200 services. Know three things: who may do what (IAM), what can reach what (VPC), and which service takes work away from you."
ideas:
- "Give applications a **role**, never a long-lived access key."
- "Databases sit in **private** subnets. Only the load balancer is public."
- "**Multi-AZ** is for surviving a failure; **read replicas** are for more reads."
- "SQS and Lambda can deliver twice, so handlers must be idempotent."
quiz:
- q: "How does an application on AWS get access to S3 without a password?"
  a: "It runs with an IAM role (EC2 instance profile, ECS task role, EKS Pod Identity or IRSA, Lambda execution role). The SDK receives temporary credentials and renews them by itself."
- q: "Security group or network ACL?"
  a: "A security group protects one resource, such as a server or a database. If a request may come in, the answer may go out (stateful). A network ACL protects a whole subnet, and you must allow both directions (stateless). Most of the time you use security groups."
- q: "What is the SQS visibility timeout?"
  a: "After a consumer receives a message, others do not see it for that time (30 seconds by default). If the consumer does not delete it in time, it appears again. Set it longer than the processing time and make the handler idempotent."
- q: "When is Lambda a poor choice?"
  a: "For long jobs, steady heavy traffic where servers are cheaper, very strict latency because of cold starts, and when thousands of parallel functions would use up the database connections."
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

The ideas are the same on Google Cloud and Azure; only the names change. Limits below were read in the AWS documentation in January 2027 and do change, so check them before you quote them.

### 50.1 A normal setup

```
 Region (e.g. Singapore)
 ┌─ VPC 10.0.0.0/16 ───────────────────────────────────────────────┐
 │        Availability Zone A            Availability Zone B       │
 │ public   [ Load balancer ]              [ Load balancer ]       │ ◀── internet
 │ private  [ app ] [ app ]                [ app ] [ app ]         │
 │ private  [ DB primary ] ── synchronous ─▶ [ DB standby ]        │
 └─────────────────────────────────────────────────────────────────┘
   S3, SQS, Secrets Manager: reached through VPC endpoints, not through the internet
```

- A **region** is a place; an **Availability Zone** is one or more separate data centres in it. Run in at least two zones.
- A subnet is **public** if its route table leads to an internet gateway. Private subnets go out through a NAT gateway, which is billed per GB, so use VPC endpoints for S3.
- Security groups can point to each other: "the database accepts port 5432 only from the app's group". No IP addresses to maintain.

### 50.2 IAM: who may do what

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

Order of decision: an **explicit deny** always wins → otherwise an allow is needed → otherwise it is denied.

- People sign in through single sign-on with MFA. Programs use **roles**. CI/CD uses OIDC to get a role for a few minutes, so there is no key in GitHub.
- Start with few permissions and add what is missing. `"Action": "*"` on `"Resource": "*"` is how a small leak becomes a disaster.
- A key in a Git repository must be treated as stolen: revoke it, do not just delete the commit.

### 50.3 Where to run the code

| Service | You manage | Choose it when |
| --- | --- | --- |
| **EC2** | The operating system and everything above it | You need full control or special software |
| **ECS on Fargate** | Only the container | A few services, small team, no Kubernetes knowledge |
| **EKS** | Kubernetes objects and upgrades | Many services, or you need the Kubernetes world |
| **Lambda** | Only the function | Events, rare or spiky traffic, small glue code |

**Lambda in numbers:** up to **30 minutes** per run (the default is 3 seconds; many books still say 15 minutes). Java starts slowly when a new instance is created (**cold start**): keep dependencies few, and use SnapStart or provisioned concurrency. Connect to a relational database through **RDS Proxy**, or 1,000 parallel functions open 1,000 connections.

### 50.4 Storage and databases

- **S3** is object storage, not a disk: you replace whole objects. It is strongly consistent: after a successful write, every read sees it. Keep buckets private, give access through presigned URLs (48.1), and use lifecycle rules to move old files to cheaper classes.
- **RDS** runs PostgreSQL or MySQL for you: backups, patches, failover. **Aurora** has its own shared storage across three zones and several readers (12.4).
- **Multi-AZ with one standby:** the standby serves **no** reads; it only takes over. **Read replica:** serves reads, is copied asynchronously, so it can lag.
- A failover usually takes from some seconds to a minute or two. The connection pool must throw away dead connections, and Java must not cache DNS answers for long.
- **DynamoDB** for key access at any scale (41.3). **ElastiCache** is managed Redis/Valkey.

### 50.5 Messaging: which one?

| | SQS | SNS | EventBridge | Kinesis / MSK |
| --- | --- | --- | --- | --- |
| Idea | A queue: one consumer group does the work | Send one message to many | Route events by their content | A log you can read again |
| Order | Only FIFO queues, per group | Only FIFO topics | Do not rely on it | Per shard / partition |
| Use it for | Background jobs | Fan-out to several SQS queues | Events between teams or from AWS services | Streams, CDC, analytics |

**SQS details that are asked:** a standard queue delivers **at least once** and may change the order. The visibility timeout is 30 seconds by default. A message may be up to 1 MiB. After N failed receives, the message moves to a **dead letter queue**. Use **long polling** (20 seconds) to avoid paying for empty answers.

```
 order service ─▶ SNS "order-paid" ─┬─▶ SQS ─▶ ticket service
                                    ├─▶ SQS ─▶ email service        each has its own retries and DLQ
                                    └─▶ SQS ─▶ analytics
```

### 50.6 Infrastructure as code

Servers created by hand cannot be reviewed, repeated or restored. Describe them in files with **Terraform** / OpenTofu, CloudFormation or CDK.

- `plan` shows what will change. Read it in the pull request. "**replace**" on a database means it will be destroyed and created again.
- The Terraform **state** file maps files to real resources and can contain secrets. Keep it in an encrypted remote store with locking, never in Git.
- Do not change things by hand in the console afterwards: the next `apply` will undo it, or fail.

### 50.7 Cost

1. The usual surprises: NAT gateway and traffic between zones, forgotten test databases, logs kept forever, unused disks and snapshots.
2. Put tags (team, environment) on everything, and set a budget alert **on the first day**.
3. Turn off test environments at night. Choose the size from measurements (49.7), then buy a savings plan for the constant part.
4. Delete log data after 30–90 days unless a rule says otherwise.

### 50.8 What if a zone, or a region, fails?

Two words to know: **RPO** = how much data you may lose (time), **RTO** = how long you may be down.

| Plan | RPO / RTO | Cost |
| --- | --- | --- |
| Backup in another region, restore when needed | hours | lowest |
| A small copy always running (pilot light, warm standby) | minutes | medium |
| Active in two regions | close to zero | highest, and conflicts between writes must be solved |

Most companies need several zones and **tested** backups, not two active regions. A backup that nobody has ever restored is only a hope.

🎤 **"Put this booking system on AWS."** "Load balancer in public subnets, containers on ECS Fargate in private subnets across two zones, Aurora PostgreSQL with a reader, ElastiCache for holds, SQS for emails with a dead letter queue. Each service has its own role, secrets come from Secrets Manager, and everything is in Terraform."
