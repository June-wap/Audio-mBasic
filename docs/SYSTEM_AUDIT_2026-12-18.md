> Báo cáo gốc trước khắc phục. Xem [Kết quả khắc phục V1.2](V12_REMEDIATION_2026-12-18.md) để biết trạng thái hiện tại.

# Kiểm tra hệ thống AI Story Factory ngày 18/12/2026

**Tạm dừng chuyển phase V1.2.** Giao diện Account & Local đã có trong bản build nhưng ứng dụng chính chưa cung cấp API tương ứng. Chưa nên nhập tài khoản thật, dùng dữ liệu riêng hoặc chạy tự động không giám sát.

## Phạm vi và phiên bản

Kiểm tra thư mục hiện tại trên Windows, gồm nền `f0cd762` và các thay đổi OAuth, Local LLM, giao diện và test chưa commit khi bắt đầu. Đối chiếu với V1.1 Audio-Only và hợp đồng V1.2. Không đánh giá video, các worktree khác, dịch vụ LIVE hay sản lượng thực tế. Không tải model, không gọi nhà cung cấp tính phí.

Nhánh GitHub `feature/v1.2-local-llm` tại `ffe8ceb` đi trước nền local 5 commit, khác 18 tệp so với nền. Bản kiểm tra nằm riêng trên `codex/audit-local-v12-no-ci`. Không dùng bản này để thay thế toàn bộ nhánh đã tích hợp. Không force push, không sửa main.

## Các vấn đề theo thứ tự xử lý

### 1. Cao · Bộ lọc model local còn thiếu trường hợp

Trong `backend/app/ai/local_llm.py`, hàm `_execute_generate` chỉ chặn tên kết thúc bằng `:cloud`. Kiểm tra với `httpx.MockTransport` trả 404, prompt MOCK, không kết nối mạng cho kết quả sau.

| Tên giả lập | POST đến transport giả lập | Kết quả |
|---|---:|---|
| demo:cloud | 0 | local_endpoint |
| demo-cloud | 1 | model_unavailable |
| cloud/demo | 1 | model_unavailable |
| demo | 1 | model_unavailable |

Loopback, tắt proxy môi trường và tắt redirect giới hạn kết nối trực tiếp. Dịch vụ chạy tại máy vẫn có thể chuyển yêu cầu đi tiếp. Thử nghiệm chỉ chứng minh bộ lọc cho qua tên model, chưa ghi nhận rò rỉ hay chi phí. Đối chiếu `zero_billing_policy.py`, kiểm tra digest và test tại `ffe8ceb`. Chỉ cho phép model local đã xác minh. Tiêu chí đạt là không gửi prompt khi model không xác định, có dấu hiệu cloud hoặc khi cần chuyển sang dịch vụ trả phí.

### 2. Cao · Sáu API đọc trạng thái chưa được tích hợp

Đọc `backend.app.api.app.openapi()['paths']` được 50 đường dẫn. Không có 6 đường dẫn mà `frontend/src/services/v12Api.ts` sử dụng dưới tiền tố `/api/v1`.

| Đường dẫn tương đối | Chức năng chưa xác minh được với ứng dụng chính |
|---|---|
| /auth/openai/status | Trạng thái đăng nhập ChatGPT |
| /local-ai/status | Model và tình trạng Local LLM |
| /local-tts/status | Trạng thái giọng đọc cục bộ |
| /local-models/downloads | Tiến độ tải model |
| /routes/stages | Định tuyến theo công đoạn |
| /system/resources | CPU, RAM và VRAM |

`backend/app/api.py` đăng ký các router AI, Story, Audio và Automation. `oauth_poc_server.py` tạo ứng dụng thử nghiệm riêng. Giao diện xử lý 404/501 bằng thông báo chưa khả dụng. Cần tích hợp các router theo hợp đồng V1.2, kiểm tra cả thao tác ghi, CSRF và tình huống thiếu runtime. Chỉ nghiệm thu khi Playwright chạy trên ứng dụng chính không cần thay phản hồi HTTP cho các route này.

### 3. Cao trước khi dùng tài khoản thật · Danh tính OIDC chưa được xác minh

`backend/app/ai/oauth_openai.py` tạo nonce ở dòng 393, đọc payload bằng `_decode_jwt_claims_unverified` ở dòng 472 và dùng sub/email khi phản hồi thiếu thông tin. Chưa thấy kiểm tra chữ ký, issuer, audience, hạn sử dụng và nonce ở bước này. Nguy cơ là lưu hoặc hiển thị nhầm danh tính. Chưa có bằng chứng truy cập trái phép. Cần xác minh ID token trước khi dùng claims hoặc bỏ các trường chưa xác minh. Bổ sung test từ chối token sai chữ ký, hết hạn, sai audience và nonce.

### 4. Trung bình · Kiểm thử giao diện chưa chứng minh toàn tuyến V1.2

Trong `tests/frontend/test_v12_account_local_ui.py`, hai kịch bản OAuth và Local dùng `page.route` thay phản hồi. WAV mẫu là âm thanh giả lập. Giữ các test này để kiểm tra giao diện và bổ sung test hợp đồng với backend chính, chỉ giả lập nhà cung cấp bên dưới. Kiểm tra thêm trường hợp mất runtime, huỷ tải và phát lại sau lỗi.

### 5. Trung bình · Chất lượng và công suất chưa được xác nhận

Theo [báo cáo ngày 14/12](LOCAL_LLM_POC_REPORT.md), Qwen 7B đạt 1/4 schema, Gemma 3 4B đạt 4/4 nhưng có chương kết thúc hụt. Đây là số liệu cũ. Chưa có kết quả mới cho chuỗi viết truyện 30 phút, kiểm duyệt, TTS tiếng Việt, phụ đề và xuất âm thanh. Nên nghe kiểm tra đầu, giữa, cuối và đối chiếu thời lượng trước khi thử 5 rồi 20 job trong 24 giờ. Giữ duyệt thủ công.

## Quản lý mã nguồn và dữ liệu

- Đã gỡ workflow duy nhất `.github/workflows/checks.yml` trên nhánh này theo yêu cầu. Các nhánh khác và thiết lập Actions cấp repository giữ nguyên. Cần tự chạy bộ kiểm thử trước khi hợp nhất.
- Báo cáo OAuth cũ có email, account_id và client_id của máy. Đã ẩn trong bản Git, giữ bản gốc ở vùng cache local bị Git bỏ qua. Không đưa thư mục data, outputs, key hay log kiểm thử vào commit. Rà soát theo mẫu chỉ bao phủ thay đổi chuẩn bị push.
- Khi tích hợp, ưu tiên giữ các bảo vệ của nhánh mới hơn, đối chiếu riêng OAuth và UI, chạy lại kiểm thử offline và kiểm tra các điều kiện ở mục 1–3.

## Kết quả kiểm thử local

Build frontend đạt (TypeScript và Vite 7.3.8, 1.687 module). Pytest 270/270 đạt trong 1.016,85 giây, gồm 9/9 Playwright, không bỏ qua, 1 cảnh báo Starlette về httpx trong TestClient.

Môi trường Windows, Python 3.12.10, Node 24.19, FFmpeg và FFprobe bản 2025-06-02. Chạy tại thư mục gốc theo thứ tự sau.

    npm.cmd --prefix frontend run build
    .venv\Scripts\python.exe -m pytest -q --tb=short --disable-warnings
    .venv\Scripts\python.exe -m pytest --collect-only -q
    git diff --cached --check

Bộ test bao gồm benchmark mô phỏng, Story, Quality, Audio, TTS, phụ đề, automation, phục hồi, backup, gateway, OAuth và Local LLM. Trong 9 bài Playwright có 1 bài Audio-Only, 3 bài nghiệm thu frontend, 3 bài Account & Local và 2 bài Studio/Story Editor. Lệnh thu thập test xác nhận cảnh báo StarletteDeprecationWarning. Ưu tiên thấp, kiểm tra tương thích FastAPI, Starlette và thư viện HTTP trước đợt nâng cấp kế tiếp. Không thay dependency trong đợt này. Không có ruff trong môi trường ảo nên chưa kiểm tra lint Python bằng ruff.
