# Hiệu chỉnh chất lượng · 14/12/2026

Đọc bản nháp 7 chương, quality_report.json và hồ sơ cố định từ bản ghi Gốm Vong Sinh trong .runtime/local-story-30 (SQLite chỉ đọc). Đối chiếu văn bản hiện hành, không chép truyện vào Git. Bản gốc giữ nguyên 67/100, 11 Critical, 15 High, 7 Medium, 14 Low. Phân loại dưới đây là nhận định kỹ thuật lần một, chưa có nghiệm thu độc giả. TRUE_POSITIVE xác nhận hiện tượng, không xác nhận mức độ của AI. UNVERIFIED vẫn cần duyệt, đặc biệt khi mức gốc là C hoặc H.

Mỗi ID gồm số chương và chỉ số gốc từ 0. C/H/M/L là mức gốc. TP = TRUE_POSITIVE, FP = FALSE_POSITIVE, D = DUPLICATE_FINDING, U = UNVERIFIED. Cột cuối nêu tiêu chí kỳ vọng và hướng xử lý.

|ID|Mức|Loại|Quy tắc|Đối chiếu thực tế|Kỳ vọng và hướng xử lý|
|---|---|---|---|---|---|
|1-0|C|FP|U04|Có di chuyển đến thư viện và tra cứu|Giữ cầu nối, có thể tăng nhịp điều tra|
|1-1|M|U|U03|Nhân vật tự đi tra cứu, nhận xét thụ động còn chủ quan|Đọc lại động cơ ra quyết định|
|1-2|L|U|LD03|Hiện tượng có dấu hiệu, chưa rõ điều kiện kích hoạt|Kiểm tra toàn bộ chuỗi quy luật|
|1-3|L|FP|U20|Câu hỏi bị tố lặp chỉ có một lần|Không xóa một câu duy nhất|
|1-4|L|U|A03|Không tìm thấy đúng đoạn được dẫn|Cần trích lại đúng phiên bản|
|2-5|C|FP|U05|Nghề nghiên cứu không loại trừ phản ứng ngạc nhiên|Giữ phản ứng phù hợp hoàn cảnh|
|2-6|H|U|U14|Có tả nhịp tim, mức độ dài dòng là đánh giá cảm nhận|Đọc lại nhịp phản ứng|
|2-7|C|D|U05|Cùng phản ứng với 2-5|Gộp thẩm định vào 2-5|
|2-8|H|D|U14|Cùng nhận xét mô tả cảm xúc 2-6|Gộp đánh giá văn phong|
|2-9|M|U|LD03|Có mô tả nghi lễ nhưng luật còn rộng|Cần đối chiếu điều kiện với chương sau|
|2-10|L|TP|A04|Một lời dẫn đáp của nhân vật phụ xuất hiện năm lần|Lược khi đã rõ người nói|
|3-11|C|FP|U04|Chương 2 đã giải thích động cơ khai thác quá mức|Đối chiếu ký ức thay vì yêu cầu kể lại|
|3-12|H|FP|C02|Đại từ trong thoại không quyết định ngôi trần thuật|Tách phần kể khỏi thoại, xem 3-14|
|3-13|C|FP|U03|Mục tiêu đối địch khớp hồ sơ hai nhân vật|Không ép hai phe có cùng mục tiêu|
|3-14|H|TP|C02|Hồ sơ ngôi thứ nhất, lời kể ngoài thoại dùng tên và ngôi ba|Chọn lại góc nhìn nhất quán toàn truyện|
|3-15|M|FP|U08|Tiết lộ huyết thống ở chương 6|Không bắt tiết lộ sớm, rà dấu báo trước ở 6-32|
|3-16|L|U|U20|Một cụm chỉ có một lần, từ khóa còn lại gắn với chủ đề|Kiểm tra lặp ý thay vì đếm tên|
|4-17|C|FP|U03|Nhận định của hai phía khác nhau khi tranh luận|Giữ quyền bất đồng, kiểm tra động cơ theo từng người|
|4-18|H|U|U14|Có thay đổi phản ứng, chưa đủ căn cứ kết luận thiếu chiều sâu|Đọc lại chuyển biến tâm lý|
|4-19|C|U|LD09|Một lời tự nhận có thể là ẩn dụ hoặc thông tin thế giới|Phân biệt lời khiêu khích với luật đã xác nhận|
|4-20|M|U|A03|Giọng khô là nhận xét cảm thụ|Đọc thành tiếng để xác định điểm ngắt|
|4-21|L|U|U08|Kỹ thuật chưa được trình bày cụ thể|Chỉ bổ sung nếu chi phối cách giải|
|4-22|L|U|U20|Các câu được viện dẫn xuất hiện riêng lẻ|Kiểm tra lặp ý trong toàn cảnh|
|4-23|L|FP|U19|Dấu chấm trước ngoặc kép đóng|Chấp nhận dấu câu trong thoại|
|5-24|H|U|LD03|Tác động cảm xúc và thanh lọc cùng xuất hiện|Cần làm rõ quan hệ giữa hai cơ chế|
|5-25|C|FP|U05|Lời nói hướng về người đối diện bị hiểu là tự nhận|Xác minh chủ thể trước khi sửa|
|5-26|H|U|U14|Nhận xét khô khan chưa có đối chiếu cụ thể|Duyệt thủ công nhịp trải nghiệm|
|5-27|M|TP|U08|Công dụng vật hỗ trợ được nêu sát lúc dùng|Gieo công dụng sớm hơn, giữ cơ chế cũ|
|5-28|L|U|A03|Mức dùng hình ảnh còn chủ quan|Cần xác nhận đoạn gây khó nghe|
|5-29|L|FP|U19|Có dấu chấm trước ngoặc đóng|Giữ câu kết|
|6-30|C|U|LD11|Trích dẫn nói về nguồn gốc, yêu cầu sửa nói về cơ chế hóa giải|Tìm bằng chứng nhân quả đúng cảnh|
|6-31|H|TP|U20|Hai lượt giải thích gần như trùng chỉ đổi thì|Lược lượt lặp, giữ diễn biến mới|
|6-32|C|TP|U08|Thư giải thích thân thế và vai trò cùng lúc sau cảnh giải quyết ở chương 5|Gieo căn cứ trước và nối rõ thời điểm phát hiện|
|6-33|H|U|U14|Chuyển giọng đã xuất hiện cuối chương trước|Rà mạch nối thay vì kéo dài mô tả|
|6-34|M|U|LD03|Khả năng cảm nhận cần đối chiếu thiết lập|Kiểm tra quy luật trước khi thêm chi tiết|
|6-35|L|D|U20|Cùng cặp câu giải thích 6-31|Sửa chung một lần|
|6-36|H|FP|C01|Hai lần nhắc tên khi bỏ phân biệt hoa thường|Chuẩn hóa chữ khi so khớp|
|7-37|C|FP|U03|Mục tiêu bảo vệ làng phù hợp giải quyết lời nguyền|Đối chiếu mục tiêu trong hồ sơ|
|7-38|H|U|A01|Có nhiều lượt giải thích, mức tự nhiên chưa được đọc duyệt|Rà đối thoại, tránh lặp kết luận|
|7-39|H|FP|A01|Hai câu được gán cùng người lại có lời dẫn khác người|Kiểm tra người nói trước khi sửa|
|7-40|M|U|U14|Mức cường điệu chưa xác minh|Đọc kết trong mạch cảm xúc|
|7-41|L|U|LD11|Thông tin nguồn gốc nằm ở các chương trước|Đối chiếu cách giải, tránh kể lại|
|7-42|L|TP|A04|Một lời dẫn đáp xuất hiện tám lần|Giảm lời dẫn thừa, vẫn rõ người nói|
|7-43|H|FP|C01|Bốn lần nhắc tên khi bỏ phân biệt hoa thường|Chuẩn hóa chữ khi so khớp|
|7-44|L|FP|U19|Có dấu chấm trước ngoặc đóng|Giữ câu kết|
|1-45|H|U|U12|Mở đầu đã có không gian và nhân vật, nhịp nhanh cần độc giả đánh giá|Đánh giá thời điểm biến cố và chuyển cảnh|
|0-46|H|D|U04|Cờ P09 không đạt tổng hợp lại 1-45, điểm thô 100 không phải trích dẫn|Giữ chặn, không xem cờ là lỗi văn bản độc lập|

## Những điểm bộ chấm bỏ sót

Ngôi kể ngoài thoại không theo hồ sơ ở nhiều chương. Chương 5 sang 6 lặp câu hỏi và trạng thái cảm xúc. Giữa chương 6 và 7 cần giải thích sự trở lại của nhân vật đã rời cảnh. Luật chỉ nêu tiêu chí của thể loại, thiếu bảng điều kiện và hệ quả cụ thể. Các mốc cần được người đọc kiểm tra trước khi đề xuất sửa, không tự duyệt hay xuất bản.
