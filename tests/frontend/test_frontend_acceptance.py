import os
import sys
import socket
import subprocess
import time
from pathlib import Path

import httpx
import pytest
from playwright.sync_api import expect, sync_playwright

SCREENSHOT_DIR = Path("test-results/legacy/screenshots")


@pytest.fixture(scope="module")
def studio_server(legacy_ui,tmp_path_factory):
    data_dir = tmp_path_factory.mktemp("asf_fe_acceptance")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = str(sock.getsockname()[1])
    env = dict(
        os.environ,
        ASF_PORT=port,
        ASF_BROWSER="0",
        ASF_DATA=str(data_dir),
    )
    url = f"http://127.0.0.1:{port}"
    proc = subprocess.Popen([sys.executable, "tests/legacy_launcher.py"], env=env)
    try:
        with httpx.Client(trust_env=False) as client:
            for _ in range(90):
                assert proc.poll() is None, "Backend process exited prematurely"
                try:
                    if client.get(url).is_success:
                        break
                except httpx.TransportError:
                    pass
                time.sleep(0.2)
            else:
                raise AssertionError("LocalWeb server did not start in time")
        yield url
    finally:
        subprocess.run([sys.executable, "manage.py", "stop"], env=env, check=True)
        assert proc.wait(timeout=15) == 0


def _launch_page(pw, viewport=(1440, 900)):
    browser = pw.chromium.launch(channel="msedge", headless=True)
    page = browser.new_page(viewport={"width": viewport[0], "height": viewport[1]})
    errors: list[str] = []
    failed_assets: list[str] = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on(
        "response",
        lambda r: failed_assets.append(f"{r.status} {r.url}")
        if r.status >= 400 and "/api/v1/" not in r.url
        else None,
    )
    return browser, page, errors, failed_assets


def test_fe_t01_t08_t10_t12_startup_responsive_scheduler_scope(studio_server):
    """FE-T01, FE-T08, FE-T10, FE-T12 + Visual QA screenshots."""
    SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        browser, page, errors, failed_assets = _launch_page(pw, (1440, 900))
        page.goto(studio_server)
        expect(page.get_by_text("Phòng sản xuất AI Story Factory")).to_be_visible(timeout=8000)
        expect(page.get_by_text("Backend trực tuyến")).to_be_visible(timeout=8000)

        # FE-T12: Audio-Only scope (no video menu / MP4 / aspect ratio)
        nav_text = page.locator("aside[aria-label='Điều hướng chính']").inner_text()
        for forbidden in ("Video", "16:9", "9:16", "MP4", "Render video"):
            assert forbidden.lower() not in nav_text.lower(), f"Forbidden video term found: {forbidden}"

        page.screenshot(path=str(SCREENSHOT_DIR / "01_dashboard_light.png"), full_page=True)

        # FE-T08: Scheduler connected to real /api/v1/automation/schedules (create -> pause -> resume -> cancel)
        page.get_by_role("button", name="Lịch tự động", exact=True).click()
        expect(page.get_by_text("Lịch sản xuất tự động")).to_be_visible()
        expect(page.locator("input[name='timezone']")).to_have_value("Asia/Ho_Chi_Minh")
        page.locator("input[name='name']").fill("Lịch QA V1.1")
        page.get_by_role("button", name="Tạo lịch tự động", exact=True).click()
        expect(page.get_by_text("Lịch QA V1.1", exact=True)).to_be_visible(timeout=8000)
        page.get_by_role("button", name="Tạm dừng", exact=True).first.click()
        expect(page.get_by_text("PAUSED", exact=True).first).to_be_visible(timeout=6000)
        page.get_by_role("button", name="Tiếp tục", exact=True).first.click()
        expect(page.get_by_text("ACTIVE", exact=True).first).to_be_visible(timeout=6000)
        page.get_by_role("button", name="Hủy lịch", exact=True).first.click()
        expect(page.get_by_text("CANCELLED", exact=True).first).to_be_visible(timeout=6000)
        assert page.evaluate("localStorage.length") == 0
        page.screenshot(path=str(SCREENSHOT_DIR / "07_scheduler.png"), full_page=True)

        # Capture Cost, Settings, and Dark Mode screenshots
        page.get_by_role("button", name="Chi phí & Ngân sách", exact=True).click()
        expect(page.get_by_text("Chi phí & Ngân sách sản xuất")).to_be_visible()
        page.screenshot(path=str(SCREENSHOT_DIR / "09_costs.png"), full_page=True)

        page.get_by_role("button", name="Cài đặt", exact=True).click()
        expect(page.get_by_text("Cài đặt & Quản trị hệ thống")).to_be_visible()
        page.screenshot(path=str(SCREENSHOT_DIR / "10_settings.png"), full_page=True)

        # Dark mode toggle
        page.get_by_role("button", name="Chuyển sang giao diện tối").click()
        assert page.evaluate("document.documentElement.dataset.theme") == "dark"
        page.get_by_role("button", name="Tổng quan", exact=True).click()
        page.screenshot(path=str(SCREENSHOT_DIR / "11_dashboard_dark.png"), full_page=True)
        page.get_by_role("button", name="Chuyển sang giao diện sáng").click()

        # FE-T10: Responsive viewports (no horizontal overflow)
        for w, h in [(1920, 1080), (1366, 768), (768, 1024), (390, 844)]:
            page.set_viewport_size({"width": w, "height": h})
            page.wait_for_timeout(150)
            scroll_w = page.evaluate("document.documentElement.scrollWidth")
            assert scroll_w <= w, f"Horizontal overflow at {w}x{h}: scrollWidth={scroll_w}"

        page.screenshot(path=str(SCREENSHOT_DIR / "12_mobile_390.png"), full_page=True)

        assert not errors, f"Page errors: {errors}"
        assert not failed_assets, f"Failed static assets: {failed_assets}"
        browser.close()


def test_fe_t02_t03_t04_t05_t06_t07_full_audio_only_flow(studio_server):
    """FE-T02, FE-T03, FE-T04, FE-T05, FE-T06, FE-T07 end-to-end against real Backend."""
    SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        browser, page, errors, failed_assets = _launch_page(pw, (1440, 900))
        page.goto(studio_server)
        expect(page.get_by_text("Backend trực tuyến")).to_be_visible(timeout=8000)

        # FE-T02: Production Studio validation + submit valid MOCK batch
        page.get_by_role("button", name="Sản xuất mới", exact=True).click()
        expect(page.get_by_text("Sản xuất truyện Audio mới")).to_be_visible()
        page.screenshot(path=str(SCREENSHOT_DIR / "02_production_studio.png"), full_page=True)

        # Invalid quantity & duration must disable submit
        qty = page.locator("main input[name='quantity']")
        dur = page.locator("main input[name='duration']")
        submit_btn = page.locator("main button[type='submit']")
        qty.fill("25")
        expect(submit_btn).to_be_disabled()
        qty.fill("1")
        dur.fill("20")
        expect(submit_btn).to_be_disabled()
        page.get_by_role("button", name="30 phút", exact=True).click()
        expect(submit_btn).to_be_enabled()
        submit_btn.click()

        # Wait for story generation to finish and open in Story Library (FE-T03 & FE-T04)
        editor = page.get_by_label("Nội dung chương")
        expect(editor).to_be_visible(timeout=35000)
        page.screenshot(path=str(SCREENSHOT_DIR / "04_story_editor.png"), full_page=True)

        # Run Quality Check & Approve
        page.get_by_role("button", name="Kiểm tra lại", exact=True).click()
        approve_btn = page.get_by_role("button", name="Duyệt bản MOCK", exact=True)
        expect(approve_btn).to_be_enabled(timeout=10000)
        approve_btn.click()
        expect(page.get_by_text("Đã duyệt bản MOCK.").first).to_be_visible(timeout=10000)

        # Visit Quality Dashboard screenshot
        page.get_by_role("button", name="Kiểm duyệt chất lượng", exact=True).click()
        expect(page.get_by_text("Kiểm duyệt chất lượng kịch bản")).to_be_visible()
        page.screenshot(path=str(SCREENSHOT_DIR / "05_quality_dashboard.png"), full_page=True)

        # FE-T07: Audio Studio — cancelling LIVE modal must NOT send POST /audio
        page.get_by_role("button", name="Phòng Audio", exact=True).click()
        expect(page.get_by_text("Phòng sản xuất Audio & Phụ đề")).to_be_visible()
        sent_audio_posts: list[str] = []
        page.on(
            "request",
            lambda r: sent_audio_posts.append(r.url)
            if r.method == "POST" and r.url.endswith("/audio")
            else None,
        )
        page.get_by_label("Chế độ tạo audio").select_option("LIVE")
        page.get_by_role("button", name="Tạo Audio", exact=True).click()
        expect(page.get_by_text("CẢNH BÁO CHI PHÍ LIVE")).to_be_visible()
        page.get_by_role("button", name="Hủy, không gửi LIVE").click()
        assert len(sent_audio_posts) == 0, "Cancelling LIVE dialog must not send POST /audio"

        # FE-T07: Confirming LIVE on a MOCK story must be rejected by Backend (mode_mismatch)
        page.get_by_role("button", name="Tạo Audio", exact=True).click()
        page.get_by_role("button", name="Xác nhận thực thi LIVE").click()
        expect(page.locator("[role='alert']").first).to_be_visible(timeout=8000)

        # FE-T05: Switch back to MOCK and synthesize audio end-to-end
        page.get_by_label("Chế độ tạo audio").select_option("MOCK")
        page.get_by_role("button", name="Tạo Audio", exact=True).click()
        expect(page.locator("audio").first).to_be_visible(timeout=90000)
        page.screenshot(path=str(SCREENSHOT_DIR / "06_audio_studio.png"), full_page=True)

        # Download MP3 & SRT artifacts
        with page.expect_download() as dl_mp3:
            page.get_by_role("link", name="master.mp3").first.click()
        assert dl_mp3.value.path().stat().st_size > 0

        with page.expect_download() as dl_srt:
            page.get_by_role("link", name="subtitles.srt").first.click()
        assert "-->" in dl_srt.value.path().read_text("utf-8")

        # FE-T06: Edit approved script -> approval invalidated & audio marked STALE
        page.get_by_role("button", name="Kho truyện", exact=True).click()
        expect(editor).to_be_visible(timeout=10000)
        editor.fill("Nội dung mới sau khi đã có audio để kiểm tra trạng thái STALE.")
        page.get_by_role("button", name="Lưu chương", exact=True).click()
        expect(page.get_by_text("Đã tạo phiên bản kịch bản mới.").first).to_be_visible(timeout=10000)
        expect(page.get_by_text("AUDIO_STALE").first).to_be_visible(timeout=10000)

        # Visit Queue screenshot
        page.get_by_role("button", name="Hàng đợi sản xuất", exact=True).click()
        expect(page.get_by_text("Hàng đợi sản xuất").first).to_be_visible()
        page.screenshot(path=str(SCREENSHOT_DIR / "03_production_queue.png"), full_page=True)

        assert not errors, f"Page errors: {errors}"
        assert not failed_assets, f"Failed assets: {failed_assets}"
        browser.close()


def test_fe_t09_t11_provider_security_and_error_handling(studio_server):
    """FE-T09 (Provider Security) & FE-T11 (Error handling)."""
    SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        browser, page, errors, _ = _launch_page(pw, (1440, 900))
        console_logs: list[str] = []
        page.on("console", lambda m: console_logs.append(m.text))

        page.goto(studio_server)
        expect(page.get_by_text("Backend trực tuyến")).to_be_visible(timeout=8000)

        page.get_by_role("button", name="Nhà cung cấp AI", exact=True).click()
        page.get_by_role("button", name="OpenAI", exact=True).click()
        key_input = page.get_by_label("API Key")
        expect(key_input).to_have_attribute("type", "password")
        fake_secret = "sk-test-secret-never-leak-9999"
        key_input.fill(fake_secret)
        page.screenshot(path=str(SCREENSHOT_DIR / "08_providers.png"), full_page=True)

        # Verify zero storage leakage and zero URL/console leakage
        assert page.evaluate("localStorage.length") == 0
        assert page.evaluate("sessionStorage.length") == 0
        assert fake_secret not in page.url
        assert not any(fake_secret in c for c in console_logs)

        # FE-T11: Simulate Backend 500 error on /api/v1/voices and ensure UI shows error cleanly without crash
        page.route(
            "**/api/v1/voices",
            lambda route: route.fulfill(
                status=500,
                content_type="application/json",
                body='{"code":"internal","message":"Lỗi mô phỏng 500","retryable":true,"correlation_id":"deadbeefdeadbeefdeadbeefdeadbeef"}',
            ),
        )
        page.get_by_role("button", name="Giọng đọc & TTS", exact=True).click()
        expect(page.get_by_text("Lỗi mô phỏng 500")).to_be_visible(timeout=6000)
        page.unroute("**/api/v1/voices")

        assert not errors, f"Page errors: {errors}"
        browser.close()
