import asyncio, json, os
from playwright.async_api import async_playwright

D = json.load(open("/downloads/dhoop/docs/video/durations.json"))
OUT = "/downloads/dhoop/docs/video/raw"
os.makedirs(OUT, exist_ok=True)


async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch(channel="chrome", headless=True)
        ctx = await browser.new_context(
            viewport={"width": 1280, "height": 800},
            device_scale_factor=1.5,
            record_video_dir=OUT,
            record_video_size={"width": 1280, "height": 800},
        )
        page = await ctx.new_page()
        await page.goto("http://127.0.0.1:8000/?city=lucknow", wait_until="networkidle")
        await page.wait_for_selector(".bar")
        await page.wait_for_timeout(int(D["seg1"] * 1000))

        # seg2: hover a red bar for the reason
        bars = page.locator(".bar.avoid")
        if await bars.count():
            await bars.first.hover()
        await page.wait_for_timeout(int(D["seg2"] * 1000))

        # seg3: city board, pick Patna
        await page.click("text=Patna")
        await page.wait_for_timeout(int(D["seg3"] * 1000))

        # seg4: plan a dawn shift for a rider with asthma
        await page.fill("#start", "05:00")
        await page.fill("#end", "11:00")
        await page.select_option("#work", "rider")
        await page.select_option("#sensitivity", "asthma")
        await page.click("#plan-btn")
        await page.wait_for_selector(".shift-hour")
        await page.wait_for_timeout(int(D["seg4"] * 1000))

        # seg5: same forecast, different job
        await page.select_option("#work", "construction")
        await page.select_option("#sensitivity", "none")
        await page.click("#plan-btn")
        await page.wait_for_timeout(1200)
        await page.locator(".how").scroll_into_view_if_needed()
        await page.wait_for_timeout(int(D["seg5"] * 1000) - 1200)

        # seg6: sandbox
        await page.locator(".sandbox").scroll_into_view_if_needed()
        for value in ["4", "2", "9", "250", "6"]:
            await page.fill("#s-temp", value)
            await page.dispatch_event("#s-temp", "input")
            await page.wait_for_timeout(900)
        await page.wait_for_timeout(int(D["seg6"] * 1000) - 4500)

        await page.close()
        await ctx.close()
        await browser.close()
        print("recorded", os.listdir(OUT))


asyncio.run(main())
