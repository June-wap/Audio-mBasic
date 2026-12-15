# Gemini Free 30 phút · Run 2 · 15/12/2026

**Dừng tại P07-01, 0/7 chương có Story Memory.** Chưa tới P09 hoặc bước duyệt cuối. Không tự duyệt, không ZIP, không đổi mã ứng dụng hay Quality Gate.

## Điều kiện đối chứng

- HEAD `017aa9f9f0f6c81ef6454ccad95ab76cec2fa1c2`, lúc 10:43–10:45 (+07). Story `39675dd1b0fb47aa840a432e702508ea`, job `a1f832647a0149a48da7ece155da1596`.
- Hồ sơ mới `11e3c0b69c7d465589e30d7670366ec6` dùng lại key từ Windows Credential Manager và project của Run 1. Xác minh chữ ký, hạn và xác nhận của Owner trước khi chạy. Model `gemini-3.1-flash-lite`, GPT_MANUAL_GEMINI_FREE, QUALITY_FIRST, 32 request, 15 RPM, 250.000 TPM, 500 RPD. Không fallback.
- Kế hoạch *Biên bản chuông thứ ba* khớp từng trường P01–P05 của Run 1. SHA-256 `d96d6e5a5004df32837f5c8c105887993f899e6fd36dd0b3c021999dae53758a`. Giữ nguyên writing contract, snapshot `7965cd24bb95dc2fb15c2979db99f6516761bd7ed9910e13eda715951c8ee427`.
- Dữ liệu ở `.runtime/gemini_30m_017aa9f`. Sổ quota riêng kế thừa 10 dòng từ Run 1 bằng SQLite backup. Khi đối chiếu về sau cần tính cả 13 request mới và tránh đếm trùng 10 dòng cũ.

## Kết quả LIVE

| Bước | Request | Input | Output | Kết quả |
|---|---:|---:|---:|---|
| Tra model | 3 | — | — | Ba phiên tiến trình trên cùng story |
| SELECTION tới CONTEXT-01 | 0 | 0 | 0 | Đạt |
| P06-01 | 2 | 4.074 | 2.489 | Lần đầu incomplete. Lần hai đúng ordinal, 846 đơn vị, 4 đoạn. Qua ngưỡng 800–1.200 nhưng chưa đạt yêu cầu prompt 6–8 đoạn và tối thiểu 850 đơn vị |
| P08-01 | 2 | 3.709 | 453 | Review gốc passed=false, 1 High và 1 Medium. Sau phân xử, pipeline chuyển sang P07 |
| P07-01 | 6 | 12.780 | 4.814 | Cả 6 lần bị từ chối schema, không commit |
| Tổng | 13 | 20.563 | 7.756 | Thinking không được báo |

CR-GEM-01 đã kích hoạt phân xử HYBRID trên Gemini thật. Không có bản ghi riêng của phán quyết cuối nên chưa xác nhận được lý do gỡ High. Cùng model làm cả hai lượt. Kiểm tra lại bằng mã hiện tại trên kết quả P08 lưu sẵn nhận đúng C03 từ !C03/!U07 và LD03 từ !LD03 (CR-GEM-02). Medium thiếu căn cứ khớp văn bản. CR-GEM-03 mới đạt một phần. Chưa thử P10.

Ba lần P07 đầu chỉ lưu lỗi schema chung. Ba lần sau quan sát trực tiếp các điều kiện kiểm tra trên phản hồi trước khi backend loại bỏ. Lần 4–6 đều có conflicts và vi phạm điều kiện prior.revealed ⊆ state.revealed ⊆ book.planned_reveals. Lần 6 còn thiếu trích dẫn hợp lệ. Không suy diễn nguyên nhân chi tiết của ba lần đầu. Cần kiểm tra đầu vào P07 có cung cấp đủ kế hoạch tiết lộ và quy tắc sao chép bằng chứng trước lượt mới.

Tự dừng sau sáu lỗi cùng bước. Không có giới hạn sáu lần trong Quality Gate. Còn 19 request, vừa đủ về lý thuyết cho một P07 và sáu chương × ba bước nếu mọi lượt đều đạt và không cần tra model. Checkpoint thực tế là P07-01, queue IDLE, integrity_check ok. Trường jobs.status mặc định WAITING_APPROVAL từ lúc tạo job manual. Chưa có màn duyệt cuối, P09 hay Final QC. Không chuyển phase.

## Sai lệch số liệu

Bảng usage chỉ ghi 9 lượt, 17.728 input và 7.443 output. Thiếu lượt review P08 đầu 2.835 input và 313 output. Trong backend/app/ai/hybrid.py, run đặt lại router.attributed khi tiếp tục phân xử. Dùng sổ gemini_free_usage để tính đủ 10 lượt suy luận. Chi phí cục bộ 0 microusd, billing tắt theo Owner, chưa đối chiếu hóa đơn Google.

## Kiểm thử cục bộ

HEAD 017aa9f · npm run build PASS. Playwright V1.2 đạt 2/2 (Script Only và Hybrid MOCK). Full pytest đạt 564/564 trong 892,86 giây, một cảnh báo Starlette về httpx trong TestClient. Benchmark Gemini LIVE dừng tại P07-01, 0/7 chương commit, 13/32 request.
