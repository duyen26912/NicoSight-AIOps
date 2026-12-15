# Lịch sử phiên bản NicoSight

Các thay đổi mới ghi ở mục **Chưa phát hành**. Trong PR release, chuyển các mục đã chọn sang tiêu đề `## [vX.Y.Z] – dd/mm/yyyy` và giữ mục Chưa phát hành ở đầu. Dùng các nhóm Thêm, Thay đổi, Sửa lỗi và An toàn khi phù hợp. Gắn liên kết GitHub vào số PR nếu đã có.

## [Chưa phát hành]

## [v2.18.2] – 15/12/2026

### Thay đổi

- Chi tiết incident: tiêu đề các mục nằm ngoài khung, phân cấp rõ chữ chính và chữ phụ ở mọi tab; Verifier và Thông tin chẩn đoán thành hai cột; tiêu đề trong tab Post-mortem đổi thành "Báo cáo sau sự cố"; link Langfuse dùng chung một kiểu. Trang Cài đặt chia hai cột bằng nhau. Không đổi API hay backend ([#329](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/329)).

### Sửa lỗi

- Dropdown bộ lọc không còn cắt chữ, robot Trợ lý AI không che nút phân trang, nút Xoá bộ lọc chuyển đỏ khi đang lọc ([#329](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/329)).
- Server khởi động lại lúc GHCR không vào được thì backend và dashboard vẫn lên bằng image đã có sẵn: `deploy.yml` đặt `imagePullPolicy: IfNotPresent` cho tag bất biến (`vX.Y.Z`, `sha-<commit>`), tag nhánh vẫn `Always`. Trước đây production phải sửa tay sau lần reboot 14/12 ([#PRNUM](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/PRNUM)).

## [v2.18.1] – 14/12/2026

### Thay đổi

- Hộp thoại Duyệt và thực thi: hai cột ngang cao bằng nhau, bộ đếm ký tự ghi chú lên cùng hàng với nhãn để không tràn xuống. Không đổi API hay backend ([#324](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/324)).

### Sửa lỗi

- Đổi lại mã sinh viên bị nhầm giữa Nguyễn Đức Huân và Đỗ Minh Hoàng trong bảng thành viên của brief, PRD, `docs/g2/` và `docs/g3/` ([#323](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/323)).

## [v2.18.0] – 13/12/2026

### Thêm

- Shop demo cho giám khảo tự theo dõi: icon cửa hàng ở top bar mở trang chủ Online Boutique ở tab mới; URL cấu hình ở Cài đặt (thẻ "Shop demo", Team Lead sửa, có audit; trống = `http://<hostname>:30080`, production nhập `https://c5-ob-t060.hieukd.dev`). Drawer kịch bản ở `/chaos` có phần "Trên shop demo": trang cần mở (có link), sẽ thấy gì và khi nào hết, đo thật trên cụm testing. API `/settings/monitoring` thêm trường `shop_url`, không cần migration ([#320](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/320)).

## [v2.17.0] – 13/12/2026

### Thêm

- Robot Trợ lý AI 3D nổi ở góc dưới phải mọi trang (trừ `/agent` và chi tiết incident); bấm mở chat dạng modal nền mờ, dùng lại phiên chat của trang Trợ lý AI; thu nhỏ thì giữ cuộc trò chuyện. Không đổi API hay backend ([#303](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/303)).
- Tour hướng dẫn riêng cho Danh sách incident, Phê duyệt, Kho tri thức, Nhật ký audit, Đánh giá và tab Chi tiết kỹ thuật của incident, mở bằng nút la bàn đầu trang, tự mở một lần khi vào trang lần đầu ([#308](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/308), [#309](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/309)).
- Trang Tài liệu (`/docs`) 10 chương thay mục Trợ giúp: menu Tài khoản, Ctrl K và Cài đặt trỏ về đây thay cho README trên GitHub ([#310](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/310)).

### Thay đổi

- Lời gọi OpenAI (agent chẩn đoán, Trợ lý AI, embedding RAG) thử lại tối đa 5 lần khi provider lỗi tạm thời (429, 5xx, mất kết nối, timeout), dùng backoff hàm mũ có sẵn của OpenAI SDK; chỉnh qua `LLM_MAX_RETRIES`. Trước đây là 1 lần (chat) và 2 lần (embedding). Timeout tổng của chẩn đoán (150 s) và chat (90 s) không đổi; hết lượt thử thì incident vẫn chuyển sang Không chắc như cũ. Không đổi prompt, model hay logic chẩn đoán (G7-06, [#306](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/306)).
- Nút viền đầu trang hover nền xanh nhạt; cụm thao tác Chi phí LLM / Chaos rộng bằng một thẻ KPI; nút "Khôi phục môi trường" rút gọn thành "Khôi phục" ([#309](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/309)).
- Hồ sơ nộp bài: sơ đồ kiến trúc vẽ lại theo code, tài liệu kiểm thử `docs/testing.md`, README; `presentation/` chỉ giữ slide pitching và video của nhóm (G6-26, [#311](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/311) – [#317](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/317)).

### Sửa lỗi

- Trang chi tiết incident: đang ở tab Chi tiết kỹ thuật mà bấm nút hướng dẫn thì tour chạy nhầm các bước của tab NicoSight; giờ mở đúng tour theo tab ([#308](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/308)).

## [v2.16.0] – 11/12/2026

### Thêm

- Nút la bàn ở top bar (màn hình từ `md` trở lên) mở lại tour chính từ màn chào; trước đây chỉ mở lại được trong Cài đặt ([#302](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/302)).

### Thay đổi

- Trợ lý AI trả lời dễ quét hơn: dòng đầu là kết luận in đậm, gạch đầu dòng mỗi ý một dòng, nhóm ý có tiêu đề nhỏ, so sánh dùng bảng nhỏ (`prompts/chat_agent.md`); tiêu đề Markdown trong câu trả lời và post-mortem hiện thành heading thật. Agent chẩn đoán không đổi (G7-02, [#295](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/295), [#300](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/300)).
- Trang Đánh giá (`/eval`) hiện số báo cáo trên bản freeze `v2.14.0`: live đợt `b2`, false positive đợt quiet `q2`, safety 127/127, thay cho số phát triển `b1`, `q1`, 121/121 (G6-25, [#298](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/298)).

### Sửa lỗi

- Số liệu khớp nhau giữa các trang: lịch sử Trợ lý AI đếm "N lượt hỏi" thay vì "0 tin"; chú thích thẻ KPI trang Incident ghi rõ nhãn; biểu đồ nhỏ của thẻ Tổng ở Tổng quan chia theo ngày lịch như biểu đồ Xu hướng, thẻ Chất lượng AI dùng chung mốc đầu kỳ với thẻ Tổng; tab Post-mortem ở Kho tri thức có link tới số incident đang cần post-mortem, khớp thẻ "Cần post-mortem" (G7-04, [#299](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/299)).
- Xem demo trên trang chủ giữ lựa chọn của người xem (Đã duyệt, Xem bằng chứng) khi tạm dừng và chuyển bước; chỉ Phát lại mới đặt lại (G7-03, [#301](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/301)).

## [v2.15.0] – 09/12/2026

### Thêm

- Chuyển tài khoản demo ngay trong menu Tài khoản ở đáy sidebar: hiện hai tài khoản còn lại, bấm là đăng nhập sang luôn, không qua trang login. Backend `POST /auth/switch` cần phiên hợp lệ (nên không đòi Turnstile), chỉ chạy khi đăng nhập nhanh còn hạn; vai trò, SoD không đổi; audit `auth.login` `method: switch` (PRD v2.43, Track B S128–S130, G6-28, [#290](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/290)).

### Thay đổi

- Sidebar: hiện lại mục Đánh giá (nhóm Thử nghiệm, dưới Chaos), kèm bước giới thiệu trong tour chính (G6-27, [#287](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/287)).
- Đoạn giải thích incident (card Khắc phục, "Chưa xác định được nguyên nhân"): trong câu chỉ giữ chip bằng chứng đã kiểm; mã chưa xác minh gom xuống một dòng riêng "Tham chiếu chưa xác minh: …" kèm ⓘ, thay vì gạch ngang xen giữa câu. Ô Verifier, trace, suspects giữ kiểu cũ (G7-01, [#291](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/291), [#292](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/292)).
- Thông báo Slack dạng card gọn: tiêu đề + mã incident có link, dải màu theo sự kiện, 2–4 dòng (service · severity · số alert, nguyên nhân, chi tiết) thay cho lưới 6 ô và câu hướng dẫn dài; giờ hiện theo múi giờ người xem ([#286](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/286)).

## [v2.14.0] – 08/12/2026

### Thêm

- Bản freeze agent: lượt Test chính + Generalization Test (G6-20) và đợt live `b2` (G6-22) chạy trên tag này.

- Bench: method `agent-single` (investigator single) và `agent-noA` (react, tắt quy tắc gợi ý thống kê A) để chạy cấu hình phụ trên tập giữ kín; summary ghi `diagnose_react_hint_rule` thực tế. Script `eval/bench/run_heldout.py` chạy cả lượt Test + Generalization theo thứ tự cố định (baseline → reference agent → agent → cấu hình phụ), tuần tự, có trần chi phí từng bước, dừng cả lượt khi một bước lỗi, ghi nhật ký SHA / tag / lệnh / giờ ([#279](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/279)).
- Tour giới thiệu mở rộng cho trang chi tiết incident, Chi phí LLM và Chaos ([#274](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/274)).

### Thay đổi

- Gom alert: alert đến trong 3 phút sau khi incident đã `resolved` (vd. 5xx lúc thay pod sau khi khắc phục xong), cùng service hoặc kề 1 bước gọi, được gắn vào incident đó thay vì mở incident mới; không đổi trạng thái, không chẩn đoán lại, không tạo đề xuất mới. Cấu hình `INCIDENT_LATE_ALERT_MINUTES` (0 = tắt) (PRD v2.42, [#279](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/279)).
- Bench Generalization: case TrainTicket / Sock Shop dùng app profile theo bộ dữ liệu thay vì mô tả Online Boutique; smoke test đọc dữ liệu 120 case ([#278](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/278)).
- Giao diện: đồng bộ nút, ô nhập, bảng, card thống kê có chú thích ⓘ; trang Incident 5 card, Chi phí LLM 4 card mới; card trang Chaos theo form chung ([#275](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/275), [#276](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/276), [#277](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/277)).

### Sửa lỗi

- Khoá "tập giữ kín chỉ chạy 1 lần" khớp đúng tên method (trước đây `test-agent-*` khớp cả `test-agent-noA-*`) ([#279](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/279)).
- Alert gắn trễ vào incident đã đóng resolve sau đó không gửi lại thông báo "Incident kết thúc" ([#279](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/279)).
- Huy hiệu % quá lớn ở Tổng quan (vd. +32696%) chỉ còn mũi tên kèm giá trị kỳ trước; sửa lời giải thích ⓘ sai ở nhiều card; ô tìm kiếm trang Phê duyệt không còn bị bóp ([#275](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/275), [#276](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/276)).

## [v2.13.0] – 08/12/2026

### Thay đổi

- Không phải incident nào cũng cần post-mortem: chỉ incident có đề xuất gửi duyệt, kết thúc thất bại / bị từ chối / quá hạn, hoặc SEV0 / SEV1 kéo dài từ 15 phút mới cần; còn lại là "Không cần post-mortem". Team Lead đóng sớm không cần post-mortem hoặc yêu cầu viết, bắt buộc lý do. Danh sách incident chỉ hiện badge khi đã có post-mortem (PRD v2.39, migration 014, [#270](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/270)).
- Menu Phê duyệt chỉ hiện cho Team Lead (sidebar và ô tìm kiếm) ([#271](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/271)).
- Trang incident chỉ hiện thao tác đúng vai trò: SRE gửi duyệt xong thấy "Đã gửi duyệt · chờ Team Lead" kèm hạn thay vì nút Duyệt / Từ chối bấm rồi bị chặn; Team Lead không thấy Gửi duyệt / Tự tạo đề xuất; SRE không phải IC thấy "Chờ IC gửi duyệt" (PRD v2.41). Backend vẫn chặn và ghi audit request sai vai trò ([#272](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/272)).
- Incident đã xử lý xong không còn nút Nhận xử lý / Giao IC và không còn cảnh báo "Chưa có người nhận"; backend chặn nhận / chuyển IC trên incident đã xử lý xong (409); lọc "Chưa có người nhận" chỉ gồm incident còn mở (PRD v2.41, [#272](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/272)).

### Sửa lỗi

- Incident thất bại / bị từ chối / quá hạn đóng được review post-mortem (trước đây kẹt ở "Chờ review") ([#270](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/270)).
- Trang Phê duyệt đọc thẳng danh sách đề xuất (`GET /proposals`) thay vì suy từ 1000 bản ghi audit mới nhất, nên không còn sót đề xuất đang chờ duyệt khi audit nhiều; cập nhật realtime qua WebSocket ([#271](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/271)).
- Đề xuất quá 15 phút chuyển sang hết hạn ngay cả khi không ai mở incident (backend quét mỗi 5 giây), badge Phê duyệt và tab Chờ phê duyệt không còn treo ([#271](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/271)).
- Trang chào mừng viết liền tên "NicoSight" ([#272](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/272)).

## [v2.12.0] – 07/12/2026

### Thêm

- Lịch sử trợ lý AI lưu lâu dài trong Postgres, gắn với tài khoản: agent nhớ ngữ cảnh cuộc cũ cả sau khi deploy lại; API `GET /chat/sessions`, `GET` / `DELETE /chat/sessions/{id}` (chỉ cuộc của mình) cho dashboard (G6-12, [#264](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/264)).
- Dashboard đọc lịch sử chat từ backend: trang Trợ lý AI và khung chat của incident cùng dùng danh sách, mở lại và xoá cuộc trò chuyện qua API (G6-13, [#265](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/265), [#266](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/266)).
- Trang incident: ID bằng chứng bấm được ở mọi nơi, xem được dữ liệu backend đã gửi, kèm deeplink sang Prometheus / Jaeger / Alertmanager; đề xuất ghi thời điểm và căn cứ; trợ lý chat neo theo cửa sổ thời gian của incident (G6-17, [#267](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/267)).
- Khung chat trên trang incident có thể ghim thành cột bên phải, kéo đổi bề rộng; ô hỏi nhanh gọn hơn ([#267](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/267)).

### Thay đổi

- Kết luận chỉ đạt "đủ ≥ 2 nguồn" khi có ≥ 2 nguồn quan sát thật; Verifier kiểm cả ID bằng chứng trong các giả thuyết đã loại, kết quả Verifier được lưu và hiện trong trace (G6-17, [#267](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/267)).
- Các bước thực thi đề xuất hiện thành thanh tiến trình, bước chưa chạy làm mờ; cột Alert ở danh sách incident chỉ hiện số (G6-17, [#267](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/267)).

### Sửa lỗi

- Chạy thử lại `delete_pod` khi pod đã bị xoá hoặc thay bằng pod mới: báo rõ lý do (mã `pod_gone` / `pod_replaced`) và gợi ý tạo đề xuất mới thay vì lỗi chung chung (G6-17, [#267](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/267)).

### An toàn

- Không nối tiếp được cuộc chat của người khác: `session_id` không phải của mình hoặc đã xoá → 404, không gọi model (G6-12, [#264](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/264)).

## [v2.11.0] – 07/12/2026

### Thêm

- Review post-mortem sau sự cố: Team Lead đóng, trả lại hoặc mở lại post-mortem; danh sách và chi tiết incident có trạng thái review; post-mortem đã đóng thì khóa, không sửa được tới khi Team Lead mở lại (G6-9, [#258](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/258)).
- Dashboard review post-mortem: tab Post-mortem có badge Chờ review / Cần sửa / Đã đóng, Team Lead bấm Đóng hoặc Trả lại / Mở lại (bắt buộc lý do), SRE thấy lý do trả lại và bị khóa sửa khi đã đóng; danh sách incident có badge review, bộ lọc `?review=` và 2 thẻ "Chờ post-mortem" / "Chờ review"; tiến trình thêm bước "Post-mortem / Review"; trang Tổng quan của Team Lead có hàng "Post-mortem cần review" (G6-10, [#261](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/261)).

### Thay đổi

- Trợ lý AI hiểu mức độ SEV0–SEV3: trả lời được "SEV0 là gì?", hiện mức theo mã SEV giống dashboard và lọc incident theo mã SEV (G6-11, [#255](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/255)).
- Tiến trình incident tách rõ AI và người: khi SRE tự đề xuất thao tác AI không gợi ý (AI không có thao tác an toàn, chưa kết luận hoặc gợi ý khác), bước Đề xuất chuyển màu hổ phách "SRE làm thay AI", ghi cả kết luận của AI lẫn việc SRE làm; header có thêm badge thứ hai "SRE làm thay AI" cạnh badge kết quả (G6-15, [#256](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/256), [#257](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/257)).

### Sửa lỗi

- Độ trễ p99 chính xác hơn ở khoảng 10–60 s: thêm mốc histogram 15 s, 20 s, 60 s (trước đây request chậm ~20 s hiện thành 23,6 s, quá 30 s thì kẹt ở 30 s) (G6-16, [#260](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/260)).
- Runbook pod failure không còn mâu thuẫn: pod bị kill / không Ready mà không phải OOM, lỗi cấu hình hay thiếu tài nguyên thì gợi ý `rollout_restart`; chỉ đưa cho người khi restart không giúp (G6-14, [#259](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/259)).

## [v2.10.1] – 06/12/2026

### Thay đổi

- Tài liệu Gate 3: báo cáo production (G6-1) cập nhật theo bản đang chạy production.

## [v2.10.0] – 06/12/2026

### Thêm

- Tour hướng dẫn khi đăng nhập lần đầu: lời chào và từng bước theo các mục sidebar (Tổng quan, Incident, Phê duyệt, Trợ lý AI, Kho tri thức, Nhật ký audit), có hình minh hoạ; xem lại ở trang Cài đặt, mục Hướng dẫn làm quen (G5-39, [#234](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/234)).
- Tổng quan: thẻ Tổng Incidents có thêm kỳ 24 giờ (theo giờ) và Toàn bộ (G6-6, [#238](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/238)).

### Thay đổi

- Tổng quan: thẻ Tổng Incidents theo bộ lọc kỳ ở đầu trang, bỏ ô chọn kỳ riêng trong thẻ (G6-6, [#238](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/238)).

### Sửa lỗi

- Tổng quan: thẻ MTTR không hiện % so với kỳ trước khi kỳ trước quá ít mẫu (trước đây có thể ra hàng nghìn %); biểu đồ Tổng Incidents không còn cong xuống dưới 0 (G6-6, [#238](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/238)).

## [v2.9.1] – 06/12/2026

### Sửa lỗi

- Lịch sử phiên bản: mục v2.9.0 bỏ các dòng về tài liệu Gate 3.

## [v2.9.0] – 06/12/2026

### Thay đổi

- README và tài liệu Gate 2: thêm video giới thiệu NicoSight, cập nhật vai trò thành viên ([#228](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/228)).
- Sidebar: mục Đánh giá chuyển từ nhóm Quản trị xuống nhóm Thử nghiệm, ngay dưới Thử nghiệm Chaos ([#231](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/231)).
- Chẩn đoán: agent ReAct bật mặc định luật gợi ý loại lỗi từ thống kê (`DIAGNOSE_REACT_HINT_RULE`), cấu hình đã chốt freeze react + RAG + A, chọn trên Dev ([#230](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/230)).

## [v2.8.0] – 06/12/2026

### Thêm

- Trang Đánh giá (nhóm Quản trị) so agent với baseline mạnh nhất trên benchmark RCAEval: AC@1 service và service + fault type kèm khoảng tin cậy 95%, McNemar p, chất lượng bằng chứng, chi phí, ablation RAG, theo loại lỗi, cùng số live, an toàn và Generalization; mỗi khối ghi rõ là số phát triển hay số báo cáo (G5-45, [#223](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/223)).
- Trang Phê duyệt hiển thị đề xuất khắc phục dạng bảng với ba tab Chờ phê duyệt, Đã phê duyệt, Đã từ chối, tìm kiếm, bộ lọc kết hợp được và phân trang 10 đề xuất mỗi trang. Duyệt hoặc từ chối vẫn thực hiện ở trang chi tiết incident (G5-41, [#220](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/220)).

### Thay đổi

- Sidebar: Tổng quan đứng riêng, các mục còn lại chia ba nhóm Vận hành, Quản trị và Thử nghiệm ([#222](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/222)).
- Phê duyệt: bấm vào đâu trên hàng cũng mở incident của đề xuất ([#222](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/222)).
- Kho tri thức: đổi tiêu đề trang; bảng post-mortem dùng tiêu đề cột nền xám in hoa như trang Incident, bấm vào đâu trên hàng cũng mở post-mortem của incident, mã incident màu chữ chính (G5-45, [#221](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/221)).
- Danh sách incident: thẻ “Chờ duyệt” có thêm ghi chú dưới số (G5-45, [#221](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/221)).
- Tổng quan, Chi phí LLM: bỏ dòng khoảng thời gian dưới tiêu đề, ô chọn khoảng thời gian giữ nguyên (G5-45, [#221](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/221)).
- Mục “Duyệt đề xuất” ở sidebar đổi tên thành “Phê duyệt” và mở trang Phê duyệt thay vì danh sách incident lọc sẵn (G5-41, [#220](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/220)).
- Trợ lý AI đọc log bằng `fetch_logs` (đủ mọi mức, đã che dữ liệu nhạy cảm); `get_error_logs` chỉ dùng khi cần lọc dòng lỗi (G5-16, [#216](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/216)).

## [v2.7.0] – 05/12/2026

### Thêm

- Có thể ghim Trợ lý AI thành cột bên phải trang chi tiết incident. Khi mở chat đã ghim, sidebar trái tự thu gọn. Trình duyệt nhớ chế độ đã chọn (G5-22, [#217](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/217)).

### Thay đổi

- Ô hỏi Trợ lý AI tự xuống dòng và cao lên theo nội dung. Gợi ý ẩn khi có chữ. Dùng Enter để gửi và Shift+Enter để xuống dòng (G5-22, [#217](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/217)).
- Thiết kế lại trang chào mừng NicoSight, gồm phần giới thiệu, bản xem thử và sơ đồ nền tảng ([#214](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/214)).
- Rút gọn menu tài khoản ở sidebar. Tên đăng nhập và vai trò hiển thị ở nút tài khoản (G5-40, [#210](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/210)).
- Tổng quan: tạm ẩn khối đề xuất chờ duyệt của Team Lead và khối “Công việc cần xử lý” của SRE. Phê duyệt vẫn thực hiện ở trang Duyệt đề xuất (G5-44, [#215](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/215)).

### Sửa lỗi

- Tổng quan: huy hiệu so với kỳ trước hiện màu đỏ khi tăng và màu xanh lá khi giảm cho Tổng Incidents, Incident nghiêm trọng, Incident đang mở, MTTR và MTTD-AI (G5-44, [#215](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/215)).

## [v2.6.0] – 05/12/2026

### Thêm

- Tab “Quá trình chẩn đoán” ở trang incident cho thấy agent đã làm gì theo thứ tự: alert, xếp hạng nghi phạm, các vòng điều tra kèm checklist, tra tài liệu, Verifier và đề xuất; các bước tự hiện thêm khi đang chẩn đoán (G5-31, [#208](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/208)).

### Thay đổi

- Sidebar chia thành hai nhóm Quy trình và Vận hành. Phiên bản, Trợ giúp, Cài đặt và Đăng xuất gom vào menu tài khoản ở cuối sidebar; mục “Phiên bản” thay cho “Có gì mới” (G5-40, [#209](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/209), [#210](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/210)).

### An toàn

- Bắt buộc phiên đăng nhập hợp lệ để đọc danh sách incident và alert. Request chưa đăng nhập hoặc có phiên hết hạn nhận HTTP `401` (G5-42, [#211](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/211)).

## [v2.5.0] – 05/12/2026

### Thêm

- Xem post-mortem đã lưu trong Kho tri thức và mở bản gốc từ nguồn tham khảo của RCA. SRE có thể xác nhận cách xử lý và chọn dùng bản đó cho các lần chẩn đoán live sau (G5-29.2, [#204](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/204)).
- Mở “Có gì mới” từ sidebar hoặc Cài đặt để xem lịch sử phát hành và nhận biết bản đang chạy (G5-38, [#203](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/203)).
- Trợ lý AI đọc quá trình chẩn đoán và tìm các incident live tương tự đã kết thúc, kèm kết quả xử lý (G5-34, [#200](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/200)).
- Đề xuất khắc phục cho biết service và số pod bị ảnh hưởng, nguy cơ rớt request và thời gian dự kiến (G5-35, [#194](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/194)).

### Thay đổi

- Chia lại mức độ alert theo SEV0–SEV3 theo ảnh hưởng tới người dùng: SEV0 chỉ còn lỗi người dùng thấy trên site, lỗi hoặc pod hỏng của một service là SEV1. Agent đọc mức độ theo mã SEV khi chẩn đoán (G5-37, [#205](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/205)).
- Sắp xếp lại menu, thêm lối tắt Duyệt đề xuất, rút gọn thông tin phiên bản và hiển thị mã SEV0–SEV3 trên dashboard (G5-36, [#202](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/202)).
- Làm gọn trang chi tiết incident, màn hình đăng nhập và luồng chọn kịch bản chaos (G5-36, [#202](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/202)).

### Sửa lỗi

- Bỏ hiện tượng nháy form đăng nhập khi người dùng còn phiên hợp lệ (G5-36, [#202](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/202)).
- Phạm vi ảnh hưởng của đề xuất scale ghi đúng chiều tăng / giảm so với số replica hiện tại; giữ nguyên số replica thì không ước lượng thời gian (G5-35, [#195](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/195)).

## [v2.4.0] – 04/12/2026

### Thêm

- Theo dõi incident qua năm bước: Phát hiện, Chẩn đoán, Đề xuất, Duyệt và Khắc phục. Chọn một bước để xem chi tiết (G5-33, [#192](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/192)).
- Dùng ô hỏi nhanh để hỏi Trợ lý AI về incident, lý do đề xuất, kết quả chạy thử và phương án hoàn tác (G5-33, [#192](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/192)).

### Thay đổi

- Trang incident có chế độ NicoSight và chế độ Chi tiết kỹ thuật. Có tab Đề xuất riêng và nút sao chép lệnh (G5-33, [#192](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/192)).

## [v2.3.0] – 04/12/2026

### Thêm

- Trang chào mừng NicoSight ở đường dẫn gốc. Bảng Tổng quan chuyển sang `/dashboard` (G5-32, [#190](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/190)).
- Ghi lại từng bước của quá trình chẩn đoán, kèm thời gian, chi phí và kết quả kiểm tra bằng chứng (G5-30, [#189](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/189)).
- Sổ thay đổi triển khai cung cấp thêm bằng chứng cho chẩn đoán live và post-mortem (G5-26, [#173](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/173), [#175](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/175)).
- Cho phép lưu post-mortem đã xác nhận làm kinh nghiệm cho lần xử lý live sau (G5-29.1, [#185](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/185)).
- Gửi thông báo incident sang Slack qua Incoming Webhook (G5-01, [#168](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/168)).

### Thay đổi

- Chat trả thông báo khi chạm ngân sách ngày. Trang FinOps cho phép xem chi phí LLM theo ngày, model, incident và người sử dụng (G5-10, G5-15, [#171](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/171), [#170](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/170)).

### Sửa lỗi

- Khi nguồn giám sát hoặc LLM lỗi, incident vẫn thoát trạng thái đang chẩn đoán và dashboard nhận sự kiện cập nhật (G5-12, [#172](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/172)).

### An toàn

- Chặn các chỉ thị chèn lộ liễu bằng tiếng Việt, che dữ liệu nhạy cảm ở câu trả lời và giới hạn số câu hỏi mỗi phút (G5-11, [#169](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/169)).
- Có thể đề xuất quay về revision triển khai trước qua luồng duyệt. Chạy thử sẽ chặn nếu revision đã thay đổi sau khi tạo đề xuất (G5-27, [#184](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/184), [#186](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/186)).

## [v2.2.0] – 03/12/2026

### Thêm

- Chọn một trong ba tài khoản trên trang đăng nhập khi bật chế độ demo (G5-24, [#164](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/164)).

### An toàn

- Bổ sung Turnstile trên trang đăng nhập production (G5-25, [#165](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/165)).

## [v2.1.0] – 02/12/2026

### Thêm

- Chỉ định SRE điều phối incident, chuyển giao khi cần và lọc danh sách theo người phụ trách (G5-21, [#159](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/159)).
- Xem ảnh hưởng, độ phủ dữ liệu và những thay đổi gần đây ở tab Tổng quan của incident. Cột chat mở sẵn ngữ cảnh incident (G5-22, [#161](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/161)).
- Bật đăng nhập nhanh cho buổi demo, tự hết hạn theo cấu hình (G5-23, [#160](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/160)).

### An toàn

- Chỉ SRE đang điều phối được gửi đề xuất của incident để Team Lead duyệt. Việc nhận và chuyển người phụ trách được ghi audit (G5-21, [#159](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/159)).

## [v2.0.0] – 02/12/2026

### Thêm

- Trợ lý AI trả lời câu hỏi vận hành từ incident, telemetry và kho tri thức, đồng thời hiện tiến độ tra cứu theo thời gian thực (G5-06, G5-07, G5-08, G5-17, G5-18, [#138](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/138), [#139](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/139), [#144](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/144), [#151](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/151), [#153](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/153), [#154](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/154)).
- Soạn, sửa và lưu post-mortem trên trang incident. Tab Hoạt động cho phép xem audit của incident đó (G5-03, G5-04, G5-05, [#137](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/137), [#147](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/147), [#150](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/150)).
- Ghi chi phí gọi LLM và phát hiện bất thường từ số liệu live để tạo cảnh báo (G5-02, G4-01, [#143](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/143), [#146](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/146)).
- Mở công cụ giám sát từ bằng chứng qua địa chỉ có thể cấu hình trong Cài đặt (G4-23, [#133](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/133)).

### Thay đổi

- Với RCA đã có kết luận nhưng chưa có thao tác an toàn, giao diện hiển thị “Cần người xử lý”, lý do và bước xử lý tiếp theo (G5-19, G5-20, [#152](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/152), [#156](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/156)).

### An toàn

- Dữ liệu nhạy cảm trong log được che trước khi Trợ lý AI đọc. Các công cụ chat có quyền chỉ đọc (G5-07, G5-09, [#139](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/139), [#141](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/141)).

## [v1.1.0] – 29/11/2026

### Thêm

- Xem phiên bản, commit, môi trường và thời gian hoạt động của dashboard trong Cài đặt (G4-18, [#113](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/113)).
- Bổ sung cấu hình theo cụm để triển khai NicoSight với ứng dụng sẵn có ngoài Online Boutique (G4-19, G4-20, [#114](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/114), [#116](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/116)).

### Thay đổi

- Dùng điều tra ReAct có giới hạn làm mặc định. Agent có thể tra runbook, sự cố Train và lý do từ chối phù hợp (G4-02, G4-12, [#115](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/115), [#122](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/122)).
- Trang đăng nhập tiếng Việt có nút hiện hoặc ẩn mật khẩu ([#124](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/124)).

### An toàn

- Công cụ giám sát production dùng phiên đăng nhập dashboard và chặn các đường dẫn ghi (G4-25, [#125](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/125)).

## [v1.0.0] – 27/11/2026

### Thêm

- Dashboard cập nhật incident theo thời gian thực và có trang Kho tri thức để xem runbook, sự cố Train và lý do từ chối (G3-20, G4-14, G4-15, [#87](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/87), [#99](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/99), [#110](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/110)).
- Incident, đề xuất và audit được lưu vào PostgreSQL. Có thể theo dõi thời gian và chi phí chẩn đoán trên Langfuse (G3-13, G3-14, [#79](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/79), [#58](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/58)).
- Cho phép đề xuất xóa một pod để khôi phục service trong phạm vi policy (G4-16, [#104](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/104)).

### Sửa lỗi

- Nút tạo sự cố đồng bộ trạng thái khi kịch bản chaos được xóa từ cụm hoặc khi backend khởi động lại ([#60](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/60)).

### An toàn

- Audit trên cơ sở dữ liệu chỉ cho thêm bản ghi. Kho tri thức kiểm tra dữ liệu trước khi nhận thẻ sự cố Train (G3-13, G4-09, [#79](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/79), [#92](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/92)).

## [v0.1.0] – 19/11/2026

### Thêm

- Bản MVP nhận cảnh báo Alertmanager, gom cảnh báo liên quan thành incident và chẩn đoán từ metrics, traces và dữ liệu Kubernetes ([#5](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/5), [#25](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/25)).
- Dashboard cho SRE và Team Lead xem incident, đề xuất khắc phục và lịch sử audit ([#21](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/21), [#23](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/23), [#33](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/33)).
- Có bảy kịch bản thử nghiệm sự cố trên Online Boutique ([#7](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/7), [#34](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/34)).

### An toàn

- SRE gửi đề xuất khởi động lại hoặc đổi số replica, sau đó một Team Lead khác người gửi duyệt. Hệ thống chạy thử trước khi thực hiện và hết hạn duyệt sau 15 phút ([#6](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/6), [#10](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/10)).
