# V1.2 · Điều kiện chạy benchmark Hybrid

Mốc kiểm tra ngày 14/12/2026 là `58c35357f18cdfec397c87ae61f5c752afbe16c9` trên local và origin. Windows CI 49300228142 đạt 515/515 tại mốc đó. Trạng thái hiện tại **BLOCKED_NEEDS_OWNER_ACTION**.

|Điều kiện|Kết quả audit|
|---|---|
|GPT Account|LIVE disabled trong mã. Tài liệu chính thức mô tả đăng nhập cho các máy khách Codex và ChatGPT. Quyền của ứng dụng này qua adapter hiện hữu chưa được xác minh. Dùng GPT Manual cho kế hoạch P01–P05 và review P09.|
|Gemini|Worktree tích hợp chưa có hồ sơ đã xác nhận. Owner cần kiểm tra API key thuộc đúng project, billing đã tắt, đúng model Standard có giá input và output Free Tier. Model thực tế và quota nhà cung cấp hiện UNKNOWN.|
|Ràng buộc|Hồ sơ lưu tham chiếu Windows Vault và xác minh chữ ký bằng khóa. Đây là ràng buộc cục bộ với khai báo của Owner. Google Console là nơi đối chiếu project và billing. Model duy nhất phải khớp hồ sơ đã ký và xuất hiện trong discovery.|
|Quota và quyền|Khai báo có hạn 24 giờ và chỉ dùng cho một truyện. Màn hình tạo truyện hiển thị project, model, nguồn xác nhận, billing, hạn mức RPM/TPM/RPD, dữ liệu và giờ hết hạn. Nút duyệt gửi phiên bản xác nhận hiện tại. SQLite trừ cả request discovery và lượt thử lại của truyện. Mức trần được ghim lúc duyệt. Giảm cap trong hồ sơ có hiệu lực, tăng cap không tăng quyền của truyện đã tạo.|
|Checkpoint và quy tắc|Xác minh hash và chuỗi artifact. Bible, Outline, Writing Contract và chỉ dẫn được ghim theo truyện. P08 chặn P07 nếu chương chưa đạt. Giữ tối đa hai vòng sửa.|
|Xuất|QC ≥85, đủ chương, không còn High/Critical, similarity đạt và Owner duyệt đúng phiên bản. P13 mới đóng gói ZIP trong `data/workspace/<story_id>/` theo thư mục dữ liệu của tiến trình.|

Nguồn chính thức đã đối chiếu gồm [đăng nhập của OpenAI](https://developers.openai.com/codex/auth/), [thanh toán Gemini](https://ai.google.dev/gemini-api/docs/billing), [bảng giá](https://ai.google.dev/gemini-api/docs/pricing), [hạn mức](https://ai.google.dev/gemini-api/docs/rate-limits) và [điều khoản dữ liệu](https://ai.google.dev/gemini-api/docs/terms). Nội dung Free Tier có thể được dùng để cải thiện sản phẩm. Hạn mức áp dụng theo project. Bộ đếm 24 giờ cục bộ là ước tính bảo thủ.

## Phiếu duyệt một truyện

- Chọn **GPT thủ công + Gemini Free**, **Quality First**, **manual**, Linh dị/quy tắc, 30 phút. Cap đề xuất **26 request Gemini**, gồm một discovery dự kiến và 21 request viết, kiểm chương và cập nhật bộ nhớ. Các trang discovery bổ sung, lỗi và lần sửa đều tiêu vào cap. Token tổng dự kiến UNKNOWN. Nhập RPM/TPM/RPD theo project.
- Kiểm tra hồ sơ trong giao diện, xem hợp đồng đã chốt và nhập gói kế hoạch hợp lệ. Nếu billing hoặc quyền chia sẻ chưa rõ, giữ trạng thái bị chặn. Xác nhận bằng **Duyệt quota và tạo một truyện**. Đây là hành động cho phép dùng Gemini cho truyện này. Sau khi tạo ở chế độ manual, bấm chạy tại checkpoint.
- Quality First chờ quota và không chuyển model. SMART_HYBRID chỉ được chọn trước khi duyệt nếu Owner chấp nhận Gemma Local cho P06–P08 sau lỗi quota. P09 chờ nhập review, P10 dùng Gemini. Dừng khi mất xác nhận, bất định billing, lỗi quyền/model, hết cap, hết hai vòng sửa hoặc lỗi nghiêm trọng chưa xác minh. Tránh thử lại thủ công để vượt trạng thái chặn.
- Checkpoint cũ chưa ghi cap bị chặn ở Gemini executor. Worktree audit chưa có hồ sơ Gemini hay lượt benchmark được phê duyệt. Chỉ lưu khóa trong Windows Vault qua giao diện.
- Khi benchmark được phép, lưu tổng request Gemini từ ledger theo `story` gồm `models`, tổng token input/output/thinking có usage, nhãn provider theo chương, retry và quota ước tính. Ghi thời gian từ Start tới chờ review và từ review tới QC, đo peak RAM/VRAM trên máy, tách thời gian Owner đọc. Đối chiếu bảng thanh toán của project sau chạy. Ghi UNKNOWN cho dữ liệu thiếu, kể cả RAM/VRAM nếu chưa lấy mẫu. Đánh giá ngôi kể, nhân quả, timeline, lời thoại, payoff, rule violations, QC và ý kiến người đọc. Không suy ra phí thực từ bộ đếm cục bộ.
