# Quyết định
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
