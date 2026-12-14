# Danh mục quy tắc sáng tác V1.2

Nguồn [genre_rules.json](../backend/app/story/genre_rules.json) phiên bản 1.0.0 gồm 173 quy tắc. [Schema và lựa chọn](../backend/app/story/genre_rules.py) kiểm tra dữ liệu bằng Pydantic. Mẫu đúng và sai chỉ là ví dụ. Không yêu cầu tác giả lặp lại tình tiết mẫu.

|Nhóm|ID|Phạm vi|
|---|---|---|
|Chung|U01–U20|Mở đầu, nhân vật, nhân quả, nhịp, cảm xúc, kết và văn phong|
|Thể loại|TS, XK, XS, HT, MT, TT, LD, DT, NT|Mỗi nhóm có 15 quy tắc|
|Mô típ|T01–T08|Báo thù, tích trữ, thiên kim thật giả, nữ phụ thức tỉnh, đọc tâm, truy thê hỏa táng tràng, thay đổi số phận, giả heo ăn thịt hổ|
|Cấu trúc|S30, S45, S60|Một quy tắc phù hợp thời lượng|
|Nhân vật và thế giới|C01–C03|Danh tính, tri thức, điều kiện|
|Đọc thành tiếng|A01–A04|Lượt thoại, kịch bản sạch, từ vựng, lời dẫn|

Mỗi thể loại có 15 mục theo thứ tự tiền đề, kỳ vọng, luật thế giới, nhân vật, xung đột, thiết lập, nhịp, gieo dấu, đảo chiều, cao trào, kết, lỗi thường gặp, mâu thuẫn, giới hạn và cảm xúc. Xem mô tả, cặp ví dụ, hướng sửa và nhóm điểm của từng ID trong JSON.

|Mã|Thể loại|Điểm cần giữ|
|---|---|---|
|TS|Trọng sinh|Tương lai mất tính chắc chắn sau thay đổi|
|XK|Xuyên không|Rào cản giao tiếp, kỹ thuật và thân phận|
|XS|Xuyên sách|Tách điều đã đọc khỏi suy đoán|
|HT|Hệ thống|Điều kiện, giá, số dư và giới hạn|
|MT|Mạt thế|Nguồn lực hữu hạn và nghĩa vụ cộng đồng|
|TT|Tu tiên|Cấp bậc, hao tổn và thử thách đạo tâm|
|LD|Linh dị/quy tắc|Luật suy luận được, gieo ngoại lệ trước|
|DT|Đô thị|Áp lực xã hội, nghề nghiệp và sức mua|
|NT|Ngôn tình|Đồng thuận và lựa chọn của cả hai|

Ma trận phiên bản đầu chặn kết hợp từng cặp giữa TS, XK và XS do chưa có quy ước hợp nhất dòng thời gian. LD với T05 cần giới hạn đọc tâm tránh phá suy luận. DT với TT cần quy ước hai hệ thế giới. Đây là lựa chọn biên tập bảo thủ, không khẳng định các thể loại vốn không thể kết hợp. Những cặp khác được phép ở cấp danh mục, vẫn cần kiểm tra đề cương. Quy tắc bắt buộc ưu tiên trước khuyến nghị. Không thể tắt quy tắc bắt buộc qua build_contract.

Snapshot lưu các quy tắc được chọn và phiên bản. Prompt chỉ chiếu mô tả theo stage, loại tiêu chí mở đầu sau chương đầu khi viết và thêm tiêu chí kết ở chương cuối. Chỉ báo review cần thẩm định bằng chứng, không tự suy ra mức lỗi từ quy tắc. Các nhóm điểm dùng lại thang 100 hiện có.
