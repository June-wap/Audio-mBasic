"""Playwright E2E tests for V1.2 Account & Local AI Frontend (Agent E)."""

from __future__ import annotations

from contextlib import ExitStack
import io
import json
import os
import socket
import subprocess
import time
import wave

import httpx
import pytest
from playwright.sync_api import expect, sync_playwright


def _minimal_wav_bytes() -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        wf.writeframes(b"\x00\x00" * 1600)
    return buf.getvalue()


@pytest.fixture(scope="module")
def v12_server(tmp_path_factory):
    data_dir = tmp_path_factory.mktemp("asf_v12_fe")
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
    proc = subprocess.Popen(["cmd.exe", "/c", "START.bat"], env=env)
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
        subprocess.run(["cmd.exe", "/c", "STOP.bat"], env=env, check=True)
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


def test_v12_no_fake_connected_state_no_password_no_localstorage(v12_server):
    """Exercise all six live application routes with no intercepted HTTP responses."""
    with sync_playwright() as pw:
        browser, page, errors, failed_assets = _launch_page(pw, (1440, 900))
        page.goto(v12_server)
        expect(page.get_by_text("Backend trực tuyến")).to_be_visible(timeout=8000)
        paths = (
            "auth/openai/status",
            "local-ai/status",
            "local-tts/status",
            "routes/stages",
            "system/resources",
            "local-models/downloads",
        )
        with ExitStack() as stack:
            pending = [
                stack.enter_context(page.expect_response(f"{v12_server}/api/v1/{path}"))
                for path in paths
            ]
            page.locator("aside[aria-label='Điều hướng chính']").get_by_role(
                "button", name="Tài khoản & Local AI", exact=True
            ).click()
        assert [item.value.status for item in pending] == [200] * len(paths)
        expect(page.get_by_text("Tài khoản ChatGPT & Local AI")).to_be_visible()
        expect(page.get_by_text("Chưa kết nối", exact=True).first).to_be_visible(
            timeout=10000
        )
        assert page.get_by_text("Đã kết nối", exact=True).count() == 0

        # Must NEVER ask for ChatGPT password in LocalWeb
        assert page.locator("input[type='password']").count() == 0

        # Must NEVER store tokens in localStorage or sessionStorage
        assert page.evaluate("localStorage.length") == 0
        assert page.evaluate("sessionStorage.length") == 0

        # Zero-API-Cost mode & No-Paid-Fallback policy visible by default
        expect(
            page.get_by_text("Chế độ không phát sinh phí API ($0 API)")
        ).to_be_visible()
        expect(
            page.get_by_text("Không tự fallback sang API trả phí", exact=True)
        ).to_be_visible()

        page.get_by_role("tab", name="Định tuyến công đoạn (14)").click()
        with page.expect_response(
            lambda r: r.url.endswith("/routes/stages") and r.request.method == "PUT"
        ) as saved:
            page.get_by_role("button", name="Lưu cấu hình định tuyến công đoạn").click()
        assert saved.value.status == 200
        assert len(saved.value.json()["stages"]) == 14

        # Responsive check on mobile 390px
        page.set_viewport_size({"width": 390, "height": 844})
        page.wait_for_timeout(150)
        assert page.evaluate("document.documentElement.scrollWidth") <= 390

        assert not errors, f"Page errors: {errors}"
        assert not failed_assets, f"Failed static assets: {failed_assets}"
        browser.close()


def test_v12_oauth_states_and_logout_revoke(v12_server):
    """Verify all 4 ChatGPT OAuth states (disconnected, connected, expired, quota_exhausted) + PKCE login + logout/revoke."""
    with sync_playwright() as pw:
        browser, page, errors, _ = _launch_page(pw, (1440, 900))
        page.context.route("https://**/*", lambda route: route.abort())
        current_auth = {
            "state": "disconnected",
            "connected": False,
            "mode": "ACCOUNT_MODE",
            "account_id": None,
            "email": None,
        }
        logout_called: list[bool] = []

        page.route(
            "**/api/v1/auth/openai/status",
            lambda route: route.fulfill(
                status=200,
                content_type="application/json",
                body=json.dumps(current_auth),
            ),
        )
        page.route(
            "**/api/v1/auth/openai/start",
            lambda route: route.fulfill(
                status=200,
                content_type="application/json",
                body=json.dumps(
                    {
                        "auth_url": "https://auth.openai.com/api/accounts/authorize?client_id=dynamic_agent_client&code_challenge_method=S256&state=test123",
                        "state": "test123",
                        "redirect_uri": f"{v12_server}/api/v1/auth/openai/callback",
                    }
                ),
            ),
        )
        page.route(
            "**/api/v1/auth/openai/logout",
            lambda route: (
                logout_called.append(True),
                current_auth.update(
                    {
                        "state": "disconnected",
                        "connected": False,
                        "account_id": None,
                        "email": None,
                    }
                ),
                route.fulfill(
                    status=200,
                    content_type="application/json",
                    body=json.dumps({"logged_out": True, "revoked_remote": True}),
                ),
            )[-1],
        )

        page.goto(v12_server)
        expect(page.get_by_text("Backend trực tuyến")).to_be_visible(timeout=8000)
        page.locator("aside[aria-label='Điều hướng chính']").get_by_role(
            "button", name="Tài khoản & Local AI", exact=True
        ).click()

        # 1. Disconnected + Official OAuth start
        expect(page.get_by_text("Chưa kết nối", exact=True).first).to_be_visible(
            timeout=6000
        )
        page.get_by_role(
            "button", name="Đăng nhập với ChatGPT (OAuth chính thức)"
        ).click()
        expect(
            page.get_by_text("Mở lại trang đăng nhập auth.openai.com")
        ).to_be_visible(timeout=6000)

        # 2. Connected state
        current_auth.update(
            {
                "state": "connected",
                "connected": True,
                "account_id": "acct_v12_test",
                "email": "creator@example.com",
                "scope": "openid profile email offline_access chatgpt.tokens.use.direct",
                "expires_at": int(time.time()) + 3600,
            }
        )
        page.get_by_role("button", name="Làm mới trạng thái").click()
        expect(page.get_by_text("Đã kết nối", exact=True).first).to_be_visible(
            timeout=6000
        )
        expect(page.get_by_text("creator@example.com").first).to_be_visible()

        # 3. Expired state
        current_auth.update({"state": "expired", "connected": False})
        page.get_by_role("button", name="Làm mới trạng thái").click()
        expect(page.get_by_text("Hết hạn phiên", exact=True).first).to_be_visible(
            timeout=6000
        )
        expect(
            page.get_by_role("button", name="Đăng nhập lại với ChatGPT")
        ).to_be_visible()

        # 4. Quota exhausted state + no paid fallback notice
        current_auth.update(
            {
                "state": "quota_exhausted",
                "connected": False,
                "retry_after_seconds": 900,
            }
        )
        page.get_by_role("button", name="Làm mới trạng thái").click()
        expect(page.get_by_text("Hết quota", exact=True).first).to_be_visible(
            timeout=6000
        )
        expect(page.get_by_text("Đã hết quota gói ChatGPT")).to_be_visible()

        # 5. Logout & revoke
        page.get_by_role("button", name="Đăng xuất & Thu hồi quyền").click()
        page.get_by_role("button", name="Đăng xuất & Thu hồi", exact=True).click()
        expect(
            page.get_by_text("Đã đăng xuất, thu hồi quyền tại OpenAI").first
        ).to_be_visible(timeout=6000)
        assert len(logout_called) == 1
        assert page.evaluate("localStorage.length") == 0
        assert not errors, f"Page errors: {errors}"
        browser.close()


def test_v12_local_llm_tts_preview_routing_resources_and_warnings(v12_server):
    """Verify Ollama/Local LLM, Piper/F5-TTS, Voice Preview, Per-Stage Routing, CPU/RAM/VRAM, Downloads, and Warnings."""
    with sync_playwright() as pw:
        browser, page, errors, _ = _launch_page(pw, (1440, 900))
        saved_llm_posts: list[str] = []

        page.route(
            "**/api/v1/local-ai/status",
            lambda route: route.fulfill(
                status=200,
                content_type="application/json",
                body=json.dumps(
                    {
                        "engine": "ollama",
                        "base_url": "http://127.0.0.1:11434/v1",
                        "ollama_root_url": "http://127.0.0.1:11434",
                        "installed": True,
                        "reachable": True,
                        "active_model": "qwen2.5:7b-instruct-q4_K_M",
                        "loaded_in_vram": True,
                        "timeout": 180,
                        "auto_unload_vram": True,
                        "models": [
                            {
                                "id": "qwen2.5:7b-instruct-q4_K_M",
                                "name": "qwen2.5:7b-instruct-q4_K_M",
                                "engine": "ollama",
                                "size_bytes": 4700000000,
                                "vram_estimate_mb": 4700,
                                "install_status": "installed",
                            }
                        ],
                    }
                ),
            ),
        )
        page.route(
            "**/api/v1/local-ai/config",
            lambda route: (
                saved_llm_posts.append(route.request.url),
                route.fulfill(status=200, content_type="application/json", body="{}"),
            )[-1],
        )
        page.route(
            "**/api/v1/local-tts/status",
            lambda route: route.fulfill(
                status=200,
                content_type="application/json",
                body=json.dumps(
                    {
                        "piper": {
                            "installed": True,
                            "binary_path": "piper",
                            "models_dir": "data/models/piper",
                            "default_voice": "vi_VN-vais1000-medium",
                            "speaking_rate": 1.0,
                            "uses_gpu": False,
                            "available_voices": [],
                        },
                        "f5tts": {
                            "installed": False,
                            "endpoint_url": "http://127.0.0.1:8188",
                            "checkpoint_dir": "data/models/f5tts",
                            "device": "cuda",
                            "vram_required_mb": 3500,
                            "default_voice": "f5_vi_vivoice_narrator",
                            "reference_audio_path": "",
                            "uses_gpu": True,
                            "gpu_handoff_enabled": True,
                            "available_voices": [],
                        },
                    }
                ),
            ),
        )
        page.route(
            "**/api/v1/local-tts/preview",
            lambda route: route.fulfill(
                status=200,
                content_type="audio/wav",
                body=_minimal_wav_bytes(),
            ),
        )
        page.route(
            "**/api/v1/system/resources",
            lambda route: route.fulfill(
                status=200,
                content_type="application/json",
                body=json.dumps(
                    {
                        "cpu_percent": 32.5,
                        "cpu_cores": 12,
                        "cpu_name": "Intel Core i5-12450H",
                        "ram_used_mb": 7200,
                        "ram_total_mb": 16108,
                        "ram_percent": 44.7,
                        "gpu_available": True,
                        "gpu_name": "NVIDIA GeForce RTX 4050 Laptop GPU",
                        "vram_used_mb": 4650,
                        "vram_total_mb": 6144,
                        "vram_percent": 75.7,
                        "gpu_slot": "llm_local",
                        "updated_at": int(time.time()),
                    }
                ),
            ),
        )
        page.route(
            "**/api/v1/local-models/downloads",
            lambda route: route.fulfill(
                status=200,
                content_type="application/json",
                body=json.dumps(
                    {
                        "items": [
                            {
                                "id": "dl-1",
                                "name": "vi_VN-vais1000-medium.onnx",
                                "engine": "piper",
                                "status": "downloading",
                                "progress_pct": 64,
                                "downloaded_bytes": 40000000,
                                "total_bytes": 62500000,
                                "message": "Đang tải mô hình giọng tiếng Việt Piper...",
                            }
                        ]
                    }
                ),
            ),
        )

        page.goto(v12_server)
        expect(page.get_by_text("Backend trực tuyến")).to_be_visible(timeout=8000)
        page.locator("aside[aria-label='Điều hướng chính']").get_by_role(
            "button", name="Tài khoản & Local AI", exact=True
        ).click()

        # Tab 2: Local LLM loopback validation rejects remote URL
        page.get_by_role("tab", name="Ollama & Local LLM").click()
        url_input = page.get_by_label(
            "Base URL (chỉ chấp nhận loopback 127.0.0.1 / localhost)"
        )
        url_input.fill("https://remote-llm.example.com/v1")
        page.get_by_role("button", name="Lưu cấu hình Local LLM").click()
        expect(page.get_by_text("bắt buộc dùng loopback").first).to_be_visible(
            timeout=5000
        )
        assert len(saved_llm_posts) == 0, (
            "Remote Local LLM URL must be rejected client-side"
        )

        # Tab 3: Piper & F5-TTS + Voice Preview
        page.get_by_role("tab", name="Piper & F5-TTS").click()
        page.get_by_role("button", name="Nghe thử giọng đọc", exact=True).click()
        audio_el = page.locator("audio[aria-label='Trình phát nghe thử giọng đọc']")
        expect(audio_el).to_be_visible(timeout=6000)
        assert (audio_el.get_attribute("src") or "").startswith("blob:")

        # Tab 4: Per-Stage Routing + Unavailable Method Warning + Zero-Cost Lock
        page.get_by_role("tab", name="Định tuyến công đoạn (14)").click()
        fallback_cb = page.get_by_label("Cho phép fallback sang API trả phí")
        expect(fallback_cb).to_be_disabled()
        expect(fallback_cb).not_to_be_checked()

        # Hybrid preset assigns P01..P05, P09 to ACCOUNT_MODE -> ChatGPT is unavailable -> warning banner MUST appear
        page.get_by_role("button", name="Mẫu Hybrid ChatGPT + Local ($0)").click()
        expect(
            page.get_by_text("công đoạn đang chọn phương thức AI không khả dụng")
        ).to_be_visible(timeout=6000)

        # Tab 5: CPU, RAM, VRAM & Model Download Progress
        page.get_by_role("tab", name="CPU/RAM/VRAM & Tải model").click()
        expect(
            page.get_by_text("NVIDIA GeForce RTX 4050 Laptop GPU").first
        ).to_be_visible(timeout=6000)
        expect(page.get_by_text("Đang giữ cho Local LLM")).to_be_visible()
        expect(page.get_by_text("vi_VN-vais1000-medium.onnx")).to_be_visible()
        expect(page.get_by_text("64%")).to_be_visible()

        assert not errors, f"Page errors: {errors}"
        browser.close()


def test_local_studio_health_and_queue(v12_server):
    with sync_playwright() as pw:
        browser, page, errors, failed = _launch_page(pw)
        page.context.route("https://**/*", lambda route: route.abort())
        page.goto(v12_server)
        expect(page.get_by_text("Backend trực tuyến")).to_be_visible(timeout=10000)
        with page.expect_response("**/api/v1/studio/health") as health:
            page.get_by_role("button", name="Xưởng Local", exact=True).click()
        assert health.value.status == 200
        info = health.value.json()
        assert info["db"] == "009"
        expect(page.get_by_text("Kịch bản mới", exact=True)).to_be_visible()
        page.get_by_label("Chủ đề", exact=True).fill("MOCK · một chuyến tàu")
        if info["llm_error"]:
            expect(page.get_by_role("button", name="Tạo tác vụ Local")).to_be_disabled()
        page.get_by_role("combobox", name="Quy trình", exact=True).select_option(
            "manual_plan"
        )
        expect(page.get_by_label("Kế hoạch JSON gồm P01–P05")).to_be_visible()
        page.get_by_role("combobox", name="Điều phối", exact=True).select_option(
            "manual"
        )
        assert not page.locator('input[name="start"]').count()
        page.set_viewport_size({"width": 390, "height": 844})
        page.wait_for_timeout(200)
        assert page.evaluate("document.documentElement.scrollWidth") <= 390
        assert not errors and not failed
        browser.close()
