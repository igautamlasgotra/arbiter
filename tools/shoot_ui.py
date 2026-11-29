"""Screenshot the interface for the report, in both appearances.

Run the web server first:

    python -m uvicorn arbiter.web.app:app --port 8011
    python tools/shoot_ui.py

The run-view shots drive a real offline run and wait for the timeline to
finish, so the figure in the report shows the interface in the state a reader
would actually see rather than an empty form. The offline provider is used
deliberately: a screenshot is not a result, and spending API quota to make a
picture would be silly.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "report" / "assets"
BASE = "http://127.0.0.1:8011"


def shoot(theme: str, view: str, name: str, *, run: bool, page,
          full_page: bool = False, scroll_to: str | None = None) -> None:
    url = f"{BASE}/?view=results" if view == "results" else BASE
    page.goto(url, wait_until="networkidle")
    page.evaluate(
        "t => { document.documentElement.setAttribute('data-theme', t);"
        "localStorage.setItem('arbiter-theme', t); }",
        theme,
    )

    if run:
        # Condition E on a code task, so the signal gate appears in the figure.
        page.select_option("#condition", "E")
        page.fill(
            "#task",
            "Write a function double_it(x) that returns twice the integer x.",
        )
        page.click("#offline")
        page.wait_for_selector(".event.final", timeout=90_000)
        page.wait_for_timeout(700)
    if view == "results":
        page.wait_for_timeout(1800)

    # A full-page screenshot renders a position:sticky header wherever the
    # viewport happened to be, which drops it into the middle of the image.
    # Pinning it to the top of the document is a capture concern only and
    # changes nothing about how the page behaves for a real visitor.
    if scroll_to:
        page.eval_on_selector(
            scroll_to,
            "el => el.scrollIntoView({block: 'center'})",
        )
        page.wait_for_timeout(400)
    elif full_page:
        page.add_style_tag(content="header{position:static !important;}")
    page.wait_for_timeout(350)
    path = OUT / name
    # Viewport-sized, not full page. A full-page capture of this
    # interface is about 2760x4080, which lands in the report as a
    # figure one and a half pages tall; the viewport crop shows the
    # same thing at a usable aspect ratio.
    page.screenshot(path=str(path), full_page=full_page)
    size = path.stat().st_size // 1024
    print(f"  {name}  {theme:5s} {view:8s} {size} KB")


def main() -> None:
    from playwright.sync_api import sync_playwright

    ap = argparse.ArgumentParser()
    ap.add_argument("--width", type=int, default=1380)
    ap.add_argument("--height", type=int, default=900)
    args = ap.parse_args()

    OUT.mkdir(parents=True, exist_ok=True)
    print(f"writing to {OUT}")

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            ctx = browser.new_context(
                viewport={"width": args.width, "height": args.height},
                device_scale_factor=2,  # the report is printed; 1x looks soft
            )
            page = ctx.new_page()
            errors: list[str] = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on(
                "console",
                lambda m: errors.append(m.text) if m.type == "error" else None,
            )

            # The run view is scrolled to the timeline so the captured
            # viewport shows the agent cards and the gate decision, which is
            # what the figure in the report is there to show.
            shoot("light", "run", "ui-run-light.png", run=True, page=page,
                  scroll_to=".event.gate")
            shoot("dark", "run", "ui-run-dark.png", run=True, page=page,
                  scroll_to=".event.gate")
            shoot("light", "results", "ui-results-light.png", run=False, page=page)

            if errors:
                print("\nconsole/page errors seen while rendering:")
                for e in dict.fromkeys(errors):
                    print("  -", e)
                sys.exit(1)
            print("\nno console or page errors")
        finally:
            browser.close()


if __name__ == "__main__":
    main()
