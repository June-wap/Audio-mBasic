# V1.2 · Giao diện Hybrid và quy tắc sáng tác

Ngày 14/12/2026 · Agent D · nhánh codex/hybrid-d từ d75bc42

- Tạo truyện mặc định đề xuất GPT + Gemini Free và Smart Hybrid. Chỉ cho gửi yêu cầu Hybrid 30 phút sau khi có xác nhận quota, thể loại và quyền tương ứng. Nút tạo bản nháp Local Offline riêng giữ luồng cục bộ. Chọn tuyến cho truyện mới trong phiên, không đổi tuyến của truyện cũ.
- Mục Chế độ & Tài khoản hiển thị nguồn xác nhận, thời hạn, model, hạn mức ước tính và cooldown. Khóa chỉ đi qua ô mật khẩu rồi POST loopback có CSRF. Xóa giá trị khi gửi. Giao diện không lưu khóa trong storage. Chính sách dữ liệu miễn phí cần Owner xác nhận. Phí ghi nhận lấy từ usage, không dùng để xác minh billing.
- Chọn tổ hợp thể loại và mô típ, lọc quy tắc đang áp dụng, tắt gợi ý, xem phiên bản hợp đồng. Nhập JSON thủ công P01–P05, xem schema và kiểm tra trước khi tạo. Tab chất lượng hiển thị vi phạm, báo cáo qua phiên bản, bản thảo, hồ sơ và nhập P09 khi cần. Theo dõi provenance, đếm QC / đã duyệt / chờ quota / chương chờ sửa. Làm mới để lấy trạng thái mới nhất.
- npm --prefix frontend run build PASS. Playwright Edge 390×844 đạt 2/2 với test_script_only.py (server local, dữ liệu tạm) và test_hybrid_ui.py (MOCK route trình duyệt). Lần đầu server cũ trả 422 do mảng lựa chọn rỗng. Đã sửa để gửi đúng hợp đồng Local cũ khi không chọn quy tắc, chạy lại đạt.
- Chưa kiểm chứng kết nối LIVE, quota thật, dữ liệu Owner hoặc hiệu quả sáng tác. Cần kiểm tra lại toàn bộ nhánh sau tích hợp backend. Không kích hoạt batch, tải model, hay gửi nội dung ra bên ngoài trong kiểm thử.
