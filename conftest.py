"""Root conftest: every fixture lives here, so the test files contain ONLY tests."""
import json
import os
import time
from pathlib import Path

import pytest
from dotenv import load_dotenv
from playwright.sync_api import expect

load_dotenv(Path(__file__).parent / ".env")     # must run before the project imports below

# =====================================================================
#  URL + LOGIN: the ONLY place these three values are read (from .env)
# =====================================================================
BASE_URL_1 = os.path.expandvars("$BASE_URL").rstrip("/")
APP_USERNAME = os.path.expandvars("$APP_USERNAME")
APP_PASSWORD = os.path.expandvars("$APP_PASSWORD")
# =====================================================================

# ---- Fake Save: False = the create scenarios save REAL clients; True = Save is faked, nothing is saved.
#      (The edit scenarios always create real clients.)  You can also switch it for ONE run only:
#      MOCK_SAVE=true pytest ...
# True  = the first test logs in, the other tests reuse that saved login (faster, but the restored login
#         sometimes comes back WITHOUT its data: empty dropdowns, no Create button)
# False = every test logs in by itself (about 3-5 s slower per test, but a clean session each time)
REUSE_SAVED_LOGIN = False

MOCK_SAVE = False
if os.path.expandvars("$MOCK_SAVE").lower() in ("1", "true", "yes"):
    MOCK_SAVE = True

from utils.common_utils import install_mock_save, is_missing, log      # noqa: E402

# The page fixtures live in their page files (login_page, dashboard_page, clients_page, client_form, create_page); importing them here makes pytest see them:
from pages.login_page import login_page                                         # noqa: E402,F401
from pages.dashboard_page import dashboard_page                                 # noqa: E402,F401
from pages.clients_page import clients_page, create_page                        # noqa: E402,F401
from pages.client_form_page import client_form, new_client                                  # noqa: E402,F401

expect.set_options(timeout=15_000)      # "expect(...)" checks wait up to 15 s (Playwright default: 5 s)

# The first test that needs a login does it in ITS OWN window and saves the session here.
# Every later test starts from that saved session (no second login window).
saved_login = {}      # {"path": ..., "session_storage": ...}


# ---------------- URL + credentials ----------------
@pytest.fixture(scope="session")
def base_url():
    """Pages use relative paths like '/#/dashboard'; Playwright adds this URL in front."""
    if is_missing(BASE_URL_1, "BASE_URL"):
        pytest.exit("BASE_URL is not set. Copy .env.example to .env and fill it in.", returncode=2)
    return BASE_URL_1


def login_for_this_worker():
    """The email + password to use. Normal run: APP_USERNAME / APP_PASSWORD.
    Parallel run (pytest -n 3): worker 1 uses APP_USERNAME, worker 2 uses APP_USERNAME_2,
    worker 3 uses APP_USERNAME_3 ... (if those are not in .env, everybody uses the main one).
    Some apps allow only ONE active login per account - then each worker needs its own."""
    worker = os.environ.get("PYTEST_XDIST_WORKER", "gw0")          # "gw0", "gw1", ... (gw0 = normal run)
    number = int(worker[2:]) + 1                                    # 1, 2, 3 ...
    if number > 1:
        user = os.path.expandvars(f"$APP_USERNAME_{number}")
        password = os.path.expandvars(f"$APP_PASSWORD_{number}")
        if not is_missing(user, f"APP_USERNAME_{number}") and not is_missing(password, f"APP_PASSWORD_{number}"):
            return user, password
    return APP_USERNAME, APP_PASSWORD


@pytest.fixture
def credentials():
    if is_missing(APP_USERNAME, "APP_USERNAME") or is_missing(APP_PASSWORD, "APP_PASSWORD"):
        pytest.skip("Set your REAL APP_USERNAME and APP_PASSWORD in .env")
    return login_for_this_worker()


# ---------------- browser window ----------------
# Headed (you watch it): maximised window, page uses the whole screen.
# Headless (GitHub / no --headed): there is no screen, so Chromium's window is only 800x600 and the page
# switches to its small-screen layout (the Create button can disappear). A fixed big size avoids that.
HEADLESS_SIZE = {"width": 1920, "height": 1080}


@pytest.fixture(scope="session")
def browser_type_launch_args(browser_type_launch_args, pytestconfig):
    if pytestconfig.getoption("headed"):
        return {**browser_type_launch_args, "args": ["--start-maximized"]}
    return browser_type_launch_args


@pytest.fixture(scope="session")
def browser_context_args(browser_context_args, pytestconfig):
    if pytestconfig.getoption("headed"):
        return {**browser_context_args, "no_viewport": True}
    return {**browser_context_args, "viewport": HEADLESS_SIZE}


@pytest.fixture
def context(new_context, request, base_url):
    """A fresh browser window per test. Tests marked @pytest.mark.no_auth start logged out;
    all others start from the login saved by the first test."""
    if request.node.get_closest_marker("no_auth") or not saved_login or not REUSE_SAVED_LOGIN:
        ctx = new_context()
    else:
        ctx = new_context(storage_state=saved_login["path"])           # cookies + localStorage
        age = int(time.time() - saved_login.get("time", time.time()))
        keys = list(json.loads(saved_login["session_storage"] or "{}"))
        log.info("Starting from the saved login (%s s old); sessionStorage keys restored: %s", age, keys)
        if saved_login["session_storage"] not in ("", "{}"):
            # the app keeps (part of) its login in sessionStorage: put it back - only the keys that are
            # missing, so a page refresh never overwrites what the app has updated in the meantime
            ctx.add_init_script(
                "(() => { if (location.origin === %s) { const d = %s;"
                " for (const k in d) { if (sessionStorage.getItem(k) === null) sessionStorage.setItem(k, d[k]); } } })();"
                % (json.dumps(base_url), saved_login["session_storage"])
            )
    if MOCK_SAVE and request.node.get_closest_marker("saves_client"):
        install_mock_save(ctx)      # only the tests that really save a client
    return ctx


# ---------------- logged-in page ----------------
def _save_login(page, tmp_path_factory):
    path = str(tmp_path_factory.mktemp("auth") / "state.json")
    page.context.storage_state(path=path)
    saved_login["path"] = path
    saved_login["session_storage"] = page.evaluate("() => JSON.stringify(sessionStorage)")
    saved_login["time"] = time.time()
    log.info("Login saved for the next tests (sessionStorage keys: %s)", list(json.loads(saved_login["session_storage"])))


# --- switched OFF (commented): keep_newest_login ---
# @pytest.fixture(autouse=True)
# def keep_newest_login(request, page, tmp_path_factory):
#     """The login test logs in AGAIN with the same account. Some apps then cancel the older login,
#     which would break the saved login of the tests that run after it. So after the login test,
#     the NEWEST login is saved and the following tests start from that one."""
#     yield
#     if request.node.get_closest_marker("no_auth"):
#         try:
#             if "#/dashboard" in page.url:
#                 _save_login(page, tmp_path_factory)
#         except Exception:
#             pass


@pytest.fixture
def logged_in(page, login_page, dashboard_page, credentials, tmp_path_factory):
    """Gives the test a page that is logged in.
    - first test of the run: logs in here (one login) and saves the session
    - later tests: open the dashboard with the saved session (no login)"""
    if not REUSE_SAVED_LOGIN:
        login_page.load()
        login_page.login(*credentials)                  # every test logs in by itself
    elif not saved_login:
        login_page.load()
        login_page.login(*credentials)
        _save_login(page, tmp_path_factory)
    elif dashboard_page.open_with_saved_session():
        print("\n[SESSION] saved login was not accepted - logging in again")
        login_page.login(*credentials)
        _save_login(page, tmp_path_factory)
    return page


# --- switched OFF (commented): log_in_again ---
# @pytest.fixture
# def log_in_again(page, login_page, credentials, tmp_path_factory):
#     """Returns a function that throws away the saved login and logs in from scratch.
#     Used when the restored login came back without its permissions (no Create button)."""
#     def do_it():
#         log.warning("Logging in again from scratch (saved login had no Create button)")
#         page.context.clear_cookies()
#         page.goto("/#/login")
#         page.evaluate("() => { localStorage.clear(); sessionStorage.clear(); }")
#         page.reload()
#         login_page.login(*credentials)
#         _save_login(page, tmp_path_factory)
#     return do_it


# ---------------- the log file ----------------
@pytest.hookimpl(tryfirst=True)
def pytest_configure(config):
    """Everything that is logged (login steps, dropdown choices, server answers, create requests...)
    is ALSO written to a .log file:  reports/lifeline.log
    (in a parallel run every worker gets its own file: reports/lifeline_gw0.log, lifeline_gw1.log ...)"""
    worker = os.environ.get("PYTEST_XDIST_WORKER")
    config.option.log_file = f"reports/lifeline_{worker}.log" if worker else "reports/lifeline.log"
    config.option.log_file_level = "INFO"
    config.option.log_file_format = "%(asctime)s %(levelname)-7s %(message)s"
    config.option.log_file_date_format = "%Y-%m-%d %H:%M:%S"


def pytest_runtest_logstart(nodeid, location):
    log.info("=" * 20 + " TEST START: %s", nodeid)


# ---------------- "run this test only if that one passed" ----------------
PASSED_TESTS = set()          # function names of the tests that passed in this worker


def pytest_runtest_setup(item):
    """A test marked  @pytest.mark.depends_on("test_a")  is SKIPPED unless test_a has already passed.
    (Both tests must run on the same worker - give them the same xdist_group - and test_a must be
    ABOVE it in the file.)"""
    marker = item.get_closest_marker("depends_on")
    if marker:
        for needed in marker.args:
            if needed not in PASSED_TESTS:
                pytest.skip(f"skipped: '{needed}' did not pass first (or did not run)")


def pytest_runtest_logreport(report):
    """Write the result of each step of every test (setup / test / teardown) to the log."""
    if report.when == "call" and report.passed:
        PASSED_TESTS.add(report.nodeid.split("::")[-1].split("[")[0])
    if report.when == "call" or report.failed or report.skipped:
        log.info("TEST %s [%s]: %s", report.when.upper(), report.nodeid, report.outcome.upper())
    if report.failed:
        log.error("FAILURE DETAILS for %s:\n%s", report.nodeid, str(report.longrepr)[-3000:])
    if report.skipped:
        log.info("SKIPPED because: %s", str(report.longrepr)[-300:])