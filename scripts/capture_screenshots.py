"""Capture the fictional sample. Run python scripts/capture_screenshots.py [URL]."""

import argparse
from pathlib import Path

from playwright.sync_api import Locator, Page, expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
IMAGES = ROOT / "docs/img"
SIZE = {"width": 1600, "height": 1000}


def wait_for_dashboard(page: Page) -> None:
    """Wait for the chart and Streamlit rerun, including the locally served fonts."""
    chart = page.get_by_test_id("stPlotlyChart")
    chart.locator(".barlayer path:visible").first.wait_for()
    chart.locator(".scatterlayer path.point:visible").last.wait_for()
    page.locator('[data-testid="stSpinner"]:visible, [data-stale="true"]:visible').first.wait_for(
        state="hidden"
    )
    page.evaluate("document.fonts.ready")


def scroll_to(container: Locator, target: Locator | None = None, y: int = 75, ms: int = 0) -> None:
    """Align a heading inside a Streamlit scroll area, or return to the top."""
    top = 0
    if target is not None:
        target.wait_for()
        top = container.evaluate("el => el.scrollTop") + target.bounding_box()["y"] - y
    container.evaluate("""(el, [top, ms]) => new Promise(resolve => {
        const from = el.scrollTop, start = performance.now();
        const to = Math.max(0, Math.min(top, el.scrollHeight - el.clientHeight));
        function tick(now) {
            const t = ms ? Math.min(1, Math.max(0, (now-start)/ms)) : 1;
            el.scrollTop = from + (to-from) * (1-Math.cos(Math.PI*t))/2;
            if (t < 1) requestAnimationFrame(tick);
            else requestAnimationFrame(() => resolve());
        }
        requestAnimationFrame(tick);
    })""", [top, ms])


def capture(page: Page, url: str) -> None:
    """Show the overview, both loans and each pair of sensitivity tables."""
    IMAGES.mkdir(parents=True, exist_ok=True)
    page.goto(url, wait_until="domcontentloaded")
    main = page.get_by_test_id("stMain")
    wait_for_dashboard(page)
    # Compact the tables slightly so both closing balances fit in one still.
    page.add_style_tag(content="""
        .stMainBlockContainer {padding-bottom: 360px !important}
        table.finance.dataframe :is(th, td) {padding-block: 7px}
    """)

    def save(name: str, first: Locator, last: Locator) -> None:
        page.mouse.move(0, 0)
        page.evaluate("document.fonts.ready")
        for edge in (first, last):
            expect(edge).to_be_in_viewport(ratio=0.95)
        path = IMAGES / f"{name}.png"
        page.screenshot(path=path, animations="disabled")
        print(path)

    scroll_to(main)
    save("dashboard", main.locator(".company"), main.locator(".finance.bridge tr").last)
    tabs = main.get_by_role("tablist")
    main.get_by_role("tab", name="Debt schedule").click()
    balances = main.get_by_text("Closing debt", exact=True)
    balances.last.wait_for()
    scroll_to(main, tabs)
    save("detail", balances.first, balances.last)

    main.get_by_role("tab", name="Sensitivity").click()
    grids = main.locator("table.heat")
    expect(grids).to_have_count(4)
    scroll_to(main, tabs)
    # Crop the next section at the whitespace between the two pairs of grids.
    bottom = grids.nth(1).evaluate("el => el.getBoundingClientRect().bottom")
    main.evaluate("(el, y) => el.style.clipPath = 'inset(0 0 ' + (innerHeight-y-8) + 'px)'", bottom)
    save("pricing", grids.nth(0), grids.nth(1))
    main.evaluate("el => el.style.clipPath = ''")
    scroll_to(main, main.get_by_text("Leverage × exit year · IRR", exact=True), y=65)
    save("timing", grids.nth(2), grids.nth(3))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url", nargs="?", default="http://localhost:8501")
    parser.add_argument("--url", dest="app_url")
    args = parser.parse_args()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page(viewport=SIZE, device_scale_factor=1)
            capture(page, args.app_url or args.url)
        finally:
            browser.close()


if __name__ == "__main__":
    main()
