# QA độc lập V1.2 SCRIPT ONLY · 14/12/2026

Agent E kiểm tra 531ba78 cùng registry 8f1d4dc trên worktree hybrid-e. Hai đợt pytest trên dữ liệu cô lập, transport MOCK, không gọi model thật. Bản tích hợp cuối cùng cần đối chiếu với TEST_REPORT.md.

| Phạm vi | Kết quả |
| --- | --- |
| test_production_profile, test_smart_hybrid, test_gemini_free, test_script_restore | 31/31 đạt |
| test_genre_rules, test_hybrid_independent_qa, test_hybrid_writing, test_script_queue | 28/28 đạt |
| Tổng kiểm tra có mục tiêu | 59/59 đạt, có cảnh báo Starlette TestClient |
| LIVE, cài Windows sạch, CI đúng HEAD, nghiệm thu của Owner | Chưa xác minh trong phiên QA này |

Tám ca bổ sung kiểm tra chuyển Gemini sang Local giữ nguyên prompt, schema, ngữ cảnh và snapshot khi registry không còn sẵn sàng. Kiểm tra chín thể loại ở ba thời lượng, khóa quy tắc bắt buộc, giới hạn worker và nhân vật theo chương. Bốn trường hợp hết quota ở P01/P05/P09/P10 xác nhận không tự đổi sang Local.

Đường thủ công với fixture đi qua P01–P05, 21 lượt MOCK P06–P08, chờ P09, P11 xác định bằng thuật toán và dừng trước duyệt. Không dùng số lượt này để suy ra quota thực tế, chất lượng văn học hay năng suất. Bài phục hồi là checkpoint LOCAL qua manage.py trên máy đã có môi trường Python.

## Điểm cần đối chiếu trước phát hành

Các ghi nhận dưới đây áp dụng cho mã tại mốc kiểm tra. Lead đã nhận để xử lý trên nhánh tích hợp.

- Kiểm tra ràng buộc tham chiếu Windows Vault khi đọc lại profile và khi thu hồi. Snapshot ngoại tuyến không chứng minh billing trên console. Không có xác minh tài khoản GPT hoặc Free Tier thật.
- Cần loại trừ hai lượt advance thủ công đồng thời cho cùng checkpoint trước khi dùng quota. Đối chiếu trường model trên ZIP Hybrid với usage thực tế.
- Kiểm tra khôi phục lịch sử quota và cách cấp phép lại cho checkpoint sau backup. Backup LOCAL đạt chưa bao phủ trường hợp này.
- Đối chiếu mã vi phạm thực với ID trong registry, bằng chứng P09 và trừ điểm trùng nguyên nhân. Cần người đọc đối chiếu lỗi ngữ nghĩa.
- Dừng trước benchmark LIVE, batch và Release Candidate khi chưa có đủ bằng chứng cho các gate tương ứng.

## Kết quả xử lý sau QA

Codex đã khóa advance trùng trong cùng tiến trình, kiểm tra tham chiếu và chữ ký profile trước thao tác vault, đưa provider/model thật từ usage vào metadata ZIP và sao lưu ledger riêng. Khôi phục không tự cấp quyền LIVE. Giữ lại rủi ro cần thử trên máy sạch khi thay khóa hoặc thiếu ledger. Đã chặn tự sửa khi bằng chứng nghiêm trọng không khớp, thêm ID quy tắc, lọc trùng bằng chứng, tích hợp Q0–Q6 và kiểm tra ancestry tại f84a90e. Xem TEST_REPORT.md cho kết quả tích hợp.
