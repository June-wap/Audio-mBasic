# Bàn giao Phase 1
Kho Git dùng origin tại https://github.com/June-wap/Audio-mBasic.git và nhánh main. Khi clone mới, chạy INSTALL.bat trước START.bat.

Mở README.md để chạy bản đã cài. API và worker của phiên test đã dừng. DB chính trong data/database, backup ở data/backups. Không đưa .venv, dữ liệu, cache hay thư mục video ngoài phạm vi vào Git.

Đã xác minh luồng mô phỏng bằng Edge và pytest. Một cảnh báo TestClient còn tồn tại. Nếu thay đổi giao diện, build lại trước khi chạy test. Phục hồi backup thủ công chưa được kiểm thử.

Tiếp theo đọc lại trạng thái và tài liệu nguồn. Phase 2 bắt đầu bằng xác minh tài liệu chính thức OpenAI, Gemini, tích hợp Windows Credential Manager và cấu hình model từ người dùng. Tách adapter khỏi worker, dự trù nguyên tử trước request, kiểm thử lỗi và chặn fallback chưa được phép. Không gửi dữ liệu hoặc gọi tính phí khi chưa được đồng ý. Chưa cần nhập khóa ở bản hiện tại.
