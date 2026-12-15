# LOCAL CHECKPOINT RESUME REPORT (Tasks F & G)

- **Target Job:** `43c8f5d3fc484fb0b36cb8682975cb1f` (`.runtime/gate_h4_h5_trackb_data/database/asf.sqlite`, giữ nguyên vẹn ngoài Git)
- **Baseline State:** `1/7` chương chấp nhận (Chương 1 `907` từ), `P07-01` đã commit đúng 1 lần (`sha256=24a24a422a8f8e5ec9a00537db7d972db8808e5e3dc1ba780ac35b67eda814bc`), `rewrites=[]` (`0/2`), `job.stage="BLOCKED"` tại `P08-02`.

---

## 1. Kiểm tra 6 điều kiện Checkpoint Resume (Task F)

| Điều kiện | Trạng thái | Bằng chứng |
|---|---|---|
| Snapshot tương thích | **ĐẠT** | `extension_snapshot_hash = 7965cd24bb95dc2fb15c2979db99f6516761bd7ed9910e13eda715951c8ee427` bất biến (`test_10_and_11` PASS). |
| Draft revision hợp lệ | **KHÔNG ĐẠT ĐỂ PATCH CỤC BỘ** | Chương 2 (`978` từ) bị `21/30` đoạn lệch POV + `10/30` đoạn lặp (`42,9%` chương). |
| Story Memory hash hợp lệ | **ĐẠT** | `P07-01` có đúng 1 artifact hợp lệ (`24a24a42...`), không commit lần thứ hai (`test_10_and_11` PASS). |
| Rewrite counter được bảo toàn | **ĐẠT** | `rewrites=[]` (`0/2`), không reset. |
| Provider/model provenance bảo toàn | **ĐẠT** | `gemma3:4b` (`68ceab7e...`) + `qwen2.5:7b-instruct-q4_K_M` (`845dbda0...`). |
| State machine hỗ trợ resume từ `BLOCKED` | **KHÔNG HỖ TRỢ** | `local.py:_advance()` từ chối mọi job ở `stage == "BLOCKED"` bằng `Fault("version", "Checkpoint hết hiệu lực.", 409)` (`test_06_07_08_09` PASS). |

---

## 2. Quyết định dừng (Tuân thủ Section 8 & Section 14)

- **Không chỉnh trực tiếp SQLite** để ép job `43c8f5d3...` thoát `BLOCKED`.
- **Không chạy lặp lại toàn bộ truyện nhiều lần** trên Local 4B/7B vì:
  1. State machine hiện tại không có nhánh resume từ `BLOCKED` về `P06-02` (cần Codex Lead thiết kế CR nếu muốn cho phép tái tạo 1 chương bị `BLOCKED` mà vẫn giữ `P07-01`).
  2. Gemma 3 4B ở Chương 2 lộ rõ giới hạn năng lực (trôi POV 21/30 đoạn + lặp 5× đoạn văn khi `repeat_penalty` chưa cấu hình).
- **Khuyến nghị theo Section 14 (Stop Condition):** Dừng tối ưu thêm Local 4B/7B ở mốc **Gate H4 PASSED (`1/7` chương, `P07-01` committed)**, bàn giao Codex Lead tích hợp nhánh `antigravity/wave-semantic-verification`, và ưu tiên chuyển sang **GPT Manual + Gemini Free Tier** (đã đồng bộ lỗi `P06 incomplete`) khi Owner phê duyệt hồ sơ.
