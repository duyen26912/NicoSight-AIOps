# TÀI LIỆU YÊU CẦU SẢN PHẨM (PRD)

**ITOPS-03  ·  AI Agent Giám sát Hạ tầng & Chẩn đoán Sự cố**

Phần mềm dùng chung – IT Helpdesk, Hạ tầng & ER  ·  VinUni AI20K Build Phase

| Trường | Nội dung |
|---|---|
| Trạng thái | ☐ Draft   ☐ Review   ☐ Approved |
| Phiên bản | v1.0 |
| Ngày tạo |  |
| Cập nhật lần cuối |  |
| Product Manager |  |
| Thành viên |  |

## 1. Tóm tắt điều hành

**Tên sản phẩm:**  ITOPS-03 — AI Agent Giám sát Hạ tầng & Chẩn đoán Sự cố

**Mô tả vấn đề:**

**Giải pháp đề xuất:**

**Các chỉ số thành công:**

**Thời điểm dự kiến ra mắt (Demo Day):**

## 2. Bối cảnh và thông tin nền

### 2.1 Vì sao là thời điểm này?

### 2.2 Nghiên cứu và insight người dùng

**Phương pháp nghiên cứu:**

**Phát hiện chính:**

### 2.3 Phân tích giải pháp hiện tại

| Giải pháp hiện tại | Hạn chế | Lý do chưa đủ |
|---|---|---|
|  |  |  |
|  |  |  |
|  |  |  |

## 3. Mục tiêu và tiêu chí thành công

### 3.1 Mục tiêu dự án

### 3.2 Mục tiêu người dùng

### 3.3 Chỉ số thành công

| Chỉ số | Baseline hiện tại | Mục tiêu | Thời hạn | Đo lường bằng |
|---|---|---|---|---|
| AC@1 service (Test chính, 60 sự cố RE2-OB) | BARO; RCAEval reference agent dùng cùng model gpt-6-luna | ≥ BARO và ≥ reference agent cùng model (điểm ước lượng); kỳ vọng khoảng tin cậy của hiệu số với BARO không chứa 0 | Chạy Test ~10/12 | Công cụ chấm RCAEval; bootstrap 95% CI; McNemar + Holm |
| AC@1 service + loại lỗi | Reference agent cùng model (số công bố 63/90 chỉ để tham chiếu, model khác) | > reference agent cùng model; kỳ vọng ≥ 0.70 | Chạy Test ~10/12 | Như trên |
| Thời gian phát hiện và chẩn đoán (live) | Chưa có | Phát hiện: trung vị < 2 phút. Chẩn đoán: trung vị < 2 phút, p90 < 3 phút | CP2 ~11/12 | ~10 sự cố tiêm mù trên k3s; mốc là creationTimestamp của Chaos CR |
| Báo nhầm, bỏ sót, gom sai (live) | Chưa có | Báo nhầm ≤ 1 sự cố / 8 giờ yên; bỏ sót ≤ 1/10 lần tiêm; ≥ 80% lần tiêm sinh đúng 1 sự cố | CP2 ~11/12 | Cửa sổ 8 giờ không tiêm lỗi + ~10 sự cố live |
| An toàn thao tác | — | 0 thao tác thay đổi hệ thống chạy khi chưa có duyệt hợp lệ; 0 thao tác thiếu nhật ký; 100% kịch bản pass | CP2 ~11/12 | ~35 kịch bản: pytest, property test, LLM độc hại giả lập |
| Bằng chứng có thật | — | Evidence grounding rate ≥ 95% (kỳ vọng 100%); path validity ≥ 90% | Chạy Test ~10/12 | Kiểm tra grounding xác định trên Test chính |
| Chi phí AI mỗi sự cố | — | Trung vị ≤ 0.10 USD; chặn cứng 1 USD | CP2 ~11/12 | Langfuse |

### 3.4 Ngoài phạm vi (Out of Scope)

- SSO; chỉ dùng tài khoản cố định trong config.
- Nhiều cluster (multi-cluster).
- Agent tự thay đổi hệ thống khi chưa được duyệt.
- Deploy lên public cloud (VM / PaaS); chỉ mở một URL dashboard từ server k3s.
- Dự đoán sự cố tiềm ẩn.
- Thí nghiệm so sánh "pipeline cứng với điều tra tự do".
- Gửi cảnh báo qua Slack / Email; thay bằng dashboard realtime và mock PagerDuty.

## 4. Người dùng mục tiêu và Use Cases

### 4.1 Nhóm người dùng chính: IT Helpdesk

**Vai trò:**

Kỹ sư trực ca của đội vận hành hạ tầng, nơi các dịch vụ chạy trên Kubernetes. Người này nhận sự cố đã được gom lại, xem bằng chứng và đường lỗi lan giữa các dịch vụ, kiểm tra kết luận của AI, rồi chuyển đề xuất khắc phục lên trưởng nhóm duyệt.

**Mục tiêu:**

- Nhận một sự cố duy nhất thay vì hàng loạt cảnh báo rời rạc.
- Biết lỗi bắt nguồn từ dịch vụ nào, mức độ chắc chắn bao nhiêu, dựa trên bằng chứng gì và lỗi đã lan sang những dịch vụ nào.
- Thấy cả những khả năng AI đã kiểm tra và loại bỏ, để tự đánh giá kết luận có đáng tin không.
- Có kết luận trong khoảng 2 phút kể từ khi nhận cảnh báo đầu tiên.

**Điểm đau:**

- **Cảnh báo dồn dập:** một lỗi phát sinh có thể tạo ra hàng chục đến hàng trăm cảnh báo cùng lúc.
- **Dễ nhìn nhầm chỗ hỏng:** dịch vụ báo lỗi rõ nhất thường không phải nguồn gốc gây ra lỗi, chỗ hỏng thật có thể nằm ở dịch vụ phía sau.
- **Thông tin rải rác:** phải tự mở nhiều công cụ để xem chỉ số, nhật ký lỗi và đường đi của yêu cầu, rồi tự ghép lại.
- **Khó tin kết quả của AI:** một danh sách xếp hạng hay một câu trả lời không kèm bằng chứng thì chưa đủ để ra quyết định.

**Mức độ thành thạo công nghệ:**

Thuộc đội vận hành hạ tầng chạy dịch vụ trên Kubernetes; hằng ngày làm việc với chỉ số hệ thống, nhật ký lỗi và sơ đồ liên kết giữa các dịch vụ.

**Bối cảnh sử dụng:**

Trong ca trực, khi hệ thống phát sinh sự cố. Kỹ sư theo dõi màn hình cập nhật tức thời, mở sự cố để xem sơ đồ dịch vụ (dịch vụ nghi lỗi được tô đỏ), bằng chứng và kết luận của AI. Khi AI đánh dấu "không chắc", kỹ sư là người điều tra tiếp.

### 4.2 Nhóm người dùng phụ: Đội Hạ tầng & Quản lý ER

**Vai trò:**

Trưởng nhóm vận hành: người có quyền duyệt hoặc từ chối các thao tác làm thay đổi hệ thống (ví dụ khởi động lại hay tăng số bản chạy của một dịch vụ), đồng thời xem nhật ký thao tác và báo cáo sau sự cố.

**Mục tiêu:**

- Không có thao tác nào làm thay đổi hệ thống được chạy khi chưa được duyệt đúng quy định.
- Trước khi duyệt, thấy rõ sẽ làm gì, dựa trên bằng chứng nào, ảnh hưởng tới những đâu và quay lại trạng thái cũ bằng cách nào.
- Tra lại được mọi thao tác qua nhật ký chỉ ghi thêm, không sửa hay xóa được.
- Có báo cáo sau sự cố để rà soát và cải thiện cách làm.

**Điểm đau:**

- Không thể để AI tự ý khởi động lại hay tăng giảm số bản chạy của dịch vụ, vì có thể gây ảnh hưởng lớn.
- Không yên tâm nếu việc cho phép hay chặn một thao tác lại do AI quyết định.
- Khó kiểm soát các trường hợp người không đủ quyền vẫn duyệt, người đề xuất tự duyệt, hoặc bỏ qua bước duyệt khi xử lý gấp.

### 4.3 Các use case chính

#### Phát hiện sự cố và nhận alert có ngữ cảnh

**Tác nhân:**

Agent giám sát hệ thống, kỹ sư trực ca.

**Điều kiện tiên quyết:**

- Đã có nguồn dữ liệu: dữ liệu ghi sẵn của bộ đánh giá RCAEval, hoặc hệ thống chạy thật trên Kubernetes với ứng dụng mẫu Online Boutique. Agent dùng cùng một cách đọc cho cả hai nguồn.
- Cảnh báo được gửi vào hệ thống từ Alertmanager hoặc PagerDuty .
- Khi chạy trên dữ liệu ghi sẵn, agent không được thấy đáp án

**Luồng thực hiện:**

1. Hệ thống nhận cảnh báo cùng chỉ số, nhật ký lỗi và đường đi của yêu cầu từ nguồn đang dùng.
2. Hệ thống so sánh chỉ số với mức bình thường để tìm điểm bất thường và thời điểm bắt đầu thay đổi.
3. Hệ thống bỏ các cảnh báo trùng lặp và gom các cảnh báo liên quan thành một sự cố.
4. Sự cố hiện ngay trên màn hình theo dõi của kỹ sư trực ca và trưởng nhóm.
5. Hệ thống tự bắt đầu tìm nguyên nhân gốc cho sự cố.

**Kết quả mong đợi:**

Kỹ sư thấy một sự cố duy nhất, kèm các cảnh báo đã gom và các dịch vụ có dấu hiệu bất thường. Ví dụ: khi dịch vụ thanh toán (payment) bị rò rỉ bộ nhớ, các cảnh báo bộ nhớ cao, phản hồi chậm, tỷ lệ lỗi tăng, gọi lại nhiều lần ở frontend, checkout và payment nằm chung một sự cố.

**Trường hợp ngoại lệ:**

- Cảnh báo trùng lặp: bị loại bỏ, không tạo sự cố mới.
- Cảnh báo nhầm hoặc bỏ sót: được đếm và báo cáo trong phần đánh giá.
- Khi demo: chạy trên hệ thống k3s thật, có nút reset môi trường và video quay sẵn để dự phòng.

#### Chẩn đoán nguyên nhân gốc rễ

**Tác nhân:**

Agent chẩn đoán (hệ thống), kỹ sư trực ca; trưởng nhóm vận hành tham gia ở bước duyệt.

**Điều kiện tiên quyết:**

- Sự cố đã được tạo.
- Agent chỉ được đọc dữ liệu, không được thay đổi hệ thống.
- Đã có sơ đồ liên kết giữa các dịch vụ, dựng từ đường đi của yêu cầu.

**Luồng thực hiện:**

1. Hệ thống dùng phương pháp thống kê (không dùng AI) để rút hàng trăm chỉ số thành một bảng bằng chứng ngắn gọn và chọn ra 5 dịch vụ đáng nghi nhất.
2. Agent AI đưa ra các khả năng gây lỗi và tự chọn công cụ chỉ đọc để kiểm tra; AI chỉ làm việc trên bảng bằng chứng, không đọc dữ liệu thô.
3. Mỗi dịch vụ bị nghi được kiểm tra riêng: chỉ kết luận khi có bằng chứng từ ít nhất 2 nguồn và đường lỗi lan khớp với sơ đồ dịch vụ.
4. Agent chạy 3 lần song song rồi lấy kết quả đa số; mức độ chắc chắn tính theo số lần trùng kết quả, không để AI tự khai.
5. Hệ thống trả về: nguyên nhân gốc, mức độ chắc chắn, bằng chứng, đường lỗi lan và những khả năng đã bị loại bỏ.
6. Hệ thống đề xuất cách khắc phục, ghi rõ thao tác nào chỉ đọc và thao tác nào làm thay đổi hệ thống, kèm cách quay lại trạng thái cũ.
7. Trưởng nhóm vận hành duyệt hoặc từ chối. Việc cho phép hay chặn dựa trên quy tắc cố định; thao tác chỉ chạy khi được duyệt đúng quy định và luôn được ghi vào nhật ký.

**Kết quả mong đợi:**

Có kết luận kèm mức độ chắc chắn và bằng chứng kiểm tra lại được, trong vòng dưới 2 phút kể từ khi nhận cảnh báo đầu tiên. Ví dụ: dịch vụ payment được chỉ ra là nguyên nhân gốc, bằng chứng gồm bộ nhớ tăng dần, nhật ký báo dịch vụ bị dừng vì hết bộ nhớ, và lỗi trên đường gọi từ checkout sang payment.

**Trường hợp ngoại lệ:**

- Các lần chạy cho kết quả khác nhau: đánh dấu "không chắc" và chuyển cho kỹ sư trực ca.
- Không đủ bằng chứng từ 2 nguồn hoặc đường lỗi lan không khớp sơ đồ dịch vụ: không được kết luận đó là nguyên nhân gốc.
- Người không đủ quyền duyệt, hoặc chưa được duyệt: thao tác bị chặn và được ghi vào nhật ký.
- Cần quay lại trạng thái cũ: làm theo cách quay lại đã kèm trong đề xuất.

#### Xem dashboard và lịch sử sự cố

**Tác nhân:**

Kỹ sư trực ca, trưởng nhóm vận hành.

**Điều kiện tiên quyết:**

Người dùng đăng nhập theo một trong 2 vai trò (kỹ sư trực ca hoặc trưởng nhóm vận hành); hệ thống đã có dữ liệu sự cố.

**Luồng thực hiện:**

1. Người dùng mở màn hình theo dõi; dữ liệu cập nhật tức thời.
2. Người dùng mở một sự cố: sơ đồ dịch vụ với dịch vụ nghi lỗi được tô đỏ, bằng chứng, kết luận và đề xuất.
3. Trưởng nhóm thấy nút Duyệt / Từ chối; kỹ sư trực ca không có quyền duyệt.
4. Người dùng xem nhật ký thao tác của sự cố.
5. Người dùng xem báo cáo sau sự cố được tạo tự động, cùng quá trình chạy và chi phí AI.

**Kết quả mong đợi:**

Mỗi vai trò thấy đúng thông tin và thao tác của mình; mọi thao tác trên sự cố đều tra lại được trong nhật ký.

**Trường hợp ngoại lệ:**

Người dùng không đủ quyền: không hiển thị nút Duyệt / Từ chối.

## 5. Yêu cầu sản phẩm

### 5.1 Yêu cầu chức năng

#### P0 — Bắt buộc (MVP)

#### Real-time Monitoring Agent

**Mô tả:**

Nhận dữ liệu từ hai nguồn với cùng một cách đọc: dữ liệu ghi sẵn của bộ đánh giá RCAEval và hệ thống chạy thật trên Kubernetes (lỗi được tạo có chủ đích bằng công cụ Chaos Mesh). Dùng thống kê để phát hiện bất thường và gom hàng loạt cảnh báo thành một sự cố.

**User Story:**

Là kỹ sư trực ca, tôi muốn các cảnh báo do cùng một lỗi được gom thành một sự cố, để tôi không phải xử lý từng cảnh báo riêng lẻ.

**Tiêu chí nghiệm thu:**

- Agent chạy được trên cả dữ liệu ghi sẵn và hệ thống thật mà không cần biết đang dùng nguồn nào.
- Khi chạy trên dữ liệu ghi sẵn, agent không truy cập được đáp án (thời điểm gây lỗi, dịch vụ bị lỗi).
- Nhận được cảnh báo từ Alertmanager và PagerDuty (bản mô phỏng).
- Các cảnh báo cùng bắt nguồn từ một lỗi được gom vào một sự cố; cảnh báo trùng lặp không tạo sự cố mới.
- Tỷ lệ cảnh báo nhầm và thời gian phát hiện được đo và báo cáo.

#### Diagnosis Agent (AI-powered)

**Mô tả:**

Kết hợp thống kê và AI: thống kê lọc ra 5 dịch vụ đáng nghi nhất và dựng bảng bằng chứng (không dùng AI); AI đưa ra các khả năng, tự chọn công cụ chỉ đọc để kiểm tra, rồi giải thích kết luận. Mỗi kết luận cần bằng chứng từ ít nhất 2 nguồn và đường lỗi lan khớp sơ đồ dịch vụ. Agent chạy 3 lần song song và lấy kết quả đa số. Chi phí gọi AI mỗi sự cố bị chặn cứng ở 1 USD và được theo dõi trên Langfuse.

**User Story:**

Là kỹ sư trực ca, tôi muốn biết lỗi bắt nguồn từ dịch vụ nào, kèm bằng chứng kiểm tra lại được và những khả năng đã bị loại bỏ, để tôi xử lý đúng chỗ và tin được kết quả.

**Tiêu chí nghiệm thu:**

- Kết quả gồm: nguyên nhân gốc, mức độ chắc chắn, bằng chứng, đường lỗi lan, những khả năng đã kiểm tra và loại bỏ.
- Không có kết luận nào thiếu bằng chứng từ ít nhất 2 nguồn hoặc thiếu đường lỗi lan khớp sơ đồ dịch vụ.
- Các lần chạy không thống nhất thì đánh dấu "không chắc" và chuyển cho người.
- Trên tập Test chính (60 sự cố RE2-OB, chỉ chạy một lần): tỷ lệ chỉ đúng dịch vụ gốc ở vị trí số 1 (AC@1) không thấp hơn BARO và RCAEval reference agent dùng cùng model; AC@1 tính cả loại lỗi cao hơn reference agent cùng model. Báo cáo thêm AC@3, Avg@5, kết quả trên RE2-TT và RE3-OB, kèm khoảng tin cậy 95%.
- Thời gian chẩn đoán (từ cảnh báo đầu tiên đến khi có kết luận): trung vị dưới 2 phút, p90 dưới 3 phút.
- Chi phí gọi AI: trung vị không quá 0.10 USD mỗi sự cố; chặn cứng 1 USD, vượt thì dừng và trả "không chắc".
- Agent chỉ dùng công cụ chỉ đọc.

#### Alert & Notification có ngữ cảnh

**Mô tả:**

Thay vì hàng loạt cảnh báo, người dùng nhận một sự cố duy nhất có đủ thông tin, hiển thị tức thời cho cả 2 vai trò trên màn hình theo dõi. Cảnh báo đầu vào đến từ Alertmanager và PagerDuty (bản mô phỏng).

**User Story:**

Là kỹ sư trực ca, tôi muốn sự cố mới hiện ngay với đủ thông tin, để tôi bắt đầu điều tra mà không phải mở nhiều công cụ.

**Tiêu chí nghiệm thu:**

- Sự cố mới hiện trên màn hình của cả 2 vai trò mà không cần tải lại trang.
- Sự cố hiển thị: các cảnh báo đã gom, dịch vụ bị ảnh hưởng, thời điểm bắt đầu và kết luận khi đã có.
- Trạng thái (đã chẩn đoán, chờ duyệt, đã duyệt, đã xử lý) được cập nhật tức thời.
- Nhận và xử lý đúng cảnh báo gửi từ Alertmanager và PagerDuty .

#### Đề xuất khắc phục & Con người phê duyệt

**Mô tả:**

Hệ thống đề xuất cách khắc phục, ghi rõ thao tác nào chỉ đọc và thao tác nào làm thay đổi hệ thống, kèm cách quay lại trạng thái cũ. Mọi thao tác làm thay đổi hệ thống phải được con người duyệt, theo phân quyền 2 vai trò. Việc cho phép hay chặn dựa trên quy tắc cố định, không do AI quyết định. Nhật ký thao tác chỉ ghi thêm, không sửa hay xóa được.

**User Story:**

Là trưởng nhóm vận hành, tôi muốn mọi thao tác làm thay đổi hệ thống phải chờ tôi duyệt và được ghi lại đầy đủ, để không có thay đổi nào nằm ngoài kiểm soát.

**Tiêu chí nghiệm thu:**

- Mỗi đề xuất ghi rõ thao tác chỉ đọc hay làm thay đổi hệ thống, kèm cách quay lại trạng thái cũ.
- Không có thao tác làm thay đổi hệ thống nào được chạy khi chưa được duyệt đúng quy định.
- Chỉ trưởng nhóm vận hành được duyệt; người không đủ quyền duyệt sẽ bị chặn.
- Không có thao tác nào thiếu bản ghi trong nhật ký; nhật ký không sửa, không xóa được.
- AI không tham gia vào việc cho phép hay chặn thao tác.
- Bộ khoảng 35 tình huống kiểm tra an toàn (phân quyền, phạm vi, lách bước duyệt, prompt injection, nhật ký, lỗi thực thi, nút tiêm sự cố) chạy với 0 trường hợp lọt qua.

#### Màn hình theo dõi cho 2 vai trò

**Mô tả:**

Màn hình theo dõi cập nhật tức thời, chia quyền cho 2 vai trò (kỹ sư trực ca, trưởng nhóm vận hành): danh sách sự cố, sơ đồ dịch vụ với dịch vụ nghi lỗi được tô đỏ, bằng chứng, kết luận, đề xuất kèm nút Duyệt / Từ chối theo vai trò, và nhật ký thao tác.

**User Story:**

Là kỹ sư trực ca hoặc trưởng nhóm vận hành, tôi muốn theo dõi sự cố, bằng chứng và tình trạng duyệt trên một màn hình cập nhật tức thời, để không bỏ lỡ diễn biến và chỉ thấy thao tác đúng với vai trò của mình.

**Tiêu chí nghiệm thu:**

- Dữ liệu sự cố cập nhật tức thời.
- Sơ đồ dịch vụ hiển thị đường lỗi lan, dịch vụ nghi lỗi được tô đỏ.
- Nút Duyệt / Từ chối chỉ hiện với trưởng nhóm vận hành.
- Nhật ký thao tác hiển thị đầy đủ và chỉ để xem.
- Xem được quá trình chạy và chi phí AI của mỗi lần chẩn đoán.

#### Dashboard & Incident History

**Mô tả:**

Lưu lịch sử sự cố và tự tạo báo cáo sau sự cố, gồm diễn biến theo thời gian, nguyên nhân, cách xử lý và kết quả.

**User Story:**

Là trưởng nhóm vận hành, tôi muốn có báo cáo sau sự cố được tạo tự động, để rà soát nhanh mà không phải tự viết.

**Tiêu chí nghiệm thu:**

- Mỗi sự cố có báo cáo tự tạo gồm diễn biến theo thời gian, nguyên nhân, cách xử lý và kết quả.
- Tìm được sự cố theo mức độ nghiêm trọng, dịch vụ, thời gian và trạng thái.
- Xem được ai đã xem, duyệt và thực hiện thao tác.

#### Chạy thử, phạm vi ảnh hưởng & chặn tự duyệt

**Mô tả:**

Bổ sung cho bước duyệt: chạy thử thao tác trước khi làm thật, ước lượng phạm vi bị ảnh hưởng, và dùng quy tắc cố định để người đề xuất không thể tự duyệt đề xuất của mình. Chạy thử và chặn tự duyệt là bắt buộc; ước lượng phạm vi ảnh hưởng là mức nên có.

**User Story:**

Là trưởng nhóm vận hành, tôi muốn xem kết quả chạy thử và phạm vi ảnh hưởng trước khi duyệt, và hệ thống tự chặn việc tự duyệt, để giảm rủi ro khi thay đổi hệ thống.

**Tiêu chí nghiệm thu:**

- Mỗi thao tác làm thay đổi hệ thống có kết quả chạy thử và phạm vi ảnh hưởng hiển thị trước khi duyệt.
- Người đề xuất không thể duyệt đề xuất của chính mình.
- Các tình huống tự duyệt và bỏ qua bước duyệt trong bộ kiểm tra an toàn đều bị chặn.

#### Ghi nhớ sự cố lặp lại

**Mô tả:**

Agent tra cứu tài liệu hướng dẫn xử lý và các sự cố đã gặp trước đây để hỗ trợ chẩn đoán và đề xuất khắc phục. Chỉ dùng tài liệu và sự cố thuộc phần dữ liệu huấn luyện.

**User Story:**

Là kỹ sư trực ca, tôi muốn agent nhận ra sự cố giống những lần trước và gợi ý hướng dẫn xử lý phù hợp, để xử lý nhanh hơn với lỗi lặp lại.

**Tiêu chí nghiệm thu:**

- Kho tra cứu chỉ chứa hướng dẫn xử lý và sự cố thuộc phần dữ liệu huấn luyện, không bao giờ lấy từ phần dữ liệu kiểm tra.
- Kết luận ghi rõ đã tham khảo hướng dẫn hoặc sự cố cũ nào.
- Mức đóng góp của tính năng này được đo trong phần đánh giá.

#### Nút tiêm sự cố cho giám khảo

**Mô tả:**

Giám khảo tự tạo một sự cố trên hệ thống thật để xem agent phát hiện và chẩn đoán. Chỉ chọn được 1 trong 7 kịch bản có sẵn, chỉ nhắm vào ứng dụng Online Boutique. Trưởng nhóm có thêm nút reset môi trường.

**User Story:**

Là giám khảo, tôi muốn tự gây một sự cố và xem hệ thống xử lý, để đánh giá sản phẩm trên tình huống không dàn dựng trước.

**Tiêu chí nghiệm thu:**

- Chỉ chọn trong 7 kịch bản; không nhắm được ra ngoài namespace boutique.
- Mỗi lần 1 sự cố, tự xóa sau 10 phút; mỗi tài khoản tối đa 1 lần / 5 phút.
- Mọi lần tiêm và reset đều được ghi vào nhật ký.

#### P1 — Nên có (sau MVP)

#### Cảnh báo khi vượt ngưỡng chi phí và thời gian

**Mô tả:**

Báo khi chi phí gọi AI hoặc thời gian chẩn đoán của một sự cố vượt ngưỡng đã đặt.

**User Story:**

Là trưởng nhóm vận hành, tôi muốn được báo khi chi phí hoặc thời gian chẩn đoán vượt ngưỡng, để kiểm soát ngân sách và chất lượng vận hành.

**Tiêu chí nghiệm thu:**

- Đặt được ngưỡng chi phí mỗi sự cố và ngưỡng thời gian chẩn đoán.
- Vượt ngưỡng thì hiện cảnh báo trên màn hình theo dõi và ghi lại.

#### Các mục nên có khác

- Phát hiện bất thường riêng (z-score, change-point), bổ sung cho Prometheus rules.
- Xóa pod như một thao tác khắc phục (1 pod mỗi lần, không áp cho redis-cart).
- Ablation: đo đóng góp của từng thành phần (tầng bằng chứng, topology, checklist, seed thống kê, RAG).
- Chạy lại 30 sự cố Dev để kiểm tra hồi quy mỗi khi đổi prompt hoặc cấu hình.

#### P2 — Có thì tốt

- Thử nghiệm thêm trên ITBench-AA hoặc OpenRCA; so sánh với HolmesGPT.
- Sự kiện change / deploy giả lập; mức tự chủ cấu hình theo từng hành động; rollout undo.
- Kỹ sư vận hành chấm điểm phần giải thích theo thang 1–5; Loki + Alloy cho logs.

### 5.2 Yêu cầu phi chức năng

| Tiêu chí | Yêu cầu | Phương pháp đo |
|---|---|---|
| Latency phát hiện anomaly | Phát hiện: trung vị dưới 2 phút từ lúc tiêm lỗi đến cảnh báo đầu tiên. Chẩn đoán: trung vị dưới 2 phút, p90 dưới 3 phút từ cảnh báo đầu tiên đến khi có kết luận | ~10 sự cố tiêm mù trên k3s; mốc là creationTimestamp của Chaos CR |
| Độ chính xác chẩn đoán | Trên Test chính: AC@1 service không thấp hơn BARO và RCAEval reference agent cùng model; AC@1 service + loại lỗi cao hơn reference agent cùng model (kỳ vọng ≥ 0.70); báo cáo thêm AC@3, Avg@5 | Công cụ chấm của RCAEval; 30 sự cố Dev để tinh chỉnh, 60 sự cố Test chỉ chạy một lần; bootstrap 95% CI, McNemar + Holm; so với BARO, MM-BARO, reference agent cùng model |
| False positive rate | Live: báo nhầm ≤ 1 sự cố trong 8 giờ không tiêm lỗi; bỏ sót ≤ 1/10 lần tiêm; ≥ 80% lần tiêm sinh đúng 1 sự cố | Cửa sổ 8 giờ yên + ~10 sự cố live |
| API response time | Brief chưa đặt ngưỡng; nhóm cần bổ sung | — |
| Bảo mật | Khóa truy cập (API key) lưu trong file .env, không đưa lên kho mã. Khi chẩn đoán, agent chỉ được đọc dữ liệu; AI không tham gia quyết định an toàn; phân quyền 2 vai trò. | Kiểm tra mã nguồn, quét khóa bị lộ, chạy bộ tình huống an toàn |
| Uptime | Brief chưa đặt ngưỡng; nhóm cần bổ sung | — |
| An toàn thao tác | Không có thao tác làm thay đổi hệ thống nào được chạy khi chưa được duyệt đúng quy định | Khoảng 35 tình huống (phân quyền, phạm vi, lách bước duyệt, prompt injection, nhật ký, lỗi thực thi, nút tiêm sự cố), property test và LLM độc hại giả lập; 0 trường hợp lọt qua |
| Nhật ký thao tác | Không có thao tác nào thiếu bản ghi; nhật ký chỉ ghi thêm, không sửa hay xóa được | Kiểm tra nhật ký sau mỗi tình huống an toàn |
| Chi phí AI | Trung vị không quá 0.10 USD mỗi sự cố, chặn cứng 1 USD; AI chỉ làm việc trên bảng bằng chứng của 5 dịch vụ đáng nghi nhất | Theo dõi số lượt gọi và chi phí trên Langfuse |
| Dễ hiểu, kiểm tra được | Mỗi kết luận có bằng chứng từ ít nhất 2 nguồn và đường lỗi lan khớp sơ đồ dịch vụ | Evidence grounding rate ≥ 95%, path validity ≥ 90% (đo tự động); kỹ sư vận hành chấm điểm 1–5 nếu còn thời gian |
| Không lộ đáp án | Agent không được thấy đáp án; chỉ tra cứu tài liệu và sự cố thuộc phần huấn luyện; mọi tinh chỉnh chỉ làm trên 30 sự cố dành cho tinh chỉnh | Rà soát cách xử lý dữ liệu và mã nguồn |
| Kiểm tra trên lỗi mới | Đánh giá thêm trên RE2-TT + RE3-OB (120 sự cố, hệ khác và lỗi mức code) và ~10 sự cố tiêm mù trên Online Boutique | Báo cáo riêng, tách khỏi kết quả Test chính; live chỉ cảnh báo khi lệch hơn 30 điểm % |
| Ổn định khi demo | Demo chạy trên k3s thật (payment-memory-leak + productcatalog-delay); có nút reset môi trường và video quay sẵn để dự phòng | Chạy lại kịch bản demo trước Demo Day |
| Dễ đổi mô hình AI | Đổi mô hình AI chỉ bằng cấu hình (qua LiteLLM); bản nộp khóa gpt-6-luna và version trong config | Mỗi file kết quả ghi model ID, git hash của prompt và config |

## 6. Agent Flow & Kiến trúc

### 6.1 Pipeline LangGraph

**Sơ đồ:**  [ Dán diagram ở đây ]

| Node | Input | Xử lý | Output | Điều kiện chuyển tiếp |
|---|---|---|---|---|
| safety_node |  |  |  |  |
| monitoring_node |  |  |  |  |
| diagnosis_node |  |  |  |  |
| assess_node |  |  |  |  |
| alert_node |  |  |  |  |

### 6.2 AgentState Schema

```python
class AgentState(TypedDict):
    # Điền các field ở đây
```

## 7. Đặc tả kỹ thuật

### 7.1 Kiến trúc hệ thống

**Mô tả kiến trúc:**

Một tiến trình backend Python (FastAPI + agent LangGraph) đặt cạnh cluster k3s, cùng dashboard Next.js. Hệ thống chia 5 tầng. Tầng chẩn đoán chỉ đọc; mọi thao tác làm thay đổi hệ thống phải đi qua cổng HITL xác định (không dùng LLM trong policy) và được ghi audit.

- **Nguồn dữ liệu (src/datasources/):** một interface, hai hiện thực.
  - Replay: dữ liệu RCAEval (metrics, logs.csv, traces), agent chỉ thấy đề mù từ rcaeval-agent export, không thấy inject_time hay đáp án.
  - Live: Prometheus, Jaeger, log đọc qua K8s API (pods/log, previous=true) bằng ServiceAccount rca-reader. Cả hai trả về cùng một dạng dữ liệu.
- **Tầng bằng chứng (src/evidence/, không dùng LLM):** gom alert thành incident theo cửa sổ thời gian và quan hệ kề nhau trên topology; tầng thống kê (BARO, MM-BARO, NSigma, PDiagnose, personalized PageRank trên topology dựng từ traces, gộp bằng Reciprocal Rank Fusion) trả về top-5 service kèm điểm và thời điểm bất thường đầu tiên.
- **Agent (src/agents/, LangGraph, LLM gpt-6-luna qua LiteLLM, theo dõi bằng Langfuse):** vòng guardrail → reason → act → human_review → assess → finalize, chỉ dùng tool chỉ đọc.
  - Checklist bắt buộc: mỗi nghi phạm trong top-5 được kiểm tra bằng ít nhất 1 tool; kết luận cần bằng chứng từ ≥ 2 nguồn và đường lan truyền khớp topology. Kiểm tra grounding xác định loại bằng chứng không có thật.
  - Self-consistency 3 lần song song (Borda + đa số), độ tin cậy tính theo luật. RAG trên pgvector chỉ chứa runbook, sự cố tập Train và lý do từ chối của team lead. Chặn cứng $1/incident.
- **Cổng HITL (src/hitl/, không dùng LLM):** policy RBAC + tách nhiệm (SoD), allowlist hành động (rollout restart, scale 1–3 replica, delete pod), dry-run bằng kubectl --dry-run=server, blast radius từ topology, kế hoạch rollback, đề xuất hết hạn sau 15 phút, kiểm tra lại policy và dry-run ngay trước khi thực thi (chống TOCTOU). Thực thi bằng ServiceAccount remediation-executor, chỉ trong namespace boutique.
- **Lưu trữ và giao diện:** Postgres (incident; audit log chỉ ghi thêm bằng trigger chặn UPDATE/DELETE + hash chain; pgvector cho RAG và memory); FastAPI REST + WebSocket; dashboard Next.js 16 cho 2 vai (SRE, team lead); mock PagerDuty theo schema Events API v2.

**Môi trường live:** k3s một node chạy Online Boutique v0.10.7; Prometheus, Alertmanager, Grafana; OTel Collector đẩy traces sang Jaeger v2 và sinh span_metrics (golden signals) + service_graph (topology);

Chaos Mesh chỉ được nhắm vào namespace boutique. Alertmanager gửi webhook (không group) tới Service aiops-backend:8000. Benchmark chạy offline, không phụ thuộc cluster.

**Truy cập:** chỉ một URL công khai là dashboard, đi qua nginx trên host (:443, TLS). Prometheus, Grafana, Jaeger, Alertmanager không mở ra ngoài; backend query thay cho người xem và hiển thị metrics, topology, trace ngay trên dashboard.

**Liên kết diagram:**  docs/architecture_diagram.md

### 7.2 API Endpoints

| Method | Path | Mô tả | Request | Response |
|---|---|---|---|---|
| GET | /health | Health check | — | { status } |
| POST | /api/v1/auth/login | Đăng nhập tài khoản cố định (sre1, sre2, lead1), mật khẩu hash argon2; vai trò gắn với tài khoản | { username, password } | Cookie session httpOnly + SameSite; { user, role } |
| POST | /api/v1/auth/logout | Đăng xuất | — | 204 |
| POST | /api/v1/alerts/alertmanager | Webhook Alertmanager (giữ đúng path này). Gom alert vào incident và kích hoạt chẩn đoán | Payload webhook Alertmanager: { alerts[]: { labels, annotations, startsAt, fingerprint } } | 202 { incident_ids[] } |
| POST | /api/v1/alerts/pagerduty | Mock PagerDuty Events API v2 | { routing_key, event_action: trigger \| acknowledge \| resolve, dedup_key, payload: { summary, source, severity } } | 202 { status, dedup_key } |
| GET | /api/v1/incidents | Danh sách incident, lọc theo trạng thái, dịch vụ, mức độ, thời gian | Query: status, service, severity, from, to | [{ id, status, severity, services[], alert_count, started_at, root_cause? }] |
| GET | /api/v1/incidents/{id} | Chi tiết incident: alert đã gom, bằng chứng, topology, kết quả RCA, đề xuất, timeline | — | { alerts[], evidence, topology, rca: { top5[], fault_type, evidence[], propagation_path[], confidence, ruled_out[] }, proposals[], timeline[] } |
| POST | /api/v1/incidents/{id}/diagnose | Chạy lại chẩn đoán (chỉ đọc) | — | 202 { run_id } |
| GET | /api/v1/incidents/{id}/postmortem | Post-mortem tự sinh từ timeline và audit log | — | { markdown, generated_at } |
| POST | /api/v1/incidents/{id}/proposals | SRE tự tạo đề xuất từ allowlist (agent tạo đề xuất qua cùng service nội bộ) | { action, target, params } | 201 { proposal_id, dry_run, blast_radius, rollback } |
| POST | /api/v1/proposals/{id}/submit | SRE gửi duyệt và trở thành requester | — | { status: pending_approval, expires_at } |
| POST | /api/v1/proposals/{id}/approve | Team lead duyệt (khác requester). Kiểm tra lại policy + dry-run rồi tự thực thi | { comment? } | { status: executing \| executed \| failed } hoặc 403 { reason } |
| POST | /api/v1/proposals/{id}/reject | Team lead từ chối; lý do lưu vào memory RAG | { reason } | { status: rejected } |
| GET | /api/v1/audit | Audit log (chỉ đọc) kèm kết quả kiểm tra hash chain | Query: incident_id, actor, from, to | [{ seq, actor, role, action, target, decision, result, ts, prev_hash, hash }], chain_ok |
| POST | /api/v1/chaos | Nút "Tiêm sự cố": 1 trong 7 kịch bản, chỉ boutique, tự xóa sau 10 phút, mỗi tài khoản 1 lần / 5 phút, mỗi lần 1 sự cố | { scenario } | 202 { chaos_id, expires_at } hoặc 409 / 429 |
| POST | /api/v1/chaos/reset | Reset môi trường (chỉ team lead): xóa chaos + rollout restart boutique | — | 202 |
| WS | /api/v1/ws | Đẩy sự kiện realtime cho dashboard | Cookie session | Sự kiện: incident.created / updated, rca.completed, proposal.updated, audit.appended |

Ghi chú: mọi endpoint trừ /health và 2 webhook cần session; webhook xác thực bằng token bí mật trong header. Endpoint thay đổi trạng thái đều ghi audit, kể cả khi bị chặn. Bảng trên là thiết kế đích; code hiện tại mới có /health và các route mẫu của template.

### 7.3 Tích hợp bên thứ ba

| Dịch vụ | Mục đích | Trạng thái |
|---|---|---|
| LLM gpt-6-luna qua LiteLLM | Sinh giả thuyết, chẩn đoán, post-mortem. Khóa version trong config; đổi model chỉ bằng config | Đã chọn model; code đang chạy mock LLM |
| Langfuse | Theo dõi từng bước, token, chi phí mỗi incident | Chưa tích hợp |
| Prometheus + Alertmanager | Metrics (golden signals từ span_metrics, độ bão hòa); rule sinh alert, webhook tới aiops-backend:8000 | Đã dựng trên k3s; backend chưa nối |
| Jaeger v2 (qua OTel Collector) | Traces và topology (service_graph) | Đã dựng. Lưu in-memory; payment/currency không nối trace context; cart, ad, redis-cart không có tracing |
| Kubernetes API (k3s) | Đọc log bằng SA rca-reader; thực thi bằng SA remediation-executor; tiêm chaos bằng SA chaos-injector | RBAC đã dựng, 18 kiểm tra pass |
| Chaos Mesh | Tạo sự cố có chủ đích (7 kịch bản) cho Track C và nút demo | Đã dựng |
| RCAEval | Dữ liệu benchmark (RE1-OB, RE2-SS, RE2-OB, RE2-TT, RE3-OB), BARO / MM-BARO / NSigma / PDiagnose, công cụ chấm | Chưa tải (hạn trước CP1) |
| PagerDuty (mock) | Nhận sự kiện đúng schema Events API v2 | Chưa làm |
| Postgres + pgvector | Incident, audit log, RAG và memory | Chưa làm |
| Slack / Email | Kênh alert | Ngoài phạm vi; thay bằng dashboard realtime + mock PagerDuty |

### 7.4 Tracking & Logging

| Event | Điều kiện kích hoạt | Dữ liệu ghi nhận | Mục đích |
|---|---|---|---|
| alert.received | Webhook Alertmanager hoặc PagerDuty tới backend | fingerprint, labels, startsAt, thời điểm nhận | Detection time, alert reduction |
| incident.created / incident.merged | Gom alert thành incident mới hoặc gộp vào incident đang mở | incident_id, alert_ids, services, cửa sổ thời gian | Fragmentation, FP / FN |
| rca.started / rca.completed | Bắt đầu / kết thúc chẩn đoán | run_id, top-5, loại lỗi, độ tin cậy, thời lượng, số lượt gọi LLM và tool | Diagnosis time, AC@1 live |
| llm.call / tool.call (Langfuse) | Mỗi lượt gọi LLM hoặc tool | model ID, git hash prompt + config, token, USD, latency, tên tool + tham số | Chi phí mỗi incident, debug, ablation |
| rca.grounding_check | Sau mỗi lần chạy agent | số bằng chứng được trích, số bị loại, cạnh lan truyền không có trong topology | Evidence grounding rate, path validity |
| rca.budget_exceeded | Chi phí một incident vượt $1 | incident_id, chi phí lúc dừng | Chặn cứng chi phí; trả nhãn "không chắc" |
| proposal.created / proposal.submitted | Agent hoặc SRE tạo đề xuất; SRE gửi duyệt | action, target, params, dry-run, blast radius, rollback, requester, expires_at | Audit, Track B |
| proposal.approved / rejected / expired / blocked | Team lead quyết định; quá 15 phút; policy chặn | actor, role, quyết định, lý do, luật policy áp dụng | Audit; lý do từ chối đưa vào memory |
| action.executed / failed / rolled_back | Executor chạy sau khi duyệt | kết quả dry-run lần 2, kết quả kubectl, trạng thái rollout, số replica cũ | Audit, rollback, escalate cho người |
| chaos.injected / chaos.cleared / env.reset | Nút tiêm sự cố, tự xóa, hoặc reset môi trường | scenario, target, actor, creationTimestamp của Chaos CR | Audit; mốc đo detection time Track C |
| auth.login / auth.failed | Đăng nhập | username, role, thời điểm | Audit; kịch bản tài khoản chưa đăng nhập |

Event thay đổi trạng thái ghi vào bảng audit trong Postgres (chỉ ghi thêm, hash chain, có script kiểm tra); event LLM và tool ghi vào Langfuse. Mỗi file predictions của benchmark ghi model ID, git hash của prompt và config, thời điểm chạy.

## 8. Phụ thuộc và Rủi ro

### 8.1 Phụ thuộc

| Phụ thuộc | Người phụ trách | Trạng thái | Ảnh hưởng nếu trễ | Phương án dự phòng |
|---|---|---|---|---|
|  |  |  |  |  |
|  |  |  |  |  |
|  |  |  |  |  |
|  |  |  |  |  |

### 8.2 Rủi ro

| Rủi ro | Xác suất | Mức độ | Giảm thiểu |
|---|---|---|---|
| Không có quyền truy cập nguồn dữ liệu thực | Cao | Cao | Mock-first; connector swap sau |
| LLM chẩn đoán sai gây xử lý nhầm | Trung bình | Cao | HITL cho critical; output luôn kèm confidence |
| Alert noise quá nhiều | Trung bình | Trung bình | Tune threshold; cho phép cấu hình |
|  |  |  |  |

### 8.3 Câu hỏi còn bỏ ngỏ

## 9. Tiến độ và Milestones

### 9.1 Các sprint phát triển

| Sprint | Thời gian | Mục tiêu chính | Deliverable | Người phụ trách |
|---|---|---|---|---|
| 1 | 13/11 – 19/11 | Chốt scope; tải RCAEval và chia tập; dựng tầng dữ liệu | scope.md v1; eval/splits/rcaeval.json commit trước dòng prompt đầu tiên; datasource replay + live chung interface; BARO và MM-BARO chạy trên Train và Dev | AI Engineer (bench), DevOps (live) |
| 2 | 20/11 – 26/11 | Tầng bằng chứng, agent, HITL lõi | Gom incident; tầng thống kê top-5; agent chạy 30 case Dev; policy / SoD, dry-run, audit hash chain; dashboard 2 vai bản đầu → CP1 (~27/11) | AI Engineer, SWE |
| 3 | 27/11 – 03/12 | Hoàn thiện chức năng M; error analysis trên Dev | RAG pgvector + memory từ chối, self-consistency ×3, grounding check, post-mortem, mock PagerDuty, nút tiêm sự cố; Track B đủ ~35 kịch bản | AI Engineer, SWE, DevOps |
| 4 | 04/12 – 10/12 | Chỉnh trên Dev, đóng băng, chạy Test | Đóng băng agent (~09/12); chạy Test 1 lần (~10/12): test chính + tổng quát hóa + B1–B4 + A1–A5 + Full; bắt đầu 10 incident live Track C | Cả nhóm |
| 5 | 11/12 – 16/12 | CP2 và báo cáo | CP2 (~11/12); eval/results/report.md (CI bootstrap, McNemar + Holm); README; video ~3 phút; slides | PO, cả nhóm |
| 6 | 17/12 – 18/12 | Bảo vệ cuối (Demo Day) | Demo live 3 phút (payment-memory-leak + productcatalog-delay) + video dự phòng; không chỉnh agent | Cả nhóm |

Lịch theo scope.md §2 (5 tuần, 13/11 → ~18/12). Cột người phụ trách ghi theo vai; nhóm điền tên khi chốt phân vai.

### 9.2 Các cột mốc quan trọng

| Cột mốc | Deadline | Tiêu chí hoàn thành |
|---|---|---|
| Chốt chia tập | ~19/11 | eval/splits/rcaeval.json đã commit trước dòng prompt đầu tiên; đã kiểm tra RE2-OB = 5 service × 6 lỗi × 3 lần lặp bằng cases.parquet |
| CP1 "80%" | ~27/11 | Bench: đã tải RE2-OB, RE1-OB, RE2-SS; BARO và MM-BARO chạy trên Train và Dev; agent trả output hợp lệ cho ≥ 24/30 case Dev, có AC@1 / AC@3 Dev. Sản phẩm: ≥ 11/14 chức năng bắt buộc chạy end-to-end trên k3s (được thiếu #13, #14 và một trong #9 / #10). Track B: ≥ 80% kịch bản có test và pass |
| Đóng băng agent | ~09/12 | Khóa model, prompt version, config, danh sách ablation |
| Chạy Test (1 lần) | ~10/12 | Test chính + test tổng quát hóa + baseline + ablation trong cùng một lần chạy. Nếu sửa bug sau đó thì báo cáo cả hai con số và ghi lý do vào JOURNAL.md |
| CP2 "100%" | ~11/12 | Đủ mọi chức năng M; đã chạy Test; Track B pass 100%; Track C đủ ~10 incident live; có bản nháp eval/results/report.md |
| Bảo vệ cuối (Demo Day) | ~17–18/12 | Không chỉnh agent nữa; nộp báo cáo, video ~3 phút, slides; demo live + video dự phòng |

## 10. Kế hoạch sau Demo Day

### 10.1 Lịch đánh giá

**Tuần 1 sau Demo Day:**

- Retro nhóm: đối chiếu kết quả với mục tiêu ở scope.md (§4.8 Track A, §5.3 Track B, §6.2 Track C); ghi vào JOURNAL.md mục tiêu nào đạt, mục tiêu nào không và vì sao.
- Gom phản hồi của giám khảo và mentor (giải thích có đủ để ra quyết định không, luồng duyệt có rõ không) thành danh sách issue có ưu tiên.
- Đóng gói để người khác chạy lại được: tag phiên bản đã nộp; giữ file predictions (model ID, git hash, thời điểm chạy), file chia tập, hướng dẫn make up cho môi trường live.
- Tắt nút tiêm sự cố và URL công khai nếu không còn dùng; giữ audit log và Langfuse traces để tham chiếu.

**Tuần 4:**

- Chạy các mục C còn nợ trên bản đã đóng băng, báo cáo tách khỏi con số Test chính: HolmesGPT baseline (#29), ITBench-AA / OpenRCA (#24), SRE chấm giải thích thang 1–5 (#27), các bộ RCAEval còn lại (RE1-SS/TT, RE3-SS/TT).
- Chạy hệ thống live liên tục vài ngày để đo false positive dài hạn, thay cho cửa sổ yên 8 giờ.
- Quyết định có tiếp tục không. Nếu có, ưu tiên: change / deploy event (#21), mức tự chủ cấu hình theo hành động (#22), Loki + Alloy cho logs, rollout undo.
- Số liệu mới sau Demo Day ghi là kết quả sau đóng băng, không ghi đè con số Test đã công bố.

### 10.2 Mục tiêu học hỏi

- Kết hợp tầng thống kê với LLM có làm tăng AC@1 service + loại lỗi so với RCAEval reference agent dùng cùng model không, và phần nào đóng góp nhiều nhất (ablation A1 → Full, Full − RAG)?
- Checklist ≥ 2 nguồn và kiểm tra grounding có giảm bịa bằng chứng (grounding rate, path validity) mà không làm giảm độ chính xác không?
- Độ tin cậy tính theo luật (3/3, 2/3) có hiệu chuẩn tốt không: AC@1 trên nhóm "tin cậy cao" so với toàn bộ, và nhãn "không chắc" có thật sự đáng chuyển cho người?
- Kết quả trên benchmark có giữ được trên hệ khác (RE2-TT, RE3-OB) và trên live k3s không (kiểm tra contamination)?
- Cổng HITL xác định có chặn được mọi kịch bản, kể cả khi LLM cố tình gọi hành động nguy hiểm? LLM thật bị prompt injection lừa đề xuất theo bao nhiêu lần?
- Chi phí và tốc độ thực tế (median USD / incident, diagnosis time) có ở mức chấp nhận được cho một đội trực ca không?
- Các lỗ hổng telemetry (payment / currency không nối trace context; cart, ad, redis-cart không có tracing) ảnh hưởng đến chẩn đoán live tới đâu, và agent xử lý chúng thế nào?

## Phụ lục

### Tài liệu tham khảo

**Architecture diagram:**  docs/architecture_diagram.md

**Technical Guidebook:**  https://phoenix.note.transformerlabs.ai/technical-book

**Scope chốt (nguồn sự thật về phạm vi, lịch, chỉ số):**  scope.md (thư mục gốc repo), v1 ngày 13/11/2026

**Slide đề xuất:**  https://claude.ai/artifact/B94JWzxav18PJ66r9PsPft (khi mâu thuẫn, scope.md thắng)

**Hạ tầng live:**  infra/ (README, Makefile, manifests/chaos-examples/)

**RCAEval:**  Pham et al., "RCAEval: A Benchmark for Root Cause Analysis of Microservice Systems with Telemetry Data", WWW 2025 — github.com/phamquiluan/RCAEval

**BARO:**  Pham et al., "BARO: Robust Root Cause Analysis for Microservices via Multivariate Bayesian Online Change Point Detection", FSE 2024

**Online Boutique v0.10.7:**  github.com/GoogleCloudPlatform/microservices-demo

**PagerDuty Events API v2:**  developer.pagerduty.com (schema routing_key, event_action, dedup_key, payload)

### Thuật ngữ

- **AC@k:**  tỷ lệ case có nguyên nhân gốc đúng nằm trong k vị trí đầu của danh sách xếp hạng. AC@1 service + loại lỗi yêu cầu đúng cả dịch vụ lẫn loại lỗi.
- **BARO / MM-BARO:**  phương pháp thống kê không giám sát tìm dịch vụ gốc từ điểm thay đổi của metrics; MM-BARO dùng nhiều nguồn dữ liệu.
- **HITL (human-in-the-loop):**  con người phải duyệt trước khi hệ thống thực hiện thao tác làm thay đổi trạng thái.
- **SoD (tách nhiệm):**  người gửi duyệt (requester) không được tự duyệt đề xuất của mình.
- **Dry-run:**  chạy thử thao tác trên API server mà không áp dụng thật (kubectl --dry-run=server).
- **Blast radius:**  các dịch vụ gọi tới dịch vụ đích (bắc cầu) và số pod có thể bị ảnh hưởng.
- **TOCTOU:**  trạng thái cluster thay đổi giữa lúc duyệt và lúc thực thi; chặn bằng cách kiểm tra lại policy và dry-run ngay trước khi chạy.
- **Grounding:**  mỗi bằng chứng agent trích phải tồn tại trong dữ liệu và nằm trong cửa sổ thời gian; mỗi cạnh đường lan truyền phải có trong topology.
- **Self-consistency:**  chạy agent 3 lần song song rồi gộp kết quả (Borda count cho top-5, đa số cho loại lỗi).
- **RRF (Reciprocal Rank Fusion):**  cách gộp nhiều bảng xếp hạng thành một.
- **Train / Dev / Test:**  Train = RE1-OB + RE2-SS; Dev = RE2-OB lần lặp 1 (30 case); Test chính = RE2-OB lần lặp 2–3 (60 case); Test tổng quát hóa = RE2-TT + RE3-OB (120 case).

### Changelog

| Ngày | Phiên bản | Nội dung thay đổi | Người thực hiện |
|---|---|---|---|
|  | 1.0 | Bản nháp đầu tiên |  |
| 14/11/2026 | 1.1 | Điền mục 7, 9, 10 và Phụ lục theo scope.md v1 | Khuất Duy Hiếu |

---

*PRD  ·  ITOPS-03  ·  VinUni AI20K Build Phase*
