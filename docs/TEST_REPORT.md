# Kiểm thử
Trước commit đầu tiên ngày 13/12/2026, build Vite đạt, pytest gồm Playwright trên Edge đạt 14/14 trong 31,64 giây. Vẫn còn cảnh báo TestClient.
Phase 0 đạt kiểm kê, phiên bản và mã hóa ngắn theo ENVIRONMENT_REPORT.md. Lần đầu truyền tham số PowerShell sai, đã chạy lại bằng subprocess và kiểm tra mã thoát. So sánh byte của cả ba bản nguồn với docs đều khớp.

## Phase 1 · 13/12/2026 · Windows 11

- INSTALL.bat chạy thành công. Alembic 001 head. npm.cmd --prefix frontend run build qua tsc và Vite 7.3.8. BACKUP.bat chạy được trên DB cục bộ và DB test có kết quả.
- .venv/Scripts/python.exe -m pytest -q --tb=short kết thúc mã 0, **14 passed, 1 warning in 30.16s**. Starlette cảnh báo sẽ bỏ hỗ trợ HTTPX hiện tại trong TestClient. Theo dõi khi nâng phụ thuộc. npm cảnh báo script postinstall của esbuild chưa được duyệt rõ, build vẫn đạt.
- Bài API kiểm tra phiên, Host/Origin/CSRF, năm trường hợp đầu vào sai, WAL, FK, năm lần gửi đồng thời cùng khóa chỉ tạo một lô 20 nhiệm vụ. Kiểm tra thao tác, lease, heartbeat, thử lại tự động và thủ công, từ chối kết quả cũ. Làm hỏng tệp trong DB tạm dẫn tới FAILED như yêu cầu.
- Ngắt tiến trình khi đang chạy bước thứ hai. Sau khi lease hết, số lần nhận ba bước là 1, 2, 1. Đọc lại SSE từ Last-Event-ID, tải manifest, sao lưu và kiểm checksum thành công. Ba luồng xử lý lô 20 mô phỏng ghi 60 artifact, không có lỗi FK.
- Playwright chạy Edge headless qua START.bat và STOP.bat trên cổng tạm. Tạo hai nhiệm vụ, tạm dừng, tiếp tục, xem sự kiện hoàn tất, tải JSON và kiểm tra trang không tràn chiều ngang ở 390px.
- Các lần đầu gặp DNS, quyền ghi npm, loopback bị sandbox chặn. Đã chạy ngoài sandbox theo phê duyệt. Khắc phục kiểu batch_id, tách thông điệp nhật ký khỏi thời gian để kiểm tra đúng nội dung, sửa truy cập SQLAlchemy mapping theo tên cột. Giữ nguyên yêu cầu kiểm tra.

Phase 2–9 chưa chạy. Chưa thử phục hồi bản sao trên máy sạch, tắt nguồn vật lý, API trả phí, TTS, render dài hoặc tải sản xuất thật.
