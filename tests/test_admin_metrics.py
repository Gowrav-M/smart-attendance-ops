import os
from playwright.sync_api import sync_playwright

CHROME_PATH = r"C:\Users\gowra\AppData\Local\ms-playwright\chromium-1228\chrome-win64\chrome.exe"
OUTPUT_DIR = r"C:\Users\gowra\.gemini\antigravity\brain\bc7c613e-308d-4aba-81e6-79097358d75a"

def verify_admin_metrics():
    print("=== Phase 5.9.3: Admin Reconciled Metrics Verification ===")
    admin_password = os.environ.get("ADMIN_TEST_PASSWORD", "")
    if not admin_password:
        raise RuntimeError("Set ADMIN_TEST_PASSWORD before running test_admin_metrics.py")
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=CHROME_PATH, headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.goto("http://localhost:3005/login", wait_until="networkidle")
        page.fill("input[name='email']", os.environ.get("ADMIN_TEST_EMAIL", "admin"))
        page.fill("input[name='password']", admin_password)
        page.click("button:has-text('Sign In')")
        page.wait_for_url("**/admin**", timeout=15000)
        page.wait_for_timeout(3000)
        
        content = page.content()
        has_cohort_64 = "Cohort Roster" in content and "64" in content
        has_cloud_acc = "Cloud Accounts" in content
        has_ia1_384 = "IA-1 & Sessions" in content and "384" in content
        has_vtu_comp = "VTU Compliance" in content
        print(f"1. Academic Cohort Roster (64 Students): {has_cohort_64}")
        print(f"2. Provisioned Cloud Accounts (Supabase Auth): {has_cloud_acc}")
        print(f"3. Historical IA-1 Records (384 Records): {has_ia1_384}")
        print(f"4. Overall VTU Compliance: {has_vtu_comp}")
        
        screenshot_path = f"{OUTPUT_DIR}/phase593_admin_metrics_reconciled.png"
        page.screenshot(path=screenshot_path)
        print(f"Saved screenshot: {screenshot_path}")
        browser.close()

if __name__ == "__main__":
    verify_admin_metrics()
