# Kiểm thử
## Phase 3 · Story Engine MOCK · 13/12/2026

- Chạy .venv/Scripts/python.exe -m pytest -q --tb=short --durations=6 đạt **62/62** trong 83,30 giây. Giữ 51 bài hồi quy, thêm 10 bài unit và tích hợp Story Engine cùng một bài Playwright Edge. Còn một StarletteDeprecationWarning đã ghi nhận ở Phase 2.
- Build npm.cmd --prefix frontend run build qua TypeScript và Vite 7.3.8. Ruff đạt trên các module story, queue, worker, API, gateway, migration 004 và hai tệp test story, browser. Đã sửa tên biến khó đọc và import thừa. Playwright ban đầu thấy hai nhãn thời lượng trùng nhau, đã chuyển sang chọn spinbutton hiển thị.
- Kiểm tra phân bố 1.000 seed, mục khóa, trọng số 0, giảm trọng số lịch sử, ba ý tưởng, lựa chọn tốt nhất theo điểm MOCK, hồ sơ, dàn ý, tên, quan hệ, timeline, bằng chứng bộ nhớ, biến prompt và ghim phiên bản. Không cho luồng truyện dùng registry LIVE.
- Kịch bản 30, 45 và 60 phút theo độ dài mục tiêu. Bản thử ban đầu có 29 bước ở 30 phút. Sau bổ sung P08, bản cuối lần lượt có 36, 48 và 64 bước. Mẫu 45 phút seed 20261213 được xuất vào thư mục riêng, 10 chương, 10.268 đơn vị, 35 lượt MOCK và 0 USD.
- Ngắt tiến trình thật khi P07-01 đã nhận việc, kiểm tra chặn nhận lại trước khi giả lập lease hết hạn, pause/resume và retry. P06-01 chạy một lần, P07-01 nhận hai lần, đủ 7 chương duy nhất. Bài Phase 1 vẫn chờ lease hết hạn thật.
- Lô 5 và 20 truyện 30 phút MOCK hoàn tất trong 4,98 và 20,44 giây ở bài test cục bộ. Kiểm tra 26 lượt theo từng story_id, 7 chương mỗi truyện, không lỗi FK. Đây là kiểm thử dữ liệu mẫu, không phải benchmark sản xuất thật.
- Edge chạy qua START/STOP, tạo danh mục, xem prompt, tạo truyện, sửa chương thứ hai, tải và đọc lại TXT, kiểm tra trang rộng 390 px. API kiểm tra xung đột phiên bản, hủy duyệt, giữ bản cũ, SHA-256 và từ chối tệp sai checksum.
- BACKUP.bat thành công trước khi nâng DB máy 003 lên 004. integrity_check trả ok, foreign_key_check không có dòng lỗi. Không gửi yêu cầu tới nhà cung cấp LIVE.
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
