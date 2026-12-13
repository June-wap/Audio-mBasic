# Bàn giao Phase 2
Kho Git dùng origin tại https://github.com/June-wap/Audio-mBasic.git và nhánh feature/phase-2-ai-gateway. Chưa merge vào main. Khi clone mới, chạy INSTALL.bat trước START.bat.

Mở README.md để chạy bản đã cài. API và worker của phiên test đã dừng. DB chính trong data/database, backup ở data/backups. Không đưa .venv, dữ liệu, cache hay thư mục video ngoài phạm vi vào Git.

Đã xác minh luồng mô phỏng bằng Edge và pytest. Một cảnh báo TestClient còn tồn tại. Nếu thay đổi giao diện, build lại trước khi chạy test. Đã kiểm tra phục hồi DB thử vào thư mục mới.

Đọc AI_GATEWAY.md để chạy thử. Bước kế tiếp là review thay đổi từ 7460c03, xác nhận CI và kiểm tra LIVE nếu được phê duyệt. Không nhập khóa vào chat hoặc CI. Chưa chuyển hàng đợi sang LIVE. Chưa được phép merge.
