# BÁO CÁO AGENT E — ACCOUNT & LOCAL MODE FRONTEND (`V1.2`)

- **Agent:** Agent E (Frontend V1.2 — Account & Local Mode UI)
- **Baseline:** `f0cd762` (`feat(v1.2-poc): bootstrap Account Mode OAuth PKCE, Local LLM, Local Piper TTS, and GPU coordinator`)
- **Nhánh làm việc:** `feature/v1.2-account-local-ui`
- **Ngày hoàn tất:** 2026-12-14
- **Phạm vi tuân thủ:** 100% cục bộ (`127.0.0.1`), Audio-Only (không video/MP4), bảo toàn toàn bộ V1.1 UI và Backend (không chỉnh sửa mã nguồn thuộc quyền sở hữu Agent A/B/C/D).

---

## 1. Đối Chiếu 12 Yêu Cầu Giao Diện Tiếng Việt

| # | Yêu cầu | Triển khai thực tế | Trạng thái |
|---|---|---|---|
| 1 | **Đăng nhập ChatGPT chính thức** | `AccountLocalPage.tsx` (Tab *Tài khoản ChatGPT*): gọi `POST /api/v1/auth/openai/start`, kiểm tra chặt tên miền `https://auth.openai.com/oauth/authorize` trước khi mở tab OAuth 2.0 + PKCE S256 loopback. **Tuyệt đối không có ô nhập mật khẩu ChatGPT trong LocalWeb.** | DONE |
| 2 | **Trạng thái chưa kết nối / đã kết nối / hết hạn / hết quota** | Ánh xạ đủ 4 trạng thái (`disconnected` → *Chưa kết nối*, `connected` → *Đã kết nối*, `expired` → *Hết hạn phiên*, `quota_exhausted` → *Hết quota*) + trạng thái trung thực `unavailable` (*Chưa kết nối · Backend chưa kích hoạt*) khi API trả `404`/`501`. | DONE |
| 3 | **Đăng xuất và thu hồi quyền** | Nút *Đăng xuất & Thu hồi quyền* kèm hộp thoại xác nhận `ConfirmDialog` → gọi `POST /api/v1/auth/openai/logout` để thu hồi token phía OpenAI (best-effort) và xóa khỏi `WindowsVault`. | DONE |
| 4 | **Cấu hình Ollama và Local LLM** | `AccountLocalPage.tsx` (Tab *Ollama & Local LLM*): chọn engine `ollama` (`127.0.0.1:11434/v1`) hoặc `llamacpp` (`127.0.0.1:8080/v1`), chặn URL ngoài loopback ngay tại client (`isLoopbackHttpUrl`), kiểm tra kết nối, chọn model, giải phóng VRAM (`keep_alive: 0`). | DONE |
| 5 | **Cấu hình Piper và F5-TTS** | `AccountLocalPage.tsx` (Tab *Piper & F5-TTS*) & `VoicesPage.tsx`: cấu hình Piper TTS (CPU ONNX, 0 VRAM, 0 USD) và F5-TTS Vietnamese (CUDA GPU ~3.5 GB VRAM, bật `GPUCoordinator` handoff với Ollama). Cam kết không dùng `edge-tts`. | DONE |
| 6 | **Nghe thử giọng đọc** | `AccountLocalPage.tsx` (Tab *Piper & F5-TTS*): nhập câu thoại tiếng Việt, gọi `POST /api/v1/local-tts/preview` phát trực tiếp qua `<audio controls>` (tự thu hồi ObjectURL). `VoicesPage.tsx`: mở nghe thử 0 USD cho `mock_tts`, `local_piper`, `local_f5tts`; giữ khóa nghe thử LIVE trả phí. | DONE |
| 7 | **Chọn phương thức AI theo từng công đoạn** | `AccountLocalPage.tsx` (Tab *Định tuyến công đoạn*): bảng cấu hình độc lập cho đủ 14 công đoạn (`P01`–`P13` + `TTS`) chọn `MOCK_MODE` / `LOCAL_MODE` / `ACCOUNT_MODE` / `API_MODE`, kèm 3 mẫu nhanh (*100% Local $0*, *Hybrid ChatGPT + Local $0*, *MOCK*). | DONE |
| 8 | **Hiển thị CPU, RAM, VRAM** | `AccountLocalPage.tsx` (top summary + Tab *CPU/RAM/VRAM & Tải model*) & `DashboardPage.tsx`: hiển thị CPU (%), RAM (MB/GB, %), GPU/VRAM (tên GPU, MB/GB, %) và slot hiện tại của `GPUCoordinator` (`idle` / `llm_local` / `tts_f5`). Không dựng số liệu phần cứng giả khi API chưa bật. | DONE |
| 9 | **Chế độ không phát sinh phí API** | Thanh chính sách `$0 API` bật mặc định ở `AccountLocalPage.tsx`, badge `$0 API` trên `AppShell.tsx`, cảnh báo đồng bộ ở `ProvidersPage.tsx`. Khi bật: khóa tùy chọn `API_MODE` trên toàn bộ công đoạn và khóa `allow_paid_fallback = false`. | DONE |
| 10 | **Hiển thị tiến độ tải model và trạng thái cài đặt** | Hiển thị trạng thái (`Đã cài đặt`, `Đang tải`, `Chưa cài đặt`, `Lỗi cài đặt`) kèm `ProgressBar` (%) và dung lượng đã tải/tổng dung lượng cho Ollama, Piper ONNX và F5-TTS tại Tab *Ollama & Local LLM* và Tab *CPU/RAM/VRAM & Tải model*. | DONE |
| 11 | **Cảnh báo khi phương thức đang chọn không khả dụng** | Bộ kiểm tra khả dụng tự động đối chiếu từng công đoạn `P01`–`P13` & `TTS` với trạng thái thực tế của ChatGPT OAuth, Ollama, Piper/F5-TTS và API provider → hiển thị banner `[role="alert"]` tổng hợp và nhãn *Không khả dụng* ngay trên từng dòng công đoạn. | DONE |
| 12 | **Không tự fallback sang API trả phí** | Chính sách mặc định `allow_paid_fallback: false` hiển thị rõ trên UI, bị khóa cứng khi bật chế độ `$0 API`, và yêu cầu hộp thoại xác nhận nguy hiểm (`ConfirmDialog`) nếu người dùng cố ý bật thủ công khi tắt `$0 API`. Hiển thị cảnh báo rõ khi ChatGPT trả `quota_exhausted` (429). | DONE |

---

## 2. Xác Minh 3 Quy Tắc An Toàn & Trung Thực Bắt Buộc

1. **Không hiển thị trạng thái kết nối thành công bằng dữ liệu giả trong production UI:**
   - Mọi hàm `GET` trong `frontend/src/services/v12Api.ts` trả về `EndpointResult<T>` phân biệt rõ `ok: true` và `unavailable: true` (`404`/`501`).
   - Khi Backend ở baseline `f0cd762` chưa gắn các route V1.2, UI hiển thị trung thực **`Chưa kết nối (Backend chưa kích hoạt)`** và `Chưa khả dụng (chờ API ...)`, tuyệt đối không hiển thị `Đã kết nối` hay số liệu CPU/RAM/VRAM giả.
2. **Không yêu cầu người dùng nhập mật khẩu ChatGPT vào LocalWeb:**
   - Trang *Tài khoản & Local AI* có **0 phần tử `input[type="password"]`** (đã kiểm chứng bằng Playwright). Đăng nhập chỉ thực hiện qua OAuth 2.0 + PKCE chính thức tại `https://auth.openai.com/oauth/authorize`.
3. **Không lưu token trong `localStorage` / `sessionStorage`:**
   - Kiểm chứng `localStorage.length === 0` và `sessionStorage.length === 0` xuyên suốt toàn bộ các luồng đăng nhập, làm mới, đăng xuất và cấu hình. Token OAuth chỉ nằm trong `WindowsVault` phía Backend.

---

## 3. Đề Xuất Thống Nhất API Contract V1.2 Với Agent C

Toàn bộ kiểu dữ liệu TypeScript và client nằm tại `frontend/src/types/v12.ts` và `frontend/src/services/v12Api.ts`. Agent C cần mount các endpoint sau dưới prefix `/api/v1` (kèm session cookie + `X-CSRF` + loopback guard hiện có):

| Nhóm | Method & Endpoint | Payload / Response chính |
|---|---|---|
| **ChatGPT OAuth (`ACCOUNT_MODE`)** | `GET /api/v1/auth/openai/status` | `{ state: "disconnected" \| "connected" \| "expired" \| "quota_exhausted", connected, mode: "ACCOUNT_MODE", account_id, email, scope, expires_at, quota_reset_at, retry_after_seconds, weekly_cap_pct }` *(không bao giờ trả token)* |
| | `POST /api/v1/auth/openai/start` | Req: `{ redirect_origin }` → Res: `{ auth_url, state, redirect_uri }` (`auth_url` thuộc `https://auth.openai.com/oauth/authorize`) |
| | `POST /api/v1/auth/openai/logout` | Req: `{ revoke: true }` → Res: `{ logged_out: boolean, revoked_remote: boolean }` |
| **Local LLM (Ollama / llama.cpp)** | `GET /api/v1/local-ai/status` | `{ engine: "ollama" \| "llamacpp", base_url, ollama_root_url, installed, reachable, active_model, loaded_in_vram, timeout, auto_unload_vram, models: LocalModelItem[] }` |
| | `POST /api/v1/local-ai/config` | Lưu cấu hình loopback-only (`127.0.0.1` / `localhost`) |
| | `POST /api/v1/local-ai/test` | `{ reachable, models: string[], latency_ms, error? }` |
| | `POST /api/v1/local-ai/unload` | Req: `{ model }` → gọi Ollama `keep_alive: 0` → `{ unloaded, model }` |
| | `POST /api/v1/local-ai/models/pull` | Req: `{ model }` → `{ job_id, model, status }` |
| **Local TTS (Piper & F5-TTS)** | `GET /api/v1/local-tts/status` | `{ piper: PiperConfigState, f5tts: F5TTSConfigState }` |
| | `POST /api/v1/local-tts/config` | Lưu đường dẫn binary/models_dir/checkpoint_dir/endpoint loopback & `gpu_handoff_enabled` |
| | `POST /api/v1/local-tts/models/install` | Req: `{ engine: "piper" \| "f5tts", model_id }` → `{ job_id, engine, model_id, status }` |
| | `POST /api/v1/local-tts/preview` | Req: `{ engine, voice_id, text, speaking_rate }` → trả binary `audio/wav` (`$0`) |
| **Định tuyến & Chính sách `$0`** | `GET /api/v1/routes/stages` | `{ zero_api_cost_mode: boolean, allow_paid_fallback: boolean, stages: StageRouteConfig[] }` (`P01`–`P13` + `TTS`) |
| | `PUT /api/v1/routes/stages` | Cập nhật chế độ theo công đoạn; khi `zero_api_cost_mode === true` bắt buộc từ chối `API_MODE` và ép `allow_paid_fallback = false` |
| **Tài nguyên & Tải model** | `GET /api/v1/system/resources` | `{ cpu_percent, cpu_cores, cpu_name, ram_used_mb, ram_total_mb, ram_percent, gpu_available, gpu_name, vram_used_mb, vram_total_mb, vram_percent, gpu_slot, updated_at }` |
| | `GET /api/v1/local-models/downloads` | `{ items: ModelDownloadProgress[] }` (`id, name, engine, status, progress_pct, downloaded_bytes, total_bytes, message`) |

---

## 4. Danh Sách Tệp Thay Đổi

### Tạo mới
- `frontend/src/types/v12.ts` — Hợp đồng kiểu dữ liệu V1.2 (OAuth, Local LLM, Piper/F5-TTS, Per-Stage Routing, CPU/RAM/VRAM, Downloads).
- `frontend/src/services/v12Api.ts` — Client gọi API V1.2 với `EndpointResult<T>`, kiểm tra loopback URL và kiểm tra URL OAuth chính thức.
- `frontend/src/pages/AccountLocalPage.tsx` — Trang quản trị hợp nhất 5 tab cho 12 yêu cầu V1.2.
- `tests/frontend/test_v12_account_local_ui.py` — Bộ kiểm thử Playwright E2E cho toàn bộ 12 yêu cầu & 3 quy tắc bảo mật.
- `V1_2_FRONTEND_REPORT.md` — Báo cáo bàn giao Agent E.

### Cập nhật tối thiểu (bảo toàn 100% V1.1)
- `frontend/src/types/api.ts` — Bổ sung `"LOCAL" | "ACCOUNT"` vào `ExecutionMode` và `"account-local"` vào `NavPageId`.
- `frontend/src/components/ui.tsx` — Mở rộng `ModeIndicator` hỗ trợ `LOCAL · 0 USD` và `ACCOUNT · CHATGPT`.
- `frontend/src/components/AppShell.tsx` — Thêm mục điều hướng `Tài khoản & Local AI` và badge `$0 API` trên thanh tiêu đề.
- `frontend/src/App.tsx` — Nối route `account-local` và trạng thái `zeroApiCostMode`.
- `frontend/src/pages/DashboardPage.tsx` — Bổ sung tóm tắt CPU/RAM/VRAM và nút chuyển nhanh sang `Tài khoản & Local AI`.
- `frontend/src/pages/ProvidersPage.tsx` — Bổ sung nút mở trang V1.2 và thông báo khi chế độ `$0 API` đang khóa fallback trả phí.
- `frontend/src/pages/VoicesPage.tsx` — Bổ sung tùy chọn `local_piper` và `local_f5tts` cùng trình nghe thử giọng đọc inline (`$0`).

---

## 5. Bằng Chứng Kiểm Thử

| Kiểm thử | Lệnh chạy | Kết quả |
|---|---|---|
| **TypeScript & Vite Build** | `cd frontend && npm run build` | **PASSED** (`tsc --noEmit && vite build`, `2.53s`, 0 lỗi, 0 warning) |
| **V1.2 Account & Local UI (Playwright)** | `.venv\Scripts\pytest.exe tests/frontend/test_v12_account_local_ui.py -v` | **3/3 PASSED** (`21.15s`) |
| **V1.1 Frontend Acceptance (Playwright)** | `.venv\Scripts\pytest.exe tests/frontend/test_frontend_acceptance.py -v` | **3/3 PASSED** |
| **V1.1 Audio-Only E2E & Browser (Playwright)** | `.venv\Scripts\pytest.exe tests/e2e/test_audio_only_v11_ui.py tests/test_browser.py -v` | **3/3 PASSED** (`52.63s`) |
| **V1.2 PoC Contracts (pytest)** | `.venv\Scripts\pytest.exe tests/contract/test_v12_poc_contracts.py -v` | **4/4 PASSED** |

> **Lưu ý bàn giao cho Agent C:** Frontend đã sẵn sàng ghép trực tiếp với Backend ngay khi Agent C mount các endpoint ở Mục 3 và migration `007_account_local_modes.py` trên nhánh `integration/account-local-v1.2`.
