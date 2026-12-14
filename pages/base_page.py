from playwright.sync_api import Page, Locator
from playwright.sync_api import TimeoutError as PlaywrightTimeout
from utils.common_utils import log

DEFAULT_TIMEOUT_MS = 30000     # how long clicks / waits may take


class BasePage:
    def __init__(self, page: Page):
        self.page = page
        self.page.set_default_timeout(DEFAULT_TIMEOUT_MS)

    def open(self, path: str):
        """`path` is relative (e.g. "/#/dashboard"); the base URL is added by Playwright."""
        # wait only until the page's HTML is ready ("domcontentloaded"), NOT for the "load" event:
        # "load" also waits for every picture / script / background request, which can take more than
        # 30 s when the server is busy (e.g. several browsers running at once)
        try:
            self.page.goto(path, wait_until="domcontentloaded", timeout=60000)
        except PlaywrightTimeout:
            log.warning("Opening %s took more than 60 s - trying once more", path)
            self.page.goto(path, wait_until="domcontentloaded", timeout=60000)

    def click(self, locator: Locator):
        locator.wait_for(state="visible")
        locator.click()

    def fill(self, locator: Locator, value: str):
        locator.wait_for(state="visible")
        locator.fill(value)
