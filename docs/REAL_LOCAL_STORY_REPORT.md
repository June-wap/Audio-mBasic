# Truyện LOCAL 30 phút · Wave 1 · 14/12/2026

**BLOCKED_NEEDS_OWNER_ACTION** trên nguồn `63d78e2f112981a885839043f8145588a88aea20`. Chỉ kiểm tra LIVE bằng GET. [JSON tại thời điểm đo](benchmarks/local_llm/real_story_30.json).

## Kiểm tra trực tiếp

- `ollama.exe` PID 12864 lắng nghe duy nhất tại 127.0.0.1:11434. `/api/ps` trống. `/api/tags` có đúng một gemma3:4b Q4_K_M, digest khớp toàn bộ 64 ký tự đã ghim, không có trường remote.
- `/api/status` trả `{"cloud":{"disabled":false,"source":"none"}}`. Dừng trước prompt. Không sinh truyện, tải model, dùng hạn mức, đổi cấu hình, đóng hay mở máy chủ. Chưa có số đo hiệu năng hoặc bản xuất thật.
- Cần Owner tắt Cloud cho tiến trình Ollama bằng `OLLAMA_NO_CLOUD=1` rồi khởi động lại khi máy chủ rảnh theo mục 9 của [báo cáo PoC](LOCAL_LLM_POC_REPORT.md). Chỉ tiếp tục khi máy chủ xác nhận `cloud.disabled=true`. Việc đặt biến cho riêng CLI đo không thay đổi máy chủ đang chạy.

## Thay đổi và kiểm thử

- Thêm CLI đo, bộ kiểm thử riêng và JSON kiểm tra máy. Đường LOCAL hiện có đi từ `frontend/src/script.tsx` qua `/api/v1/scripts/{sid}/advance` trong `script_api.py` đến `story.local.advance` và LocalExecution. Đối chiếu mã nguồn, chưa xác minh UI với inference thật.
- `.venv/Scripts/python.exe -m pytest -q tests/test_benchmark_local_story.py tests/test_local_gateway.py tests/test_local_llm.py tests/test_script_local.py` đạt 36/36 trong 9,28 giây. Một cảnh báo Starlette TestClient. Có kiểm tra lease đa tiến trình, thu hồi sau crash, chặn Cloud trước prompt, phản hồi cắt, JSON sai, checkpoint và duyệt đúng phiên bản. Transport sinh truyện là **MOCK**. Chưa đo gián đoạn giữa lúc sinh thật.
- Build, Playwright và hồi quy toàn bộ thuộc đợt tích hợp cuối.

## Bàn giao

1. Chạy `.venv/Scripts/python.exe benchmark_local_story.py` từ gốc repo. Mặc định chỉ kiểm tra, in JSON, mã thoát 1 khi bị chặn. Không ghi DB.
2. Chỉ sau khi Lead mở Wave 3, preflight đạt và GPU rảnh, dùng thêm `--run-one`. Mặc định dùng chung lease với runtime `data/automation/gpu_lease.sqlite`. Khi có nhiều worker hoặc thư mục dữ liệu khác, đặt cùng đường dẫn tuyệt đối `ASF_GPU_LEASE_DB` cho tất cả. Không chạy đồng thời với hồi quy hoặc workload GPU khác.
3. DB, workspace và `benchmark.json` ở `.runtime/local-story-30` ngoài Git. Khóa tạo cố định để chạy lại tiếp tục cùng một truyện. Tối đa 64 bước mỗi lượt. Dừng khi lỗi hoặc WAITING_APPROVAL. Owner mở UI với `ASF_DATA` trỏ đến thư mục này và cùng lease để đọc, duyệt đúng phiên bản. Sau khi duyệt, chạy lại để hoàn tất P13 và kiểm checksum ZIP. Không tự duyệt.
4. Token, retry, rewrite thành công và tốc độ tổng token xuất trên tổng giây gọi được cộng dồn từ usage. Thời gian và đỉnh bộ nhớ chỉ tính lượt gọi CLI hiện tại. RAM toàn máy và VRAM model do Ollama báo được lấy mẫu mỗi giây, có thể bỏ lỡ đỉnh. Thiếu mẫu thì bỏ trường. TTFT để null vì provider trả JSON không streaming. Thời lượng đọc ước tính 230 đơn vị khoảng trắng/phút. Chưa mở 45/60 phút hoặc batch.
