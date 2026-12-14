import re
import time
from typing import List, Optional
import pytest
from playwright.sync_api import Page, expect
from playwright.sync_api import TimeoutError as PlaywrightTimeout
from pages.base_page import BasePage
from locators.clients_locators import ClientsLocators as L
from locators.common_locators import CommonLocators as C
from locators.login_locators import LoginLocators
from utils.common_utils import log, recent_bad_responses, save_screenshot

VALIDATION_PAUSE_MS = 3000     # how long the green-highlighted result stays on screen


class ClientsPage(BasePage):
    FILTER_KEY = "delivery_manager"      # data-key / react-admin source
    FILTER_LABEL = "Delivery Manager"    # column header text
    PLACEHOLDER_RE = re.compile(r"^\s*(select|choose|please select|--)", re.I)

    def __init__(self, page: Page):
        super().__init__(page)
        self.add_filter_btn = page.locator(L.ADD_FILTER_BTN).first
        self.delivery_manager_item = page.locator(L.filter_menu_item(self.FILTER_KEY))
        self.create_btn = page.locator(L.CREATE_BTN).first
        self.rows = page.locator(L.TABLE_ROWS)

    # ---------- actions ----------
    def click_add_filter(self):
        self.click(self.add_filter_btn)
        self.delivery_manager_item.wait_for(state="visible")

    def click_create(self, log_in_again=None):
        """Click Create. If the button is missing (the restored login came without its permissions),
        1) refresh and look again, 2) log in again from scratch (log_in_after_clearing) and look again."""
        steps = [("first look", None), ("after refresh", self.page.reload)]
        if log_in_again:
            steps.append(("after a fresh login", log_in_again))
        for name, action in steps:
            if action:
                log.warning("Create button missing - trying again (%s)", name)
                action()
                self.page.goto("/#/clients", wait_until="domcontentloaded")
            try:
                self.create_btn.wait_for(state="visible", timeout=10000)
                break
            except PlaywrightTimeout:
                continue
        try:
            self.click(self.create_btn)
        except PlaywrightTimeout:
            raise AssertionError(self._why_no_create_button()) from None
        expect(self.page).to_have_url(re.compile(r"#/clients/create/?$"))

    def _why_no_create_button(self) -> str:
        """Describe what the page shows instead of the Create button (to find the cause)."""
        shot = save_screenshot(self.page, "no_create_button", add_time=True)
        login_form = self.page.locator(LoginLocators.PASSWORD_INPUT).first.is_visible()
        rows = self.rows.count()
        alerts = " | ".join(t.strip() for t in self.page.locator("[role='alert']").all_inner_texts() if t.strip())
        text = " ".join(self.page.locator("body").inner_text().split())[:250]
        return (f"The Create button did not appear on the Clients list. URL={self.page.url}  "
                f"login form showing={login_form}  table rows={rows}  alerts='{alerts}'  "
                f"page text='{text}'  server errors seen: {recent_bad_responses(self.page)}  "
                f"(screenshot: {shot})")

    def open_client_by_id(self, client_id):
        """Open a client straight from its id (#/clients/<id>) - no searching through pages."""
        if self.page.url.rstrip("/").endswith(f"#/clients/{client_id}"):
            # already on this client's page: going to the same address would NOT reload the form
            # (it would keep whatever was typed) - so refresh the page to get what is really saved
            self.page.reload(wait_until="domcontentloaded")
        else:
            self.page.goto(f"/#/clients/{client_id}", wait_until="domcontentloaded")
        expect(self.page).to_have_url(re.compile(rf"#/clients/{re.escape(str(client_id))}(/show)?/?$"))
        if self.page.url.rstrip("/").endswith("/show"):
            self.click(self.page.locator(L.EDIT_BTN).first)
            expect(self.page).to_have_url(re.compile(rf"#/clients/{re.escape(str(client_id))}/?$"))

    def _find_client_row(self, name: str, max_pages: int = 100):
        """The list row for `name`. Goes to the next page until the client is found
        (first row of the first page if name is blank)."""
        self.rows.first.wait_for(state="visible")
        if not name:
            return self.rows.first
        pattern = re.compile(re.escape(name), re.I)
        for page_number in range(1, max_pages + 1):
            match = self.rows.filter(has_text=pattern)
            if match.count():
                print(f"\n[CLIENT FOUND] '{name}' on page {page_number}")
                return match.first
            next_btn = self.page.locator(L.NEXT_PAGE_BTN).first
            if next_btn.count() == 0 or next_btn.is_disabled():
                raise AssertionError(
                    f"Client '{name}' was not found in the list ({page_number} page(s) checked)."
                )
            first_row_before = self.rows.first.inner_text()
            next_btn.click()
            expect(self.rows.first).not_to_have_text(first_row_before)   # wait for the next page
        raise AssertionError(f"Client '{name}' not found after {max_pages} pages.")

    def open_client(self, name: str = ""):
        """Open a client from the list: the row containing `name` (first row if name is blank).
        Ends on the client's EDIT page (clicks Edit first if the app opens a read-only page)."""
        row = self._find_client_row(name)
        cell = row.locator(L.ROW_CELLS).filter(has_text=re.compile(re.escape(name) if name else r"\S")).first
        cell.click()
        client_url = re.compile(r"#/clients/(?!create)[^/]+(/show)?/?$")
        expect(self.page).to_have_url(client_url)
        if self.page.url.rstrip("/").endswith("/show"):
            self.click(self.page.locator(L.EDIT_BTN).first)
            expect(self.page).to_have_url(re.compile(r"#/clients/(?!create)[^/]+/?$"))

    def filter_by_delivery_manager(self, name: Optional[str] = None, attempts: int = 3) -> str:
        """Add the Delivery Manager filter and pick `name`.  If a step fails (empty dropdown, wrong
        dropdown ...) the page is REFRESHED and everything is tried again, up to `attempts` times.
        Returns the name that was selected."""
        for attempt in range(1, attempts + 1):
            try:
                log.info("Filter attempt %s/%s: Delivery Manager = %s", attempt, attempts, name or "(first)")
                self.click_add_filter()
                self.tick_delivery_manager()
                chosen = self.select_delivery_manager(name)
                log.info("Filter OK: selected '%s'", chosen)
                return chosen
            except (AssertionError, PlaywrightTimeout) as problem:
                log.warning("Filter attempt %s/%s FAILED: %s | server errors: %s", attempt, attempts,
                            str(problem).splitlines()[0][:300], recent_bad_responses(self.page))
                if attempt == attempts:
                    raise
                log.warning("Filter: refreshing the page and trying again (URL now: %s)", self.page.url)
                self.page.reload()
                self.rows.first.wait_for(state="visible")

    def tick_delivery_manager(self):
        item = self.delivery_manager_item
        # aria-checked="true" means the filter is already added; clicking would remove it
        if item.get_attribute("aria-checked") != "true":
            item.click()
        else:
            self.page.keyboard.press("Escape")

    def _dropdown(self):
        """The Delivery Manager filter dropdown.  NOT the 'Rows per page' dropdown under the table
        (its choices are 5, 10, 25, 50) - that one is always on the page, so it must never be
        picked just because the filter dropdown has not appeared yet."""
        own = self.page.locator(L.filter_dropdown(self.FILTER_KEY))
        try:
            own.first.wait_for(state="visible", timeout=8000)
            log.info("Filter: found the Delivery Manager dropdown by its name")
            return own.first
        except PlaywrightTimeout:
            others = self.page.locator(f"{C.COMBOBOX}:not([class*='MuiTablePagination'])")
            others.last.wait_for(state="visible", timeout=8000)
            log.warning("Filter: dropdown not found by name - using the last dropdown that is not 'Rows per page'")
            return others.last

    def select_delivery_manager(self, name: Optional[str] = None) -> str:
        """Open the Delivery Manager dropdown and pick `name` (first option if None).
        Returns the name that was selected."""
        page = self.page
        self._dropdown().click()

        options = page.locator(C.OPTION)
        options.first.wait_for(state="visible")
        # ignore blank rows and placeholders such as "Select ...", and wait until the list is loaded
        real = options.filter(has_text=re.compile(r"\S")).filter(has_not_text=self.PLACEHOLDER_RE)
        last, since, deadline = -1, time.time(), time.time() + 8
        while time.time() < deadline:
            n = real.count()
            if n != last:
                last, since = n, time.time()
            elif n >= 1 and time.time() - since > 0.7:
                break
            time.sleep(0.1)

        log.info("Filter: the dropdown offers %s", [t.strip() for t in real.all_inner_texts()][:12])
        if name:
            matches = real.filter(has_text=re.compile(rf"^\s*{re.escape(name)}\s*$"))
            if matches.count() == 0:
                raise AssertionError(
                    f"Delivery Manager '{name}' is not in the dropdown. "
                    f"Available: {[t.strip() for t in real.all_inner_texts()]}"
                )
            option = matches.first
        else:
            option = real.first
        choice = option.inner_text().strip()
        option.click()

        expect(page.locator(C.LISTBOX_OPEN)).to_be_hidden()
        page.wait_for_load_state("networkidle")
        return choice

    # ---------- reading the list ----------
    def get_delivery_manager_values(self) -> List[str]:
        self.rows.first.wait_for(state="visible")

        cells = self.page.locator(L.column_cells(self.FILTER_KEY))
        if cells.count():
            return [t.strip() for t in cells.all_inner_texts()]

        # Fallback: find the column by its header text
        headers = [h.strip() for h in self.page.locator(L.TABLE_HEADERS).all_inner_texts()]
        idx = next(
            (i for i, h in enumerate(headers) if re.search(self.FILTER_LABEL, h, re.I)), None
        )
        assert idx is not None, f"Column '{self.FILTER_LABEL}' not found. Headers: {headers}"
        values = []
        for i in range(self.rows.count()):
            tds = self.rows.nth(i).locator(L.ROW_CELLS)
            if tds.count() > idx:
                values.append(tds.nth(idx).inner_text().strip())
        return values

    def _show_result(self, name: str, values: List[str]):
        """Make the validation visible: print the values, outline the cells, hold the page."""
        print(f"\n[VALIDATION PASSED] {len(values)} rows, all Delivery Manager = '{name}'")
        print(f"[VALUES] {values}")
        cells = self.page.locator(L.column_cells(self.FILTER_KEY))
        if cells.count():
            cells.evaluate_all(
                "els => els.forEach(e => { e.style.outline='3px solid limegreen';"
                " e.style.backgroundColor='#e8ffe8'; })"
            )
            cells.first.scroll_into_view_if_needed()
        self.page.wait_for_timeout(VALIDATION_PAUSE_MS)

    def verify_only_delivery_manager(self, name: str, timeout_s: int = 25):
        """Retries until the list has refreshed and every row shows `name`."""
        deadline = time.time() + timeout_s
        values: List[str] = []
        last_problem = ""
        while time.time() < deadline:
            self.page.wait_for_load_state("networkidle")
            if self.rows.count():
                try:
                    values = self.get_delivery_manager_values()
                except AssertionError as problem:      # table still loading (e.g. empty headers)
                    last_problem, values = str(problem), []
                    time.sleep(0.5)
                    continue
                if values and all(v.lower() == name.lower() for v in values):
                    self._show_result(name, values)
                    return
            time.sleep(0.5)
        assert values, f"No rows displayed after applying the filter. {last_problem}"
        unexpected = {v for v in values if v.lower() != name.lower()}
        assert not unexpected, f"Expected only '{name}', but list also shows: {unexpected}"


@pytest.fixture
def clients_page(page):
    return ClientsPage(page)


# ---------------- scenario starting point ----------------
@pytest.fixture
def create_page(logged_in, dashboard_page, clients_page, client_form):
    """Login -> dashboard check -> Clients -> click Create. The test starts on the empty create form.
    (Used by every create-client test, so these 4 steps are written only once.)"""
    dashboard_page.verify_loaded()          # 1 dashboard is showing
    dashboard_page.go_to_clients()          # 2 open the Clients list
    clients_page.click_create()             # 3 click the Create button
    client_form.wait_loaded()               # 4 the empty form is open
