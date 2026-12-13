# Quyết định
- Thiếu docs lúc đầu. Sao chép 3 bản gốc cùng tên, dùng docs làm chuẩn phát triển. Không sửa bản gốc.
- Không tìm thấy rtk.exe trong PATH. Dùng hàm PowerShell tạm chuyển tiếp lệnh với tiền tố rtk trong phiên, không có nén đầu ra. Cache đặt tại dự án vì cache mặc định của uv bị chặn.
- Mục 17 giới hạn đợt này tới Phase 1. Áp dụng giai đoạn A trong kiến trúc. Mô phỏng kiểm tra đường đi của dữ liệu và hàng đợi, chưa sinh truyện hoặc media. Chưa chọn nhà cung cấp TTS. Không bật full-auto trước đánh giá người đọc.
- SQLite qua SQLAlchemy Core, Alembic 001, timestamp Unix. Mỗi bước giữ lease 15 giây và gia hạn sau 5 giây. Tạm dừng hoặc hủy làm mất quyền ghi của lượt cũ. Tệp bất biến trong data/workspace để backup theo cùng thư mục dữ liệu. Lỗi checkpoint chặn thực thi tiếp, không tự ghi đè. Chỉ thao tác với DB thử trong pytest.
- Cấu hình mặc định chỉ hỗ trợ semi. CONFIG, MOCK, MANIFEST là các bước thử độc lập với P01–13. Các trạng thái chờ duyệt và cần kiểm tra dành cho phase có QC. JSON mô phỏng không phải gói xuất FR13.
