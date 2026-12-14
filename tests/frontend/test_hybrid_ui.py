"""MOCK frontend contract checks. No credentials or inference requests leave the page."""
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def test_hybrid_ui_mock():
    dist = Path("frontend/dist")
    saved = []
    created = []

    def respond(route):
        req = route.request
        path = req.url.removeprefix("http://127.0.0.1:8801/")
        if path.startswith("assets/") or not path:
            return route.fulfill(path=dist / (path or "index.html"))
        assert path.startswith("api/v1/")
        endpoint = path[7:]
        if endpoint == "session":
            return route.fulfill(json=dict(csrf="mock", genres=["Trọng sinh"]))
        if endpoint == "system/rules":
            return route.fulfill(json=dict(genres=["Trọng sinh"], tropes=["Đọc tâm"], rules=[
                dict(id="U01", name="Mở đầu", description="MOCK", mandatory=True, version="1"),
                dict(id="A02", name="Nhịp", description="MOCK", mandatory=False, version="1")]))
        if endpoint == "system/gemini":
            if req.method == "POST":
                assert req.headers["x-csrf"] == "mock"
                saved.append(req.post_data_json)
            return route.fulfill(json=dict(status="FREE_TIER_VERIFIED" if saved else "NOT_CONFIGURED",
                                           expires_at=1700000000 if saved else None, quota={"actual":"UNKNOWN"}))
        if endpoint == "system/contract":
            assert req.post_data_json["disabled"] == ["A02"]
            return route.fulfill(json=dict(versions={"MOCK":"1"}))
        if endpoint == "scripts" and req.method == "POST":
            created.append(req.post_data_json)
            return route.fulfill(json=dict(story_id="abc", title="MOCK", mode="HYBRID", simulation=True,
                stage="P06-02", cursor="mock", chapters=1, queue_state="WAITING_QUOTA", pending_rewrites=[1],
                preset="GEMINI_FREE_ONLY", cost=dict(input_tokens=11, output_tokens=10, cost_microusd=0),
                provenance=[dict(stage="P06-01",provider="local_llm",model="gemma3:4b",timestamp=1000)]))
        if endpoint in ("scripts", "scripts/queue"):
            return route.fulfill(json=[])
        if endpoint == "system/account-status":
            return route.fulfill(json=dict(status="DISCONNECTED",live_enabled=False))
        return route.abort()

    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="msedge", headless=True)
        page = browser.new_page(viewport=dict(width=390, height=844))
        page.route("**/*", respond)
        page.goto("http://127.0.0.1:8801/")
        page.get_by_text("Chế độ & Tài khoản").click()
        expect(page.get_by_label("Tuyến sản xuất")).to_have_value("GPT_GEMINI_FREE")
        expect(page.get_by_label("Khi hết quota")).to_have_value("SMART_HYBRID")
        page.get_by_label("Tuyến sản xuất").select_option("GEMINI_FREE_ONLY")
        for name, value in dict(api_key="MOCK_PLACEHOLDER",project="mock",model="gemini-mock",
                                rpm="1",tpm="100",rpd="2",request_cap="2").items():
            page.locator(f'input[name="{name}"]').fill(value)
        for box in page.locator("form input[type=checkbox]").all():
            box.check()
        page.get_by_text("Lưu xác minh và hạn mức").click()
        expect(page.get_by_text("Gemini Free · FREE_TIER_VERIFIED")).to_be_visible()
        expect(page.locator("input[type=password]")).to_have_value("")
        assert saved[0]["api_key"] == "MOCK_PLACEHOLDER"
        assert page.evaluate("localStorage.length + sessionStorage.length") == 0
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.get_by_text("Tạo kịch bản & Lô").click()
        page.locator("#genre").select_option("Trọng sinh")
        page.get_by_text("Quy tắc sáng tác",exact=False).click()
        expect(page.get_by_label("U01",exact=False)).to_be_disabled()
        page.get_by_label("A02",exact=False).uncheck()
        page.get_by_text("Kiểm tra tổ hợp và xem hợp đồng").click()
        expect(page.get_by_text("Hợp đồng ·",exact=False)).to_be_visible()
        page.get_by_text("Duyệt quota và tạo một truyện").click()
        expect(page.locator("article")).to_contain_text("WAITING_QUOTA")
        assert created[0]["preset"] == "GEMINI_FREE_ONLY"
        assert "api_key" not in created[0]
        page.get_by_text("Nguồn và mức sử dụng theo chương").click()
        expect(page.locator("article")).to_contain_text("local_llm")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        browser.close()
