# Prompt cho Antigravity · Test Local một truyện 30 phút

Bạn là agent QA và tích hợp của AI Story Factory V1.2 SCRIPT ONLY. Tạo và chạy **một** bản test Local cho **Biên bản chuông thứ ba** trong worktree riêng. Đọc AGENTS.md, tài liệu nguồn và docs/CODEX_ANTIGRAVITY_COORDINATION.md. Xác minh SHA thực tế trước khi chạy. Ưu tiên commit Codex có tính năng nhập kế hoạch Local. Nếu thiếu commit đó, ghi blocker hoặc triển khai adapter nhập P01–P05 dùng các schema và checkpoint hiện có trên nhánh riêng. Đừng yêu cầu LLM sáng tạo lại P01–P05.

## Điều kiện chạy

- Dùng kế hoạch tại `docs/benchmarks/hybrid_manual_30m_plan.json` và `docs/benchmarks/HYBRID_MANUAL_30M_PLAN.md`. Linh dị/quy tắc, 30 phút, 7 chương, mục tiêu khoảng 6.900 đơn vị khoảng trắng. Giữ Bible, nhân vật, Outline, Writing Contract, manh mối và payoff. Chỉ Local thực thi các bước AI sau giai đoạn nhập kế hoạch.
- Dùng riêng model **gemma3:4b** đã có và đối chiếu digest với `LOCAL_DIGESTS`. Khởi động một tiến trình Ollama chỉ nghe trên `127.0.0.1` ở cổng trống. Đặt `OLLAMA_NO_CLOUD=1`, kiểm tra `/api/status` trả `cloud.disabled=true` trước khi suy luận và ghi bằng chứng. Với adapter hỗ trợ biến `ASF_SCRIPT_OLLAMA_URL`, trỏ URL vào đúng tiến trình đó. Nếu thiếu model, sai digest hoặc chưa tắt Cloud, ghi blocker và dừng. Giữ nguyên Ollama mặc định của Owner.
- Dùng `ASF_DATA` riêng trong worktree và chạy migration trên dữ liệu cô lập. Đảm bảo phiên, cổng, DB, output, GPU lease không đụng lượt chạy khác. Không mở Gemini, GPT API, Ollama Cloud, billing, tải model hoặc dùng khóa. Không chạy batch, TTS, Audio hay Video.
- Baseline Gemini đã lưu ở checkpoint P06-01 sau hai phản hồi bị validator từ chối. Đối chứng cũ dùng 3/26 request, 3.700 token vào và 2.538 token ra, 0 chương được chấp nhận. Giữ nguyên DB và checkpoint đó. Bản Local là một lượt đối chứng riêng cho cùng kế hoạch.

## Thực thi và đo

1. Kiểm tra import và preflight rồi tạo đúng một job Local. Ghi SHA, preset, phiên bản rule pack, hash của kế hoạch và Writing Contract, đường dẫn DB tương đối, model digest và thời điểm bắt đầu.
2. Chạy pipeline có checkpoint. Lưu số lượt theo stage, số input/output token có usage, thời gian thực, peak RAM/VRAM và retry. Khi P06 bị lỗi, phân biệt rõ ordinal, độ dài ngoài 800–1.200 đơn vị, câu kết, schema hoặc timeout. Báo số đo và mã lỗi, không đưa nguyên chương hay khóa vào log. Giữ checkpoint và dừng khi blocker lặp lại.
3. Khi có chương, kiểm tra ID nhân vật, timeline, nguyên nhân và hậu quả, dấu hiệu trước cú lật, consistency, phong cách kể và kết thúc có payoff. Ghi finding theo ID quy tắc, chương, bằng chứng cục bộ, mức độ và trạng thái xác minh. Giữ tối đa hai vòng sửa và ngưỡng QC ≥85. Không đọc chữ P09 như kết luận của người đọc.
4. Nếu đạt QC, dừng ở **WAITING_APPROVAL** để Codex và Owner đọc bản nháp. Nếu chưa đạt, báo checkpoint và lý do. Giữ mọi bản nháp ở output cục bộ và để quyền duyệt xuất cho Owner. Không tạo ZIP chính thức.
5. Chạy pytest liên quan, frontend build và Playwright trước bàn giao nếu có sửa mã. Ghi kết quả thực tế, thời gian, giới hạn kiểm chứng và ca còn lỗi. Phân biệt test MOCK với lượt chạy Gemma thật.

## Bàn giao

Ghi kết quả vào `docs/antigravity/LOCAL_BENCHMARK_HANDOFF_TO_CODEX.md` trên nhánh Antigravity riêng. Dùng bảng so sánh Local với Gemini gồm số chương, độ dài, token, request theo stage, thời gian, RAM/VRAM, lỗi P06, QC và trạng thái duyệt. Ghi UNKNOWN nếu không đo được. Không đưa DB, dữ liệu riêng, toàn văn chương, log nhạy cảm, model weights hoặc khóa vào Git. Codex giữ quyền tích hợp và Owner giữ quyền nghiệm thu. Không merge main hoặc tự push.
