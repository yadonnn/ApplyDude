"""
imag.py — 바운딩 박스 스크린샷 + 요소 로그 저장 도구 (리팩터링 버전)

실행:
    python imag.py

프로세스:
    1. config.yaml 에서 설정 로드
    2. BrowserHandler 로 Playwright headful 브라우저 실행
    3. DomHandler 로 JS 주입 → 요소 탐색 → 바운딩 박스 렌더링
    4. image_processor 로 스크롤 분할 스크린샷 합성
    5. 요소 정보 JSON 로그 저장

출력 디렉터리: output/  (config.yaml 에서 변경 가능)
"""

import asyncio
import datetime
import json
import os
from typing import Any

from playwright.async_api import Page, async_playwright

from core.browser_handler import BrowserHandler
from core.dom_handler import DomHandler
from core.image_processor import merge_screenshots_by_position
from utils.config_loader import load_config, resolve_path


# ─────────────────────────────────────────────────────────────────
# 메인 분석 함수
# ─────────────────────────────────────────────────────────────────
async def generate_tagged_image(
    page: Page,
    dom: DomHandler,
    output_dir: str,
    scraper_cfg: dict[str, Any],
) -> dict:
    """
    페이지의 인터랙터블 요소에 바운딩 박스를 그리고
    스크린샷 + 요소 JSON 을 저장한다.

    Returns:
        { "image_path": str, "elements_path": str, "elements": list }
    """
    if page.is_closed():
        print("  ⚠ Page is closed.")
        return {}

    scroll_overlap = scraper_cfg.get("scroll_overlap_px", 200)
    max_screenshots = scraper_cfg.get("max_screenshots", 10)

    os.makedirs(output_dir, exist_ok=True)
    timestamp = datetime.datetime.now().strftime("%H%M%S")
    image_path = os.path.join(output_dir, f"tagged_{timestamp}.png")
    elements_path = os.path.join(output_dir, f"elements_{timestamp}.json")

    elements: list[dict] = []
    final_image_bytes = b""
    is_scrollable = False

    try:
        # 1) JS 주입
        await dom.inject_js(page)

        # 2) 요소 발견
        elements = await dom.discover_elements(page)
        if not elements:
            print("  ⚠ No interactable elements found.")
            return {}

        radio_count = sum(1 for e in elements if e.get("isRadioOrCheckbox"))
        print(f"  📋 Found {len(elements)} elements (radio/checkbox: {radio_count})")

        # 3) 스크롤 가능 여부
        is_scrollable = await page.evaluate("isWindowScrollable()")

        if is_scrollable:
            # ── 스크롤 분할 모드 ─────────────────────────
            print("  📜 Scrollable page → split screenshot mode")

            hidden_count = await dom.hide_fixed(page)
            if hidden_count:
                print(f"  🔇 Hidden {hidden_count} fixed/sticky elements")

            original_scroll = await page.evaluate("getScrollInfo()")
            orig_x = original_scroll.get("scrollX", 0)
            orig_y = original_scroll.get("scrollY", 0)

            await page.evaluate("scrollToTop()")
            await asyncio.sleep(0.1)

            screenshots: list[bytes] = []
            positions: list[int] = []
            prev_scroll_y = -30.0

            while len(screenshots) < max_screenshots:
                current_y = await page.evaluate("() => window.scrollY")

                if abs(prev_scroll_y - current_y) < 25 and len(screenshots) > 0:
                    break

                await dom.inject_js(page)
                viewport_elements = await dom.discover_elements(page)
                if viewport_elements:
                    await dom.draw_boxes(page, viewport_elements)

                await dom.hide_fixed(page)

                screenshot = await page.screenshot(full_page=False)
                screenshots.append(screenshot)
                positions.append(int(current_y))
                print(f"    📸 Screenshot #{len(screenshots)} at scrollY={int(current_y)}")

                await dom.remove_boxes(page)
                prev_scroll_y = current_y
                await page.evaluate(f"scrollToNextPage({scroll_overlap})")
                await asyncio.sleep(0.1)

            if screenshots:
                final_image_bytes = merge_screenshots_by_position(screenshots, positions)
                print(f"  🧩 Merged {len(screenshots)} screenshots")

            await dom.restore_fixed(page)
            await page.evaluate(f"scrollToXY({orig_x}, {orig_y})")

        else:
            # ── 단일 뷰포트 모드 ─────────────────────────
            print("  📄 Non-scrollable page → single screenshot mode")
            await dom.draw_boxes(page, elements)

            overlay_info = await page.evaluate("""
                () => {
                    const c = document.querySelector("#boundingBoxContainer");
                    return { hasContainer: !!c, markerCount: c ? c.querySelectorAll("div").length : 0 };
                }
            """)
            print(f"  🔲 Drew {overlay_info.get('markerCount', 0)} marker divs")

            final_image_bytes = await page.screenshot(full_page=False)

    except Exception as e:
        print(f"  ❌ Error: {e}")
        import traceback

        traceback.print_exc()
        return {}
    finally:
        try:
            await dom.remove_boxes(page)
        except Exception:
            pass

    # 이미지 저장
    if final_image_bytes:
        with open(image_path, "wb") as f:
            f.write(final_image_bytes)
        print(f"  📸 Image saved: {image_path}")

    # 요소 JSON 저장
    elements.sort(
        key=lambda el: (
            el.get("docRect", {}).get("top", 0),
            el.get("docRect", {}).get("left", 0),
        )
    )

    log_data = {
        "url": page.url,
        "timestamp": datetime.datetime.now().isoformat(),
        "viewport": await page.evaluate(
            "() => ({w: window.innerWidth, h: window.innerHeight})"
        ),
        "scrollable": is_scrollable,
        "total_elements": len(elements),
        "radio_checkbox_count": sum(
            1 for e in elements if e.get("isRadioOrCheckbox")
        ),
        "elements": elements,
    }

    with open(elements_path, "w", encoding="utf-8") as f:
        json.dump(log_data, f, indent=2, ensure_ascii=False)
    print(f"  📄 Elements saved: {elements_path}")

    return {
        "image_path": image_path,
        "elements_path": elements_path,
        "elements": elements,
    }


# ─────────────────────────────────────────────────────────────────
# Interactive CLI
# ─────────────────────────────────────────────────────────────────
async def main():
    cfg = load_config()
    browser_cfg = cfg.get("browser", {})
    scraper_cfg = cfg.get("scraper", {})

    output_dir = str(resolve_path(cfg, "scraper.output_dir"))

    browser = BrowserHandler(cfg)
    dom = DomHandler(cfg)

    async with async_playwright() as pw:
        context = await browser.launch(pw)
        page = browser.get_first_page() or await browser.new_page()

        await browser.apply_stealth(page)

        target_url = browser_cfg.get(
            "target_url", "https://example.com"
        )
        print(f"🌐 Navigating to: {target_url}")
        await page.goto(target_url, wait_until="networkidle")

        print("\n" + "=" * 60)
        print(" [Interactive Test Mode]")
        print("  Enter  = Analyze current page (auto scroll-split)")
        print("  t      = Switch tab")
        print("  Ctrl+C = Exit")
        print("=" * 60 + "\n")

        while True:
            try:
                user_input = await asyncio.to_thread(
                    input,
                    ">> Press Enter to analyze (t=switch tab, Ctrl+C=exit)... ",
                )

                # ── 탭 전환 ────────────────────────────────
                if user_input.strip().lower() == "t":
                    next_page = browser.switch_tab(page)
                    if next_page is None:
                        print("No valid tabs.")
                        continue
                    page = next_page
                    print(f"🔀 Switched to: {page.url}")
                    try:
                        await page.bring_to_front()
                    except Exception:
                        pass
                    continue

                # ── 닫힌 탭 처리 ──────────────────────────
                if page.is_closed():
                    ctx = browser.context
                    if ctx and ctx.pages:
                        page = ctx.pages[-1]
                        print(f"⚠ Previous tab closed. Switched to: {page.url}")
                    else:
                        page = await browser.new_page()
                        print("⚠ All tabs closed. Opened new tab.")

                # ── 분석 실행 ─────────────────────────────
                print(f"\n🔍 Analyzing: {page.url}")
                result = await generate_tagged_image(
                    page, dom, output_dir, scraper_cfg
                )

                if result and result.get("elements"):
                    el_count = len(result["elements"])
                    print(f"\n--- Result: {el_count} elements ---")
                    for el in result["elements"][:5]:
                        tag = el.get("tagName", "?")
                        txt = el.get("text", "")[:30]
                        eid = el.get("id", "?")
                        chk = ""
                        if el.get("isRadioOrCheckbox"):
                            chk = f" [{'✓' if el.get('checked') else '○'}]"
                        print(f"  [{eid}] <{tag}>{chk} {txt}")
                    if el_count > 5:
                        print(f"  ... and {el_count - 5} more")
                    print("-" * 40)
                else:
                    print("  No elements found.")

            except KeyboardInterrupt:
                print("\n👋 Exiting...")
                break
            except Exception as e:
                print(f"\n❌ Error: {e}")
                import traceback

                traceback.print_exc()

        await browser.close()


if __name__ == "__main__":
    asyncio.run(main())
