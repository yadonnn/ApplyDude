"""
dom_handler.py — DOM 요소 탐색, JS 주입, 바운딩 박스 렌더링

domUtils.js + boundingBox.js 를 페이지에 주입하고,
buildTreeFromBody() 를 통해 인터랙터블 요소를 탐색·보강합니다.
"""

import pathlib
from typing import Any

from playwright.async_api import Page

from utils.config_loader import PROJECT_ROOT


# ─── 인라인 JS ──────────────────────────────────────────────────

ENRICH_ELEMENTS_JS = """
(elements) => {
    const scrollTop  = window.pageYOffset || document.documentElement.scrollTop;
    const scrollLeft = window.pageXOffset || document.documentElement.scrollLeft;

    return elements.map(el => {
        const domEl = document.querySelector('[unique_id="' + el.id + '"]');
        if (!domEl) return el;

        const rect    = domEl.getBoundingClientRect();
        const cs      = window.getComputedStyle(domEl);
        const tagName = (el.tagName || '').toLowerCase();
        const inputType = (el.attributes && el.attributes.type || '').toLowerCase();
        const role    = (el.attributes && el.attributes.role || '').toLowerCase();

        const isRadio    = (tagName === 'input' && inputType === 'radio')    || role === 'radio';
        const isCheckbox = (tagName === 'input' && inputType === 'checkbox') || role === 'checkbox';
        const isRadioOrCheckbox = isRadio || isCheckbox;

        let checked = null;
        if (isRadioOrCheckbox) {
            checked = (tagName === 'input') ? !!domEl.checked
                                            : domEl.getAttribute('aria-checked') === 'true';
        }

        return {
            ...el,
            isRadioOrCheckbox,
            checked,
            cursor: cs.cursor,
            rect: {
                top: rect.top, left: rect.left,
                bottom: rect.bottom, right: rect.right,
                width: rect.width, height: rect.height,
            },
            docRect: {
                top: rect.top + scrollTop,  left: rect.left + scrollLeft,
                bottom: rect.bottom + scrollTop, right: rect.right + scrollLeft,
                width: rect.width, height: rect.height,
            },
        };
    });
}
"""

HIDE_FIXED_JS = """
() => {
    const hidden = [];
    for (const el of document.querySelectorAll('*')) {
        if (el.id === 'boundingBoxContainer') continue;
        const cs = window.getComputedStyle(el);
        if (cs.position === 'fixed' || cs.position === 'sticky') {
            hidden.push({
                element: el,
                originalDisplay: el.style.display,
                originalVisibility: el.style.visibility,
            });
            el.style.visibility = 'hidden';
        }
    }
    window.__hiddenFixedElements = hidden;
    return hidden.length;
}
"""

RESTORE_FIXED_JS = """
() => {
    const hidden = window.__hiddenFixedElements || [];
    for (const item of hidden) {
        item.element.style.visibility = item.originalVisibility;
    }
    window.__hiddenFixedElements = [];
    return hidden.length;
}
"""

SKIP_TAGS = {"body", "html", "head", "script", "style", "noscript", "meta", "link"}


class DomHandler:
    """페이지에 JS 를 주입하고 인터랙터블 요소를 탐색·조작하는 클래스."""

    def __init__(self, cfg: dict[str, Any]) -> None:
        js_files = cfg.get("scraper", {}).get("js_files", {})
        self._domutils_path: pathlib.Path = PROJECT_ROOT / js_files.get(
            "dom_utils", "domUtils.js"
        )
        self._bbox_path: pathlib.Path = PROJECT_ROOT / js_files.get(
            "bounding_box", "boundingBox.js"
        )

    # ── JS 주입 ─────────────────────────────────────────────────

    async def inject_js(self, page: Page) -> None:
        """domUtils.js + boundingBox.js 를 페이지에 주입."""
        domutils_code = self._domutils_path.read_text(encoding="utf-8")
        bbox_code = self._bbox_path.read_text(encoding="utf-8")
        await page.evaluate(domutils_code)
        await page.evaluate(bbox_code)

    # ── 요소 탐색 ───────────────────────────────────────────────

    @staticmethod
    def _flatten_tree(elements: list[dict]) -> list[dict]:
        """트리 구조 → flat list. children 제거."""
        flat: list[dict] = []
        for el in elements:
            children = el.pop("children", [])
            flat.append(el)
            if children:
                flat.extend(DomHandler._flatten_tree(children))
        return flat

    async def discover_elements(self, page: Page) -> list[dict]:
        """buildTreeFromBody → enrich. interactable 요소만 반환."""
        result = await page.evaluate(
            "async () => await buildTreeFromBody('main.frame', 0)"
        )
        tree_elements = result[0] if result else []
        if not tree_elements:
            return []

        flat_all = self._flatten_tree(tree_elements)

        interactable = [
            el
            for el in flat_all
            if el.get("interactable")
            and el.get("tagName", "").lower() not in SKIP_TAGS
        ]
        if not interactable:
            return []

        enriched: list[dict] = await page.evaluate(ENRICH_ELEMENTS_JS, interactable)
        return enriched

    # ── 바운딩 박스 ─────────────────────────────────────────────

    async def draw_boxes(self, page: Page, elements: list[dict]) -> None:
        """현재 뷰포트의 요소들에 바운딩 박스 그리기."""
        await page.evaluate("removeBoundingBoxes()")
        refs = [{"id": el["id"], "interactable": True} for el in elements]
        await page.evaluate("(els) => drawBoundingBoxes(els)", refs)
        # 렌더링 대기
        await page.evaluate(
            "() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))"
        )

    async def remove_boxes(self, page: Page) -> None:
        """바운딩 박스 오버레이 제거."""
        await page.evaluate("removeBoundingBoxes()")

    # ── fixed/sticky 제어 ───────────────────────────────────────

    async def hide_fixed(self, page: Page) -> int:
        """fixed/sticky 요소 숨기기. 숨긴 개수 반환."""
        return await page.evaluate(HIDE_FIXED_JS)

    async def restore_fixed(self, page: Page) -> int:
        """숨긴 fixed/sticky 요소 복원. 복원 개수 반환."""
        return await page.evaluate(RESTORE_FIXED_JS)
