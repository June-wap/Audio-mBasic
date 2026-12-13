# AI Story Factory — Kiến trúc kỹ thuật V1.0

## Stack
Python 3.12, FastAPI, Pydantic, SQLAlchemy, Alembic, SQLite WAL; React/TypeScript/Vite; FFmpeg/FFprobe; Windows Credential Manager. Modular monolith với worker riêng. UI build phục vụ cùng origin 127.0.0.1. Không cần Redis ở MVP.

## Luồng dữ liệu
Batch → job → genre → ideas → dedup → bible → outline → chapters (write/review/state) → global QC → approval → normalize → TTS chunks → merge → alignment → render → media QC → export.
Mỗi bước nhận artifact version cụ thể, xuất artifact mới. Không sửa artifact đã hoàn tất tại chỗ.

## Mô hình dữ liệu tối thiểu
| Bảng | Trường chính |
|---|---|
| batches | id, config_json, budget_microusd, created_at |
| jobs | id, batch_id, story_id, status, stage, config_snapshot, created_at |
| steps | id, job_id, stage, unit_index, input_hash, status, attempts, lease_until, worker_id, fencing_token, next_retry_at, output_artifact_id |
| artifacts | id, story_id, kind, version, path, sha256, parent_ids_json, created_at |
| stories | id, title, genre_json, approved_script_id |
| chapters | id, story_id, ordinal, artifact_id, state_artifact_id |
| prompts | id, task, version, template, schema_json |
| providers | id, kind, base_url, credential_ref, enabled |
| routes | task, primary_model, fallback_model, options_json |
| usage | id, step_id, attempt_id, provider, model, input_tokens, output_tokens, cost_microusd, status |
| assets | id, path, sha256, source, license, commercial_allowed |
| reviews | id, artifact_id, score, issues_json, decision |
| schedules | id, config_json, timezone, next_run_at, enabled |

FK bật trên mọi connection; unique(job_id,stage,unit_index,input_hash); unique(task,version) cho prompt; index status/next_retry_at. Dùng transaction ngắn, busy_timeout, không giữ lock trong khi gọi API.

## Worker contract
Claim step bằng transaction nguyên tử, lease và fencing token. Heartbeat gia hạn; khi hết lease worker mới có thể claim. Chỉ worker có fencing token hiện hành được commit kết quả. File ghi tạm riêng theo attempt, kiểm tra rồi đổi tên nguyên tử. Khi restart đối chiếu checksum. Pause/cancel hợp tác giữa các bước; render có thể dừng subprocess. API timeout có thể vẫn tính phí: ghi trạng thái unknown và giữ dự trù đến khi đối soát.

## AI gateway
`generate(task, messages, schema, route, budget_context) -> {data, usage, provider, model, request_id}`. Adapter chuẩn hóa lỗi và khả năng structured output; validate Pydantic; không tin JSON do model sinh. Retry 429 tạm thời/5xx có backoff+jitter, tối đa 3 lần; lỗi auth không retry. Fallback chỉ theo route được phép. Dự trù chi phí nguyên tử trước request, ghi thực tế sau request. Không cam kết trần tuyệt đối khi provider báo usage chậm.

## API nội bộ
- POST /api/v1/batches: quantity, duration, mode, outputs, budget_usd, genre, voice_profile_id, template_id; trả 202 + batch_id. Idempotency-Key chống submit lặp.
- GET /api/v1/jobs, GET /api/v1/jobs/{id}, GET /api/v1/jobs/{id}/events (SSE, sequence ID).
- POST /api/v1/jobs/{id}/{pause|resume|retry|cancel} (từng route riêng).
- GET /api/v1/stories/{id}; PUT /api/v1/chapters/{id} với expected_version; POST /api/v1/stories/{id}/approve với script_version.
- POST /api/v1/providers/test; CRUD providers/prompts/genres/assets/voices/templates; GET /api/v1/usage.
- Lỗi chuẩn: code, message, retryable, correlation_id; 409 khi version/state xung đột.

## Bảo mật
Bind loopback; session token, kiểm tra Host/Origin và CSRF cho mutation. Key chỉ backend, lưu credential vault, không log. Base URL HTTPS theo allowlist hoặc local endpoint được bật rõ ràng; chặn redirect tới đích không được phép. Giới hạn đường dẫn trong workspace; subprocess không shell. Không đưa bí mật vào prompt. Backup SQLite bằng backup API; không copy riêng file DB đang chạy WAL.

## Media
TTS chunks theo giới hạn provider, cache theo hash text+voice+settings; PCM chuẩn hóa, ghép theo thứ tự; alignment theo audio thật. Render H264/AAC, 30fps, 1920x1080 hoặc 1080x1920; encoder GPU nếu test thành công. Một render worker mặc định; AI/TTS 2 concurrent mỗi nhóm rồi hiệu chỉnh. Kiểm tra dung lượng trước render. Chia dọc theo ranh giới câu/cảnh, độ dài cấu hình; không mặc định mọi nền tảng chấp nhận cùng độ dài.

## Cấu trúc code
backend/app/{api,core,engines,providers,models,schemas,repositories,workers}; frontend/src/{pages,features,components,services}; tests/{unit,integration,e2e}; data/{database,assets,backups}; workspace; outputs; docs.

## Thứ tự triển khai
A: mock gateway + persistent queue + UI cơ bản. B: story pipeline thật. C: QC/dedup. D: TTS/alignment. E: render. F: benchmark, recovery, packaging. Mỗi giai đoạn có test trước khi mở rộng.
