# Story & Quality LIVE · Báo cáo Agent A

Ngày 13/12/2026 · Nhánh `feature/story-quality-live` · Nền `b3a0b6e5c67694a54bf9ebe0eca29e990f7c23a3` đã nghiệm thu MOCK/offline.

**Chưa nghiệm thu LIVE.** Chỉ dùng nhà cung cấp mô phỏng qua HTTPX MockTransport và DB thử cô lập. Chưa gửi truyện đến OpenAI hoặc Gemini, chưa sử dụng khóa thật, chưa phát sinh chi phí. Các giá trị usage của ca thử là dữ liệu kỹ thuật.

## Phạm vi và quyết định

- Đã đối chiếu hợp đồng V1.1 của Architect tại `5cdc5d60b58bb824773518361401fd013a0dd566`, đặc biệt §2 và §3. Không thay migration 005, route chung, worker, queue, frontend hay mã Audio. Không làm video, không merge main. Tài liệu trạng thái dùng chung do Architect cập nhật khi tích hợp.
- Đã đối chiếu biên bản Supervisor do Project Owner bổ sung cho commit b3a0b6e. Theo dõi từng finding ở dưới. Trạng thái offline chỉ phản ánh kết quả thử cục bộ.
- Luồng mặc định giữ nguyên MOCK. API riêng thuộc Story chỉ được gắn khi tiến trình localweb có `ASF_STORY_LIVE=1`. Truyện LIVE dùng cấu hình `story_live`, job chờ phê duyệt và chỉ ghi step đã hoàn tất. Worker hiện tại chỉ xử lý tự động luồng MOCK. API LIVE không tự chạy nền, không tự thử lại, không chuyển model. Cần Architect duyệt cách tích hợp vào UI và hàng đợi chung trước khi bật mặc định. Không dùng màn hình Kho truyện MOCK để điều khiển LIVE.
- Mỗi lượt có cursor gắn với story_id, stage, phiên bản, SHA-256, mã checkpoint và bộ đếm usage. Trước khi gửi, Gateway kiểm tra lại cursor cùng giao dịch giữ dự trù. Chờ mạng ngoài giao dịch. Khi ghi, đối chiếu lại bước, phiên bản, nonce, attempt và số lượt. Từ chối kết quả cũ, vẫn hạch toán nếu provider đã nhận yêu cầu.
- Gateway dùng trực tiếp model đã chọn từ registry và vault đã cấu hình. Chặn MOCK ở đường LIVE. Kiểm soát RPM, ngân sách provider, từng truyện và từng lượt bằng micro-USD. Chặn khi có pending hoặc unknown trong truyện. Token đầu vào ước tính thận trọng bằng byte UTF-8, schema JSON và 256 đơn vị dự phòng, cộng max_tokens. Cửa sổ do chủ máy khai báo cho model đã chọn. P09 gửi toàn văn nếu đủ chỗ, từ chối trước mạng khi vượt. Không tự cắt dữ liệu hoặc khẳng định trần chi phí tuyệt đối. Đơn giá cần được chủ máy kiểm tra.
- P01–P11 dùng mẫu ghim và schema Pydantic nội bộ. Gỡ tham chiếu cục bộ, chuyển từ điển động thành mảng key/value, kiểm tra JSON Schema rồi Pydantic strict và ràng buộc nghiệp vụ. Ràng buộc provider cụ thể, độ chính xác ngữ nghĩa, độ dài thực tế và hỗ trợ schema của từng model vẫn cần xác minh LIVE.
- P08 và P07 rà từng chương, kiểm tra bằng chứng, chuỗi thời gian, nhân vật và luật thế giới. P09 có điểm riêng của reviewer. Cổng yêu cầu cả điểm reviewer và điểm backend đạt 85, không high/critical, P11 và kết quả so trùng cục bộ đều distinct. So sánh trên kho cục bộ. P11 chỉ nhận đặc trưng truyện và tối đa năm kết quả gần nhất đã bỏ tên và ID truyện khác. Không quét Internet.
- P10 chỉ sửa một chương có lỗi. Giới hạn hai lần gửi cho cả truyện kể cả khi đầu ra sai schema. Sau sửa, duyệt cũ bị vô hiệu, phải CHECK và xác nhận lại từng lượt P08/P07/P09/P11. Nếu chưa đạt thì NEEDS_REVIEW. Không tự duyệt. Giữ bản TXT, JSON, manifest cũ và lịch sử rewrite. DB chứa báo cáo gần nhất theo phiên bản, các lượt đã gửi còn trong usage.

## Bàn giao Audio và Architect

- Fixture `tests/story_audio_fixture.py::build_approved_mock()` dùng trong pytest với DB cô lập, hàng đợi và thư viện trống. Tạo truyện 7 chương, chạy kiểm tra và duyệt MOCK qua API nội bộ. Trả mode, simulation, chapters và script_binding. Ví dụ kiểm tra trong `tests/test_story_handoff.py`.
- Trong transaction của bên nhận gọi `backend.app.story.binding.approved_binding(q, sid, version, mode="MOCK")`. Lưu nguyên dict gồm `story_id`, `script_version`, `approved_script_id` (artifact full_script.json), `script_sha256` (byte TXT) và `full_script_json_sha256` (byte JSON). Truyền mode thực của yêu cầu. Tại claim và trước publish, gọi lại với `expected=binding` trong giao dịch tương ứng. Không giữ transaction trong lúc tổng hợp âm thanh.
- Sai ràng buộc trả 409 approval_gate. Dùng kịch bản MOCK cho Audio LIVE trả 409 mode_mismatch. Audio Agent thực hiện kiểm tra tại enqueue, claim và pre-publish. Hàm chỉ đọc không tạo audio_run hay thay đổi artifact. Kết quả bộ test độc lập không thay thế kiểm thử E2E Audio.
- Đề nghị Architect tích hợp hiển thị trạng thái WAITING_APPROVAL, LIVE_CHECK và chi phí chờ đối soát. Giữ các khóa điểm hiện có `character`, `audio_prose` của baseline. Bổ sung ánh xạ nếu consumer dùng `characters`, `audio_style` như tên mô tả trong hợp đồng.

## Hướng dẫn smoke test có kiểm soát

Chỉ Project Owner thực hiện sau khi duyệt chi phí. Không chạy tự động, không gửi khóa qua chat, file, console hoặc CI.

1. Dùng DB local riêng của worktree, cấu hình cổng riêng nếu có Agent khác chạy. Đặt biến môi trường tiến trình `ASF_STORY_LIVE=1` trước START.bat. Trong AI Provider của localweb, nhập khóa vào vault, bật đúng provider, chọn model, kiểm tra đơn giá, timeout và hạn mức. Chỉ thử kết nối hoặc lấy danh sách model khi chủ máy cho phép. Làm riêng cho từng provider.
2. Các đường dẫn dưới đây có tiền tố `/api/v1`. Dùng phiên localweb cùng origin, cookie asf và X-CSRF từ GET /session. Không truyền API key vào Story. GET /providers lấy **ID bản ghi model** theo provider, không dùng tên model thay ID. Hiện chỉ có API thử nghiệm, chưa có nút LIVE trong frontend Story.
3. POST /story-live với Idempotency-Key mới và body gồm genre, trope, duration 30–60 và budget_usd dương do chủ máy chọn. Có thể bỏ genre và trope để chọn tự động. Nhận story_id, stage, cursor. Không gọi mạng. GET /story-live/{sid} để xem lại. POST /story-live/{sid}/advance với stage và cursor vừa nhận cho SELECTION. Các bước CONTEXT-NN, ASSEMBLY, EXPORT, CHECK cũng chỉ chạy cục bộ.
4. Đến P01, xem xét dữ liệu được gửi và giới hạn chi phí. Chỉ khi chủ máy xác nhận, gửi **một** POST advance với stage, cursor và object consent gồm approved bằng true, model_id, context_tokens của model, max_tokens đầu ra, max_microusd tối đa dự trù cho lượt. Không dùng vòng lặp. Kiểm tra GET /usage?story_id={sid}, GET /stories/{sid}, trạng thái và hóa đơn trước khi tiếp tục. Dừng ở P01 cho lượt smoke tối thiểu. Không tự động chạy toàn truyện.
5. Nếu được phép thử thêm, xác nhận từng stage có tiền tố P, gồm cả các bước kiểm duyệt và P10. Sau EXPORT, CHECK khởi tạo báo cáo theo phiên bản. Xem quality.report và quality.history trên GET /stories/{sid}. Khi READY, người duyệt đọc kịch bản rồi POST /stories/{sid}/approve với script_version hiện hành. Sửa chương qua PUT /chapters/{cid} với text, expected_version và kiểm tra duyệt bị gỡ. Không khởi động Audio.
6. Timeout hoặc lỗi không rõ chi phí giữ dự trù. Đối chiếu hóa đơn trước khi xác nhận /usage/reconcile, tải lại cursor rồi quyết định có phê duyệt lại bước dở dang hay không. Khi dừng thử, tắt provider và khởi động lại không đặt ASF_STORY_LIVE. Không chuyển dữ liệu thử vào Git.

## Kiểm thử và giới hạn

- Bộ đánh giá tái tạo bằng `tests/test_story_handoff.py` với 10 ca thuộc 8 thể loại. Ba ca đạt, năm ca cố ý sai tên, timeline, luật thế giới, độ dài hoặc nút thắt và hai ca trùng lặp. Mỗi ca dùng thư viện riêng. Đây là kiểm tra kỹ thuật trên khuôn MOCK, chưa có đánh giá người đọc.
- Test `tests/test_story_live.py` dùng HTTPX MockTransport, vault trong RAM và phản hồi tạo tại chỗ. Không cấu hình secret CI. Cần chủ máy duyệt riêng việc thử provider thật.

## Biên bản review Phase 4 và tình trạng xử lý

| Finding | Mức | Nội dung gốc | Trạng thái | Bằng chứng |
|---|---|---|---|---|
| ASF-021 | HIGH | Story Engine thiếu LiveExecution thực tế | VERIFIED_OFFLINE | live_execution.py, live.py, ai/gateway.py và tests/test_story_live.py. Hai adapter qua MockTransport, kiểm tra schema, giới hạn token và tiền, timeout, đối soát, thử lại có xác nhận, duy trì P01 khi P02 lỗi, loại kết quả trễ khi có chỉnh sửa trong HTTP |
| ASF-022 | HIGH | Quality Reviewer và Rewrite Engine phụ thuộc MOCK | VERIFIED_OFFLINE | live_review.py dùng P08, P07, P09, P11, P10 qua Gateway. Các test pipeline_and_review, rewrite_bound, bad_rewrites_also_consume_limit, memory_rejects_unsubstantiated_change và fixture_mode_and_binding. P08 ban đầu bị chặn vẫn là lỗi trên bản chưa sửa. Không bỏ gate khi tạo fixture |
| ASF-027 | MEDIUM | Chưa hiệu chỉnh similarity trên kịch bản thật | PENDING_LIVE_VALIDATION | similarity.py và tests/test_story_similarity.py có cấu hình, bằng chứng, dữ liệu gắn nhãn, đo sai số. Vẫn cần kịch bản thật và người đọc đối chiếu |

Với ASF-021 và ASF-022, xác nhận adapter trên dịch vụ thật vẫn là PENDING_LIVE_VALIDATION. Kiểm thử offline không xác nhận giá, model hỗ trợ schema, khả năng viết truyện, ngữ nghĩa hay chất lượng sửa của dịch vụ. Với ASF-022, LIVE dùng chung các kiểm tra tên, độ dài, lặp, văn phong, dấu câu và quy tắc timeline/nước rút khi Bible khai báo tương ứng. Quy tắc yêu cầu câu mở đầu và sự kiện khớp nguyên văn của fixture chỉ áp dụng MOCK. LIVE kiểm tra chuỗi timeline, cập nhật nút thắt, bằng chứng, các ID và world_rules qua P07, P08 và P09. Chưa thể đảm bảo suy luận đúng mọi luật bằng văn xuôi.

## ASF-027 · Thử nghiệm ngưỡng

Đặt biến môi trường tiến trình `ASF_SIMILARITY` dạng JSON trước khi chạy localweb và worker. Cấu hình mặc định vẫn là `{"review":0.80,"reject":0.95,"simhash_max":3,"simhash_min_overlap":0.65}`. Bỏ biến để dùng mặc định. Yêu cầu 0 < simhash_min_overlap ≤ review ≤ reject ≤ 1, khoảng cách Hamming nguyên từ 0 đến 64. Cấu hình sai chặn kiểm tra. Mỗi báo cáo ghi cấu hình trong fingerprint.thresholds, thay đổi cấu hình yêu cầu kiểm tra lại trước khi duyệt hoặc nhận binding.

Trùng SHA-256 gốc, sau chuẩn hóa NFC hoặc Jaccard 5-gram đạt reject đều chặn. Các điều kiện review cũng chặn, gồm Jaccard đạt review, SimHash đủ gần kèm Jaccard tối thiểu, hoặc trùng đủ sáu đặc trưng cốt truyện có dữ liệu. Thể loại và trope không phải điều kiện chặn. Lưu reasons, số 5-gram giao và hợp, khoảng cách Hamming, các đặc trưng plot giống và khác, ID và phiên bản đối chứng trong report.matches. Không dùng số đã làm tròn để ra quyết định.

### Đánh giá 20 cặp ngắn có nhãn

Tệp tests/test_story_similarity.py chứa 15 đoạn tiếng Việt viết riêng, 5 nhóm Trọng sinh, Xuyên không, Linh dị/quy tắc, Tu tiên và Mạt thế. Từ mỗi nhóm tạo một cặp sao chép, một diễn đạt lại, một cùng thể loại và trope nhưng khác cốt truyện, một độc lập khác nhóm. Ba bản sao giữ nguyên byte, hai bản đổi hoa thường và dấu câu. Tính review hoặc reject là dương. Các cặp dùng lại văn bản gốc, không phải 20 phép đo độc lập. Cốt truyện trong bộ thử được chú thích thủ công, chưa kiểm tra khả năng tự rút trích ngữ nghĩa từ truyện dài.

| Tín hiệu khi dùng riêng | Đúng trong 10 cặp dương | Chặn nhầm trong 10 cặp âm |
|---|---:|---:|
| SHA-256 gốc | 3 | 0 |
| SHA-256 chuẩn hóa | 5 | 0 |
| Jaccard 5-gram ≥ 0,80 hoặc ≥ 0,95 | 5 | 0 |
| SimHash 64 bit, Hamming ≤ 3 | 5 | 0 |
| Plot trùng 6/6 | 8 | 0 |
| Kết hợp mặc định | 8 | 0 |

TP 8, TN 10, FP 0, FN 2. Tỷ lệ chặn nhầm 0/10, tỷ lệ bỏ sót 2/10. Không có ca chặn nhầm trong bộ này. Hai ca bỏ sót là diễn đạt lại Tu tiên và Mạt thế. Jaccard bằng 0, khoảng cách Hamming lần lượt 25 và 26, plot khớp 5/6 do cách diễn đạt kết thúc khác nhau. Cả ba ca diễn đạt lại được phát hiện đều nhờ plot đầy đủ. Không đổi ngưỡng để tối ưu cho bộ mẫu nhỏ này. Không suy ra độ chính xác thực tế từ các tỷ lệ trên hoặc từ 10/10 truyện bị chặn ở Phase 4.

### Chuẩn bị kiểm định 15 truyện thật sau phê duyệt

1. Chọn năm nhóm nêu trên. Mỗi nhóm lấy A là truyện gốc, B độc lập cùng thể loại và trope, C diễn đạt lại A với quyền sử dụng phù hợp. Mục tiêu 15 truyện hoàn chỉnh. Tạo thêm bản sao byte và bản chuẩn hóa từ A làm đối chứng tại máy, không tốn lượt model.
2. Hai người đọc gắn nhãn độc lập trước khi xem điểm. Hòa giải trường hợp bất đồng, giữ nhãn chưa rõ riêng. Tạo các cặp A–B, A–C, A–bản sao và A–truyện khác nhóm. Tách theo nhóm truyện nguồn để tránh dùng cùng truyện cho cả hiệu chỉnh và kiểm định.
3. Trong dữ liệu riêng ngoài Git, lưu mỗi mẫu dưới dạng object gồm text và features. Lấy features từ Story Bible và outline với premise, conflict, motive, twist, events, ending. Dùng `evaluate(pairs, policy)` trong tests/test_story_similarity.py với mỗi phần tử gồm thể loại, loại cặp, nhãn bool, hai object mẫu. Ghi ID cục bộ, phiên bản, SHA-256, model, prompt, chi phí và lý do của người đọc, không ghi khóa.
4. So với cấu hình mặc định trên cùng đầu vào, báo cáo FP, FN, FPR, FNR và từng trường hợp sai. Không triển khai thay đổi ngưỡng khi chưa có quyết định review. Không gửi thư viện hoặc nội dung không được phép cho provider.

## Kết quả bàn giao cục bộ

- Chạy `.venv/Scripts/python.exe -m pytest -q --tb=short --durations=5` đạt **100/100** trong 231,62 giây. Gồm 76 bài hồi quy ban đầu với Playwright Edge và 24 bài mới. Một cảnh báo Starlette TestClient dùng httpx đã được ghi nhận từ Phase 2.
- Chạy riêng 24/24 bài hợp đồng tại 5cdc5d60b58bb824773518361401fd013a0dd566 trong thư mục tạm cô lập với conftest của nhánh này. Không merge hoặc sửa mã Architect. Ruff đạt trong phạm vi sửa. TypeScript và Vite đạt khi chạy `npm.cmd --prefix frontend run build`.
- Kiểm tra API bật riêng trong DB tạm qua TestClient. Chặn thiếu CSRF, tạo idempotent 202, SELECTION 200, P01 thiếu consent 403. Không gọi provider thật. Một lượt thử riêng với MockTransport xác nhận khóa giả ngẫu nhiên không xuất hiện trong phản hồi truyện, usage, log, database hoặc các tệp sinh ra sau kiểm duyệt.
- Kiểm tra Git diff, danh sách file và quét mẫu bí mật trong index. Không đưa .env, dữ liệu, khóa hoặc output vào Git. Không có thay đổi ngoài module AI, Story, các test liên quan và báo cáo này.
