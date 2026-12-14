import os
import socket
import subprocess
import sys
import time

import httpx
from playwright.sync_api import expect, sync_playwright


def test_script_production(tmp_path):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    base = f"http://127.0.0.1:{port}"
    env = dict(os.environ, ASF_DATA=str(tmp_path), ASF_PORT=str(port), ASF_BROWSER="0")
    proc = subprocess.Popen([sys.executable, "manage.py", "start"], env=env)
    try:
        with httpx.Client(base_url=base, trust_env=False) as client:
            for _ in range(100):
                assert proc.poll() is None
                try:
                    if client.get("/api/v1/session").is_success:
                        break
                except httpx.TransportError:
                    pass
                time.sleep(.2)
            for path in ("audio", "voices", "providers", "automation", "story-live"):
                assert client.get("/api/v1/" + path).status_code == 404
            assert client.post("/api/v1/scripts", json={}).status_code == 403
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel="msedge", headless=True)
            page = browser.new_page(viewport={"width":390, "height":844})
            page.goto(base)
            expect(page.get_by_text("Local Only · $0")).to_be_visible()
            expect(page.locator("header")).to_contain_text("gemma3:4b")
            page.get_by_role("button", name="Tạo truyện mới").click()
            page.get_by_role("button", name="Tạo bản nháp kịch bản").click()
            expect(page.locator("article")).to_contain_text("Giai đoạn: SELECTION")
            assert "Audio" not in page.locator("body").inner_text()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            page.reload()
            page.get_by_role("button", name="Thư viện & Biên tập (1)").click()
            page.locator("aside button").filter(has_text="LOCAL ·").first.click()
            expect(page.get_by_text("Bắt đầu viết")).to_be_visible()
            browser.close()
    finally:
        subprocess.run([sys.executable, "manage.py", "stop"], env=env, check=True)
        assert proc.wait(timeout=20) == 0
