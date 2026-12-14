# QA độc lập V1.2 SCRIPT ONLY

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
