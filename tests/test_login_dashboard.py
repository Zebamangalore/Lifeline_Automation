import re
import pytest
from playwright.sync_api import expect


@pytest.mark.smoke
@pytest.mark.no_auth          # this test must start logged out
def test_login_lands_on_dashboard(login_page, dashboard_page, credentials, page, base_url):
    """Scenario 1: login -> dashboard displayed by default."""
    # STEP 1  open the login page
    login_page.load()
    # STEP 2  type username + password, click Login
    login_page.login(*credentials)

    # STEP 3  the dashboard is showing
    dashboard_page.verify_loaded()
    # STEP 4  and the URL is the dashboard URL
    expect(page).to_have_url(re.compile(re.escape(base_url) + r"/#/dashboard"))

    print(f"\n[LOGIN SUCCESS] dashboard opened: {page.url}")
    # page.wait_for_timeout(3000)          # keep the dashboard on screen so you can see it
