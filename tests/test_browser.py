import os
import socket
import subprocess
import sys
import time
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright


def start_server(port, db_path):
    url = f"http://127.0.0.1:{port}"
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "apps.api.main:app", "--port", str(port)],
        env={**os.environ, "KISE_DB": str(db_path)},
    )
    for _ in range(100):
        try:
            with urlopen(url + "/api/health", timeout=1) as response:
                if response.status == 200:
                    return proc
        except OSError:
            time.sleep(0.1)
    proc.terminate()
    proc.wait(timeout=10)
    raise AssertionError("Local API did not become ready.")


def test_panel(tmp_path):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    db_path = tmp_path / "browser.db"
    proc = start_server(port, db_path)
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=os.getenv("KISE_CHROMIUM"))
            page = browser.new_page()
            errors = []
            outbound = []
            page.on("pageerror", lambda e: errors.append(str(e)))

            def restrict_external(route):
                if route.request.url.startswith(url):
                    route.continue_()
                else:
                    outbound.append(route.request.url)
                    route.abort()

            page.route("**/*", restrict_external)
            page.goto(url)
            assert not errors, errors
            expect(page.locator("#arena tbody tr")).to_have_count(6)
            expect(page.locator("#assistant-status")).to_contain_text("Desativado")
            page.click("#demo-dataset")
            expect(page.locator("#dataset-rows")).to_contain_text("720")
            expect(page.locator("#experiment-dataset option")).to_have_count(2)
            expect(page.locator("#experiment-dataset")).to_have_value(
                page.locator("#experiment-dataset option").nth(1).get_attribute("value")
            )
            expect(page.locator("#selected-dataset-meta")).to_contain_text(
                "720 observações"
            )
            expect(page.locator("#selected-dataset-meta")).to_contain_text(
                "não verificada independentemente"
            )
            expect(page.locator("#experiment-hypothesis option")).to_have_count(5)
            page.select_option("#experiment-hypothesis", "mean-reversion|1.0")
            page.click("#experiment-form .primary")
            expect(page.locator("#job-rows")).to_contain_text("job-", timeout=10000)
            expect(page.locator("#job-rows")).to_contain_text(
                "Relatório retrospectivo; hipótese não validada", timeout=10000
            )
            page.click("#job-rows button:has-text('Ver relatório')")
            expect(page.locator("#report-content")).to_contain_text("coverage")
            expect(page.locator("#report-content")).to_contain_text("synthetic")
            expect(page.locator("#report-content")).to_contain_text("configuration")
            expect(page.locator("#report-content")).to_contain_text(
                "not independently verified"
            )
            expect(page.locator("#report-content")).to_contain_text(
                '"hypothesis_id": "mean-reversion"'
            )
            expect(page.locator("#report-content")).to_contain_text('"training": 240')
            page.click("#configure")
            assert not errors, errors
            expect(page.locator("dialog").first).to_be_visible()
            page.fill("[name=expiry]", "1")
            page.select_option("[name=asset]", "USD/BRL Sintético")
            page.click("dialog:not([id]) .primary")
            page.click("#play")
            expect(page.locator("#asset")).to_have_text("USD/BRL Sintético")
            expect(page.locator("#events")).to_contain_text("resultado", timeout=12000)
            page.click("#play")
            expect(page.locator("#status")).to_contain_text("Pausado")
            proc.terminate()
            proc.wait(timeout=10)
            proc = start_server(port, db_path)
            page.reload()
            expect(page.locator("#status")).to_contain_text("Pausado")
            expect(page.locator("#job-rows")).to_contain_text(
                "Relatório retrospectivo; hipótese não validada"
            )
            page.click("#play")
            expect(page.locator("#status")).to_contain_text("Em execução")
            page.click("#stop")
            expect(page.locator("#status")).to_contain_text("Interrompido")
            with page.expect_download() as download:
                page.click("#download")
            assert download.value.suggested_filename == "kise-1.json"
            page.set_viewport_size({"width": 375, "height": 812})
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            assert not errors
            assert not outbound
            browser.close()
    finally:
        proc.terminate()
        proc.wait(timeout=10)
