# Bàn giao Phase 2
Kho Git dùng origin tại https://github.com/June-wap/Audio-mBasic.git và nhánh feature/phase-2-ai-gateway. Chưa merge vào main. Khi clone mới, chạy INSTALL.bat trước START.bat.

Mở README.md để chạy bản đã cài. API và worker của phiên test đã dừng. DB chính trong data/database, backup ở data/backups. Không đưa .venv, dữ liệu, cache hay thư mục video ngoài phạm vi vào Git.

Đã xác minh luồng mô phỏng bằng Edge và pytest. Một cảnh báo TestClient còn tồn tại. Nếu thay đổi giao diện, build lại trước khi chạy test. Đã kiểm tra phục hồi DB thử vào thư mục mới.

Đọc AI_GATEWAY.md và LIVE_SMOKE.md. Review phần bổ sung từ 797eba1, kiểm tra CI nhánh và chờ Project Owner nhập khóa ở local, phê duyệt từng lần gửi rồi đối chiếu hóa đơn. DB 003, 51 test cục bộ đạt. Không nhập khóa vào chat hoặc CI. Không merge. Dừng ở Phase 2 cho đến khi nghiệm thu hoặc được phép tiếp tục bằng MOCK.
