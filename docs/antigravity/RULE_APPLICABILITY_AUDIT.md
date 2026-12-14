# RULE APPLICABILITY & CONTEXT OPTIMIZATION AUDIT (Tasks B, D & E)

- **Tested Base SHA:** `3f3f4877057c2dd20c11b89f89e731b295e10afd`
- **Branch:** `antigravity/wave-semantic-verification`
- **Snapshot bất biến:** `extension_snapshot_hash = 7965cd24bb95dc2fb15c2979db99f6516761bd7ed9910e13eda715951c8ee427` (không đổi trọng số QC, không sửa snapshot giữa benchmark, không thêm rule đặc thù truyện).

---

## 1. Audit 4 quy tắc trọng tâm (Task B)

| Rule ID | Loại / Phạm vi | Định nghĩa thực tế | Phân tích áp dụng & Sai sót trên LIVE |
|---|---|---|---|
| `LD13` | Genre (`Linh dị/quy tắc`), `mandatory`, `high`, `P03/P06/P08/P09/P10` | *Không hồi sinh khi chưa có cơ chế* (`negative_examples: ["Người mất trở lại vô cớ"]`) | Chỉ áp dụng cho **hồi sinh nhân vật**. Áp cho loa/thiết bị (`Task E`: *"Loa này không phải loa thông thường"*) hoặc mô tả tủ sổ (`Gate H1`: `1-1`) là **`NOT_APPLICABLE`**. |
| `U09` | Universal, `mandatory`, `high`, `P04/P06/P08/P09/P10`, `rubric=pacing` | *Mỗi cảnh đổi hiểu biết hoặc tình thế* | Áp dụng mọi chương, nhưng Chương 1 đã đổi hiểu biết của Mai (nghe tên mình ở ca cũ + phát hiện lệch sổ). Đòi Mai mở tủ ở Chương 1 trái `P04` Chương 2. |
| `GD_LD_01` | Extension `1.2.0` (`Linh dị/quy tắc`), `mandatory`, `critical`, `chapter_scope=all`, `deterministic` | *Quy tắc cấm kỵ đã công bố không được tự ý đổi nội dung hoặc mất hiệu lực giữa chừng nếu không có ngoại lệ đã gieo* | Chỉ áp dụng khi **một điều luật đã thiết lập bị thay đổi/mất hiệu lực giữa chừng**. Loa phát ca cũ ở Chương 1 là tiền đề khởi phát, không phải đổi luật → **`DISPROVED`** (đã xác nhận LIVE ở Gate H1). |
| `GD_LD_02` | Extension `1.2.0` (`Linh dị/quy tắc`), `mandatory`, `high`, **`chapter_scope=middle`** | *Nếu có hai điều luật mâu thuẫn nhau, phải có tầng nghĩa hợp lý hoặc dấu hiệu nhận diện bản nội quy giả mạo* | **Không áp dụng ở Chương 1 (`opening`).** Trước đây `render_contract` vẫn bơm vào `P08` Chương 1 gây `rule_scope_mismatch` ở Task G; sau bản vá Task D đã loại sạch khỏi `P08` Chương 1. |

---

## 2. Đo lường Rule Context Optimization trong `P08` (Task D)

- **Phân loại rule trong contract `Linh dị/quy tắc` (30 phút, 7 chương):**
  - Base (`43` rules): `universal=20`, `genre=15`, `audio=4`, `character_world=3`, `structure=1`.
  - Extension (`6` rules): `chapter_scope=all` (`2`: `GD_LD_01`, `GD_LD_05`), `chapter_scope=middle` (`3`: `GD_LD_02`, `GD_LD_03`, `GD_LD_04`), `chapter_scope=climax` (`1`: `GD_LD_06`).
- **Tối ưu tại `genre_rules.render_contract(contract, "P08", args)`:**
  - Lọc bỏ `ending` rules khi `ordinal != ending`, bỏ `hook` rules khi `ordinal != 1`, và lọc bỏ các dòng extension có `_applies(..., "P08", ordinal) is False` (loại `4/6` extension rules ngoài phạm vi khỏi Chương 1, giữ nguyên 100% mandatory rules hợp lệ).
  - **Đo token thực tế trước/sau trên Qwen 7B:**
    - Bản nháp 864 từ: `3.278` → **`3.191`** input tokens (`-87` tokens; thời gian `75,83s` → `50,80s`).
    - Bản nháp 917 từ: `3.413` → **`3.326`** input tokens (`-87` tokens; thời gian `73,91s` → `43,78s`; hết lỗi `GD_LD_02` `rule_scope_mismatch`).

---

## 3. Generic Timeline Semantics (Task E · `QA-WAVE-02`)

- Bổ sung `gates.classify_sentence_modality(sentence)` phân loại câu trần thuật thành `EVENT`, `FORESHADOWING`, `PREDICTION`, `REVEAL`, `MEMORY`, `CHARACTER_KNOWLEDGE` dựa hoàn toàn trên cấu trúc ngôn ngữ tiếng Việt tổng quát (**0 hardcode tên truyện, hồi chuông hay nhân vật**).
- `gates.mechanical_findings()` sử dụng bộ phân loại này để loại trừ `PREDICTION`, `FORESHADOWING`, `MEMORY` khỏi nhóm sự kiện đã thực sự xảy ra, giữ chặt phát hiện `EVENT` xảy ra trước lịch `P04`.
- Đã kiểm thử bằng `tests/antigravity/test_wave_semantic_verification.py` (positive/negative đa thể loại `Linh dị/quy tắc` & `Trọng sinh`, `50/50 PASS` cùng bộ test Codex).
