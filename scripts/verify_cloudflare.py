import time

from playwright.sync_api import expect, sync_playwright

url = "https://kise-trader-ai.transjap-controle.workers.dev"
with sync_playwright() as p:
    b = p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
    c = b.new_context()
    a = c.new_page()
    a.goto(url)
    expect(a.locator("tbody tr")).to_have_count(6)
    expect(a.locator("#health")).to_contain_text("Cloudflare Worker online")
    expect(a.locator("#mode")).to_have_text(
        "Simulação no Cloudflare — sem conexão com a IQ Option"
    )
    expect(a.locator("#params")).to_contain_text("Simulação no Cloudflare")
    a.click("#configure")
    a.fill("[name=expiry]", "1")
    a.click(".primary")
    a.click("#play")
    expect(a.locator("#status")).to_contain_text("Em execução", timeout=15000)
    expect(a.locator("#events")).to_contain_text("resultado", timeout=20000)
    a.click("#play")
    expect(a.locator("#status")).to_contain_text("Pausado")
    a.reload()
    expect(a.locator("#status")).to_contain_text("Pausado")
    a.click("#play")
    expect(a.locator("#status")).to_contain_text("Em execução")
    before = a.evaluate("fetch('/api/state').then(r=>r.json())")["t"]
    a.close()
    time.sleep(4)
    a = c.new_page()
    a.goto(url)
    after = a.evaluate("fetch('/api/state').then(r=>r.json())")["t"]
    assert after > before, (before, after)
    expect(a.locator("#status")).to_contain_text("Em execução")
    a.click("#stop")
    expect(a.locator("#status")).to_contain_text("Interrompido")
    with a.expect_download() as d:
        a.click("#download")
    assert d.value.suggested_filename == "kise-1.json"
    outsider = b.new_context()
    other = outsider.new_page()
    other.goto(url)
    assert other.evaluate("fetch('/api/state').then(r=>r.json())")["id"] == 0
    assert (
        a.evaluate("fetch('/api/start/1',{method:'POST',body:'{}'}).then(r=>r.status)")
        == 403
    )
    a.set_viewport_size({"width": 375, "height": 812})
    assert a.evaluate("document.documentElement.scrollWidth <= innerWidth")
    a.screenshot(path="docs/evidencias/cloudflare-mobile.png", full_page=True)
    print(
        "PASS: remote UI, results, pause/reload/resume, background alarms, stop, export, session isolation, missing-header block, mobile"
    )
    b.close()
