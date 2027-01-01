---
number: 54
title: "Tự làm: một service đặt ghế"
part: H
core: "Đọc cho bạn từ ngữ. Tự xây một hệ thống nhỏ rồi cố tình làm nó hỏng mới cho bạn câu trả lời của riêng mình."
ideas:
- "Tám bước. Mỗi bước kết thúc bằng thứ bạn **nhìn thấy** được: một request lỗi, một test, một biểu đồ."
- "Làm cho lỗi xảy ra trước, rồi mới sửa. Đó chính là câu chuyện bạn sẽ kể."
- "Ghi nhật ký: mình tưởng gì, thực tế ra sao, vì sao."
quiz:
- q: "Chứng minh service không bán quá số ghế thế nào?"
  a: "Gửi hàng trăm request cho cùng một ghế vào cùng một lúc, rồi đếm trong database: đúng một booking. Chạy nhiều lần, và chạy cả với hai instance của service."
- q: "Kiểm tra không mất event nào bằng cách nào?"
  a: "Giết process giữa lúc commit database và lúc gửi. Chạy lại, rồi so số booking với số event khác nhau trên topic."
sources:
- title: 'Testcontainers for Java'
  url: https://java.testcontainers.org/
- title: 'Apache Kafka Docker image'
  url: https://hub.docker.com/r/apache/kafka
- title: 'PostgreSQL Docker image'
  url: https://hub.docker.com/_/postgres
- title: 'k6 documentation'
  url: https://grafana.com/docs/k6/latest/
---

Bạn cần Java 21 trở lên, Docker, và khoảng 20 giờ. Đưa nó lên GitHub: đó là phần đính kèm tốt nhất cho CV.

### 54.1 Mọi thứ trên một máy tính

```yaml
services:
  db:
    image: postgres:18
    environment: { POSTGRES_PASSWORD: local, POSTGRES_DB: booking }
    ports: ["5432:5432"]
    volumes: ["db:/var/lib/postgresql"]
  redis:
    image: redis:8
    ports: ["6379:6379"]
  kafka:
    image: apache/kafka:4.4.0
    ports: ["9092:9092"]
volumes:
  db: {}
```

`docker compose up -d` để chạy, `docker compose down -v` để xoá hết, kể cả dữ liệu. ⚠️ Từ bản 18, image PostgreSQL để dữ liệu ở `/var/lib/postgresql`, không còn ở `/var/lib/postgresql/data`.

Tạo project tại start.spring.io với Web, Data JPA, PostgreSQL, Flyway, Validation, Actuator, Kafka, Redis và Testcontainers.

### 54.2 Tám bước

| Bước | Làm | Xong khi | Đọc |
| --- | --- | --- | --- |
| 1 | `POST /bookings`, một bảng, Flyway | Lưu được booking, đầu vào sai thì nhận lỗi 400 rõ ràng | 42.1, 40.11 |
| 2 | **Làm cho nó bán quá**: đọc, kiểm tra, ghi | 200 request song song cho ra nhiều hơn một chủ ghế | 7.11, 15.4c |
| 3 | Sửa theo ba cách: `UPDATE` có điều kiện, `@Version`, `FOR UPDATE` | Test qua, và bạn đã đo cả ba cách | 10.3 |
| 4 | `Idempotency-Key` | Gửi 10 lần cùng một request chỉ ra một booking và cùng câu trả lời | 13.23 |
| 5 | Giữ ghế 10 phút, job nhả ghế | Chạy hai instance mà mỗi ghế chỉ được nhả một lần | 42.5, 48.3 |
| 6 | Outbox + Kafka + consumer gửi "email" | `kill -9` lúc nào cũng không mất gì | 15.22 |
| 7 | Service thanh toán giả, chậm và lỗi ngẫu nhiên | API đặt ghế vẫn nhanh khi nó chết | 15.5, 42.3 |
| 8 | Metric, load test, một dashboard | Bạn nói được cái gì hỏng trước, ở bao nhiêu request mỗi giây | 49 |

### 54.3 Test quan trọng nhất (bước 2 và 3)

```java
static int winners(int people, Callable<Boolean> book) throws Exception {
    var start = new CountDownLatch(1);
    var won = new AtomicInteger();
    try (var pool = Executors.newVirtualThreadPerTaskExecutor()) {
        for (int i = 0; i < people; i++) {
            pool.submit(() -> {
                start.await();                       // mọi người chờ ở vạch xuất phát
                if (book.call()) won.incrementAndGet();
                return null;
            });
        }
        start.countDown();                           // chạy
    }                                                // close() chờ tất cả xong
    return won.get();
}
```

Gọi nó với một request HTTP thật, và mong đợi `winners(200, …) == 1`. Sau đó nhìn cả database: câu trả lời cho client và dòng đã lưu phải khớp nhau.

💡 Test cho race condition có thể qua nhờ may mắn. Chạy 50 lần, và chắc chắn rằng nó **thất bại** với code ở bước 2. Một test chưa từng thấy đỏ thì chưa chứng minh được gì nhiều.

### 54.4 Cố tình làm hỏng

| Làm thế này | Đáng ra phải xảy ra |
| --- | --- |
| `docker compose stop redis` trong lúc load test | Chậm hơn hoặc bị giới hạn, nhưng không có booking sai (15.5) |
| `docker compose pause db` trong 20 giây | Lỗi trả về nhanh, không treo request; tự hồi phục |
| Dừng Kafka 5 phút | Vẫn đặt ghế được, outbox dài ra rồi cạn dần |
| Đưa một message hỏng lên topic | Nó sang dead letter topic, phần còn lại vẫn chạy (13.24) |
| Chạy hai consumer cùng group | Partition được chia ra, không ai nhận hai email |
| Đặt pool còn 2 connection | Bạn thấy hàng đợi trong metric (49.7) |

Ghi từng kết quả vào README. "Tôi dừng Kafka năm phút và đây là biểu đồ" mạnh hơn mọi danh sách công nghệ.

### 54.5 Kể lại khi phỏng vấn

"Em làm một service đặt ghế nhỏ để hiểu race condition. Bản đầu bán một ghế mười một lần khi có 200 request song song. Em so sánh ba cách sửa; update có điều kiện là đơn giản nhất và nhanh nhất trong bài đo của em. Sau đó em giết process giữa lúc commit và lúc gửi, thế là mất một event, và vì vậy em thêm outbox."

Hãy dùng con số của **chính bạn**. Và nói cả phần còn thiếu: chưa có thanh toán thật, chỉ một máy, chưa có lưu lượng thật. Biết giới hạn là một dấu hiệu tốt.

### 54.6 Làm tiếp gì nữa

- Chuyển phần tìm kiếm sang Elasticsearch và giữ cho đồng bộ (41.5).
- Deploy lên một cụm Kubernetes nhỏ (`kind`) có probe và rolling update không lỗi (33).
- Thêm service thứ hai và biến thanh toán thành một Saga thật, có compensation (15.4).
- Thêm đăng nhập bằng Keycloak (32.1).
