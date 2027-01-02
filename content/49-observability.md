---
number: 49
title: "Observability và hiệu năng"
core: "Metric cho biết có chuyện, trace cho biết ở đâu, log cho biết vì sao. Đo trước rồi mới tối ưu."
ideas:
- "Số trung bình che mất chỗ đau. Hãy nhìn **p95 và p99**."
- "Không bao giờ dùng user id hay order id làm nhãn của metric."
- "Cảnh báo theo điều người dùng cảm nhận (lỗi, chậm), không theo CPU."
- "Định luật Little: số request đang chạy = số request mỗi giây × thời gian mỗi request."
quiz:
- q: "Độ trễ trung bình 80 ms mà người dùng vẫn kêu. Vì sao?"
  a: "Số trung bình che mất các request chậm nhất. Nếu p99 là 4 giây thì 100 request có 1 cái chậm, và một trang gọi 30 lần sẽ có khoảng 26% khả năng gặp ít nhất một cái."
- q: "Vì sao không được lấy trung bình p99 của năm máy?"
  a: "Percentile không cộng chia trung bình được. Phải cộng các bucket histogram của mọi máy trước, rồi mới tính percentile từ tổng."
- q: "500 request mỗi giây, mỗi cái 200 ms. Bao nhiêu cái chạy cùng lúc?"
  a: "500 × 0,2 = 100. Đó là số thread cần có, và cũng là số connection nếu chúng dùng database suốt thời gian đó."
- q: "Burn rate của error budget bằng 14,4 nghĩa là gì?"
  a: "Lỗi đang nhiều gấp 14,4 lần mức SLO cho phép. Với tốc độ đó, một giờ tiêu hết 2% ngân sách của 30 ngày, một ngưỡng thường dùng để gọi người dậy."
sources:
- title: 'Google SRE Book: Monitoring Distributed Systems'
  url: https://sre.google/sre-book/monitoring-distributed-systems/
- title: 'Google SRE Workbook: Alerting on SLOs'
  url: https://sre.google/workbook/alerting-on-slos/
- title: 'Prometheus: Histograms and summaries'
  url: https://prometheus.io/docs/practices/histograms/
- title: 'OpenTelemetry: Signals'
  url: https://opentelemetry.io/docs/concepts/signals/
- title: 'Micrometer: Timers'
  url: https://docs.micrometer.io/micrometer/reference/concepts/timers.html
---

### 49.1 Ba loại tín hiệu, ba câu hỏi

| Tín hiệu | Trả lời câu hỏi | Chi phí | Ví dụ |
| --- | --- | --- | --- |
| **Metric** | Có chuyện gì không? Từ lúc nào? | Thấp, không phụ thuộc lưu lượng | tỷ lệ lỗi 4% từ 10:32 |
| **Trace** | Thời gian mất ở đâu? | Vừa, thường lấy mẫu | 1,8 s trong 2 s nằm ở Payment |
| **Log** | Chính xác là vì sao? | Cao, tăng theo lưu lượng | `card declined: code 51` |

Ghi `traceId` vào mọi dòng log để đi được từ cảnh báo sang trace rồi sang log của đúng request đó. OpenTelemetry (15.23) là cách phổ biến để gửi cả ba. **Profile** (chương 28) trả lời câu tiếp theo: dòng code nào đang ăn CPU.

**Lấy mẫu:** giữ 1% trace, chọn ngay từ đầu, thì rẻ nhưng bỏ lỡ phần lớn lỗi. **Tail sampling** quyết định ở cuối nên giữ được mọi request lỗi và mọi request chậm.

### 49.2 Nên đo gì

- **Với một service, bốn con số:** mất bao lâu, bao nhiêu request tới, bao nhiêu cái lỗi, và đã đầy tới đâu (bốn tín hiệu vàng). RED (15.6) là ba cái đầu.
- **Với một tài nguyên** (CPU, đĩa, pool), dùng **USE:** bận tới đâu (utilisation), có hàng đợi không (saturation), có lỗi không (errors)?
- **Với nghiệp vụ:** số booking mỗi phút. Cái này hay bắt được thứ metric kỹ thuật bỏ sót: mọi thứ đều "xanh" mà không ai thanh toán được.

Đo riêng request thành công và request lỗi. Lỗi trả về rất nhanh làm độ trễ trung bình trông đẹp hơn thực tế.

### 49.3 Percentile và histogram

```
100 request:  98 cái 50 ms, 2 cái 5.000 ms
 trung bình 149 ms  ← không ai trải qua con số này
 p50       50 ms
 p99    5.000 ms    ← vấn đề nằm ở đây
```

**Histogram** đếm request theo từng khoảng (≤ 50 ms, ≤ 100 ms, ≤ 250 ms…). Bucket của nhiều máy cộng lại được, percentile thì không:

```
histogram_quantile(0.99, sum by (le) (rate(http_server_requests_seconds_bucket[5m])))
```

Kết quả là ước lượng: nó chỉ chính xác bằng độ rộng của bucket chứa nó, nên hãy đặt một mốc bucket đúng bằng mục tiêu của bạn.

### 49.4 Metric tự định nghĩa và bẫy nhãn

```java
class BookingMetrics {
    private final Timer payment;
    private final MeterRegistry registry;

    BookingMetrics(MeterRegistry registry) {
        this.registry = registry;
        this.payment = Timer.builder("payment.call").publishPercentileHistogram().register(registry);
    }
    void paid(Runnable call)        { payment.record(call); }
    void rejected(String reason)    { registry.counter("booking.rejected", "reason", reason).increment(); }
}
```

⚠️ Mỗi tổ hợp nhãn khác nhau là một **chuỗi thời gian mới**. `reason` có 5 giá trị thì ổn. `userId` có một triệu giá trị sẽ tạo một triệu chuỗi và có thể làm sập Prometheus. Id thì để trong log và trace. Cùng lý do đó, dùng mẫu đường dẫn `/orders/{id}`, không dùng đường dẫn thật `/orders/8123`.

### 49.5 Cảnh báo đáng để gọi người dậy

- Cảnh báo theo **triệu chứng**: "3% thanh toán bị lỗi", không phải "CPU 85%".
- Mỗi cảnh báo phải có việc để làm và link tới hướng dẫn xử lý (**runbook**). Không có gì để làm thì đó là biểu đồ, không phải cảnh báo.
- Có SLO (15.19) rồi thì cảnh báo theo tốc độ tiêu error budget:

| Ngân sách đã tiêu | Trong | Burn rate | Việc cần làm |
| --- | --- | --- | --- |
| 2% | 1 giờ | 14,4 | Gọi người dậy |
| 5% | 6 giờ | 6 | Gọi người dậy |
| 10% | 3 ngày | 1 | Mở ticket |

Với SLO 99,9%, burn rate 14,4 nghĩa là tỷ lệ lỗi trên 1,44%.

### 49.6 Log có ích

```json
{"time":"2026-01-05T09:12:44Z","level":"WARN","service":"booking","traceId":"4bf92f35","event":"seat_rejected","flightId":77,"seat":"12A","reason":"TAKEN"}
```

- Mỗi sự kiện một dòng JSON, có **trường** để lọc, không giấu giá trị trong câu văn.
- `ERROR` = cần có người xem. `WARN` = bất thường nhưng đã xử lý. `INFO` = sự kiện nghiệp vụ. Đừng vừa ghi log **vừa** ném lại: một lỗi sẽ hiện ra năm lần.
- Không bao giờ ghi mật khẩu, token, số thẻ hay nguyên body của request.

### 49.7 Định luật Little và các pool

```
đang chạy    =  số đến mỗi giây      ×  số giây mỗi cái
   100       =        500            ×      0.2

database chậm đi, 0.2 s → 1 s:
   500       =        500            ×      1       → pool 100 đã đầy, hàng đợi dài ra
```

Điều này giải thích phần lớn sự cố: lưu lượng không đổi, chỉ **một phụ thuộc chậm đi**, và mọi pool đứng trước nó đầy lên. Cách chữa là timeout (42.3), giới hạn, và từ chối sớm.

Và nó chậm đi từ rất lâu trước mốc 100%. Trong một hàng đợi đơn giản, bận 80% thì request phải chờ gấp khoảng 4 lần thời gian xử lý. Bận 90% thì khoảng 9 lần. Nên hãy tính cho mức 60–70%.

### 49.8 Load test

1. Viết rõ mục tiêu: "300 booking mỗi giây, p99 dưới 500 ms, lỗi dưới 0,1%".
2. Dùng dữ liệu giống thật: nhiều người dùng và chuyến bay khác nhau, thử cả cache trống lẫn cache đã ấm, database cỡ production.
3. Các loại: **load** (mức cao điểm dự kiến), **stress** (tới khi hỏng: nó hỏng kiểu gì?), **soak** (nhiều giờ: tìm rò rỉ), **spike** (đột ngột × 10).
4. Mỗi lần chỉ đổi một thứ, và tìm tài nguyên đầy đầu tiên.

⚠️ Nhiều công cụ chờ trả lời xong mới gửi request tiếp theo. Khi server đứng, chúng cũng ngừng hỏi, nên lúc tệ nhất gần như không được đo (**coordinated omission**). Hãy dùng tốc độ gửi cố định: trong k6 là `constant-arrival-rate`.

### 49.9 Trên máy chủ: những lệnh đầu tiên

| Câu hỏi | Lệnh | Tìm gì |
| --- | --- | --- |
| CPU có bận không, bận vì gì? | `top`, rồi `top -H -p <pid>` | thread nào |
| Thread đó đang làm gì? | `printf '%x\n' <tid>`, tìm nó ở `nid` trong `jcmd <pid> Thread.print` | cùng một stack ba lần liên tiếp |
| Bộ nhớ? Process có bị giết không? | `free -h`, `dmesg -T \| grep -i oom` | `Killed process` |
| Đĩa đầy hay chậm? | `df -h`, `df -i`, `iostat -x 1` | dùng 100%, `await` cao |
| Kết nối? | `ss -s`, `ss -tnp state close-wait` | nhiều `CLOSE-WAIT` = code của bạn không đóng kết nối |
| Bên kia có tới được không? | `curl -v --max-time 3 URL`, `dig host` | chậm ở DNS, connect hay TLS |
| GC? | `jstat -gcutil <pid> 1000` | old generation đầy, Full GC liên tục (2.3) |

Trong Kubernetes, bắt đầu bằng `kubectl describe pod` (lý do khởi động lại lần cuối), `kubectl logs --previous` và `kubectl top pod`. CPU limit gây **throttling**: ứng dụng chậm dù CPU trông còn rảnh.

🎤 **"API tự nhiên chậm. Bạn làm từng bước thế nào?"** "Đầu tiên: ai bị ảnh hưởng, từ lúc nào? Có vừa deploy không? Nếu có thì em rollback trước, tìm nguyên nhân sau. Rồi em xem bốn tín hiệu vàng, mở một trace chậm để biết chậm ở đâu, và kiểm tra đúng chỗ đó: pool đầy, query chậm, GC, hay đối tác. Em xử lý triệu chứng, rồi nguyên nhân, sau đó thêm cảnh báo mà đáng ra đã báo cho mình sớm hơn."
