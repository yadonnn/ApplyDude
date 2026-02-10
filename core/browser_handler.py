"""
browser_handler.py — Playwright 브라우저 라이프사이클 관리

persistent context 생성, stealth 적용, 탭 관리 등을 담당합니다.
"""

from typing import Any

from playwright.async_api import BrowserContext, Page, Playwright

from utils.config_loader import PROJECT_ROOT


class BrowserHandler:
    """Playwright persistent-context 브라우저 세션을 관리하는 클래스."""

    def __init__(self, cfg: dict[str, Any]) -> None:
        self._browser_cfg: dict[str, Any] = cfg.get("browser", {})
        self._context: BrowserContext | None = None
        self._has_stealth: bool = False

        try:
            from playwright_stealth import Stealth  # noqa: F401
            self._has_stealth = True
        except ImportError:
            self._has_stealth = False

    # ── 라이프사이클 ────────────────────────────────────────────

    async def launch(self, playwright: Playwright) -> BrowserContext:
        """persistent context 를 시작하고 반환."""
        user_data_dir = str(
            PROJECT_ROOT / self._browser_cfg.get("user_data_dir", "user_data_dir")
        )
        viewport = self._browser_cfg.get("viewport", {"width": 1280, "height": 960})
        args = self._browser_cfg.get("args", [])
        ignore_default = self._browser_cfg.get("ignore_default_args", [])

        print(f"🚀 Starting browser... (user_data: {user_data_dir})")

        self._context = await playwright.chromium.launch_persistent_context(
            user_data_dir,
            headless=self._browser_cfg.get("headless", False),
            viewport=viewport,
            args=args,
            ignore_default_args=ignore_default,
        )
        return self._context

    async def close(self) -> None:
        """context 종료."""
        if self._context:
            await self._context.close()
            self._context = None

    # ── 페이지·탭 ───────────────────────────────────────────────

    def get_first_page(self) -> Page | None:
        """열린 첫 번째 페이지를 반환. 없으면 None."""
        if self._context and self._context.pages:
            return self._context.pages[0]
        return None

    async def new_page(self) -> Page:
        """새 탭 생성."""
        assert self._context is not None
        return await self._context.new_page()

    async def apply_stealth(self, page: Page) -> None:
        """playwright-stealth 적용 (설치된 경우에만)."""
        if not self._has_stealth:
            return
        from playwright_stealth import Stealth  # noqa: WPS433

        stealth = Stealth()
        await stealth.apply_stealth_async(page)
        print("🛡️  Stealth mode applied")

    def switch_tab(self, current_page: Page) -> Page | None:
        """다음 유효 탭으로 전환. 유효 탭이 없으면 None 반환."""
        if not self._context or not self._context.pages:
            return None

        skip = ["recaptcha", "about:blank", "chrome-extension://", "devtools://"]
        valid = [
            pg
            for pg in self._context.pages
            if not any(s in pg.url.lower() for s in skip)
        ]
        if not valid:
            return None

        try:
            idx = valid.index(current_page) if current_page in valid else -1
            return valid[(idx + 1) % len(valid)]
        except ValueError:
            return valid[0]

    @property
    def context(self) -> BrowserContext | None:
        return self._context
