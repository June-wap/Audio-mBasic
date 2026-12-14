# QA độc lập V1.2 SCRIPT ONLY

## Wave 2 · 14/12/2026 · `76a976e` (đồng bộ `codex/v12-final-e` tại `a91796d`)

Kiểm tra bản tích hợp cuối `76a976e` (`codex/integration-v12-script-only`) trên worktree độc lập `codex/v12-final-e`. Không sửa worktree khác, không chạy prompt LIVE, không tiêu tốn hạn mức, không merge `main` hay push.

### 1. Build & Single-Pass Full Regression
- **Frontend Production Build (`npm --prefix frontend ci --offline` + `npm --prefix frontend run build`):** **PASSED** (`tsc --noEmit && vite build`, `2.04s`, `0` lỗi, `1666` modules).
- **Single-Pass Full Regression (`.venv/Scripts/python.exe -m pytest -q --tb=short`):** **351 passed, 1 warning in 893.43s (0:14:53)** (`0` failed, `0` error, `0` skipped). Cảnh báo duy nhất là `StarletteDeprecationWarning` từ `fastapi.testclient`.

### 2. Đóng Findings & Kiểm tra Kiến trúc / Bảo mật (OFFLINE / MOCK)

| Mục | Bằng chứng tại `76a976e` / `a91796d` | Trạng thái & Phạm vi kết luận |
|---|---|---|
| `V12-033` | `gpu_coordinator.py`, `test_v12_architecture_integration.py`, `test_local_gateway.py` | **CLOSED_OFFLINE**. Lease đa tiến trình, heartbeat, fencing, unload & recovery hoạt động trong full regression `351/351`. Không đo GPU thật. |
| `V12-034` | `local.py`, `test_script_local.py` | **CLOSED_OFFLINE**. Checkpoint, retry, thiếu/cắt chương, xuất sau duyệt đạt `351/351` (MOCK transport). |
| `V12-035` | `route.py`, `zero_billing_policy.py`, `test_local_gateway.py` | **CLOSED_OFFLINE**. Tuyến `LOCAL`, `ACCOUNT`, `HYBRID` định tuyến qua `ScriptExecution`, chặn Cloud và paid fallback. |
| `V12-E01` | `backend/app/story/local.py:163-172`, `backend/app/story/script_export.py`, `tests/test_script_export_b14.py` | **CLOSED_OFFLINE**. Đã nối hoàn chỉnh gói bàn giao B14 (`full_script.txt`, `full_script.json`, `story_bible.json`, `outline.json`, `chapters/chapter_NN.txt`, `quality_report.json`, `metadata.json`, `manifest.json`, `checksums.json`, zero media). |
| `V12-E02` | `backend/app/script_api.py`, `backend/app/script_queue.py`, `backend/app/story/route.py`, `backend/migrations/versions/009_script_queue.py`, `frontend/src/script.tsx`, `tests/test_script_queue.py`, `tests/frontend/test_script_only.py` | **CLOSED_OFFLINE**. Đã tích hợp `Account`/`Hybrid`/`Batch (5,10,20)`/`Queue (pause, resume, cancel, retry)`/UI 5 tab (`dashboard`, `create`, `library`, `queue`, `config`) và migration `009`. Chưa thử nghiệm LIVE trên Ollama/OAuth thật. |
| Zero-billing & Paid API | `script_api.py:208-210` (`allow_paid_fallback` -> HTTP 403 `zero_billing`), `oauth_openai.py:76` (`LIVE_INFERENCE_ENABLED = False`), `route.py:21-34` | **VERIFIED_OFFLINE**. Mặc định khóa toàn bộ LIVE inference và chặn mọi fallback sang API trả phí. |
| No Ollama Cloud bypass | `zero_billing_policy.py:43-73` (`is_cloud_model`), `local_llm.py:31-36` (`LOCAL_DIGESTS` ghim digest) | **VERIFIED_OFFLINE**. Từ chối `:cloud`, `-cloud`, `cloud/` với HTTP 403; ghim digest model cục bộ. |
| Credential leakage | `git ls-files` (chỉ có `.env.example`), grep `frontend/src/script*.ts*` (0 key/secret) | **VERIFIED_OFFLINE**. Không có token, API key, `.env` hay DB runtime trong Git hoặc frontend. |
| OAuth & Localhost | `script_api.py:37-60` (chỉ cho `127.0.0.1`, kiểm tra `Origin`, cookie `asf` HttpOnly/SameSite=Strict, `X-CSRF`), `oauth_openai.py:108-250` (`validate_loopback_redirect_uri`, `verify_oidc_id_token` RS256) | **VERIFIED_OFFLINE**. Chống CSRF, sai Host/Origin và sai redirect URI / ID Token. |
| Path traversal | `local.py:182-190` (`checked_file` dùng `resolve().is_relative_to(DATA)`), `script_export.py:305-309` (`_is_safe_zip_member`) | **VERIFIED_OFFLINE**. Chặn path traversal, ký tự `\\`, `:`, `..` trong artifact và ZIP. |
| Migration, Restore & Zero TTS | `009_script_queue.py` (`down_revision = "008"`), `test_script_restore.py`, grep `script_api.py` (0 import/mount `audio`/`tts`/`voice`) | **VERIFIED_OFFLINE**. Backup/Restore qua `BACKUP.bat`/`START.bat`/`STOP.bat` đạt; không mount runtime TTS trong `script_api.py`. |

---

## Wave 1 · 14/12/2026

E01 kiểm tra nhánh riêng `codex/v12-final-e`, cây ban đầu sạch, HEAD `63d78e2f112981a885839043f8145588a88aea20`. Mã sản phẩm giữ nguyên. Bổ sung riêng `tests/test_script_restore.py`. Kết quả dưới đây chỉ áp dụng cho thời điểm này.

Dùng Python 3.12.10 và `uv sync --offline --frozen` trong worktree riêng. SQLite tạm, cổng loopback riêng, không đăng nhập, không tải model, không chạy GPU hay gửi prompt thật.

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests/test_script_restore.py tests/test_script_local.py tests/test_local_gateway.py tests/contract/test_v12_architecture_integration.py
```

**15 passed, 1 warning in 21.25s**. Cảnh báo Starlette TestClient về httpx. Không cộng lượt này vào hồi quy cuối.

| Mục | Bằng chứng tại HEAD đã xét | Phạm vi kết luận |
|---|---|---|
| E02 · V12-033 | `test_v12_architecture_integration.py` ba test V12-008 và `test_local_gateway.py::test_default_lease_survives_process_loss` | CLOSED_OFFLINE. Tranh lease giữa tiến trình, heartbeat, stale, fencing, xác minh unload và mất tiến trình. Không đo GPU thật. |
| E02 · V12-034 | `test_script_local.py` cả ba test | CLOSED_OFFLINE theo phạm vi cũ. MOCK transport 7 chương, 43 lần gọi tính cả lần thử lại, lỗi checkpoint, thiếu chương, chương ngắn và xuất sau duyệt. Không suy ra đã đạt B14 mới. |
| E02–05 · V12-035 | `test_local_gateway.py` ba test registry/Cloud và hai test V12-004 trong contract | CLOSED_OFFLINE. Tuyến LOCAL, ACCOUNT mô phỏng quota, chặn Cloud và chuyển sang API trả phí trong tình huống đã thử. Không có bằng chứng Account toàn tuyến hay cấu hình Ollama đang chạy. |
| E06–08 | Chưa đánh giá độc lập chuyên sâu về credential, OAuth, localhost và đường dẫn | Chưa kết luận. Không dùng kiểm thử chức năng thay cho các đánh giá này. |
| E09 | Hai test V12-010 trong contract, gồm test migration tên 007 nhưng khẳng định revision 008 ở dòng 361 | PASS trên DB mô phỏng 006 lên head, kiểm tra toàn vẹn, khóa ngoại, backfill và trường usage. |
| E10, E14 | `test_script_restore.py` chạy BACKUP, START và STOP bằng BAT với .venv tại dự án | PASS. Bản nháp qua SELECTION, chép snapshot DB và workspace sang thư mục mới, đọc lại toàn bộ trạng thái P01 bằng API và dừng thành công. Chưa thử phục hồi ZIP đã duyệt. |
| E11 | `test_mock_transport_local_story` và `backend/app/story/local.py:82–108,146–162` | Chặn cursor không khớp, bước cũ, xuất trước duyệt và sau khi bỏ phê duyệt. Đối chiếu SHA văn bản, TXT/JSON và CRC ZIP. Chưa thử hai bản đã duyệt khác phiên bản. |
| E12 | `manage.py:56–69`, `backend/app/script_api.py`, `backend/app/core/gpu_coordinator.py:26–27` | Entrypoint script riêng, không mount API TTS, chỉ slot llm_local. Giữ mã và test V1.1. Kiểm tra UI trên bản tích hợp cuối còn chờ. |
| E13–16 | `INSTALL.bat:5–10`, `.github/workflows/checks.yml:41–44` | Chỉ đọc quy trình cài. Chưa chạy INSTALL trên Windows sạch, full regression cuối, build, Playwright hay CI tại Wave 1. |
| E17–19 | [Hướng dẫn](USER_GUIDE_V1_2_VI.md) và [báo cáo RC](RELEASE_CANDIDATE_REPORT.md) | Benchmark model riêng và MOCK không xác nhận truyện LIVE, chất lượng người đọc hoặc năng suất ngày. |

### Phát hiện so với yêu cầu mở rộng

Cả hai dòng dưới áp dụng tại `63d78e2f112981a885839043f8145588a88aea20`. Lead cần cập nhật trạng thái theo bằng chứng sau tích hợp.

| ID | Mức | Vị trí và bằng chứng | Ảnh hưởng và xử lý | Trạng thái |
|---|---|---|---|---|
| V12-E01 | HIGH | `backend/app/story/local.py:131–136` chỉ ghi full_script.txt, full_script.json và metadata.json | Thiếu gói bàn giao B14. Bổ sung story_bible.json, outline.json, chapters/, quality_report.json, manifest.json và checksum từng tệp nội dung. Test danh mục, hash và tránh thiếu chương. | OPEN |
| V12-E02 | HIGH | `frontend/src/script.tsx:48–78`, `backend/app/script_api.py:60–105`, `backend/app/story/local.py:25–40` chỉ cho bản LOCAL 30 phút | Chưa đủ tuyến Account và lịch sản xuất cho Gate 1–3. Tích hợp route có chủ đích và kiểm tra UI, scheduler, chống lặp. Giữ 45/60 và batch thật sau nghiệm thu 30 phút theo thứ tự được giao. | OPEN |
