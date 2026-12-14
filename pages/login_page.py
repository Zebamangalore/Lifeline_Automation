import re
import pytest
from playwright.sync_api import Page, expect
from pages.base_page import BasePage
from locators.login_locators import LoginLocators as L
from utils.common_utils import log, log_bad_responses, pending_writes, recent_bad_responses, recent_writes, save_screenshot


class LoginPage(BasePage):
    def __init__(self, page: Page):
        super().__init__(page)
        self.username_input = page.locator(L.USERNAME_INPUT).first
        self.password_input = page.locator(L.PASSWORD_INPUT).first
        self.login_button = page.locator(L.LOGIN_BUTTON).first

    def load(self):
        self.open("/")

    def login(self, username: str, password: str, attempts: int = 3):
        """Log in. If the dashboard does not open, REFRESH the page and try again (up to `attempts`
        times). Everything is logged, so a failed run shows what happened."""
        messages = ""
        for attempt in range(1, attempts + 1):
            if "#/dashboard" in self.page.url:                       # already in
                log.info("Login: already on the dashboard (%s)", self.page.url)
                return
            log.info("Login attempt %s/%s as '%s' (page: %s)", attempt, attempts, username, self.page.url)
            self.fill(self.username_input, username)
            self.fill(self.password_input, password)
            typed_ok = (self.username_input.input_value() == username
                        and self.password_input.input_value() != "")
            log.info("Login: both boxes show what was typed = %s", typed_ok)
            self.click(self.login_button)
            try:
                expect(self.page).to_have_url(re.compile(r"#/dashboard"), timeout=15000)
                log.info("Login OK -> %s", self.page.url)
                return
            except AssertionError:
                waiting = pending_writes(self.page)
                if waiting:
                    # the login request was sent but the server has not answered yet (busy server):
                    # do NOT refresh (that would cancel it) - give it more time
                    log.warning("Login: the server has not answered yet (%s) - waiting up to 45 s more", waiting)
                    try:
                        expect(self.page).to_have_url(re.compile(r"#/dashboard"), timeout=45000)
                        log.info("Login OK (slow server) -> %s", self.page.url)
                        return
                    except AssertionError:
                        pass
                messages = " | ".join(
                    t.strip() for t in self.page.locator(L.ERROR_MESSAGES).all_inner_texts() if t.strip())
                log.warning("Login attempt %s/%s FAILED: page=%s typed_ok=%s messages='%s' server errors: %s "
                            "login answers: %s | login requests with NO answer: %s", attempt, attempts,
                            self.page.url, typed_ok, messages, recent_bad_responses(self.page),
                            recent_writes(self.page), pending_writes(self.page) or "none")
                if attempt < attempts:
                    log.warning("Login: refreshing the page and trying again")
                    self.page.reload()
                    self.page.wait_for_load_state("domcontentloaded")

        shot = save_screenshot(self.page, "login_failure")
        raise AssertionError(
            f"Login did not reach the dashboard after {attempts} attempts. URL={self.page.url}  "
            f"Messages on the login page: '{messages}'  Server errors seen: {recent_bad_responses(self.page)}  "
            f"Answers to the login request: {recent_writes(self.page)}  "
            f"Requests sent but never answered: {pending_writes(self.page) or 'none'}  "
            f"Screenshot: {shot}  -> check APP_USERNAME / APP_PASSWORD in .env, and whether the same "
            f"account is being used by several browsers at once"
        )


# ---------------- fixture (the starting point of every login scenario) ----------------
@pytest.fixture
def login_page(page):
    log_bad_responses(page)               # remembers every error answer from the server
    page.on("dialog", lambda dialog: dialog.accept())        # answer "leave this page?" pop-ups with OK
    return LoginPage(page)
