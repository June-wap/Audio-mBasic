# POV & DUPLICATE SCENE VALIDATION REPORT (Tasks C & D)

- **Branch / Worktree:** `antigravity/wave-semantic-verification` · `D:/ASF-Antigravity-Worktrees/wave-semantic-verification`
- **Architecture Freeze:** Tái sử dụng `Story Bible`, `Chapter Contract` và `gates.py`; **không dựng Story Engine mới**, **không hardcode từ `"tôi"` là lỗi**, **không sửa `local_llm.py`** (Codex-owned).

---

## 1. POV Consistency Audit & Validation (Task C)

- **Thực trạng trên Chương 2 (`43c8f5d3...`):** `P03.fixed.pov = "Ngôi thứ ba giới hạn theo Mai"`, nhưng lời dẫn truyện ngoài dấu ngoặc thoại chứa **`53` lần `"tôi"`** trải trên **`21/30` đoạn** (trong khi chỉ `10` lần `"tôi"` nằm trong lời thoại hợp lệ).
- **Cơ chế đã triển khai (`gates.check_pov_consistency`):**
  - Tách sạch **Narration** khỏi **Dialogue / Quotation / Internal Monologue** (`_strip_quoted_speech()`).
  - Tôn trọng **First-person Bible** (`"ngôi thứ nhất"`) và **Authorized POV transition** (`authorized_transitions`).
  - Chỉ báo lỗi `high` (`U18`) khi Bible là ngôi thứ ba và lời dẫn ngoài thoại trôi sang ngôi thứ nhất có hệ thống (`>= 3` lần trên `>= 2` đoạn).
- **Kiểm thử MOCK (`tests/antigravity/test_chapter2_recovery_qa.py`):**
  - `test_01_pov_drift_in_narration_is_detected`: **PASS**.
  - `test_02_first_person_dialogue_is_allowed_in_third_person_story`: **PASS**.
  - `test_03_authorized_pov_transition_or_first_person_bible_allowed`: **PASS**.

---

## 2. Duplicate Scene Control & Sampling Audit (Task D)

- **Audit `_has_duplicate_scene()` & `U20` (ngưỡng `similarity >= 0,72`):**
  - Nâng cấp thành `gates.classify_duplicate_scenes()` phân biệt rõ:
    - **Phát hiện (Positive):** `EXACT_DUPLICATE` (`sim >= 0,999`, ≥20 từ), `NEAR_DUPLICATE` (`0,85 <= sim < 0,999`, ≥20 từ), `REPEATED_SCENE` (`0,72 <= sim < 0,85`, ≥25 từ).
    - **Miễn trừ (Negative — 0 False Positive):** `INTENTIONAL_REFRAIN` (`< 20` từ), `REPEATED_DIALOGUE` (đoạn thoại mở đầu bằng ngoặc/gạch đầu dòng), `RULE_REMINDER` (*"Quy tắc..."*, *"Điều luật..."*), `FORESHADOWING` (`classify_sentence_modality == "FORESHADOWING"`).
  - **Đo FP / FN trên bộ fixture có nhãn (`test_04_and_05`):** **`FP = 0/4`, `FN = 0/2`**.
  - Không tự động xóa đoạn lặp để tránh phá mạch logic hoặc tụt độ dài dưới `800` đơn vị (ở Chương 2, xóa 8 bản lặp sẽ kéo chương từ `978` xuống `~642` từ `< 800`).
- **Audit cấu hình sampling & repetition penalty trong `backend/app/ai/local_llm.py:274-281`:**
  - Hiện tại chỉ gửi `"temperature": self.temperature` (`0.2`) và `"options": {"num_ctx": self.num_ctx}`.
  - **Không thiết lập `repeat_penalty`, `frequency_penalty` hay `presence_penalty`** → là nguyên nhân trực tiếp khiến Gemma 3 4B ở `temperature=0.2` rơi vào vòng lặp sao chép 5 lần trên Chương 2.
  - **Đề xuất cho Codex Lead (thay đổi đúng 1 thông số, không đổi nhiều thông số cùng lúc):** Thử đặt `repeat_penalty: 1.15` trong `options` của Ollama riêng cho tác vụ viết `P06` trên `gemma3:4b`.
