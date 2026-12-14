# Q1 Report — Genre & Trope Rule Architect (Wave 1)

- **Worktree:** `D:/ASF-Antigravity-Worktrees/q1-genre-rules`
- **Branch:** `antigravity/v1.2-q1-genre-rules`
- **Base SHA:** `258924725bfb7567515729013eca5cd0d49e0ccb` (Wave 0)
- **Scope:** OFFLINE / MOCK ONLY · Zero billing · Zero Codex file modifications.

---

## 1. Kiến trúc triển khai

Module `backend/app/story/quality_ext/genre_rules_ext.py` bọc trực tiếp registry bất biến của Codex (`backend/app/story/genre_rules.py` & `genre_rules.json` v1.0.0) mà không sửa bất kỳ file Codex nào:

1. **Strict Pydantic Validation (Zero arbitrary code execution):**
   - `ExtendedRule`, `RuleApplicability`, `RulePack`, `HardConflict`, `ConditionalConstraint`, `SynergyEntry`, `CompatibilityMatrix` đều dùng `ConfigDict(extra="forbid", frozen=True, strict=True)`.
   - Chặn cứng sai phạm ở tầng schema: rubric ngoài Codex `LIMITS`, quy tắc `advisory` mang severity `critical`/`high`, quy tắc `mandatory` mang `defer_to_mandatory`, hoặc thiếu ví dụ đạt/không đạt.
2. **Cross-Registry Integrity:**
   - Xác minh **0 trùng lặp ID** giữa 173 quy tắc Codex và 71 quy tắc Q1 Extension (tổng 244 quy tắc).
   - Xác minh toàn bộ 5 cặp `hard_conflicts` đồng bộ tuyệt đối với `genre_rules.json` của Codex.
   - Xác minh mọi `required_rule_ids` và `recommended_rule_ids` trong `compatibility_matrix.json` đều trỏ tới ID hợp lệ.
3. **Immutable Versioned Snapshot & Wave 0 Adapter:**
   - `resolve_rules(genres, tropes, duration, disabled_advisory=())` gọi `codex_build_contract(...)`, đồng thời giải quyết extension rules + `CompatibilityReport` và trả về `RuleSnapshot` bất biến (`frozen=True`) kèm `snapshot_hash` SHA-256.
   - Hỗ trợ tắt riêng từng quy tắc `advisory` (cả Codex lẫn Extension), đồng thời chặn mọi nỗ lực tắt quy tắc `mandatory`.
   - `RuleSnapshot.to_story_writing_contract(...)` xuất trực tiếp `StoryWritingContractExt` tương thích Wave 0 `contracts.py`.
4. **Token-Efficient Stage & Chapter Selector:**
   - `select_relevant_rules(snapshot, stage, chapter_ordinal, total_chapters, max_rules)` và `render_relevant_rules(...)` chỉ chọn đúng quy tắc khớp `stage` và pha chương (`opening | middle | climax | ending | all`), sắp xếp theo thứ tự ưu tiên `mandatory_deterministic > mandatory_semantic > advisory` và không bao giờ đổ toàn bộ thư viện quy tắc vào một prompt.

---

## 2. Danh sách file đã tạo (Allowed Ownership Only)

- `backend/app/story/quality_ext/data/trope_rule_packs.json` (36 quy tắc cho đủ 8 mô típ)
- `backend/app/story/quality_ext/data/genre_depth_packs.json` (35 quy tắc chuyên sâu cho đủ 9 thể loại; ưu tiên Linh dị/quy tắc +6, Trọng sinh +6, Mạt thế +6)
- `backend/app/story/quality_ext/data/compatibility_matrix.json` (5 hard conflicts đồng bộ Codex, 9 conditional rules, 8 synergies, precedence order)
- `backend/app/story/quality_ext/genre_rules_ext.py`
- `tests/antigravity/test_q1_genre_rules_ext.py`
- `docs/antigravity/GENRE_RULE_CATALOG.md`
- `docs/antigravity/Q1_GENRE_RULE_REPORT.md`

---

## 3. Kết quả kiểm thử (Offline)

Lệnh chạy:
```powershell
& 'D:\Tool Tạo Audio\.venv\Scripts\python.exe' -m pytest tests/antigravity/test_q1_genre_rules_ext.py tests/test_genre_rules.py -v
```

- **Kết quả:** `25 passed, 0 failed` (18 tests Q1 + 7 tests Codex `test_genre_rules.py`).
- Bao phủ: schema validation (10 invalid cases), zero duplicate IDs, đủ số lượng rule theo genre/trope, kiểm tra không nâng style/advisory lên critical/high, hard/conditional conflicts + synergies, immutable snapshot + hash, lọc rule theo stage/chapter + `max_rules` + precedence, tương thích ngược hoàn toàn với `codex_build_contract`, `codex_render_contract` và `StoryWritingContractExt`.

---

## 4. Đề xuất Change Request cho Codex (`CR-Q1-001`)

- **Mã CR:** `CR-Q1-001`
- **Mục tiêu:** Cho phép `backend/app/story/genre_rules.py` (do Codex sở hữu) tùy chọn kích hoạt Q1 Extended Rule Registry thông qua feature flag/adapter mà không phá vỡ API hiện hữu `build_contract()` và `render_contract()`.
- **Phạm vi đề xuất cho Codex xem xét (chưa sửa trong Wave 1):**
  1. Thêm tham số tùy chọn hoặc adapter hook trong `pipeline.py` để lưu `RuleSnapshot.snapshot_hash` và `extension_versions` vào job metadata.
  2. Cho phép `render_contract()` hoặc tầng prompt builder đọc trực tiếp `select_relevant_rules(snapshot, stage, chapter_ordinal, max_rules)` nhằm tối ưu token prompt theo từng pha chương (`opening/middle/climax/ending`).
  3. (Tùy chọn V1.3+) Xem xét cơ chế mở khóa có điều kiện cho 2 cặp `COND_LD_DT` (`Linh dị/quy tắc` + `Đọc tâm`) và `COND_DT_TT` (`Đô thị` + `Tu tiên`) khi bật guardrail cứng đi kèm; hiện tại Q1 vẫn giữ đồng bộ 100% hard block với Codex.
- **Rủi ro & Rollback:** Rủi ro thấp; toàn bộ Q1 sống độc lập trong `quality_ext/`, có thể bật/tắt bằng feature flag mà không ảnh hưởng luồng Codex hiện tại.
