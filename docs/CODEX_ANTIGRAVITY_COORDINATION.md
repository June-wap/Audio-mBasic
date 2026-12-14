# Điều phối Codex và Antigravity · V1.2 SCRIPT ONLY · 14/12/2026

## Mốc đồng bộ

**Mốc mã tích hợp** `f84a90e77f26ee877e90fb2134b9f042d13b6888` trên `codex/integration-v12-script-only`. Nền `625c97a`. Nhận gói Q0–Q6 tại `02dd748` qua merge `9f3b447`. Sau khi rà soát diff 625c97a..99e8afd, Codex nối các adapter tại `2665966` rồi merge nhánh đầy đủ `99e8afda9eddf08774ebb25e6c5bcbef9c40f5c7` tại `04d1254`. Commit f84a90e kiểm tra đúng phạm vi bàn giao và tải đủ lịch sử cho CI. Các commit báo cáo có thể thay đổi HEAD. Dùng `git rev-parse codex/integration-v12-script-only` và kiểm tra diff từ mốc này.

Codex là bên duy nhất tích hợp vào `codex/integration-v12-script-only`. Antigravity làm trên nhánh riêng. Owner đã đồng ý push riêng nhánh tích hợp để kiểm tra CI sau khi kiểm thử local đạt. Không merge main, không suy ra quyền sử dụng quota LIVE. Đồng bộ bằng commit, [handoff](antigravity/FINAL_HANDOFF_TO_CODEX.md) và Owner. Không chuyển DB, khóa, log, model hay bản thảo.

## Worktree Antigravity tại bàn giao

Dưới ASF-Antigravity-Worktrees, nhánh `antigravity/v1.2-story-quality` ở lead-story-quality, `antigravity/v1.2-integrated-story-quality` ở integration-v12-quality. Sáu worktree q1-genre-rules, q2-creative-design, q3-story-memory, q4-writing-style, q5-quality-review và q6-independent-qa có nhánh tương ứng với tiền tố `antigravity/v1.2-`. SHA nguồn trong handoff. Đã nhận qua Git, không chỉnh các checkout này.

## Nhánh và worktree Codex

Đường dẫn tương đối dưới thư mục worktrees của Codex. Mỗi checkout có runtime riêng. Năm nhánh chuyên trách đã chốt, không có agent đang viết thêm trên các nhánh này.

|Worktree|Branch|SHA gốc|SHA tích hợp|Phạm vi|
|---|---|---|---|---|
|v12-script/Audio-mBasic|codex/integration-v12-script-only|625c97a|f84a90e|Lead, API, cấu hình, tích hợp và QA|
|hybrid-a/Audio-mBasic|codex/hybrid-a|51ec5f5|1f5b6c3|Gemini Free và quota|
|hybrid-b/Audio-mBasic|codex/hybrid-b|5525e30, 8f1d4dc, 7245002|0a44e46, 80aa5b0, 8d2ac57|Quy tắc, hiệu chỉnh và phân loại|
|hybrid-c/Audio-mBasic|codex/hybrid-c|016ccb8|531ba78|Fallback, gate và queue|
|hybrid-d/Audio-mBasic|codex/hybrid-d|fc95cf0|3586bf2|UI và Playwright|
|hybrid-e/Audio-mBasic|codex/hybrid-e|f3df406|c6e64fb|QA độc lập|

Các worktree cũ v12-final-*, story-handoff, story-quality-live và checkout V1.1 nằm ngoài đợt này. Không checkout đè, không sử dụng DB chung. Chỉ dùng diff từ base đã ghi trong handoff, tránh cherry-pick lại SHA đã tích hợp.

## Quyền sở hữu và giao diện đã có

Đường dẫn backend dưới `backend/app/` trừ khi ghi khác.

|Thành phần|Chủ trì|Giao diện và ranh giới|
|---|---|---|
|ai/*, core/*, story/route.py, story/*execution.py|Codex|Execution.run(task, prompt, contract, args) trả kết quả Pydantic và usage. Route dùng cùng prompt và snapshot khi đổi Gemini sang Local. Provider, vault, giá, quota, GPU và quyền mạng là lõi bảo vệ.|
|db.py, backend/migrations, queue.py, script_queue.py, worker.py, manage.py|Codex|SQLite, lease, retry, phục hồi, backup. Giữ migration 009. Không tự tạo bảng hay thay checkpoint.|
|script_api.py, story/production.py, story/catalog.py, frontend/*|Codex|API loopback có session và CSRF. GET system/rules, POST system/contract, GET system/plan-schema, POST system/plan, POST scripts, GET scripts/{sid}/report, POST scripts/{sid}/review dưới /api/v1.|
|story/schemas.py, context.py, pipeline.py, local.py, storage.py|Codex|OUTPUT và checkpoint theo stage. Bible.fixed và Outline bất biến. State động qua P07. Ghi nhớ sau khi chương được chấp nhận, không ghi đè snapshot.|
|story/gates.py, live_review.py, validators.py, evidence.py, quality.py, similarity.py, script_export.py|Codex|preflight, chapter, chỉ thị sửa, đối chiếu bằng chứng, điểm, so trùng, approval và xuất. Mọi thay đổi giao diện cần CR.|
|story/genre_rules.json, genre_rules.py, writing_contract.py|Antigravity mở rộng trên nhánh riêng, Codex tích hợp|Kế thừa registry 1.0.0 và DIRECTIONS. Bổ sung nội dung qua pack có version. Không tạo registry hay pipeline thứ hai. Thay đổi schema, chữ ký hoặc mức bắt buộc cần CR.|
|story/quality_ext/*, tests/antigravity/*, docs/antigravity/*|Antigravity|Vùng mở rộng đã tích hợp. Codex gọi tường minh từ lõi. Chỉ hàm thuần, fixture tổng hợp và đặc tả, không side effect khi import.|

## Phần giao nhau đã chốt

- Registry có 173 quy tắc nền và 71 quy tắc mở rộng thuộc sáu tầng, 9 thể loại, 8 mô típ. `catalog()` trả bản sao JSON. `build_contract(genres, tropes, duration, disabled)` kiểm tra xung đột, khóa quy tắc bắt buộc, trả dict. `render_contract(contract, task, args)` chỉ đọc snapshot và chọn chỉ dẫn theo bước. Xem [danh mục](GENRE_RULE_CATALOG.md) và [hợp đồng](STORY_WRITING_CONTRACT.md).
- P01 ba ý tưởng, P02 xếp hạng, P03 Bible, P04 Outline, P05 Hooks. Chỉ nhập JSON hợp lệ. P06 nhận Context theo chương. P08 kiểm trước P07. P07 giữ ID, luật, dữ kiện, timeline, nút thắt, tiết lộ và trích dẫn. P09 kiểm toàn truyện. P10 sửa chương có finding. P11–P13 so trùng, chuẩn hóa và đóng gói với phê duyệt riêng.
- P08/P09 giữ schema hiện hữu. Đặt ID quy tắc ở đầu required_action và trích nguyên văn ở evidence. evidence.py ánh xạ rule_id, lọc trùng cùng chương, loại, quy tắc và bằng chứng chuẩn hóa. Trường hợp chưa xác minh có thể chặn duyệt. [Đối chiếu 47 finding](QUALITY_CALIBRATION_REPORT.md) lưu nhận định, không mang nội dung truyện vào Git.
- Chưa chứng minh chất lượng nghệ thuật. Kiểm tra cấu trúc chưa đủ kết luận về nhân quả, động lực, cú lật, nhịp cảm xúc, nhất quán điểm nhìn hay mức độ thỏa mãn của kết thúc. Bàn giao các phần mở rộng đó cho Antigravity.

## Kết quả review Change Requests

|CR|Quyết định tích hợp và giới hạn|
|---|---|
|CR-Q1-001|Chấp nhận bản vá 75066e2. API lấy 244 quy tắc. Ghim nội dung, phiên bản và danh sách chỉ dẫn theo stage/chương lúc tạo. Không đọc lại registry để dựng prompt cho truyện cũ. Tối đa 6 chỉ dẫn mở rộng mỗi bước, không nhắc lại quy tắc nền.|
|CR-Q2-001|Sửa tên tham số adapter thành idea, characters, target_genres. Kiểm tra gói kế hoạch khi nhập và trước P06. Giữ schema ba ý tưởng hiện có. Chọn 5–10 ứng viên, DNA và DAG chi tiết cần dữ liệu riêng, chưa ép vào mọi job.|
|CR-Q3-001|P06 dùng phần tóm tắt, dữ kiện và đoạn nối có chọn lọc. Bảo toàn Bible, state chính, timeline, dữ kiện bắt buộc và checkpoint cũ. Ledger mở rộng chưa có migration lưu độc lập.|
|CR-Q4-001|Ghim văn phong theo genre/trope, dùng chung giữa model. Chặn nhiễm chỉ dẫn AI và Markdown ở P08. Chỉ số cấu trúc không đo người nghe thật.|
|CR-Q5-001|Ánh xạ loại lỗi cho SCRIPT, thêm chẩn đoán lệch P09 và QC, tiêu chí theo thể loại. Giữ thang điểm và approval có sẵn. Phản hồi độc giả và kho mẫu là giao diện thư viện, chưa ghi tự động dữ liệu người dùng.|
|CR-Q6-001|Giữ Unicode NFC và casefold trong SCRIPT. Ngoài SCRIPT chỉ bật khi gọi rõ unicode_names=True để bảo toàn mặc định V1.1. Kiểm thử ownership so đúng 625c97a..99e8afd và kiểm tra ancestry. Không mở quyền sửa provider cho Antigravity.|

Các điểm cần CR mới nếu mở rộng gồm định dạng dữ liệu DNA và DAG, migration ledger, giao diện feedback và quyền sử dụng tập mẫu. Không tạo implementation song song. Thử Local của Antigravity dừng P04 vì JSON, không thay thế nghiệm thu Hybrid.

## Quy trình tích hợp

1. Owner chuyển tên ref, SHA base, SHA tip, danh sách commit theo dependency và đường dẫn handoff. Nếu nhánh chưa có trong clone tích hợp, cung cấp Git bundle hoặc ref được phép đọc. Không sửa lịch sử công việc hiện hữu.
2. Antigravity ghi trong handoff danh sách file và chủ sở hữu, interface/version, CR còn mở, quy tắc mới hoặc đổi, ảnh hưởng token, schema, backward compatibility, lệnh test, kết quả và giới hạn. Nêu rõ bằng chứng MOCK, lỗi chưa đóng và dữ liệu cần giữ ngoài Git.
3. Codex đối chiếu merge-base, log, diff --stat, diff --check và nội dung từng commit. Dừng hunk chạm lõi chưa duyệt. Kiểm tra không thêm mạng, dữ liệu riêng, khóa, model, tuyến trả phí hoặc tính năng ngoài SCRIPT ONLY. Không mặc định áp dụng cả nhánh.
4. Kiểm thử ở worktree sạch có DB, cổng và thư mục tạm riêng. Tích hợp theo thứ tự dữ liệu quy tắc, hàm thuần, kiểm thử độc lập, adapter CR, rồi orchestration và UI. Kiểm tra truyện cũ vẫn đọc snapshot cũ. Không dùng kết quả hiện tại làm bằng chứng cho commit mới.
5. Codex chạy pytest toàn bộ một lượt, npm run build, Playwright, kiểm thử checkpoint và Windows CI trên đúng HEAD nếu được phép push. Ghi SHA và kết quả. Chưa qua gate thì dừng chuyển phase. Không merge main.

Đang chờ xác minh quyền GPT, Gemini Free Tier và phê duyệt quota. Không chạy benchmark batch trước khi tích hợp Quality System, mẫu thật đạt QC ≥85, không còn High/Critical, qua kiểm tra tương đồng và Owner nghiệm thu. Chưa có quyền phát hành.
