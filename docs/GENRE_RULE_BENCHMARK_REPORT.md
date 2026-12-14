## 15/12/2026 · Vá đoạn và đối chứng Qwen Local

Lượt đối chứng ngày 15/12 dùng Gemma 4B P06 và Qwen 7B P08/P10 tùy chọn, Ollama loopback 11442 xác minh cloud.disabled=true và cả hai digest ghim. Đúng một job, 0 lượt AI khi nhập kế hoạch, hai request P06 và một request Qwen P08. Bản nháp 864 đơn vị, 0/7 chương chấp nhận, BLOCKED trước P07 do một High chưa xác minh. 7.414 input, 2.321 output, 92,5 giây thực. Mẫu tài nguyên lấy giữa lượt chạy có đỉnh 12.631,3 MiB RAM và 4.065 MiB VRAM, không đại diện cho toàn lượt. P10 chưa tới, không có suy luận API cloud, không duyệt, không xuất ZIP. Schema tách nhóm P08 và sửa nhãn usage được hoàn tất sau lượt thực tế.

## 15/12/2026 · Kiểm soát P06, P08 và P10

Antigravity 0576727 ghi lượt Local có kiểm soát sau khi sửa hook. P06 có bản nháp 1.070 đơn vị nhưng đưa hồi hai vào Chương 1. P08 đòi giải đáp sớm ở một số finding. Hai lượt P10 không giải quyết finding mục tiêu. Tổng 9 lượt Gemma, 27.725 input, 8.938 output, 179,62 giây thực. Kết quả 0/7, không QC cuối, BLOCKED. Chưa có số liệu cho ba thay đổi sau bàn giao.

## 14/12/2026 · Tiếp nhận benchmark Local Antigravity

Antigravity 05f41af chạy Gemma 4B offline một lần, 9 lượt với 8 có usage, 26.548 input và 10.808 output token, khoảng 235,4 giây tổng thời gian. Bản nháp Chương 1 dài 1.007 đơn vị. 0/7 chương được chấp nhận. Hai lượt sửa gần như giữ nguyên văn. Gemini trước đó dừng tại P06, Local dừng tại P08-01. Xem docs/antigravity/LOCAL_BENCHMARK_HANDOFF_TO_CODEX.md. Mốc kế hoạch mới chưa được chạy lại.

## 14/12/2026 · Kết quả Hybrid LIVE

Owner đã duyệt một truyện Biên bản chuông thứ ba, 30 phút, Quality First, cap 26. Tại mã bb63dde, kế hoạch P01–P05 và CONTEXT-01 qua kiểm tra. Hai phản hồi Gemini hoàn tất ở tầng HTTP nhưng đều bị chặn khi xác thực chương P06-01. Điều kiện trả cùng mã lỗi gồm ordinal chương và độ dài 800–1.200 đơn vị. Phản hồi bị loại không lưu văn bản, nên chưa xác định điều kiện nào sai. Ledger ghi 3/26 request gồm 1 discovery và 2 lượt P06, 3.700 input và 2.538 output token. Hai lượt viết mất 6,66 và 9,22 giây theo usage. Thinking, RAM/VRAM, số dư thực phía Google và phí thực trên báo cáo Google chưa đo. Chưa có chương đạt, QC, review, duyệt hay ZIP. Giữ checkpoint để đối chiếu hợp đồng P06 trước khi chạy tiếp.

# Đối chứng chất lượng kịch bản · 14/12/2026

## Kết quả có bằng chứng

|Phép đo|Kết quả|Giới hạn|
|---|---|---|
|Gốm Vong Sinh Local|7 chương, 6.545 đơn vị, 28,46 phút ước tính, 632.881 token, 2 vòng sửa, QC 67/100|Bị chặn, không có ZIP chính thức|
|Đọc lại 47 finding|6 hiện tượng có căn cứ, 16 báo sai, 4 trùng, 21 cần xác minh|9 Critical/High còn chưa xác minh. Không hồi tố nâng điểm|
|14 tình huống QA Q6|9 dương tính đúng, 5 âm tính đúng, 0 báo sai, 0 bỏ sót|Precision và recall 100% trên fixture này. Không ngoại suy sang truyện thật|
|Kế hoạch thủ công và Gemini MOCK|21 lượt P06–P08, 7 chương, đợi review P09, dừng chờ duyệt|Không đo năng suất, token thật, chất lượng hay mức phí nhà cung cấp|
|Thử nghiệm Local của Antigravity|P01–P03 đạt sau bản vá chống lặp chỉ dẫn, P04 dừng vì JSON không khớp|Theo [bàn giao](antigravity/FINAL_HANDOFF_TO_CODEX.md). Codex không chạy lại benchmark Gemma|
|Hybrid LIVE|BLOCKED_NEEDS_OWNER_ACTION|Chưa có quota và phê duyệt. Chưa xác nhận cải thiện|

## Thiết kế thử nghiệm sau khi được phép

Chạy lần lượt một truyện 30 phút Linh dị/quy tắc, một Trọng sinh và một thể loại thứ ba do Owner chọn. Thử nghiệm đầu tiên chỉ được dùng một ủy quyền cho một truyện. Với mỗi cặp so sánh, ghim cùng Bible, dàn ý, thời lượng, ngôi kể, thể loại, mô típ, version và seed nếu có. Không ép cạn quota thật để tạo fallback.

|Nhóm|Đối chứng|
|---|---|
|A|GPT lập kế hoạch và duyệt, Gemini viết. Giữ Quality First|
|B|Cùng cấu hình A và SMART_HYBRID khi có điều kiện chuyển thực tế|
|C|GPT lập kế hoạch và duyệt, Local viết. Chỉ khi có quyền Account phù hợp|
|D|Mẫu nền không thêm quy tắc chuyên sâu, xác nhận version trong báo cáo|
|E|Mẫu dùng quy tắc chuyên sâu, giữ các biến đối chứng còn lại|

Ghi SEMI_AUTO nếu có nhập tay. Lấy metrics theo provider, model, bước, token có bộ đếm, thời gian gọi, số lần thử, số vòng sửa, độ dài và trạng thái export qua báo cáo từng truyện. Đối chiếu ledger quota, số lần discovery, thinking token, cooldown, thời gian thực, RAM/VRAM đỉnh và TTFT nếu đo được. Ghi UNKNOWN cho số liệu thiếu. Tách chi phí API, tài nguyên máy, Internet và quota đã bao gồm trong gói. Không dùng cost_microusd=0 làm bằng chứng billing.

Người đọc đối chiếu ngôi kể, logic, nhân vật, nút thắt, cao trào và kết thúc bằng trích dẫn theo chương trong hồ sơ cục bộ. Không đưa bản thảo vào Git. Chưa chạy 45/60 phút hoặc batch sản xuất trước khi hệ thống chất lượng tích hợp, mẫu thật đạt QC, đủ điều kiện xuất và được Owner nghiệm thu. Tốc độ 5–20 truyện/ngày chưa được kiểm chứng.
