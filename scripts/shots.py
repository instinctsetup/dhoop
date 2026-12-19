import asyncio, os, sys
from playwright.async_api import async_playwright

OUT = "/downloads/dhoop/docs"
os.makedirs(OUT, exist_ok=True)

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch(channel="chrome", headless=True)
        page = await browser.new_page(viewport={"width": 1440, "height": 1100}, device_scale_factor=2)
        errors = []
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: errors.append(str(e)))
        await page.goto("http://127.0.0.1:8000/", wait_until="networkidle")
        await page.wait_for_selector(".bar")
        await page.wait_for_timeout(600)
        await page.screenshot(path=f"{OUT}/home.png", full_page=True)

        # pick a city that shows a caution band
        await page.click("text=Patna")
        await page.wait_for_timeout(1200)
        await page.screenshot(path=f"{OUT}/patna.png", full_page=True)

        # plan a shift
        await page.fill("#start", "05:00")
        await page.fill("#end", "11:00")
        await page.select_option("#work", "rider")
        await page.select_option("#sensitivity", "asthma")
        await page.click("#plan-btn")
        await page.wait_for_selector(".shift-hour")
        await page.wait_for_timeout(400)
        await page.locator(".planner").screenshot(path=f"{OUT}/planner.png")

        # sandbox at a fog morning
        await page.locator(".sandbox").scroll_into_view_if_needed()
        await page.wait_for_timeout(300)
        await page.locator(".sandbox").screenshot(path=f"{OUT}/sandbox.png")

        print("console errors:", errors[:5])
        print("title:", await page.title())
        print("verdict:", await page.inner_text("#verdict-pill"))
        print("advisory:", (await page.inner_text("#advisory-text"))[:160])
        print("plan:", (await page.inner_text(".plan-summary"))[:200])
        await browser.close()

asyncio.run(main())
