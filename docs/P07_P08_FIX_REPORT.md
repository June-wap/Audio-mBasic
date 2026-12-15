# P07 Story Memory và accounting P08 · 15/12/2026

**MOCK_VERIFIED** trên nhánh `codex/integration-v12-script-only`, nền `017aa9f`. Không chạy Gemini LIVE Run 3. Kết quả đối chứng gốc ở [Run 2](GEMINI_RUN2_017AA9F.md).

## P07 · Truyền đủ ngữ cảnh cho bộ nhớ

Prompt cũ chỉ thay ba biến previous_state, accepted_chapter và fixed_bible. Bộ kiểm tra còn đối chiếu planned_reveals của P03 và thứ tự chương trong P04. Mô hình thiếu dữ liệu để chọn nguyên văn tiết lộ hợp lệ. Chẳng hạn kế hoạch Run 2 có đúng một mục planned_reveals và chương 1 chưa có thread_updates.

Trong `backend/app/story/route.py`, các preset Hybrid nay nhận chapter_outline hiện tại, planned_reveals, previously_revealed và final_chapter trước khi tính hash prompt. Hướng dẫn phân biệt thông tin đã biết, bí ẩn còn mở và mâu thuẫn thực sự. Bằng chứng phải trích nguyên văn từ chương. Kế hoạch không được thay thế bằng chứng.

Không sửa verify, check_quality, điều kiện chương cuối hay cơ chế commit. Không tự xóa conflicts, lọc tiết lộ hoặc thay thế trích dẫn. Chưa có cơ sở kết luận mọi xung đột Run 2 đều là báo nhầm. Mô hình vẫn có thể từ chối nếu chương mâu thuẫn thật.

## P08 · Ghi đủ lượt review và phân xử

Trước đây `hybrid.run` đặt lại router.attributed mỗi lần gọi. P08 dùng chung ScriptExecution cho review và phân xử nên mất lượt đầu trước khi local.record ghi usage. Chuyển khởi tạo danh sách về lúc tạo ScriptExecution có preset. Mỗi checkpoint mới vẫn có danh sách riêng. Giữ cơ chế ghi từng lượt trong finally và nguyên trạng quota.

Kiểm thử MOCK dùng số đo Run 2. Lượt review 2.835/313 và phân xử 874/140 được lưu thành hai dòng đúng thứ tự, tổng 3.709 input và 453 output, kể cả nhánh phân xử trả schema hoặc quota có số liệu. Không ghi bù usage cũ, tránh sửa checkpoint và số liệu lịch sử. Khi đọc Run 2 cần dùng sổ quota.

## Bằng chứng cục bộ

- Năm ca hồi quy mới trong `tests/test_smart_hybrid.py` bao phủ chương 1, chương 7 và ba kết quả phân xử. Nhóm Smart Hybrid, Production Profile và Gemini Free đạt 43/43.
- Bản sao tạm thời của SQLite và workspace Run 2 được kiểm thử với Gemini MockTransport, khóa kết nối socket và không sao chép hồ sơ. Ba phản hồi MOCK sai conflicts, revealed, evidence giữ nguyên P07-01 với 0 commit. Phản hồi MOCK hợp lệ tạo đúng 1 commit và chuyển CONTEXT-02 trên bản sao. Bản sao đã được dọn.
- Build frontend đạt. Playwright V1.2 đạt 2/2 (Script Only và Hybrid MOCK).
- Chưa đánh giá chất lượng văn chương hay xác minh hiệu quả prompt trên Gemini thật. Không mở phase tiếp theo.
- Full pytest đạt 569/569 trong 833,26 giây, một cảnh báo Starlette về httpx trong TestClient. npm run build đạt. Playwright V1.2 đạt 2/2. SHA-256 của 27 tệp Run 1 và Run 2 không đổi.
