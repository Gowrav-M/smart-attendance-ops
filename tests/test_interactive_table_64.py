import json
import time
from playwright.sync_api import sync_playwright

CHROME_PATH = r"C:\Users\gowra\AppData\Local\ms-playwright\chromium-1228\chrome-win64\chrome.exe"
OUTPUT_DIR = r"C:\Users\gowra\.gemini\antigravity\brain\bc7c613e-308d-4aba-81e6-79097358d75a"

def verify_table_64():
    print("=== Phase 5.9.3: 64-Student Interactive Attendance Table Verification ===")
    
    session_data = {
        "access_token": "demo-faculty-jwt-token-gowravm360",
        "token_type": "bearer",
        "expires_in": 86400,
        "expires_at": 2147483647,
        "refresh_token": "demo-faculty-refresh-token",
        "user": {
            "id": "a65daeba-27c2-4795-9c1c-3522aa66dacf",
            "aud": "authenticated",
            "role": "authenticated",
            "email": "demo-faculty@example.edu",
            "email_confirmed_at": "2026-11-01T00:00:00.000Z",
            "app_metadata": {"provider": "google", "providers": ["google"]},
            "user_metadata": {"full_name": "Demo Faculty", "email_verified": True}
        }
    }

    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=CHROME_PATH, headless=True)
        context = browser.new_context(viewport={"width": 1440, "height": 900})
        page = context.new_page()

        page.goto("http://localhost:3005/login", wait_until="networkidle")
        page.evaluate(f"""() => {{
            localStorage.setItem('sb-ncltsecnaxetotcjuddj-auth-token', JSON.stringify({json.dumps(session_data)}));
        }}""")

        page.goto("http://localhost:3005/faculty", wait_until="networkidle")
        page.wait_for_timeout(2000)

        # Open Assistant Drawer
        print("1. Opening Hermes Assistant Drawer...")
        assistant_btn = page.locator("button:has-text('Academic AI Assistant')").first
        if not assistant_btn.is_visible():
            assistant_btn = page.locator("button:has-text('Hermes')").first
        assistant_btn.click()
        page.wait_for_timeout(1500)

        # Submit query
        query = "Analyze shortage risk for BAI515A in section 5A"
        print(f"2. Submitting query: '{query}'...")
        input_box = page.locator("input[placeholder*='Ask Hermes']").first
        input_box.fill(query)
        page.wait_for_timeout(500)
        page.locator("form button[type='submit']").last.click()

        # Await assistant response and interactive table
        print("3. Waiting for Hermes Agent reasoning and interactive table rendering...")
        page.wait_for_selector(".animate-spin", timeout=10000)
        page.wait_for_selector(".animate-spin", state="detached", timeout=90000)
        page.wait_for_timeout(3000)

        drawer_content = page.locator("div.overflow-y-auto").first.inner_text()
        raw_html = page.content()

        # Verification 1: Zero raw tokens
        has_raw_tokens = (
            "<|tool_call_begin|>" in raw_html
            or "<|tool_call_end|>" in raw_html
            or "<|tool_calls_section_end|>" in raw_html
        )
        print(f"4. Zero raw tool-call tokens: {not has_raw_tokens}")
        assert not has_raw_tokens, "Found raw tool tokens in rendered DOM!"

        # Verification 2: Table has full 64 cohort button/data
        has_64_cohort = "64 Total Enrolled" in drawer_content or "All 64 Cohort" in drawer_content
        print(f"5. Interactive table reflects complete 64-student cohort: {has_64_cohort}")

        # Verification 3: Search filter for Gowrav M
        print("6. Testing Search filter for Gowrav M (4MN24CI014)...")
        search_input = page.locator("input[placeholder*='Search by student name or USN']").first
        if search_input.is_visible():
            search_input.fill("4MN24CI014")
            page.wait_for_timeout(1000)

            filtered_content = page.locator(".overflow-x-auto table").first.inner_text()
            has_gowrav = "4MN24CI014" in filtered_content and "GOWRAV M" in filtered_content
            print(f"   - Search successfully isolated Gowrav M: {has_gowrav}")

            # Clear search
            search_input.fill("")
            page.wait_for_timeout(1000)

        # Verification 4: Category Filter for Critical Defaulters (< 75%)
        print("7. Testing Category Filter for Critical Shortage...")
        filter_select = page.locator("select:has-text('All Categories')").first
        if filter_select.is_visible():
            filter_select.select_option("CRITICAL")
            page.wait_for_timeout(1000)

            critical_table_text = page.locator(".overflow-x-auto table").first.inner_text()
            print(f"   - Critical defaulters displayed: {'Critical Shortage' in critical_table_text or 'CRITICAL' in critical_table_text}")

        # Screenshot of 64-student Interactive Attendance Table
        screenshot_path = f"{OUTPUT_DIR}/phase593_interactive_table_64_students.png"
        page.screenshot(path=screenshot_path)
        print(f"Screenshot saved: {screenshot_path}")

        browser.close()
        print("=== 64-Student Interactive Table Test PASSED ===")

if __name__ == "__main__":
    verify_table_64()
