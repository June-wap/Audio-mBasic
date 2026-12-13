# Bàn giao Phase 3
Nhánh feature/phase-3-story-engine dựa trên e41e8a0 đã duyệt offline. DB 004, 62 bài kiểm thử cục bộ đạt. Thử bằng START.bat → Kho truyện → Tạo lô truyện. Đọc README.md để xem cách chỉnh sửa và tải từng phiên bản. Không gọi LIVE, merge hoặc sang Phase 4.

Chờ Project Owner review Phase 3. Tách PR Phase 2 từ feature/phase-2-ai-gateway vào main. Chưa tạo được PR vì quyền trình duyệt chặn github.com. Không dùng nhánh Phase 3 làm nguồn cho PR đó.

## Mốc Phase 2
Kho Git dùng origin tại https://github.com/June-wap/Audio-mBasic.git và nhánh feature/phase-2-ai-gateway. Chưa merge vào main. Khi clone mới, chạy INSTALL.bat trước START.bat.

Mở README.md để chạy bản đã cài. API và worker của phiên test đã dừng. DB chính trong data/database, backup ở data/backups. Không đưa .venv, dữ liệu, cache hay thư mục video ngoài phạm vi vào Git.

Đã xác minh luồng mô phỏng bằng Edge và pytest. Một cảnh báo TestClient còn tồn tại. Nếu thay đổi giao diện, build lại trước khi chạy test. Đã kiểm tra phục hồi DB thử vào thư mục mới.

Đọc AI_GATEWAY.md và LIVE_SMOKE.md nếu Project Owner quyết định thử LIVE riêng. Không nhập khóa vào chat hoặc CI. Phase 2 đã đạt 51 bài offline.
