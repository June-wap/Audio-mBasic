# P10 LIVE TARGETED PATCH REPORT (Task F & Gate H3)

- **Nhãn kiểm chứng:** **LABELED EXPERIMENTAL LIVE FIXTURE** (tách biệt hoàn toàn khỏi full story benchmark; không tạo lỗi giả trong bản benchmark chính).
- **Model & Digest:** `qwen2.5:7b-instruct-q4_K_M` · `845dbda0ea48ed749caafd9e6037047aa19acfcfd82e704d7ca97d631a0b697e`
- **Ollama Isolation:** `http://127.0.0.1:11444`, `OLLAMA_NO_CLOUD=1`, `cloud.disabled=true`, `$0`.
- **Trạng thái Gate H3:** **`VERIFIED (PASSED LIVE)`** — chạy thành công 2/2 lần độc lập (`14,94s` và `17,22s`).

---

## 1. Cấu trúc Fixture thử nghiệm có nhãn
- **Nguồn bản nháp:** Bản sao độc lập của bản nháp Chương 1 (`917` từ) trong bộ nhớ thử nghiệm, tiêm đúng 1 câu lỗi timeline có nhãn vào cuối đoạn 2: *"Đột nhiên, hồi hai khóa tên đã ghi ngay trước mắt Mai."* → độ dài trước vá: **`929` đơn vị** (`original_chapter_hash=0b0d3c9acf1f3e37`).
- **Finding đầu vào:** `id="fixture-h3-1"`, `rule_id="U06"`, `severity="high"`, `verification_status="VERIFIED"`.

## 2. Kết quả đo thực tế trên Qwen 7B (`gates.patch_paragraph`)

| Chỉ số | Giá trị thực đo (Gate H3 LIVE) |
|---|---|
| Status | **`ok`** (`0` lỗi, `0` retry) |
| Request count | **1** (`P10`, `ParagraphPatch`) |
| Input / Output tokens | **`530` in / `252` out** (`$0`) |
| Wall-clock time | **`17,22s`** (lượt trước: `14,94s`) |
| Target span | `paragraph_index=2`, `start=69`, `end=844`, `original_span_hash=b4eaa0aa...` |
| Original / Patched chapter length | `929` → **`917` đơn vị** (khớp khung `800–1.200`, đúng độ dài gốc trước khi tiêm câu lỗi) |
| Original / Patched chapter hash | `0b0d3c9acf1f3e37` → **`4dc6870990afc321`** |
| Similarity (`SequenceMatcher`, `autojunk=False`) | **`0,993499`** |
| Echo detection (`rewrite_echo`) | **`False`** (không phải echo) |
| Target finding resolution | **`True`** (xóa sạch câu lỗi *"hồi hai khóa tên..."* khỏi đoạn 2) |
| Unchanged content outside span | **`True`** (bảo toàn 100% byte-for-byte toàn bộ 19 đoạn còn lại) |
| Deterministic revalidation (`mechanical_findings` + length + punctuation) | **`PASSED`** (`0` vi phạm mới) |

## 3. Phân biệt MOCK vs LIVE
- **MOCK (`tests/test_local_patch_validation.py`):** Phủ đủ 9 kịch bản fixture (exact echo, near echo, invalid span, ambiguous span, small patch, new violation, length damage, timeline break, unchanged preservation) — `50/50 PASS`.
- **LIVE (Gate H3):** Xác minh `P10` Targeted Patch trên Qwen 7B hoạt động chính xác, nhanh (`17,22s`, `530` in / `252` out tokens), không echo và bảo toàn 100% văn bản ngoài đoạn đích. *(Lưu ý: Chưa tuyên bố tiết kiệm token trên full story benchmark vì Gate H4 dừng tại `P08` trước khi gọi `P10`.)*
