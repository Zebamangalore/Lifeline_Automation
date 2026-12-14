import re
import pytest
from playwright.sync_api import Page, expect
from pages.base_page import BasePage
from locators.dashboard_locators import DashboardLocators as L
from locators.login_locators import LoginLocators


class DashboardPage(BasePage):
    def __init__(self, page: Page):
        super().__init__(page)
        self.clients_menu = page.locator(L.CLIENTS_MENU)

    def load(self):
        self.open("/#/dashboard")

    def open_with_saved_session(self) -> bool:
        """Open the dashboard. Returns True if the login form appeared instead
        (i.e. the saved session was not accepted and a real login is needed)."""
        self.load()
        password = self.page.locator(LoginLocators.PASSWORD_INPUT).first
        menu = self.page.locator(L.SIDEBAR_ITEM).first
        password.or_(menu).first.wait_for(state="visible")
        return password.is_visible()

    def verify_loaded(self):
        expect(self.page).to_have_url(re.compile(r"#/dashboard"))
        expect(self.clients_menu).to_be_visible()

    def go_to_clients(self):
        self.click(self.clients_menu)
        expect(self.page).to_have_url(re.compile(r"#/clients/?$"))


@pytest.fixture
def dashboard_page(page):
    return DashboardPage(page)
