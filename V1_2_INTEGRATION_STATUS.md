## 14/12/2026 · Final CI & Owner Approval Gate

- Đã kiểm tra SHA 077ff7cb330f5553d29105b7316cb1840474d616 với log 285 PASS. Bản 98595355eb20583efa4aae69578fb39beda70b84 chỉ sửa V1_2_INTEGRATION_STATUS.md và docs/{CHANGELOG,HANDOFF,PROJECT_STATUS,TEST_REPORT}.md.
- Giữ lịch sử gốc local. Tạo 5 commit tương ứng với danh tính kỹ thuật, bảo toàn cây tệp, thứ tự và merge D. Các SHA cũ bên dưới là bằng chứng local. Bản công bố tương ứng 22915f20 và c8f86f8e.
- Phát hiện thiếu phê duyệt riêng sau QC. Đã bổ sung duyệt bản chuẩn hóa với cursor và phiên bản, chặn P13 và tải ZIP khi thiếu duyệt. Kiểm thử 3 Story, 1 Playwright và npm run build PASS. Chờ CI Windows trên commit mới. Không sử dụng 285 PASS làm bằng chứng cho mã mới.
- V12-033/034/035 giữ mức CLOSED_OFFLINE theo bộ test đã nêu. Chưa có đánh giá của người đọc. Phải dừng trước P13 tới khi Owner duyệt.

---

# Tích hợp V1.2 SCRIPT ONLY · 14/12/2026

**VERIFIED_OFFLINE · Chưa nghiệm thu LIVE**. Nhánh riêng `codex/integration-v12-script-only`. Không merge main, không push, không gọi API trả phí, không tải model. [Phạm vi](docs/SCOPE_V1_2.md) · [Test](docs/TEST_REPORT.md).

## Lịch sử và bằng chứng

- SHA mã nguồn đã kiểm thử `077ff7cb330f5553d29105b7316cb1840474d616`. Commit bàn giao sau đó chỉ cập nhật tài liệu.
- Nhánh gốc `integration/account-local-v1.2` tại f0cd762 có 16 tệp chưa commit. Theo quyết định Owner, giữ nguyên thư mục đó. Worktree mới sạch trước khi chép snapshot C `8e6e4613f4d21805ee3fca1586bebbb7f22e4831`.
- Merge `70872c6e132f4f22f37ae53ec210c0a0789e32e1` có parent thứ hai là [D ffe8ceb4ad23563fc51ec69760b74ffbe976e36d](https://github.com/June-wap/Audio-mBasic/tree/ffe8ceb4ad23563fc51ec69760b74ffbe976e36d). Đối chiếu bằng git merge-base. Hai xung đột ở registry và GPU coordinator. Giữ kiểm tra phí của cả hai, chọn SQLite của C. File zero_billing_policy.py khớp D.
- A tại `f0cd762a3ae06550a04e2fed16ca96ea41be396c`. Hai bản OAuth chưa commit trong worktree A. Không nhận các thay đổi chưa bàn giao. oauth_openai.py không đổi so với baseline. E tại `623d8b966e08e88f53e0a27159426d26db5af9e2` có cả giao diện TTS. Đã đối chiếu, không merge. Frontend sản xuất có entry riêng.
- V1.1 giữ nguyên `18e57d4a5557031a6e47027b7f8e2a33fa406977`. Migrations 001–006 và tài liệu nguồn không đổi. Các tệp TTS trong danh sách diff đến từ snapshot lịch sử C và không được nạp bởi script_api.
- [Windows CI 49199065117](https://github.com/June-wap/Audio-mBasic/actions/runs/49199065117) SUCCESS theo bàn giao của D, chỉ áp dụng cho ffe8ceb. Không có URL CI của SHA mới vì chỉ được chạy local. Không suy diễn kết quả CI từ pytest trên Windows.

## Finding Supervisor

Giữ nguyên mã gốc. Đối chiếu lần hai trên `fdf0211e552f07588eae02e9254b72a55ccdda68`. Đóng ở mức OFFLINE, không xác nhận LIVE.

| Mã | Mức | Kết quả và cách kiểm chứng |
|---|---|---|
| V12-033 | HIGH | CLOSED_OFFLINE. Một SQLite WAL lease mặc định trong LocalOpenAIProvider, đường dẫn tuyệt đối, heartbeat, fencing, chỉ llm_local. Hai process tranh GPU, crash thật os._exit, stale, không có verify_hook, /api/ps lỗi và khôi phục được kiểm tra trong test_v12_architecture_integration.py và test_default_lease_survives_process_loss. |
| V12-034 | MEDIUM | CLOSED_OFFLINE. Đã có LocalExecution, wire/unpack, P01–P11, QC ≥85, P12 NFC và P13 ZIP ở fdf0211. Bổ sung kiểm tra digest, nguồn, thiếu chương, độ dài. test_script_local.py dùng MOCK transport qua schema thật, 7 chương, 43 phản hồi gồm 1 lần thử lại, chặn export sớm, checkpoint lỗi, cursor cũ. P10 chỉ khi có chỉ định. |
| V12-035 | HIGH | CLOSED_OFFLINE. Registry/Gateway dùng local_llm hoặc openai_account với giá 0, không API key. ACCOUNT qua ChatGPTOAuthProvider với OAuth, LOCAL qua Ollama. test_local_gateway.py mô phỏng hết quota, Cloud bật, tuyến trả phí bị sửa trong DB và tên chứa dấu hai chấm. Không gửi yêu cầu ACCOUNT thật. |

## Kết quả

1. Provider và contract, gồm GPU đa tiến trình, 29 PASS.
2. Zero-billing và gateway, 56 PASS. OAuth dùng MOCK transport.
3. Nâng DB thử từ 006 qua 007 đến 008, kiểm tra khóa ngoại, dữ liệu cũ và API, 2 PASS.
4. Story LOCAL dùng MOCK transport, 3 PASS. Không phải benchmark thật.
5. npm run build PASS và Playwright SCRIPT ONLY trên Edge 390 × 844 PASS. Kiểm tra tạo/mở lại nháp, bảo vệ CSRF và không có route audio.
6. Windows local, Python 3.12, pytest single-pass **285/285 PASS** trong 956,94 giây. Một StarletteDeprecationWarning về TestClient/httpx. Log cục bộ test-results/regression-077ff7c.log. Lượt trước 280/280 không dùng để cộng kết quả. Fixture 5/10/20 lịch sử chỉ là MOCK V1.1.
7. Windows GitHub Actions cho SHA này chưa chạy do chỉ chạy local. [Run của D](https://github.com/June-wap/Audio-mBasic/actions/runs/49199065117) không xác minh SHA tích hợp.

**Truyện 30 phút thật · BLOCKED**. Ollama trả cloud.disabled=false. Có đúng một tag gemma3:4b với digest 68ceab7e468a31c988b44d5a4984a0e21f58c4f7158c6ce29c1804babac38df7. Provider trả local_cloud trước khi gửi prompt, kể cả sau hồi quy. Không chạy batch thật, không có số đo token, thời gian, RAM, VRAM, retry, QC hay bản xuất thật. Phí API $0. Không có kết luận về sản lượng. Chỉ chạy một truyện sau khi CI tích hợp đạt và server xác nhận Cloud đã tắt.

## Tệp thay đổi so với f0cd762

55 tệp, A là thêm và M là sửa. Báo cáo này thay thế trạng thái cũ đã lưu ở commit 8e6e461.

```text
M	README.md
A	V1_2_INTEGRATION_STATUS.md
M	backend/app/ai/contracts.py
M	backend/app/ai/gateway.py
M	backend/app/ai/local_llm.py
M	backend/app/ai/providers.py
M	backend/app/ai/registry.py
A	backend/app/ai/zero_billing_policy.py
M	backend/app/api.py
A	backend/app/core/execution_contract.py
M	backend/app/core/gpu_coordinator.py
A	backend/app/script_api.py
M	backend/app/story/live.py
M	backend/app/story/live_review.py
A	backend/app/story/local.py
A	backend/app/story/local_execution.py
M	backend/app/story/pipeline.py
M	backend/app/story/quality.py
M	backend/app/story/schemas.py
M	backend/app/story/storage.py
M	backend/app/tts/contracts.py
M	backend/app/tts/local_piper.py
A	backend/migrations/versions/007_account_local_modes.py
A	backend/migrations/versions/008_local_usage.py
M	docs/CHANGELOG.md
M	docs/HANDOFF.md
A	docs/LOCAL_LLM_POC_REPORT.md
M	docs/PROJECT_STATUS.md
A	docs/SCOPE_V1_2.md
M	docs/TEST_REPORT.md
M	docs/V1_2_ARCHITECTURE_CONTRACT.md
A	docs/benchmarks/local_llm/bench_local_llm.py.txt
A	docs/benchmarks/local_llm/bench_pass2_results.json
A	docs/benchmarks/local_llm/bench_pass2_schemas_story.py.txt
A	docs/benchmarks/local_llm/bench_results.json
A	docs/benchmarks/local_llm/smoke_20261214.json
M	frontend/index.html
A	frontend/legacy.config.ts
A	frontend/legacy.html
A	frontend/src/script.css
A	frontend/src/script.tsx
M	manage.py
M	tests/conftest.py
A	tests/contract/test_v12_architecture_integration.py
M	tests/contract/test_v12_poc_contracts.py
M	tests/e2e/test_audio_only_v11_ui.py
M	tests/frontend/test_frontend_acceptance.py
A	tests/frontend/test_script_only.py
M	tests/integration/test_milestone05_rc_qa.py
A	tests/legacy_launcher.py
M	tests/test_browser.py
A	tests/test_local_gateway.py
A	tests/test_local_llm.py
A	tests/test_script_local.py
A	tests/test_zero_surprise_billing.py
```
