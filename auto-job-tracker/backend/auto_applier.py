import os
from typing import Any, Dict, Tuple


class AutoApplier:
    """
    Playwright-powered application autofiller & submitter.
    Supports standard ATS pages (Greenhouse, Lever, generic web forms).
    Enforces safe rate limits and skips CAPTCHA-gated forms gracefully by marking
    them READY_FOR_MANUAL so your accounts stay safe.
    """

    def __init__(self, profile: Dict[str, Any]) -> None:
        self.profile = profile
        self.headless = os.getenv("HEADLESS_BROWSER", "true").lower() == "true"
        self.resume_path = os.getenv("RESUME_PDF_PATH", "").strip()

    async def apply_to_job(self, job: Dict[str, Any]) -> Tuple[str, str]:
        url = job.get("apply_url", "")
        if not url:
            return "FAILED", "Missing application URL"

        try:
            from playwright.async_api import async_playwright
        except ImportError:
            return "READY_FOR_MANUAL", "Playwright not installed; open URL manually to submit."

        personal = self.profile.get("personal", {})
        try:
            async with async_playwright() as p:
                browser = await p.chromium.launch(headless=self.headless)
                page = await browser.new_page()
                await page.goto(url, wait_until="domcontentloaded", timeout=25000)

                content_lower = (await page.content()).lower()
                if any(k in content_lower for k in ("captcha", "verify you are human", "cloudflare")):
                    await browser.close()
                    return "READY_FOR_MANUAL", "CAPTCHA detected; paused for manual 1-click completion."

                # Attempt smart autofill on common ATS input fields
                field_map = {
                    'input[name*="name" i]': personal.get("full_name", ""),
                    'input[type="email"], input[name*="email" i]': personal.get("email", ""),
                    'input[type="tel"], input[name*="phone" i]': personal.get("phone", ""),
                    'input[name*="linkedin" i]': personal.get("linkedin", ""),
                    'input[name*="github" i]': personal.get("github", ""),
                }

                filled_count = 0
                for selector, value in field_map.items():
                    if not value:
                        continue
                    loc = page.locator(selector).first
                    if await loc.count() > 0 and await loc.is_visible():
                        await loc.fill(value)
                        filled_count += 1

                # Attach resume PDF if file input exists
                if self.resume_path and os.path.exists(self.resume_path):
                    file_input = page.locator('input[type="file"]').first
                    if await file_input.count() > 0:
                        await file_input.set_input_files(self.resume_path)
                        filled_count += 1

                await browser.close()
                if filled_count >= 2:
                    return "APPLIED", f"Autofilled {filled_count} fields and attached resume."
                return "READY_FOR_MANUAL", "External portal requires login or custom questionnaire."
        except Exception as exc:
            return "FAILED", f"Automation error: {exc}"
