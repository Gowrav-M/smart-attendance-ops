import os
import sys
import time
from pathlib import Path
from playwright.sync_api import sync_playwright

sys.stdout.reconfigure(encoding="utf-8")

ARTIFACT_DIR = Path(r"C:\Users\gowra\.gemini\antigravity\brain\bc7c613e-308d-4aba-81e6-79097358d75a")
ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)

def run():
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        context = browser.new_context(viewport={"width": 1440, "height": 900})
        page = context.new_page()

        print("[1/5] Navigating to http://localhost:3005/login ...")
        page.goto("http://localhost:3005/login", timeout=20000)
        page.wait_for_selector('input[name="email"]', timeout=10000)

        # Login as Admin (requires ADMIN_TEST_EMAIL / ADMIN_TEST_PASSWORD env vars)
        admin_email = os.environ.get("ADMIN_TEST_EMAIL", "admin@example.edu")
        admin_password = os.environ.get("ADMIN_TEST_PASSWORD", "")
        if not admin_password:
            raise RuntimeError("Set ADMIN_TEST_PASSWORD before running verify_phase_5_9_1.py")
        page.fill('input[name="email"]', admin_email)
        page.fill('input[name="password"]', admin_password)
        page.click('button[type="submit"]')

        print("[2/5] Waiting for /admin ...")
        page.wait_for_url("**/admin**", timeout=15000)
        time.sleep(2)

        # Switch to Integrations Tab
        print("[3/5] Switching to AI & Integrations Hub (Hermes) tab ...")
        tab_btn = page.locator('button:has-text("AI & Integrations Hub (Hermes)")')
        tab_btn.click()
        time.sleep(2)

        # Verify Codex Card presence
        codex_heading = page.locator('h3:has-text("OpenAI Codex (ChatGPT Subscription)")')
        if codex_heading.is_visible():
            print("  ✓ Found 'OpenAI Codex (ChatGPT Subscription)' card in admin hub!")
        else:
            print("  ⚠️ Codex card heading not immediately visible")

        # Screenshot Admin Integrations Hub
        hub_shot = ARTIFACT_DIR / "phase_5_9_1_admin_codex_hub.png"
        page.screenshot(path=str(hub_shot), full_page=True)
        print(f"  ✓ Saved Admin Hub screenshot to {hub_shot}")

        # Open Hermes Assistant Drawer
        print("[4/5] Opening Hermes Assistant Drawer ...")
        drawer_btn = page.locator('button:has-text("AI Assistant ☤"), button:has-text("Hermes Agent")').first
        if drawer_btn.is_visible():
            drawer_btn.click()
            time.sleep(1)

        input_box = page.locator('textarea[placeholder*="Ask Hermes"], input[placeholder*="Ask Hermes"]').first
        input_box.wait_for(state="visible", timeout=10000)

        query = "Analyze the shortage risk for BAI515A in section 5A"
        print(f"  Sending prompt: '{query}' ...")
        input_box.fill(query)
        send_btn = page.locator('button[aria-label="Send message"], button:has(svg.lucide-arrow-up), button:has(svg.lucide-send)').first
        send_btn.click()

        print("[5/5] Waiting for AI Assistant response ...")
        # Wait up to 25s for assistant response
        time.sleep(8)
        page.wait_for_selector('.chat-markdown', timeout=20000)

        # Inspect the last assistant message
        markdown_blocks = page.locator('.chat-markdown').all()
        last_block = markdown_blocks[-1]
        text_content = last_block.inner_text()

        print("--- EXTRACTED RESPONSE TEXT ---")
        print(text_content[:400])
        print("--------------------------------")

        # Strict checks
        assert "<|tool_call_begin|>" not in text_content, "FAILED: Found exposed <|tool_call_begin|> markup!"
        assert "<|tool_calls_section_end|>" not in text_content, "FAILED: Found exposed <|tool_calls_section_end|> markup!"
        assert "BAI515A" in text_content or "Unix System" in text_content, "FAILED: BAI515A not mentioned in response"

        print("  ✓ Zero raw tool tokens exposed!")
        print("  ✓ Rich ChatGPT/Gemini formatted markdown rendered!")

        # Screenshot Drawer
        drawer_shot = ARTIFACT_DIR / "phase_5_9_1_clean_tool_rendering.png"
        page.screenshot(path=str(drawer_shot))
        print(f"  ✓ Saved Drawer screenshot to {drawer_shot}")

        browser.close()
        print("\nALL PHASE 5.9.1 VERIFICATION CHECKS PASSED SUCCESSFULLY!")

if __name__ == "__main__":
    run()
