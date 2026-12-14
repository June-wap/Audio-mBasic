## 15/12/2026 · Vá đoạn và đối chứng Qwen Local

Giữ QC ≥85 và giới hạn hai vòng. Các nhận xét nặng chưa đủ bằng chứng chuyển sang cần xác minh, vẫn chặn. Regex chỉ chặn mẫu khẳng định rõ mốc chuông và mẫu giới thiệu người có tên, không suy luận mọi lỗi timeline hoặc tên riêng. Khi không có đoạn sửa xác định duy nhất, dừng để rà soát. Dữ liệu P06 của Gemini sau 6f4fd2c dùng check_quality chung nên sẽ trả số đơn vị khi vướng độ dài. Không suy ra lỗi của hai phản hồi lịch sử.

## 14/12/2026 · Hybrid LIVE readiness

Quyền dùng Gemini cho một truyện gắn với phiên bản hồ sơ hiện tại. Mức trần của checkpoint chỉ có thể bị giới hạn thêm bởi hồ sơ hiện hành. Tính discovery vào tổng request. Checkpoint lịch sử không có cap cần cấp lượt mới.

## 14/12/2026 · V1.2 Hybrid và Antigravity

Giới hạn chi phí API phát sinh 0 USD. Không suy ra quyền API từ gói ChatGPT. Chỉ mở Gemini khi xác nhận đúng project, giá model, tắt billing, quyền chia sẻ và quota. Xác nhận cục bộ có hạn 24 giờ, một truyện 30 phút. Discovery không chứng minh tier. Tránh tự thăm dò. Chuyển Local chỉ ở P06–P08 sau lỗi quota nếu chế độ cho phép. Không đổi giữa request, không thay P09 hoặc đặt lại hai lượt sửa. Giữ trọng số 100, QC ≥85, chặn lỗi nghiêm trọng, kiểm tra trùng và duyệt thủ công. Giữ hành vi mặc định ngoài SCRIPT của V1.1.

# Quyết định
## Final Offline RC Acceptance · ASF-078, ASF-080, ASF-081 (FEATURE FREEZE)

- **ASF-081 (Phân biệt `manual` vs `semi` vs `auto`):** Chế độ `manual` tự động tạm dừng (`PAUSED`) sau bước `P04` (Story Bible & Dàn ý) để người dùng chủ động rà soát và bấm `Resume` viết chương; chế độ `semi` chạy liền mạch `P01..EXPORT` và dừng trước Quality/Approval Gate (giữ nguyên 100% contract Phase 3/4 & `ASF-079`); chế độ `auto` (MOCK-only) chạy xuyên suốt Quality Gate 11 điều kiện + Audio MOCK.
- **ASF-078 (Single-Pass Rule):** Chỉ ghi nhận `ASF-078 = DONE` khi toàn bộ `230/230` test chạy PASS trong một lượt duy nhất (`1368.87s`), không cộng dồn kết quả từ nhiều lượt chạy tách rời.
- **Feature Freeze:** Đóng băng tính năng V1.1 trên `integration/audio-only-v1.1`; mọi xác minh có phí chuyển sang Milestone 06 theo `docs/LIVE_VALIDATION_PLAN.md`.

## Milestone 05 · Offline Release Candidate V1.1 (`integration/audio-only-v1.1`, `ASF-072` → `ASF-078`)

- **ASF-072 (Auto Mode Policy):** Chế độ `auto` trong `backend/app/worker.py` chỉ áp dụng cho `story_mock`, bắt buộc vượt qua đầy đủ 11 điều kiện `quality.gate()` (tuyệt đối không bỏ qua hoặc hạ ngưỡng khi trùng lặp) và chỉ enqueue `mode="MOCK"`, `live_approved=False`.
- **ASF-075 (Strict Package Integrity):** `GET /api/v1/stories/{sid}/package.zip` từ chối `409 Conflict` ngay khi phát hiện path traversal, thiếu artifact hoặc sai SHA-256; không đánh dấu `package_status = "COMPLETED"` nếu thiếu thành phẩm bắt buộc hoặc approval bị stale; nhúng `checksums.json` vào ZIP và loại trừ tuyệt đối `.mp4`.
- **ASF-076/077 (Finding Traceability):** Bảo toàn nguyên vẹn ý nghĩa các mã finding `ASF-060..066` do Supervisor ban hành và đối chiếu riêng `ASF-067..078` cùng `FE-GAP-001..009`.
- **Ephemeral Port cho UI E2E:** Chuyển `tests/e2e/test_audio_only_v11_ui.py` từ port cố định `8003` sang ephemeral port để tránh đụng socket `[WinError 10048]` trên Windows và CI.

## Integration Milestone 04 & 05 Final (`integration/audio-only-v1.1`, `ASF-067` → `ASF-071`)

- **Baseline History Integrity:** Xác nhận `b4940f5` (Agent D) và `2585652` (Agent E) đã là ancestor của `20f6a59`; không merge lặp.
- **ASF-068 (SchedulerRuntime Lifespan):** Khởi chạy `SchedulerRuntime` trong FastAPI `lifespan` với single-instance lease trên `scheduler.sqlite` và dispatcher gọi trực tiếp `queue.submit(StoryBatch(...), idempotency_key)`; giải phóng lease khi shutdown.
- **Đóng FE-GAP-005..009:** Bổ sung prompt `P12`/`P13` vào `/story-settings`, `/voices/{id}/preview` (MOCK) + `/audio/estimate`, `/stories/{sid}/package.zip` (audio-only, không `.mp4`), `/system/logs` (redact secret), `/stories?limit=&offset=`, và sao lưu đồng bộ cả `scheduler.sqlite` + `limits.sqlite` cùng `asf.sqlite`.
- **Test Isolation:** `tests/conftest.py` dọn thêm `DATA/automation/` giữa các test để tránh lịch tồn dư kích hoạt `SchedulerRuntime` sang test kế tiếp.
- **Phân loại nghiệm thu:** Toàn bộ mốc hiện tại là `VERIFIED_OFFLINE` (MOCK, 0 USD, không video). LIVE API/TTS giữ trạng thái `PENDING_LIVE_VALIDATION`.

## Integration Milestone 04 · Frontend V1.1, Thống nhất Scheduler & Bảo mật Backup/Restore (`integration/audio-only-v1.1`)

- **Thống nhất Scheduler API:** Chọn duy nhất đường dẫn `/api/v1/automation/schedules*` (và `/api/v1/automation/scheduler/status`) làm Contract chính thức V1.1; không duy trì hai đường dẫn song song.
- **Bảo mật Backup/Restore HTTP (`FE-GAP-003`):** Cho phép tạo và liệt kê backup trực tuyến bằng SQLite Online Backup API (`POST /api/v1/system/backup`, `GET /api/v1/system/backups`, ghi trong `DATA/backups` kèm SHA-256). Khóa cứng `POST /api/v1/system/restore` trả `409 restore_requires_offline_cli` để ngăn ghi đè DB khi Worker đang chạy.
- **Chế độ sản xuất `manual | semi | auto` (`FE-GAP-004`):** Mở rộng `StoryBatch.mode` trong `backend/app/story/catalog.py` sang `Literal["manual", "semi", "auto"] = "semi"`, giữ `Batch.mode` ở `backend/app/mock.py` là `Literal["semi"]` để bảo toàn 100% hồi quy Phase 1 (`tests/test_core.py`).
- **Bảo toàn Frontend Legacy:** Giữ nguyên các file frontend cũ (`Audio.tsx`, `Stories.tsx`, `Quality.tsx`, `Providers.tsx`) cho đến sau Full System QA (`ASF-065`).
- **Xuất OpenAPI thực tế:** Tạo `docs/openapi_v1.1.json` trực tiếp từ `backend.app.api:app.openapi()` (50 endpoints) làm nguồn chân lý cho Agent E.

## Integration Milestone 03 · Automation, ASF-043 đến ASF-053 & Frontend Handoff (`integration/audio-only-v1.1`)

- **Nhánh tích hợp chính thức:** Tiếp tục dùng `integration/audio-only-v1.1` làm nhánh tích hợp duy nhất; giữ `feature/core-integration` làm nhánh Architecture & Contract. Không tạo nhánh tích hợp thứ hai, không merge `main`.
- **ASF-052 & ASF-053:** Đã đối chiếu và commit 2 file ASF-038 (`backend/app/tts/contracts.py`, `tests/test_audio_pipeline.py` tại `2801448`) để loại bỏ sai lệch giữa working tree và commit push; xác nhận `pytest --collect-only -q` đủ **199 tests** (bảo toàn 100% test từ `4a05a6a`) và đạt **199/199 PASSED** trong 1 lượt chạy.
- **ASF-043 đến ASF-051 (Phase 7 Automation):** Hợp nhất bản hardening `139af8c` của Agent D bằng `--no-ff`, mount `automation_router` (`/api/v1/automation/*`) vào `backend/app/api.py` dưới lớp bảo vệ session/CSRF/Host/Origin. `RuntimeAudioAdapter` gọi trực tiếp `backend.app.audio.service` (không bao giờ fallback sang `MockAudioEngineFixture` ở production runtime). Giữ duy nhất một migration `006_audio.py` (Scheduler/Limits dùng SQLite WAL riêng trong `DATA/automation/`).
- **Frontend Handoff (Agent E):** Chuẩn hóa hợp đồng API, error envelope, 16 trạng thái `production_status` và quyền sở hữu `frontend/src/*` tại `docs/agents/AGENT_E_FRONTEND_HANDOFF.md` trước khi Agent E triển khai UI nâng cao.

## Integration Milestone 02 · ASF-037 đến ASF-042 (`integration/audio-only-v1.1`)

- **ASF-037:** Hợp nhất Story & Quality LIVE (`4a05a6a`) bằng `--no-ff` giữ nguyên lịch sử và ranh giới quyền sở hữu. Không thay đổi migration `001..006`.
- **ASF-038:** Phiên bản hóa TTS cache key (`cache_key_version = "v2"`) và bổ sung `model` vào cả `TTSRequest.canonical_cache_payload()` và `_voice_settings_sha256()`, đảm bảo tương thích công thức `AudioManifestV11` đồng thời tránh tái sử dụng cache cũ khi đổi model.
- **ASF-039:** Ràng buộc `audio_runs.request_hash` với cả `story_id` và toàn bộ payload request; kiểm tra tường minh `existing.story_id != story_id` trả `409 conflict`, ngăn tuyệt đối trả nhầm Audio Job giữa hai truyện.
- **ASF-040:** Loại bỏ logic kiểm tra approval trùng lặp trong `backend/app/audio/service.py`; `verify_approval_gate()` ủy quyền duy nhất cho `backend/app/story/binding.py:approved_binding()` (gọi `quality.gate()` 11 điều kiện và chặn mode không xác định cho LIVE).
- **ASF-041:** Windows CI ghim `choco install ffmpeg --version=7.1.1`, ghi thư mục binary vào `$env:GITHUB_PATH` và kiểm chứng ở step kế tiếp để bảo đảm PATH duy trì sang `pytest`.
- **ASF-042:** Tạo `.venv` cô lập trong worktree tích hợp bằng `uv sync --frozen --python 3.12` để chạy full pytest (bao gồm `START.bat`/`STOP.bat`/`BACKUP.bat` và Playwright Edge) không bỏ sót hay skip bất kỳ bài test nào.

## Integration Milestone 01 · Audio-Only V1.1 (`integration/audio-only-v1.1`)

- Hợp nhất Phase 4 (`b3a0b6e`), Architect Contract V1.1 (`docs/API_CONTRACT.md`, `docs/SCOPE_V1_1.md`, `docs/MODULE_OWNERSHIP.md`, `docs/INTEGRATION_PLAN.md`) và Phase 5 Audio Engine (`62a5cd2`) trên nhánh tích hợp riêng bằng `--no-ff`, giữ nguyên lịch sử commit và không sửa `001..005`.
- Migration `006_audio.py` tạo 5 bảng mới (`voice_profiles`, `audio_runs`, `audio_chunks`, `audio_exports`, `tts_usage`). Cho phép xuất `master.wav` bên cạnh `master.mp3`, `subtitles.srt`, `subtitles.ass`, `normalized_script.json`, `audio_manifest.json`; tiếp tục chặn mọi tệp video (`video.mp4`).
- Audio Worker chạy trong `worker.tick()` sau `queue.claim()` và `quality.resume()` với lease 30 giây, `fencing_token`, và transaction ngắn `BEGIN IMMEDIATE` — tuyệt đối không giữ khóa ghi SQLite khi gọi TTS hoặc chạy FFmpeg/FFprobe.
- Thực thi Tier-2 Approval Gate tại 3 thời điểm bắt buộc (enqueue, worker claim, pre-publish); chặn leo thang MOCK approval sang LIVE TTS (`409 mode_mismatch`); khi kịch bản thay đổi trong lúc tổng hợp sẽ chuyển `audio_run` sang `CANCELLED` thay vì công bố artifact lỗi thời.
- SCOPE-001: Loại bỏ yêu cầu aspect ratio (`16:9`/`9:16`) và video template khỏi UI và mặc định `/api/v1/batches` (`outputs=["audio"]`), vẫn chấp nhận giá trị cũ để tương thích ngược test Phase 1 lịch sử.

## Phase 4 · Quality Engine MOCK

- Pipeline gọi Execution với prompt và schema. Chỉ nối MockExecution. P08–P11 dùng Gateway.story_mock và phiên bản ghim theo truyện. Truyện DB 004 nhận các prompt còn thiếu khi kiểm tra lần đầu. Manifest là ảnh chụp lúc xuất, usage theo story_id tiếp tục cộng lượt kiểm tra sau đó.
- Migration 005 giữ tham chiếu duyệt cũ trong legacy_approval và yêu cầu kiểm tra lại. Bản xuất cũ, P06 và P07 giữ nguyên. Lưu state đã kiểm tra trong báo cáo và stories. Quét toàn văn, dùng trạng thái trước chương sửa làm mốc và xác minh lại bằng chứng các chương sau theo dàn ý MOCK. Không suy diễn tình tiết tùy ý từ văn xuôi.
- SQLite BEGIN IMMEDIATE bảo vệ từng bước CHECK hoặc REWRITE. API xử lý tối đa năm bước, worker khôi phục phần còn lại khi rảnh. Mỗi lần sửa tối đa một chương, hai lần cho cả vòng đời truyện, chỉ khớp lỗi tên đã biết, ngày của sự kiện hoặc đoạn lặp chính xác. Bản lỗi chưa sửa được chuyển NEEDS_REVIEW. Khi rollback chỉ xóa tệp vừa tạo độc quyền trong giao dịch. Mất điện trước commit vẫn có thể để lại tệp ngoài DB.
- Thang điểm mở đầu 15, logic 20, nhân vật 10, nhịp 15, khác biệt 15, cảm xúc 10, văn phong audio 10, kết thúc 5. Backend tính lại điểm từ lỗi, yêu cầu ≥85, không có high/critical, trạng thái hợp lệ, đúng phiên bản, checksum và danh sách phiên bản trong kho. Duyệt do người dùng thực hiện. API cũ được phép chạy kiểm tra lần đầu trên v1 trước khi duyệt.
- So sánh các bản hiện hành đã xuất. Trùng SHA-256 gốc hoặc chuẩn hóa NFC, hoặc Jaccard 5-gram ≥0,95 thì reject. Review nếu ≥0,80, trùng sáu đặc trưng plot hoặc khoảng cách SimHash ≤3 và Jaccard ≥0,65. Cả hai kết quả chặn duyệt. Embedding chỉ có interface. Ngưỡng thử nghiệm, không quét Internet hoặc kết luận bản quyền. Thời gian so sánh tăng theo kho, bước kiểm tra giữ khóa ghi SQLite.

## Phase 3 · Chỉ MOCK

- Tách POST /api/v1/story-batches khỏi /batches cũ, dùng chung bảng và cơ chế claim, heartbeat, fencing, pause, resume, retry. Tên bước chương có số thứ tự để mỗi artifact có khóa riêng. Checksum được kiểm tra trước khi chạy tiếp. Ghi chương, usage và bước kế tiếp trong cùng transaction sau kiểm tra lease.
- Lưu seed, trọng số, lựa chọn và 20 cặp gần nhất khi tạo job. Trọng số cặp bằng tích hai trọng số chia cho 1 cộng số lần xuất hiện gần đây. Không chọn mục khóa, trọng số 0 hoặc hai tên giống nhau. Muốn tái lập lựa chọn cần cùng seed, cấu hình và lịch sử.
- Ghim prompt P01–P08 theo ID phiên bản. Chỉ dùng schema nội bộ Pydantic và MockProvider của Gateway. Không đọc cấu hình LIVE. Số token MOCK là số đơn vị cách trắng, chi phí mỗi lượt bằng 0. Kiểm tra P08 chỉ đối chiếu cấu trúc, nhân vật, độ dài và sự kiện trước cập nhật P07. Không thực hiện chấm điểm chất lượng toàn truyện, sửa tự động hay chống trùng Phase 4.
- Bản MOCK đi qua SELECTION, P01–P05, rồi CONTEXT, P06, P08, P07 cho từng chương, ASSEMBLY và EXPORT. Số chương gần 1.000 đơn vị/chương, lấy mục tiêu 230 đơn vị/phút. Dữ liệu mẫu lặp có chủ đích để kiểm tra quy mô. Không quy đổi thành cam kết thời lượng audio.
- Mỗi lần sửa dùng expected_version của chương, tạo bộ tệp bất biến mới và bỏ duyệt. Không suy đoán state từ văn bản người dùng. Giữ lịch sử gốc, đánh dấu stale_from và bỏ state lỗi thời khỏi bản xuất. Duyệt MOCK không khởi động TTS.

## Rà soát Phase 2 từ 797eba1

- Migration 003 lưu initial_hold và budget_excess. Lượt cũ đã giải phóng dự trù để trống mức ban đầu. Đặt trước và ghi nhận dùng transaction ghi riêng, không giữ khóa SQLite khi chờ HTTP. Chi phí từ usage được ghi đủ kể cả khi vượt trần. Phân biệt tiền đã ghi nhận, đang giữ và chưa đối soát. Không thể hủy phần phí của lượt đã gửi.
- Gemini gửi pageToken từ nextPageToken, tối đa 10 trang. Trả lỗi khi gặp chu kỳ hoặc vượt giới hạn, không báo thành công một danh sách thiếu.
- Fixture JSON tối giản dùng khóa tác vụ và schema chuẩn hóa thứ tự trường. Chưa đại diện cho toàn bộ hợp đồng Story Engine hay chất lượng truyện. Hai mẫu LIVE có một lần gửi, không dự phòng, tối đa 64 token đầu ra.
- Chỉ dùng mục Windows Credential Manager đúng namespace của provider. Ghi đè cùng mục khi thay khóa. Từ chối đổi cấu hình lúc đang dùng adapter trong tiến trình API. Khi xóa, tắt trước để lỗi vault không bật lại dịch vụ. Xóa cục bộ không thu hồi tại dịch vụ.

## Phase 2
- docs/MASTER_REQUIREMENTS.md, docs/SYSTEM_ARCHITECTURE.md và docs/MASTER_PROMPT_LIBRARY.md là nguồn chính thức. Không sửa ba bản gốc ở thư mục gốc.
- Tách Gateway khỏi hàng đợi Phase 1. Dùng một cấu hình mỗi nhà cung cấp, không luân chuyển khóa. Chỉ backend đọc lại khóa từ Windows Credential Manager. Ô nhập mật khẩu gửi tạm tới API loopback, xóa ngay khi gửi và không lưu phía trình duyệt.
- Dùng HTTPX đồng bộ trong luồng xử lý FastAPI. Không theo redirect hoặc cấu hình proxy môi trường. Dùng schema nội tuyến để không tải tham chiếu từ mạng. Chọn model và nhập đơn giá thủ công do giá và khả năng schema tùy model.
- Ngân sách tích lũy mỗi nhà cung cấp. Dự trù trong BEGIN IMMEDIATE trước mỗi lần gửi, không khóa DB trong lúc gọi HTTP. Timeout, 5xx và phản hồi thiếu usage giữ khoản chưa rõ. Yêu cầu dở dang được đánh dấu khi START khởi động lại. Đối soát một lần theo hóa đơn. Chưa tích hợp ngân sách theo lô viết truyện.
- Cảnh báo Starlette TestClient được ghi nhận trong báo cáo. Giữ HTTPX của Phase 1 cho đến khi kiểm tra tương thích thư viện thay thế.

## Phase 0–1
- Thiếu docs lúc đầu. Sao chép 3 bản gốc cùng tên, dùng docs làm chuẩn phát triển. Không sửa bản gốc.
- Không tìm thấy rtk.exe trong PATH. Dùng hàm PowerShell tạm chuyển tiếp lệnh với tiền tố rtk trong phiên, không có nén đầu ra. Cache đặt tại dự án vì cache mặc định của uv bị chặn.
- Mục 17 giới hạn đợt này tới Phase 1. Áp dụng giai đoạn A trong kiến trúc. Mô phỏng kiểm tra đường đi của dữ liệu và hàng đợi, chưa sinh truyện hoặc media. Chưa chọn nhà cung cấp TTS. Không bật full-auto trước đánh giá người đọc.
- SQLite qua SQLAlchemy Core, Alembic 001, timestamp Unix. Mỗi bước giữ lease 15 giây và gia hạn sau 5 giây. Tạm dừng hoặc hủy làm mất quyền ghi của lượt cũ. Tệp bất biến trong data/workspace để backup theo cùng thư mục dữ liệu. Lỗi checkpoint chặn thực thi tiếp, không tự ghi đè. Chỉ thao tác với DB thử trong pytest.
- Cấu hình mặc định chỉ hỗ trợ semi. CONFIG, MOCK, MANIFEST là các bước thử độc lập với P01–13. Các trạng thái chờ duyệt và cần kiểm tra dành cho phase có QC. JSON mô phỏng không phải gói xuất FR13.
