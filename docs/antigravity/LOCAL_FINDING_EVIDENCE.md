# Kiểm tra finding High của lượt Local trước wave mới

## Nguồn và phạm vi

Đọc SQLite ở chế độ chỉ đọc tại runtime cô lập `.runtime/qwen-controlled-20261215` của worktree Codex. Đối chiếu báo cáo chất lượng phiên bản 0 với bản nháp Chương 1 có 864 đơn vị phân tách khoảng trắng, CONTEXT-01 và checkpoint P03/P04. Mốc tích hợp được đối chiếu là `1f63449`. Dữ liệu truyện và câu trích chỉ nằm trong runtime cục bộ.

**Raw P08: BLOCKED_EVIDENCE_UNAVAILABLE.** Không có artifact P08 hoặc tệp raw reviewer response của lượt gốc. SQLite lưu finding đã chuẩn hóa và số liệu sử dụng. Không thể đối chiếu JSON reviewer nguyên bản, trường confidence, hoặc xác định reviewer tự sửa câu trích hay câu trích đã thay đổi trước khi lưu.

## Finding đang chặn

| Mục | Kết quả |
|---|---|
| Finding và chương | `1-1`, Chương 1 |
| Quy tắc | `U04` trong báo cáo chuẩn hóa, suy ra từ nhóm logic. Hành động sửa đã lưu không mở đầu bằng mã quy tắc. Không truy xuất được mã nguồn reviewer đã chọn. |
| Mức độ gốc | High |
| Confidence | UNKNOWN |
| Trạng thái xác minh | UNVERIFIED |
| Bằng chứng | Trường evidence của finding 1-1 tại quality_reports.report. Sau chuẩn hóa Unicode, chữ hoa và dấu câu, không có phép khớp toàn bộ 36 đơn vị. Một đoạn liên tục khớp 35 đơn vị. Khớp gần không đủ để thay trích dẫn của reviewer hoặc xác minh ý nghĩa. |
| Hành vi kỳ vọng theo đề nghị sửa | Làm rõ logic tiếp cận hoặc cất giữ sổ và lý do liên quan đến Ông Tư. Chưa đủ căn cứ coi đây là yêu cầu của Bible ở chính Chương 1. |
| Hành vi quan sát được | Bản nháp có nội dung gần với trích dẫn đã lưu, nhưng không có trích dẫn đầy đủ để kiểm tra chính xác khi áp dụng bộ xác minh hiện hành. Chưa chứng minh có mâu thuẫn nhân quả. |
| Khả năng áp dụng quy tắc | U04 nằm trong Writing Contract đã ghim và có giai đoạn P08. Điều đó xác nhận phạm vi quy tắc, chưa xác nhận vi phạm. |
| Reveal schedule | Chương 1 không có thread_updates. Nút thắt đã mở được lên lịch cập nhật ở Chương 6. Chương 2 có chi tiết về tủ sổ. Finding 1-1 nói về quyền tiếp cận hoặc cất giữ sổ. Không có căn cứ đồng nhất nó với yêu cầu giải đáp sớm câu hỏi mở về tiếng loa. |
| Tham chiếu Bible | P03.fixed gồm Mai, Ông Tư, ba quy tắc thế giới và ràng buộc thời gian. Đối chiếu điều kiện tiếp cận hồ sơ với P04 trước khi kết luận. |

## Nguyên nhân và xử lý

Bản ghi đã lưu có `unverified=true`. Đối chiếu đúng bản nháp tái hiện việc evidence.anchored từ chối trích dẫn. Có thể xác định lý do **bằng chứng lưu gần đúng nhưng không neo được toàn bộ câu trích**. Việc hiểu sai nhân vật, timeline, quy tắc hoặc lỗi schema vẫn chưa được xác minh vì thiếu raw. Finding giữ High và UNVERIFIED, không tự coi là false positive hoặc chuyển sang vá đoạn.

Bộ xác minh mới phân biệt ID do reviewer trích rõ, ID suy ra từ loại finding và ID ngoài snapshot. Evidence và chapter/stage applicability là dữ kiện riêng. Chỉ bộ kiểm tra tất định có bằng chứng, hoặc phán quyết có thẩm quyền theo luồng kiểm duyệt, mới có thể ghi VERIFIED. Có thể ghi FALSE_POSITIVE, DUPLICATE và NOT_APPLICABLE qua kết luận đã được kiểm tra. Trích dẫn khớp chữ một mình vẫn giữ UNVERIFIED. Lượt replay tiếp theo cần lưu raw và normalized trong runtime riêng, đồng thời kiểm tra đề xuất sửa dựa trên mốc thật trong Outline.
