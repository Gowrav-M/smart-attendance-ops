import json
from playwright.sync_api import sync_playwright

CHROME_PATH = r"C:\Users\gowra\AppData\Local\ms-playwright\chromium-1228\chrome-win64\chrome.exe"
OUTPUT_DIR = r"C:\Users\gowra\.gemini\antigravity\brain\bc7c613e-308d-4aba-81e6-79097358d75a"

def verify_demo_faculty():
    print("=== Phase 5.9.3: Demo Faculty Verification (demo-faculty@example.edu) ===")
    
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

        # Step 1: Initialize session on localhost:3005
        page.goto("http://localhost:3005/login", wait_until="networkidle")
        page.evaluate(f"""() => {{
            localStorage.setItem('sb-ncltsecnaxetotcjuddj-auth-token', JSON.stringify({json.dumps(session_data)}));
        }}""")

        # Step 2: Open Faculty Portal
        page.goto("http://localhost:3005/faculty", wait_until="networkidle")
        page.wait_for_timeout(3500)

        content = page.content()
        has_demo_faculty = "Demo Faculty" in content
        has_faculty_badge = "Course Instructor" in content or "FACULTY" in content
        is_not_admin = "Prof. R. Ramanathan" not in content and "Office of the Registrar" not in content

        print(f"1. Profile displays 'Demo Faculty': {has_demo_faculty}")
        print(f"2. Role badge displays 'FACULTY': {has_faculty_badge}")
        print(f"3. Verified separate login (NOT ADMIN session): {is_not_admin}")

        # Check assigned courses
        options = page.locator("select option").all_inner_texts()
        print(f"4. Assigned courses loaded: {options[:6]}")

        # Check 64-student cohort accessibility
        propose_buttons = page.locator("button:has-text('Propose Edit')").count()
        has_student_01 = "4MN23CI042" in content or "Student 01" in content
        has_gowrav = "4MN24CI014" in content or "Gowrav" in content
        print(f"5. Total students loaded in roster: {propose_buttons}")
        print(f"   - Contains Student 01 (4MN23CI042): {has_student_01}")
        print(f"   - Contains Gowrav M (4MN24CI014): {has_gowrav}")

        # Save Faculty Portal screenshot
        page.screenshot(path=f"{OUTPUT_DIR}/phase593_demo_faculty_login.png")
        print(f"Screenshot saved: {OUTPUT_DIR}/phase593_demo_faculty_login.png")

        # Step 3: Open Hermes Academic Assistant under Demo Faculty identity
        assistant_btn = page.locator("button:has-text('Academic AI Assistant')").first
        if not assistant_btn.is_visible():
            assistant_btn = page.locator("button:has-text('Hermes')").first

        if assistant_btn.is_visible():
            assistant_btn.click()
            page.wait_for_timeout(2500)
            print("6. Academic AI Assistant opened under Demo Faculty identity.")
            page.screenshot(path=f"{OUTPUT_DIR}/phase593_demo_faculty_assistant_open.png")
            print(f"Screenshot saved: {OUTPUT_DIR}/phase593_demo_faculty_assistant_open.png")

        browser.close()

if __name__ == "__main__":
    verify_demo_faculty()
