# GEMINI FREE 30M LIVE ACCEPTANCE REPORT — BIÊN BẢN CHUÔNG THỨ BA

- **Tested SHA:** `fa39e1e1f087e3bb10fe2a8e38d6b213c8575922` (`codex/integration-v12-script-only`)
- **Windows CI Gate:** Run [`49442030155`](https://github.com/June-wap/Audio-mBasic/actions/runs/49442030155) (`ASF checks`) — **`SUCCESS`** (xác minh PASS trước khi gửi bất kỳ request Gemini nào).
- **Mode / Routing:** `HYBRID` · `preset=GPT_MANUAL_GEMINI_FREE` · `production_mode=QUALITY_FIRST` (khóa cứng không fallback Local, không paid fallback).
- **Story / Job ID:** `d0fd6761475a4778b0a74a227cc77099` / `2a3a43478bff4efc8681d13962ac0c7f`
- **Profile & Model:** `profile_id=5fc88f1a3db14c4e892b8bd776937420`, `project=gen-lang-client-0176379389`, `model=gemini-3.1-flash-lite` (live discovery `OK`), `request_cap=32`, `rpm=15`, `tpm=250000`, `rpd=500`.
- **Planning Snapshot (0 LLM calls):** `docs/benchmarks/hybrid_manual_30m_plan.json` (`SHA-256: d96d6e5a...`), `extension_snapshot_hash: 7965cd24bb95dc2fb15c2979db99f6516761bd7ed9910e13eda715951c8ee427`.
- **Kết quả cuối:** **`BLOCKED`** tại `P08-01` (**`0/7` chương được chấp nhận**, `P07-01` chưa commit, `P10` chưa gọi, `Final QC` chưa đạt, không auto-approval, không xuất ZIP chính thức).

---

## 1. Số liệu thực tế (LIVE Gemini Free Tier)

| Chỉ số | Giá trị đo được |
|---|---|
| `P01–P05` + `CONTEXT-01` | **PASS** (`0` LLM calls, `0,50s`, manual import + preflight) |
| `P06-01` (attempt 1 & 2) | `FAULT schema` (*"Số thứ tự chương không khớp dàn ý"*): `1.990 in / 1.085 out` (`7,20s`) và `1.990 in / 1.147 out` (`7,53s`) |
| `P06-01` (attempt 3) | **PASS** (`1.990 in / 1.267 out`, `6,84s`) — bản nháp **`863` đơn vị khoảng trắng**, `3.744` ký tự, **`1` đoạn văn gộp** (không xuống dòng `\n\n`), đúng ngôi thứ ba giới hạn theo Mai, đúng hồi chuông thứ nhất, **0 lặp đoạn**, **0 lệch POV** |
| `P08-01` (Gemini review) | `WAITING_GEMINI_REWRITE` → **`BLOCKED`** (`2.789 in / 319 out`, `8,38s`, `2` findings) |
| Tổng request (story `d0fd6761...`) | **`6/32`** (`2` model discovery + `3` `P06-01` + `1` `P08-01`); cộng `1` discovery pre-check `verify-fa39e1e` = `7` request mới (`10/500` RPD tính cả `3` rows cũ từ `bb63dde`) |
| Tổng tokens (story `d0fd6761...`) | **`8.759` input / `3.818` output / `thinking=null`** |
| Tổng thời gian LLM (4 calls) | **`29,95s`** |
| `rewrites` / `P10` calls | **`0`** (`NOT_EXERCISED`) |
| `P07` Story Memory commits | **`0`** (không commit chương bị từ chối) |
| `cost_microusd` (local ledger) | `0` *(Lưu ý: không suy ra zero billing chỉ từ `cost_microusd=0`; billing thực cần đối chiếu trực tiếp trên Google Cloud Console project `gen-lang-client-0176379389`)* |

---

## 2. Phân tích Findings & Root Cause khiến `P08-01` dừng `BLOCKED`

| Finding ID | Severity | Rule (Gốc → Map) | Verification Status | Bằng chứng & Phân loại |
|---|---|---|---|---|
| `1-0` | `high` | `!U08` → `U04` (`inferred`) | `UNVERIFIED` (`semantic_verification_needed`) | `evidence_present=True` (`exact`). Trích câu *"Tiếng loa lại vang lên... như thể nó đang phát ra từ ngay trong góc buồng phà nơi cô đứng"*. Reviewer hiểu nhầm phép so sánh cảm giác (`"như thể"`) thành *"loa hiện hình vật lý"* → nghi vấn **FALSE_POSITIVE ngữ nghĩa** nhưng chưa được adjudicate. |
| `1-1` | `medium` | `!C02` → `U04` (`inferred`) | `UNVERIFIED` (`semantic_verification_needed`) | `evidence_present=True` (`exact`). Ghi nhận giả định của Mai về chìa khóa trong tủ sắt (không chặn ở mức `medium`). |

### Ba nguyên nhân gốc rễ xác định từ bằng chứng LIVE
1. **`CR-GEM-01` (Critical — Nguyên nhân trực tiếp gây `BLOCKED`):** `backend/app/story/local.py:317` hiện giới hạn `if needs_rewrite and executor.mode == "LOCAL": gates.adjudicate_findings(...)`. Tuyến `HYBRID` (`gemini_free`) **không chạy Bounded Semantic Adjudication**, nên mọi finding `high` có `verification_status="UNVERIFIED"` đều khóa thẳng sang `BLOCKED` mà không xác minh ngữ nghĩa và không mở đường sang `P10`.
2. **`CR-GEM-02` (High — Parse rule ID):** Gemini chèn tiền tố `!` trước mã luật (`!U08`, `!C02`) trong `required_action`, khiến bộ parse không nhận diện được rule ID gốc và fallback về `U04` (`inferred`).
3. **`CR-GEM-03` (Medium — `P06` ordinal & paragraph formatting trên `gemini-3.1-flash-lite`):**
   - `gemini-3.1-flash-lite` trả sai `ordinal` 2/3 lần ở `P06-01` dù đã có hướng dẫn.
   - Bản nháp đạt `863` từ bị gộp thành **1 đoạn duy nhất (`1` paragraph, không có `\n\n`)**, làm giảm hiệu quả `P10` paragraph patch (vì 1 đoạn = toàn chương).

---

## 3. Đối chứng Local Hybrid vs Gemini Free (Ghi rõ khác biệt)

| Hạng mục | Local Hybrid (`43c8f5d3...`, Gemma 4B + Qwen 7B) | Gemini Free (`d0fd6761...`, `gemini-3.1-flash-lite`) |
|---|---|---|
| Accepted chapters | `1/7` (`P07-01` committed, `BLOCKED` ở `P08-02`) | `0/7` (`BLOCKED` ở `P08-01` do thiếu adjudication cho `HYBRID`) |
| Chương 1 length / tốc độ viết | `907` từ (~`42s` trên GPU) | `863` từ (`6,84s` trên lượt đạt; tổng `21,57s` gồm 2 lượt sai `ordinal`) |
| Chất lượng Chương 1 | Đạt qua P08 + Adjudication | Đúng POV, 0 lặp đoạn, 1 đoạn gộp không tách `\n\n` |
| P08 review latency | `~62–76s` (Qwen 7B) | `8,38s` (`gemini-3.1-flash-lite`) |
| Semantic Adjudication | Có (`executor.mode == "LOCAL"`) | **Chưa bật** (`local.py:317`) |
| Request / Tokens | `4` req Ch1 + Ch2 (Local `$0`) | `6` req (`8.759` in / `3.818` out, `10/500` RPD) |
| Final QC / Production Ready | Chưa đạt (`BLOCKED`) | Chưa đạt (`BLOCKED`) |

---

## 4. Trạng thái & Bước tiếp theo
- **Checkpoint bảo toàn:** `.runtime/gemini_30m_fa39e1e/database/asf.sqlite` (`story_id=d0fd6761475a4778b0a74a227cc77099`, `stage=BLOCKED`, không chỉnh DB).
- **Trạng thái nghiệm thu V1.2:** Vẫn **`BLOCKED` — CHƯA ĐẠT PRODUCTION READY**.
- **Đề xuất trước lượt benchmark đối chứng kế tiếp:** Vá gọn 3 lỗi kỹ thuật xác định từ bằng chứng LIVE (`CR-GEM-01` bật bounded `adjudicate_findings` cho `HYBRID`, `CR-GEM-02` hỗ trợ trích rule ID có tiền tố `!` như `!U08`/`!C02`, `CR-GEM-03` siết ràng buộc `ordinal` & tách đoạn `\n\n` trong prompt/schema P06), chạy full regression + Windows CI, sau đó xin Owner duyệt 1 lượt đối chứng mới.
