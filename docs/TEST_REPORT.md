# Kiểm thử
## Rà soát Phase 2 từ 797eba1 · 13/12/2026

- Microsoft Windows, Python 3.12. Chạy .venv/Scripts/python.exe -m pytest -q --tb=short lần cuối đạt 51/51 trong 35,53 giây. 36 bài Gateway, 14 hồi quy gồm Edge, 1 phục hồi backup. Vẫn có một cảnh báo Starlette TestClient dùng HTTPX.
- npm.cmd --prefix frontend run build đạt TypeScript và Vite 7.3.8. Ruff đạt cho module AI, migration 003 và hai file test đã sửa sau khi bỏ import sys thừa.
- Hai yêu cầu song song qua HTTPX MockTransport cùng ghi 4.000 micro-USD mỗi lượt trên hạn mức 5.000. Tổng 8.000, vượt 3.000, không mất phí và chặn lượt tiếp theo. Kiểm tra vượt dự trù khi sai schema, đối soát timeout và tăng ngân sách.
- Gemini giả lập kiểm tra token có ký tự đặc biệt, nhiều trang, loại trùng, chu kỳ và trần trang. Kiểm thử fixture theo task/schema và bốn chế độ lỗi. Windows Credential Manager dùng giá trị thử ngẫu nhiên, xóa hai lần rồi kiểm tra đọc lại thất bại. Đã kiểm tra khóa mới, tắt, xóa, xóa lỗi, đang bận và không gửi sau xóa.
- Playwright chọn cả hai mẫu LIVE trên cấu hình bị tắt, không có khóa. Hủy cả hai hộp xác nhận và xác minh không có POST generate. Kiểm tra một lượt giả lập 429 không retry hay chuyển nhà cung cấp. Không gọi API LIVE, không đánh giá sáng tác.
- BACKUP.bat thành công trước khi nâng DB máy từ 002 lên 003. Bản CI được review trước thay đổi là [797eba1](https://github.com/June-wap/Audio-mBasic/actions/runs/49060202502).

## Phase 2 · Windows 11 · 13/12/2026

- npm.cmd --prefix frontend run build đạt TypeScript và Vite 7.3.8. uv lock --check và Ruff cho module AI cùng test gateway, restore đạt.
- .venv/Scripts/python.exe -m pytest -q --tb=short đạt 37/37 trong 35,09 giây, gồm 14 bài Phase 1, 22 bài Gateway và 1 bài phục hồi. Playwright Edge chạy cả luồng sản xuất cũ và màn hình AI trên viewport 390 px, lưu model, tuyến, chạy MOCK, xem lịch sử và kiểm tra localStorage.
- HTTPX MockTransport kiểm tra payload, header, schema, 400/401/403/429/500/503, redirect, Retry-After, timeout, JSON lỗi, đơn giá, hạn mức song song, fallback cần hai lớp đồng ý, khóa tắt, phục hồi dự trù và đối soát. Soát dữ liệu thử trong response, log, SQLite và WAL. Kiểm tra Windows Credential Manager thật với giá trị ngẫu nhiên, xóa mục thử sau khi đọc. Lần đầu pywin32 từ chối bytes, đã sửa sang chuỗi Unicode và chạy lại thành công.
- Còn 1 StarletteDeprecationWarning do TestClient dùng HTTPX. Không tắt cảnh báo. Đánh giá HTTPX2 cho test khi cập nhật stack, giữ HTTPX cho adapter.
- Đã sao lưu DB cục bộ và nâng từ 001 lên 002. Không gọi API LIVE hoặc dùng khóa thật. Kết quả trên máy không xác nhận trạng thái GitHub Actions.

Phase 2 chạy tests/test_restore.py thành công trong 2,46 giây sau khi đóng tường minh kết nối SQLite trên Windows. DB mới hoàn tất bước 2 và 3, DB gốc giữ tiến độ 33%.
Trước commit đầu tiên ngày 13/12/2026, build Vite đạt, pytest gồm Playwright trên Edge đạt 14/14 trong 31,64 giây. Vẫn còn cảnh báo TestClient.
Phase 0 đạt kiểm kê, phiên bản và mã hóa ngắn theo ENVIRONMENT_REPORT.md. Lần đầu truyền tham số PowerShell sai, đã chạy lại bằng subprocess và kiểm tra mã thoát. So sánh byte của cả ba bản nguồn với docs đều khớp.

## Phase 1 · 13/12/2026 · Windows 11

- INSTALL.bat chạy thành công. Alembic 001 head. npm.cmd --prefix frontend run build qua tsc và Vite 7.3.8. BACKUP.bat chạy được trên DB cục bộ và DB test có kết quả.
- .venv/Scripts/python.exe -m pytest -q --tb=short kết thúc mã 0, **14 passed, 1 warning in 30.16s**. Starlette cảnh báo sẽ bỏ hỗ trợ HTTPX hiện tại trong TestClient. Theo dõi khi nâng phụ thuộc. npm cảnh báo script postinstall của esbuild chưa được duyệt rõ, build vẫn đạt.
- Bài API kiểm tra phiên, Host/Origin/CSRF, năm trường hợp đầu vào sai, WAL, FK, năm lần gửi đồng thời cùng khóa chỉ tạo một lô 20 nhiệm vụ. Kiểm tra thao tác, lease, heartbeat, thử lại tự động và thủ công, từ chối kết quả cũ. Làm hỏng tệp trong DB tạm dẫn tới FAILED như yêu cầu.
- Ngắt tiến trình khi đang chạy bước thứ hai. Sau khi lease hết, số lần nhận ba bước là 1, 2, 1. Đọc lại SSE từ Last-Event-ID, tải manifest, sao lưu và kiểm checksum thành công. Ba luồng xử lý lô 20 mô phỏng ghi 60 artifact, không có lỗi FK.
- Playwright chạy Edge headless qua START.bat và STOP.bat trên cổng tạm. Tạo hai nhiệm vụ, tạm dừng, tiếp tục, xem sự kiện hoàn tất, tải JSON và kiểm tra trang không tràn chiều ngang ở 390px.
- Các lần đầu gặp DNS, quyền ghi npm, loopback bị sandbox chặn. Đã chạy ngoài sandbox theo phê duyệt. Khắc phục kiểu batch_id, tách thông điệp nhật ký khỏi thời gian để kiểm tra đúng nội dung, sửa truy cập SQLAlchemy mapping theo tên cột. Giữ nguyên yêu cầu kiểm tra.

Phase 3–9 chưa chạy. Chưa thử phục hồi bản sao trên máy sạch, tắt nguồn vật lý, API trả phí, TTS, render dài hoặc tải sản xuất thật.
