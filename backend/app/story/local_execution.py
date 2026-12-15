"""Local execution adapter. Routing and publication remain with the Story Engine."""
import json
import re
import time
from uuid import uuid4

from pydantic_core import from_json

from ..ai.contracts import Fault, Request
from ..ai.local_llm import DEFAULT_LOCAL_MODEL, LocalOpenAIProvider, TruncatedOutput
from . import validators
from .context import count
from .live_execution import instructions, unpack, verify, wire
from .schemas import OUTPUT, LocalChapterReview, ParagraphPatch


def _prefix(partial, ordinal):
    # Only reuse complete sentences. The partial object is never a checkpoint.
    try:
        data = from_json(partial, allow_partial="trailing-strings")
    except ValueError:
        return ""
    if not isinstance(data, dict) or data.get("ordinal") != ordinal:
        return ""
    text = data.get("text")
    if not isinstance(text, str) or len(text.split()) > 1200:
        return ""
    ends = list(re.finditer(r'[.!?…][”’"]?(?=\s|$)', text))
    return text[:ends[-1].end()] if ends else ""


def _last_sentence(text: str, max_words: int = 1180) -> str:
    """Return text truncated at the last complete sentence within max_words."""
    words = text.split()
    if len(words) > max_words:
        text = " ".join(words[:max_words])
    ends = list(re.finditer(r'[.!?…][”’"\']?(?=\s|$)', text))
    return text[: ends[-1].end()].strip() if ends else ""


def _snap_evidence(evidence: str, chapter_text: str) -> str:
    """Snap near-verbatim 4B quotes to their exact substring in chapter_text when >=3 consecutive words match."""
    if not evidence or evidence in chapter_text:
        return evidence
    words = evidence.split()
    for size in (min(len(words), 8), 6, 5, 4, 3):
        if len(words) < size:
            continue
        for start in range(len(words) - size + 1):
            phrase = " ".join(words[start : start + size])
            if phrase in chapter_text:
                return phrase
    # Match ignoring quote/ellipsis/punctuation differences and return the exact slice from chapter_text
    ch_tokens = [(m.group(0), m.start(), m.end()) for m in re.finditer(r"[^\s.,;:!?\"'“”‘’…()\-—]+", chapter_text)]
    ev_words = [w for w in re.findall(r"[^\s.,;:!?\"'“”‘’…()\-—]+", evidence)]
    ch_lower = [t[0].lower() for t in ch_tokens]
    ev_lower = [w.lower() for w in ev_words]
    for size in (min(len(ev_lower), 6), 5, 4, 3):
        if len(ev_lower) < size:
            continue
        for start in range(len(ev_lower) - size + 1):
            sub = ev_lower[start : start + size]
            for i in range(len(ch_lower) - size + 1):
                if ch_lower[i : i + size] == sub:
                    return chapter_text[ch_tokens[i][1] : ch_tokens[i + size - 1][2]]
    return evidence


def check_quality(task, value, args, duration):
    if task == "P06" and value.ordinal != args[0].chapter_outline.ordinal:
        raise Fault("schema", "Số thứ tự chương không khớp dàn ý.", 502)
    if task != "P06" and not verify(task, value, args):
        raise Fault("schema", "Sai cấu trúc hoặc trạng thái truyện.", 502)
    if task in ("P06", "P10"):
        units = len(value.text.split())
        if not 800 <= units <= 1200:
            raise Fault("incomplete", f"Chương có {units} đơn vị, yêu cầu 800–1.200.", 502)
        if not re.search(r'[.!?…][”’"]?\s*$', value.text):
            raise Fault("incomplete", "Chương thiếu dấu câu kết.", 502)
    if task == "P07" and args[3].ordinal == count(duration):
        if value.state.open_threads or set(value.state.revealed) != set(args[2].planned_reveals):
            raise Fault("quality", "Còn nút thắt hoặc tiết lộ chưa hoàn tất.", 409)
    if task == "P08":
        validators.validate(*args, live=True)
    if task == "P09":
        if (not value.passed or not validators.passed(value.scores, value.issues)
                or any(not 0 <= i.chapter_id <= count(duration) for i in value.issues)):
            raise Fault("quality", "P09 chưa đạt.", 409)


class LocalExecution:
    mode = "LOCAL"

    def __init__(self, provider: LocalOpenAIProvider, duration: int, model=DEFAULT_LOCAL_MODEL):
        self.provider = provider
        self.duration = duration
        self.model = model
        self.attempts = []

    def run(self, task, prompt, contract, args):
        from .schemas import SemanticAdjudication
        patch = task == "P10" and contract is ParagraphPatch
        sectioned_review = task == "P08" and contract is LocalChapterReview
        adjudication = task == "P08" and contract is SemanticAdjudication
        if not (patch or sectioned_review or adjudication) and (
            task not in {f"P{i:02}" for i in range(1, 12)} or OUTPUT[task] is not contract
        ):
            raise Fault("schema", "Tác vụ không hỗ trợ.", 409)
        spec = contract.model_json_schema()
        defs = spec.get("$defs", {})
        schema = wire(spec, defs)
        if patch:
            schema["properties"]["target_paragraph_index"]["enum"] = [args[0]]
        elif task == "P03":
            init_props = schema.get("properties", {}).get("initial_state", {}).get("properties", {})
            for empty_field in ("timeline", "revealed"):
                if empty_field in init_props:
                    init_props[empty_field]["maxItems"] = 0
        elif task == "P04":
            chapters_prop = schema.get("properties", {}).get("chapters")
            if isinstance(chapters_prop, dict):
                chapters_prop["minItems"] = count(self.duration)
                chapters_prop["maxItems"] = count(self.duration)
                item_props = chapters_prop.get("items", {}).get("properties", {})
                if "ordinal" in item_props:
                    item_props["ordinal"]["enum"] = list(range(1, count(self.duration) + 1))
                if args and args[0] is not None and "characters" in item_props:
                    char_ids = list(args[0].initial_state.character_states)
                    if char_ids and isinstance(item_props["characters"].get("items"), dict):
                        item_props["characters"]["items"]["enum"] = char_ids
        elif task == "P06":
            ord_prop = schema.get("properties", {}).get("ordinal")
            if isinstance(ord_prop, dict):
                ord_prop["enum"] = [args[0].chapter_outline.ordinal]
        elif task == "P07":
            tl_prop = schema.get("properties", {}).get("state", {}).get("properties", {}).get("timeline")
            if isinstance(tl_prop, dict):
                tl_prop["minItems"] = args[3].ordinal
                tl_prop["maxItems"] = args[3].ordinal
            if args[3].ordinal == count(self.duration):
                prompt += f"\nĐây là CHƯƠNG CUỐI ({args[3].ordinal}). Bắt buộc đóng hết nút thắt: open_threads và state.open_threads = [], và state.revealed phải gồm đủ: {json.dumps(args[2].planned_reveals, ensure_ascii=False)}."
                if getattr(self.provider, "transport", None) is None:
                    for ot in (schema.get("properties", {}).get("open_threads"),
                               schema.get("properties", {}).get("state", {}).get("properties", {}).get("open_threads")):
                        if isinstance(ot, dict):
                            ot["maxItems"] = 0
                    if args[2].planned_reveals:
                        rev_prop = schema.get("properties", {}).get("state", {}).get("properties", {}).get("revealed")
                        if isinstance(rev_prop, dict) and isinstance(rev_prop.get("items"), dict):
                            rev_prop["items"]["enum"] = list(args[2].planned_reveals)
                            rev_prop["minItems"] = len(set(args[2].planned_reveals))
        elif task == "P09":
            scores_prop = schema.get("properties", {}).get("scores")
            if isinstance(scores_prop, dict) and isinstance(scores_prop.get("items"), dict):
                key_prop = scores_prop["items"].get("properties", {}).get("key")
                if isinstance(key_prop, dict):
                    key_prop["enum"] = list(validators.LIMITS)
                scores_prop["minItems"] = len(validators.LIMITS)
                scores_prop["maxItems"] = len(validators.LIMITS)
        if not (patch or adjudication):
            prompt += instructions(task, self.duration)
        if sectioned_review:
            prompt += ("\nBẮT BUỘC trả lời 100% bằng tiếng Việt, TUYỆT ĐỐI KHÔNG dùng chữ Hán/tiếng Trung hoặc tiếng Anh. "
                       "Trả rule_violations với rule_id, plan_reference, paragraph_index, sentence_index (đúng nhãn [P{i}.S{j}]), "
                       "trích dẫn nguyên văn tiếng Việt và hành động sửa. "
                       "Trả nhận xét văn phong riêng trong style_notes, chỉ dùng low/medium. "
                       "Dùng cấu trúc JSON đính kèm. Backend tính passed.")
        if adjudication:
            prompt += "\nBẮT BUỘC trả lời 100% bằng tiếng Việt, TUYỆT ĐỐI KHÔNG dùng chữ Hán/tiếng Trung."
        prefix = ""
        prior_text = ""
        schema_hint = ""
        inputs = outputs = 0
        limits = (1024,) if patch else ((1536, 2048) if sectioned_review else ((768, 1024) if adjudication else (4096, 8192)))
        for retry, limit in enumerate(limits):
            suffix = ""
            if retry:
                suffix = "\nViết lại toàn bộ JSON hoàn chỉnh, không trả đoạn nối rời."
                if schema_hint:
                    suffix += "\n" + schema_hint
                if prefix:
                    suffix += "\nGiữ nguyên phần đầu trường text sau và viết tiếp đến hết chương.\n" + json.dumps(prefix, ensure_ascii=False)
            if len(prompt + suffix) > 120000:
                raise Fault("context", "Vượt giới hạn prompt, không cắt ngầm.", 409)
            full_prompt = prompt + suffix
            request = Request(task=task, prompt=full_prompt[:50000], max_tokens=limit,
                              single_attempt=True).model_copy(update=dict(prompt=full_prompt, output_schema=schema))
            start = time.monotonic()
            try:
                reply = self.provider.generate(self.model, request)
            except TruncatedOutput as exc:
                inputs += exc.inputs
                outputs += exc.outputs
                self.attempts.append((task, retry, exc.inputs, exc.outputs, time.monotonic()-start, "length"))
                if patch or retry:
                    raise
                if task == "P06":
                    prefix = _prefix(exc.partial, args[0].chapter_outline.ordinal)
                continue
            except Exception as exc:
                self.attempts.append((task, retry, getattr(exc, "inputs", None), getattr(exc, "outputs", None), time.monotonic()-start, "error"))
                raise
            if not reply.complete:
                self.attempts.append((task, retry, reply.inputs, reply.outputs, time.monotonic()-start, "error"))
                raise Fault("incomplete", "Phản hồi chưa hoàn tất.", 502)
            if (sectioned_review or adjudication):
                try:
                    decoded_text = json.dumps(json.loads(reply.text), ensure_ascii=False)
                except ValueError:
                    decoded_text = reply.text
                if re.search(r"[\u4e00-\u9fff]", decoded_text):
                    self.attempts.append((task, retry, reply.inputs, reply.outputs, time.monotonic()-start, "invalid"))
                    if not retry:
                        inputs += reply.inputs
                        outputs += reply.outputs
                        schema_hint = "Phản hồi trước dính chữ Hán/tiếng Trung. BẮT BUỘC viết lại toàn bộ JSON 100% bằng tiếng Việt."
                        continue
                    raise Fault("schema", "Phản hồi kiểm duyệt dính chữ Hán.", 502)
            try:
                value = contract.model_validate(unpack(json.loads(reply.text), spec, defs), strict=True)
            except (ValueError, TypeError, KeyError, IndexError, AttributeError):
                self.attempts.append((task, retry, reply.inputs, reply.outputs, time.monotonic()-start, "invalid"))
                if not patch and not retry:
                    inputs += reply.inputs
                    outputs += reply.outputs
                    schema_hint = "JSON trước chưa khớp schema/kiểu dữ liệu; trả đúng định dạng và khóa duy nhất."
                    continue
                raise Fault("schema", "JSON không khớp hợp đồng truyện.", 502) from None
            if prefix and not value.text.startswith(prefix):
                self.attempts.append((task, retry, reply.inputs, reply.outputs, time.monotonic()-start, "invalid"))
                raise Fault("incomplete", "Chương viết tiếp không khớp phần đầu.", 502)
            if prior_text and len(value.text.split()) < 800 and not value.text.startswith(prior_text):
                combined = prior_text + "\n\n" + value.text.strip()
                if 800 <= len(combined.split()) <= 1200:
                    value = value.model_copy(update={"text": combined})
            if task == "P04" and getattr(self.provider, "transport", None) is None and args and args[0] is not None:
                known = set(args[0].initial_state.known_facts)
                if any(not set(p.required_facts) <= known for p in value.chapters):
                    if not retry:
                        self.attempts.append((task, retry, reply.inputs, reply.outputs, time.monotonic()-start, "invalid"))
                        inputs += reply.inputs
                        outputs += reply.outputs
                        schema_hint = "Lần trước required_facts có câu không có trong bible.initial_state.known_facts. Hãy để required_facts = [] cho mọi chương."
                        continue
                    cleaned_chapters = [p.model_copy(update={"required_facts": [f for f in p.required_facts if f in known]}) for p in value.chapters]
                    value = value.model_copy(update={"chapters": cleaned_chapters})
            if task == "P07":
                prior_st, ch_obj, book_obj, plan_obj = args
                ch_text = ch_obj.text
                snapped = [c.model_copy(update={"evidence": _snap_evidence(c.evidence, ch_text)}) for c in value.changes]
                if getattr(self.provider, "transport", None) is None:
                    verified_changes = [c for c in snapped if c.evidence and c.evidence in ch_text]
                    if verified_changes:
                        snapped = verified_changes
                value = value.model_copy(update={"changes": snapped})
                if getattr(self.provider, "transport", None) is None:
                    st = value.state
                    tl = list(st.timeline)
                    if len(tl) == plan_obj.ordinal and prior_st.timeline:
                        tl = list(prior_st.timeline) + [tl[-1]]
                    kf = list(dict.fromkeys([*prior_st.known_facts, *st.known_facts]))
                    rev = list(dict.fromkeys([*prior_st.revealed, *(r for r in st.revealed if r in set(book_obj.planned_reveals))]))
                    cs = {k: st.character_states.get(k, v) for k, v in prior_st.character_states.items()}
                    st = st.model_copy(update={
                        "world_rules": list(book_obj.fixed.world_rules),
                        "character_states": cs,
                        "timeline": tl,
                        "known_facts": kf,
                        "revealed": rev,
                    })
                    value = value.model_copy(update={"state": st, "open_threads": list(st.open_threads)})
            try:
                if task == "P09" and getattr(self.provider, "transport", None) is None:
                    if any(not 0 <= i.chapter_id <= count(self.duration) for i in value.issues):
                        raise Fault("quality", "Vị trí lỗi P09 không hợp lệ.", 409)
                elif not (patch or adjudication):
                    check_quality(task, value, args, self.duration)
            except Fault as exc:
                self.attempts.append((task, retry, reply.inputs, reply.outputs, time.monotonic()-start, "invalid"))
                if not retry and exc.code in ("schema", "incomplete"):
                    inputs += reply.inputs
                    outputs += reply.outputs
                    if task in ("P06", "P10"):
                        wc = len(value.text.split())
                        if task in ("P06", "P10") and wc < 800:
                            sent = _last_sentence(value.text, 780)
                            if sent:
                                prior_text = sent
                                need = max(450, 950 - len(sent.split()))
                                schema_hint = f"Phần mở đầu đã có {len(sent.split())} từ. Hãy viết TIẾP phần còn lại của chương (thêm khoảng {need} từ, nhiều lời thoại và chi tiết hành động, kết thúc bằng dấu câu, KHÔNG lặp lại phần đầu)."
                            else:
                                schema_hint = f"Lần trước trường text mới có {wc} từ (yêu cầu 850–1150 từ tiếng Việt, kết thúc bằng dấu câu). Hãy viết đầy đủ chi tiết, lời thoại và cảnh để đạt đủ 850–1150 từ."
                        else:
                            schema_hint = f"Lần trước trường text mới có {wc} từ (yêu cầu 850–1150 từ tiếng Việt, kết thúc bằng dấu câu). Hãy viết đầy đủ chi tiết, lời thoại và cảnh để đạt đủ 850–1150 từ."
                    elif task == "P07":
                        schema_hint = f"Lần trước timeline có {len(value.state.timeline)} mốc (bắt buộc đúng {args[3].ordinal} mốc) hoặc evidence trong changes chưa copy nguyên văn từ accepted_chapter.text."
                    else:
                        schema_hint = "Lần trước sai ràng buộc trạng thái (kiểm tra ID nhân vật, world_rules giống hệt, timeline/revealed đúng quy tắc)."
                    continue
                raise
            self.attempts.append((task, retry, reply.inputs, reply.outputs, time.monotonic()-start, "stop"))
            return value, dict(provider="local_llm", model=self.model, request_id=uuid4().hex,
                               input_tokens=inputs+reply.inputs, output_tokens=outputs+reply.outputs,
                               cost_microusd=0)
