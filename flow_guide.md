# Lifeline automation - how everything works (step by step)

This guide answers four questions, then walks through every test:

1. How the browser is set up (headed, arguments, who passes them)
2. Where reports, screenshots, videos and logs are created
3. Which classes / methods each test calls (every test, in detail)
4. How the JSON data reaches the tests (with an example)

---------------------------------------------------------------------------------------------

## 0. The folders in one minute

| Folder / file | What it holds |
|---|---|
| `.env` | BASE_URL, APP_USERNAME, APP_PASSWORD (copy from `.env.example`) |
| `pytest.ini` | markers, log settings, and the default command-line options (`addopts`) |
| `conftest.py` (root) | browser settings, login fixtures, the log file, the `depends_on` rule |
| `tests/` | ONLY tests: `test_login_dashboard.py`, `test_clients_filter.py`, `test_client_create.py` |
| `pages/` | one class per page + its fixture: `BasePage`, `LoginPage`, `DashboardPage`, `ClientsPage`, `ClientFormPage` |
| `locators/` | one file per page, only CSS / text selectors (no logic) |
| `test_data/` | the JSON files + `client_fields.py` (the list of form fields) + `files/` (upload files) |
| `utils/common_utils.py` | the ONE helper file: `unique`, `load_json`, `save_screenshot`, logging helpers ... |
| `FLOW_GUIDE.md` | this guide |
| `reports/` | everything a run produces (report, log, screenshots, videos, traces) |

---------------------------------------------------------------------------------------------

## 1. How the browser is set up

### 1.1 The command and who reads what

```
pytest --headed -n 3
```

1. **pytest** starts and reads `pytest.ini`. The line `addopts = ...` is added to every command, so your
   command is really:

   ```
   pytest --headed -n 3 --dist loadgroup --browser chromium
          --screenshot only-on-failure --video retain-on-failure --tracing retain-on-failure
          --output reports/artifacts --html=reports/report.html --self-contained-html -v
   ```

2. **pytest-playwright** (the plugin) owns the options `--headed`, `--browser`, `--screenshot`, `--video`,
   `--tracing`, `--output`, `--slowmo`. It starts Playwright, launches the browser and gives the tests the
   fixtures `browser`, `new_context`, `context`, `page`.
3. **pytest-xdist** owns `-n` and `--dist loadgroup` (`-n 3` = 3 workers = 3 separate browsers).
4. **pytest-html** owns `--html` and `--self-contained-html`.
5. **conftest.py** changes some of the plugin's defaults by *overriding its fixtures* (next table).

| Option | Meaning |
|---|---|
| `--headed` | show the browser window (default: hidden / "headless"). Only on the command line, not in `addopts`, so unattended runs stay headless |
| `--browser chromium` | which browser (`firefox`, `webkit` also work) |
| `--slowmo 500` | optional: wait 500 ms between actions so you can watch |
| `--dist loadgroup` | with `-n`: tests that share an `xdist_group` name go to the SAME worker |
| `--screenshot only-on-failure` | the plugin takes a screenshot only when a test fails |
| `--video retain-on-failure` | a video is recorded for every test but kept only if it failed |
| `--tracing retain-on-failure` | a Playwright trace is recorded but kept only if the test failed |
| `--output reports/artifacts` | the folder for the three items above |
| `--html=reports/report.html --self-contained-html` | one HTML report file with everything inside |
| `-v` | one line per test in the terminal |

### 1.2 The arguments we pass to the browser (conftest.py)

```python
@pytest.fixture(scope="session")
def browser_type_launch_args(browser_type_launch_args):
    return {**browser_type_launch_args, "args": ["--start-maximized"]}     # open the window maximised

@pytest.fixture(scope="session")
def browser_context_args(browser_context_args):
    return {**browser_context_args, "no_viewport": True}                   # page fills the whole window
```

* `browser_type_launch_args` = the arguments used when the browser program starts. We keep the plugin's own
  values (`**browser_type_launch_args`, which includes `headless` from `--headed`) and add `--start-maximized`.
* `browser_context_args` = the settings of each browser window ("context"). `no_viewport: True` stops
  Playwright from forcing a small 1280x720 page, so the maximised window is really used.
  The plugin also puts the `base_url` into these arguments.

### 1.3 The base URL (why the pages use `"/#/dashboard"`)

```python
BASE_URL_1 = os.path.expandvars("$BASE_URL").rstrip("/")     # read ONCE, from .env

@pytest.fixture(scope="session")
def base_url():
    return BASE_URL_1
```

`load_dotenv(.env)` runs at the top of `conftest.py`, so `$BASE_URL`, `$APP_USERNAME`, `$APP_PASSWORD` are
available to `os.path.expandvars`. Every page uses a relative path (`self.page.goto("/#/dashboard")`) and
Playwright puts `base_url` in front of it.

### 1.4 What happens for ONE test, in order (the fixture chain)

```
 test asks for  ->  fixture  ->  which needs                          what it does
 ---------------------------------------------------------------------------------------------------
 browser            (plugin, once per worker)  browser_type_launch_args   starts Chromium (headed or headless)
 context            (conftest.py)              new_context                a NEW, empty browser window for this test
 page               (plugin)                   context                    one tab in that window
 login_page         (pages/login_page.py)      page                       LoginPage(page) + starts listening to network
 credentials        (conftest.py)              -                          (username, password) for this worker
 logged_in          (conftest.py)              page, login_page, ...      opens "/" and logs in
 dashboard_page / clients_page / client_form   page                       one page object each
 create_page        (pages/clients_page.py)    logged_in + the 3 above    dashboard check -> Clients -> Create -> form open
 new_client         (pages/client_form_page.py) create_page, ...          creates a client, opens its edit form
```

`REUSE_SAVED_LOGIN = False` (top of `conftest.py`) means every test gets a clean window and logs in itself.
Set it to `True` to log in once per worker and reuse that login (faster, but less reliable on this server).

Other settings that matter:

| Setting | Where | Value |
|---|---|---|
| `expect(...)` waits | `conftest.py`: `expect.set_options(timeout=15_000)` | 15 s |
| click / fill / wait waits | `BasePage.__init__`: `page.set_default_timeout(30000)` | 30 s |
| page opening (`goto`) | `BasePage.open` | up to 60 s, waits only for `domcontentloaded`, tries twice |
| browser pop-ups "leave page?" | `login_page` fixture: `page.on("dialog", accept)` | accepted automatically |
| the password / username | `login_for_this_worker()` | worker 1 = `APP_USERNAME`; worker 2 = `APP_USERNAME_2` ... (if set) |

---------------------------------------------------------------------------------------------

## 2. Where reports, screenshots, videos and logs go

Everything is under `reports/` (created automatically, replaced by the next run).

| What | File | Who creates it | When |
|---|---|---|---|
| HTML report | `reports/report.html` | pytest-html (`--html`) | every run - open it in a browser |
| Failure screenshot | `reports/artifacts/<test name>/test-failed-1.png` | pytest-playwright (`--screenshot only-on-failure`) | only when a test fails |
| Failure video | `reports/artifacts/<test name>/video.webm` | pytest-playwright (`--video retain-on-failure`) | only when a test fails |
| Failure trace | `reports/artifacts/<test name>/trace.zip` | pytest-playwright (`--tracing retain-on-failure`) | only when a test fails. Open: `playwright show-trace <trace.zip>` |
| Our own screenshots | `reports/login_failure.png`, `reports/no_create_button_<time>.png`, `reports/save_failed.png`, `reports/save_no_result.png`, `reports/create_failed.png`, `reports/update_failed.png` | `save_screenshot()` in `utils/common_utils.py` | at the moment our code decides something went wrong; the path is quoted in the failure message |
| Log file | `reports/lifeline.log` (parallel: `lifeline_gw0.log`, `lifeline_gw1.log` ...) | `pytest_configure` in `conftest.py` | every run, INFO and above |
| Log in the terminal | "Captured log setup / call / teardown" under a failed test | pytest, from `log_level = INFO` in `pytest.ini` | only for failed tests |
| Printed lines | `[SAVE OK] ...`, `[CLIENT FOUND] ...`, `[LOGIN SUCCESS] ...` | `print()` in the code | terminal "Captured stdout" of failed tests (not in the .log file) |

### How the log file is wired (conftest.py)

```python
@pytest.hookimpl(tryfirst=True)
def pytest_configure(config):
    worker = os.environ.get("PYTEST_XDIST_WORKER")                # "gw0", "gw1" ... or None
    config.option.log_file = f"reports/lifeline_{worker}.log" if worker else "reports/lifeline.log"
    config.option.log_file_level = "INFO"
```

* `log = logging.getLogger("lifeline")` lives in `utils/common_utils.py`; any file does `log.info(...)`.
* Two hooks add the test names: `pytest_runtest_logstart` writes `TEST START: <test>`,
  `pytest_runtest_logreport` writes `TEST CALL [<test>]: PASSED / FAILED` and the failure text.
* The network listener `log_bad_responses(page)` (called when the `login_page` fixture is created) writes:
  `Lookup answer: ...` (data that fills dropdowns), `Write request sent: POST ...`, `Write answer: HTTP 201 ...`,
  and every HTTP error (400+) it sees. This is how a "403 Forbidden" or an empty dropdown is found later.

Quick reading guide for a failed run: open `reports/lifeline.log`, search for the test name after
`TEST START`, then read the lines up to `TEST CALL ... FAILED`.

---------------------------------------------------------------------------------------------

## 3. The classes and what each method does

### 3.1 `BasePage` (pages/base_page.py) - the parent of every page class
| Method | What it does |
|---|---|
| `__init__(page)` | keeps the Playwright `page`; sets the default wait to 30 s |
| `open(path)` | `page.goto(path)` waiting for `domcontentloaded`; tries a second time after 60 s |
| `click(locator)` | waits until visible, then clicks |
| `fill(locator, value)` | waits until visible, then types |

### 3.2 `LoginPage` (pages/login_page.py) - selectors in `locators/login_locators.py`
| Method | What it does |
|---|---|
| `load()` | opens `/` (the login page) |
| `login(username, password, attempts=3)` | types both, clicks Login, waits for `#/dashboard` (15 s). If the server has not answered yet it waits 45 s more; otherwise refreshes and tries again (3 attempts). On failure: screenshot `reports/login_failure.png` + a message listing server errors / unanswered requests |

### 3.3 `DashboardPage` (pages/dashboard_page.py) - selectors in `locators/dashboard_locators.py`
| Method | What it does |
|---|---|
| `load()` | opens `/#/dashboard` |
| `verify_loaded()` | URL contains `#/dashboard` and the sidebar "Clients" link is visible |
| `go_to_clients()` | clicks the sidebar "Clients" (`a.sidebar-menu-item[href='#/clients']`), waits for URL `#/clients` |
| `open_with_saved_session()` | only used when `REUSE_SAVED_LOGIN = True` |

### 3.4 `ClientsPage` (pages/clients_page.py) - selectors in `locators/clients_locators.py`
| Method | What it does |
|---|---|
| `click_create()` | waits for the Create button (10 s; refreshes once if missing), clicks it, waits for URL `#/clients/create`. If it never appears: screenshot + a message describing the page |
| `click_add_filter()` | clicks "Add filter" and waits for the filter menu |
| `tick_delivery_manager()` | ticks "Delivery Manager" in that menu (unless already ticked) |
| `select_delivery_manager(name)` | opens the filter's dropdown, waits until the names are loaded, clicks `name`, returns it |
| `filter_by_delivery_manager(name)` | the three methods above in order; on any failure refreshes the page and tries again (3 attempts) |
| `get_delivery_manager_values()` | reads the "Delivery Manager" column of the table |
| `verify_only_delivery_manager(name)` | waits (up to 25 s) until every row shows `name` |
| `open_client_by_id(id)` | opens `#/clients/<id>` (the edit form); refreshes instead if already on that address |
| `open_client(name)` | finds the row with `name` (walks through the pages of the list), clicks it, goes to its edit form |

### 3.5 `ClientFormPage` (pages/client_form_page.py) - selectors in `locators/client_form_locators.py`
| Method | What it does |
|---|---|
| `control(f)` | the right Playwright locator for field `f` (see section 4) |
| `error_for(f)` | the red helper text under field `f` |
| `wait_loaded()` | URL is `#/clients/create` and Save is visible |
| `wait_edit_loaded(name_field)` | Save is visible and the Client Name box is not empty (data has loaded) |
| `fill_field(f, value)` | types / picks / ticks / uploads depending on the field type |
| `pick_option(f, value)` | opens a dropdown, waits for real choices, clicks `value` (3 tries; stops early when no choices ever load) |
| `set_switch(ctl, wanted)` | turns the Internal switch on/off (3 different ways, checked each time) |
| `fill_fields(fields)` | fills every field; makes the values unique; refreshes and retries if a dropdown is empty or the page lost the text; **returns `{label: value typed}`** |
| `clear_field(f)` | empties a text/date box |
| `save()` / `cancel()` | clicks Save / Cancel |
| `save_is_disabled()` | True if Save is greyed out |
| `dropdown_options(f)` | the set of choices a dropdown offers |
| `expect_error(f)` | the field shows a red error |
| `expect_file_name_visible(name)` | the uploaded file name is on the page |
| `expect_field_value(f, expected)` | the field shows `expected` (the check depends on the field type) |
| `save_outcome(f)` | after Save: `"rejected"`, `"saved"` or `"unknown"` (used by the description-limit test) |
| `save_and_capture_create()` | clicks Save on the **create** form and records the server's answer to the create request |
| `save_new_client()` | `save_and_capture_create` + checks the status (HTTP 400+ = fail with the app's words, e.g. DUPLICATE) + waits for "Client created successfully"; **returns the new client id** |
| `save_recording_requests()` | clicks Save on the **edit** form, waits for "updated", waits for the redirect, **returns the list of write requests sent** |
| `create_requests_in(writes)` | which of those requests would create a client (`POST .../clients`) |

### 3.6 Helpers in `utils/common_utils.py`
`unique(text)` (replaces `{uid}`), `load_json(path)`, `edit_data`, `filter_data`, `find_id(body)`,
`open_for_edit(clients_page, client_form, name, id)`, `save_screenshot(page, name)`, `log`,
`log_bad_responses / recent_lookups / recent_writes / pending_writes / recent_bad_responses` (network diagnostics),
`install_mock_save` (fake Save when `MOCK_SAVE` is on), `is_missing`, `error_kind`, `explain_create_failure`.

---------------------------------------------------------------------------------------------

## 4. How the JSON data reaches the tests (example)

```
test_data/client_data.json            test_data/client_fields.py             the test                     the form
 "client_name": "AutoTest Client      -> {"label": "Client Name",         -> FIELDS / REQUIRED   ->     fill_fields(REQUIRED)
                  {uid}"                   "name": "name", "type": "text",     (imported lists)          -> unique(...)
                                           "value": client_data["client_name"]}                          -> fill_field(f, value)
                                                                                                         -> control(f).fill(value)
```

### Step by step for the field **Client Name**

1. **JSON** - `test_data/client_data.json` has `"client_name": "AutoTest Client {uid}"`.
2. **Read once** - `test_data/client_fields.py` runs `client_data = json.load(file)` when it is imported.
3. **Field list** - the same file builds one dictionary per field:
   ```python
   {"label": "Client Name", "name": "name", "type": "text", "required": True,
    "value": client_data["client_name"]}
   ```
   These dictionaries are collected in `REQUIRED` (12 mandatory), `OPTIONAL` (the rest) and
   `FIELDS = REQUIRED + OPTIONAL`. `BY_LABEL["Client Name"]` finds one by its label.
4. **The test imports the lists** - `from test_data.client_fields import FIELDS, REQUIRED, BY_LABEL, ...`.
5. **The test passes them to the page** - `typed = client_form.fill_fields(REQUIRED)`.
6. **Make the value unique** - inside `fill_fields`: `typed[label] = unique(str(f["value"]))`, so
   `"AutoTest Client {uid}"` becomes e.g. `"AutoTest Client 1201191530ab3"` (month-day-time + 3 random letters/digits).
   Every client therefore gets a different name and code.
7. **Find the box** - `fill_field(f, value)` calls `control(f)`. For a text field that is the locator
   `input[name='name'], textarea[name='name']` (from `ClientFormLocators.text_or_textarea("name")`).
8. **Type** - `ctl.fill(value)`.
9. **Return** - `fill_fields` returns `typed` = `{"Client Name": "AutoTest Client 1201191530ab3", ...}`; the test
   keeps it (`name = typed["Client Name"]`) to find and check the client later.

### The same path for the other field types

| Field | In `client_fields.py` | `control(f)` finds it with | `fill_field` does |
|---|---|---|---|
| Client Code (text) | `name: "code"`, `type: "text"` | `input[name='code']` | `fill(value)` |
| Status (dropdown with a name) | `name: "status"`, `type: "select"` | `div.MuiSelect-root:has(input[name='status']) [role='combobox']` | `pick_option`: click, wait for `li[role='option']`, click the one whose text is `ACTIVE` |
| Client Size (dropdown without a name) | `name: ""`, `near_text: "Client Size"` | the first `[role='combobox']` after the text "Client Size" | `pick_option` with `Small` |
| Planned Start Date | `type: "date"`, `prefilled: True` | `input[name='planned_start_date'][type='date']` | `fill("2026-12-01")` |
| Internal (switch) | `type: "checkbox"`, value `true` | `input[type='checkbox'][name='is_internal']` | `set_switch(ctl, True)` |
| Agreement Highlights | `type: "richtext"` | `div.tiptap.ProseMirror` | click, then type |
| Attachment | `type: "file"`, value `sample.pdf` | the "Browse Files" button | opens the file chooser and uploads `test_data/files/sample.pdf` |

### The other JSON files

| File | Read by | Used in |
|---|---|---|
| `client_data.json` | `test_data/client_fields.py` | the values typed in every create test; also `status_options` (the expected Status choices) and `description_max_length` |
| `client_edit_data.json` | `utils/common_utils.py` as `edit_data` | the edit steps: `edit_data["description"]`, `edit_data["status"]`, `edit_data["signing_name"]`, `edit_data["billing_name"]` |
| `clients_filter_data.json` | `utils/common_utils.py` as `filter_data` | `filter_data["delivery_manager"]` in the filter test |

To change a value, edit only the JSON. To add a new form field: add its key to `client_data.json` and one line to
`client_fields.py`.

---------------------------------------------------------------------------------------------

## 5. Every test, step by step

### 5.0 The starting points (read this once, it is repeated by many tests)

**`create_page`** (fixture in `pages/clients_page.py`) - the test starts on the empty Create Client form. It runs:

| # | Call | Class | What happens on screen |
|---|---|---|---|
| a | `context` fixture -> `new_context()` | conftest / plugin | a new empty browser window |
| b | `login_page.load()` | `LoginPage` -> `BasePage.open("/")` | the login page opens |
| c | `login_page.login(*credentials)` | `LoginPage` | username + password typed, Login clicked, waits for `#/dashboard` |
| d | `dashboard_page.verify_loaded()` | `DashboardPage` | URL has `#/dashboard`, sidebar "Clients" visible |
| e | `dashboard_page.go_to_clients()` | `DashboardPage` | the sidebar "Clients" is clicked; URL `#/clients` |
| f | `clients_page.click_create()` | `ClientsPage` | the Create button is clicked; URL `#/clients/create` |
| g | `client_form.wait_loaded()` | `ClientFormPage` | Save button visible: the form is open |

**`new_client`** (fixture in `pages/client_form_page.py`) - the test starts on the EDIT form of a brand-new client:

| # | Call | What happens |
|---|---|---|
| a-g | `create_page` (above) | the empty form is open |
| h | `client_form.fill_fields(REQUIRED)` | the 12 mandatory fields are filled; returns `typed` |
| i | `client_form.save_new_client()` | Save clicked, the server creates the client; returns its id |
| j | `open_for_edit(clients_page, client_form, name, id)` | `ClientsPage.open_client_by_id(id)` opens `#/clients/<id>`; `ClientFormPage.wait_edit_loaded()` waits for the data |
| | returns | `{"name": ..., "id": ..., "typed": {...}}` |

---

### 5.1 `test_login_lands_on_dashboard` (tests/test_login_dashboard.py)
Fixtures: `login_page`, `dashboard_page`, `credentials`, `page`, `base_url`. Marker `no_auth` (starts logged out).

| Step | Call | Class | Checks |
|---|---|---|---|
| 1 | `login_page.load()` | `LoginPage` | opens the login page |
| 2 | `login_page.login(*credentials)` | `LoginPage` | types the username/password from `.env`, clicks Login |
| 3 | `dashboard_page.verify_loaded()` | `DashboardPage` | URL has `#/dashboard`, Clients menu visible |
| 4 | `expect(page).to_have_url(base_url + "/#/dashboard")` | Playwright | the exact URL |

Data: username/password from `.env` (via `credentials`). Passes when the dashboard opens.

### 5.2 `test_filter_clients_by_delivery_manager` (tests/test_clients_filter.py)
Fixtures: `logged_in` (login), `dashboard_page`, `clients_page`. Data: `filter_data["delivery_manager"]` = `clients_filter_data.json`.

| Step | Call | Class | Checks |
|---|---|---|---|
| 1 | `dashboard_page.verify_loaded()` | `DashboardPage` | dashboard showing |
| 2 | `dashboard_page.go_to_clients()` | `DashboardPage` | Clients list opens |
| 3 | `clients_page.filter_by_delivery_manager(name)` | `ClientsPage` | calls `click_add_filter` -> `tick_delivery_manager` -> `select_delivery_manager`; retries with a refresh on failure; returns the chosen name |
| 4 | `clients_page.verify_only_delivery_manager(selected)` | `ClientsPage` | every row of the table shows that Delivery Manager (waits up to 25 s for the list to refresh) |

### 5.3 `test_create_form_has_all_fields`
Fixtures: `create_page`, `client_form`. Data: `FIELDS` (30 fields).

| Step | Call | Checks |
|---|---|---|
| 1 | `client_form.control(f).count()` for every field in `FIELDS` | each field's locator finds at least one element; the test fails with the list of missing field labels |

### 5.4 `test_status_dropdown_options`
Fixtures: `create_page`, `client_form`. Data: `BY_LABEL["Status"]`, `STATUS_OPTIONS` (from `status_options` in `client_data.json`).

| Step | Call | Checks |
|---|---|---|
| 1 | `client_form.dropdown_options(BY_LABEL["Status"])` | opens the dropdown, waits for real choices, reads their texts, closes it. The set must equal `{ACTIVE, ARCHIVE, INACTIVE, ONBOARDING, PROSPECT}` |

### 5.5 `test_empty_submit_flags_all_mandatory_fields`
Fixtures: `create_page`, `client_form`, `page`. Data: `REQUIRED`.

| Step | Call | Checks |
|---|---|---|
| 1 | `client_form.save()` | Save clicked on the empty form |
| 2 | `client_form.error_for(f).is_visible()` for each mandatory field (the pre-filled date is skipped) | all fields show a red error; the failure lists every field without one (one loop, all fields checked) |
| 3 | `expect(page).to_have_url(client_form.URL_RE)` | still on `#/clients/create`: nothing saved |

### 5.6 `test_each_mandatory_field_is_enforced` (12 tests, one per mandatory field)
Fixtures: `create_page`, `client_form`, `page`, `missing` (one field from `REQUIRED`, supplied by `@pytest.mark.parametrize`).

| Step | Call | Checks |
|---|---|---|
| 1 | `client_form.fill_fields([all REQUIRED fields except missing])` then `client_form.clear_field(missing)` | everything else is filled; the pre-filled date is emptied if it is the field under test |
| 2 | `client_form.save()` | Save clicked |
| 3 | `client_form.expect_error(missing)` and `expect(page).to_have_url(URL_RE)` | that field shows its error; nothing was saved |

### 5.7 `test_description_max_length`
Fixtures: `create_page`, `client_form`, `page`. Data: `DESCRIPTION_MAX_LENGTH` = 2000 (`client_data.json`).

| Step | Call | Checks |
|---|---|---|
| 1 | `client_form.control(Description).fill("x" * 2001)` | if the box cut the text at 2000 characters, the limit is enforced by the box and the test ends (pass) |
| 2 | `client_form.fill_fields(REQUIRED)` + `client_form.save()` | only when the box accepted 2001 characters |
| 3 | `client_form.save_outcome(desc)` | must be `"rejected"` (an error about the length). Otherwise the test fails and says what the screen showed |

### 5.8 `test_attachment_shows_file_name`
Fixtures: `create_page`, `client_form`, `page`. Data: `BY_LABEL["Attachment"]` (file `sample.pdf`).

| Step | Call | Checks |
|---|---|---|
| 1 | `client_form.fill_field(Attachment)` | clicks "Browse Files", uploads `test_data/files/sample.pdf` |
| 2 | `client_form.expect_file_name_visible("sample.pdf")` | the file name is shown on the form |

### 5.9 `test_create_with_all_fields`  (runs first of the two "create" tests; same worker as the next one)
Fixtures: `create_page`, `client_form`, `clients_page`. Data: `FIELDS` (all 30 fields).

| Step | Call | Checks |
|---|---|---|
| 1 | `typed = client_form.fill_fields(FIELDS)` | mandatory + optional + switch + rich text + attachment are filled |
| 2 | `client_id = client_form.save_new_client()` | HTTP status below 400 (a duplicate client gives 409 and fails with a clear message), the "Client created successfully" message appears |
| 2b | `assert client_id` | the server's answer contains the new id |
| 3 | `open_for_edit(clients_page, client_form, name, client_id)` | the new client opens from its id (it really exists) |
| 4 | `client_form.expect_field_value(f, typed[label])` for all 30 fields | every field shows what was typed; the failure lists every wrong field |

### 5.10 `test_create_with_mandatory_fields_only` (needs 5.9 to have passed: `depends_on`)
Fixtures: `create_page`, `client_form`, `clients_page`. Data: `REQUIRED`, then `edit_data["description"]`.

| Step | Call | Checks |
|---|---|---|
| 1 | `typed = client_form.fill_fields(REQUIRED)` | 12 mandatory fields filled |
| 2 | `client_id = client_form.save_new_client()` | the client is created |
| 3 | `open_for_edit(...)` | the new client's edit form opens |
| 4 | `client_form.fill_field(Description, unique(edit_data["description"]))` then `client_form.save_recording_requests()` | the new Description is saved; the "updated" message appears; returns the requests sent |
| 5 | `client_form.create_requests_in(writes)` must be empty | editing sent an update, **not** a second create |
| 6 | `open_for_edit(...)` + `client_form.expect_field_value(Description, new_description)` | the new Description is shown after reopening |

### 5.11 `test_edit_text_fields`
Fixtures: `new_client` (a client with only the mandatory fields; the edit form is open), `client_form`, `clients_page`.
Data: `edit_data["signing_name"]`, `["billing_name"]`, `["description"]`.

| Step | Call | Checks |
|---|---|---|
| 1 | `client_form.fill_field(f, new_value)` for Signing Name, Billing Name, Description | the three boxes are changed |
| 2 | `client_form.save_recording_requests()` and `create_requests_in(writes)` empty | saved as an update, no new client |
| 3 | `open_for_edit(...)` + `expect_field_value` for the three fields | the new values are shown |

### 5.12 `test_edit_status`
Fixtures: `new_client`, `client_form`, `clients_page`. Data: `edit_data["status"]` (`ONBOARDING`); the client was created with `ACTIVE`.

| Step | Call | Checks |
|---|---|---|
| 0 | `assert new_status != new_client["typed"]["Status"]` | the JSON files really use two different statuses |
| 1 | `client_form.fill_field(Status, new_status)` + `save_recording_requests()` | Status changed and saved as an update (no new client) |
| 2 | `open_for_edit(...)` + `expect_field_value(Status, new_status)` | the dropdown shows the new status |

### 5.13 `test_edit_mandatory_field_cannot_be_emptied`
Fixtures: `new_client`, `client_form`, `clients_page`, `page`. Data: the Signing Name that was typed in `new_client["typed"]`.

| Step | Call | Checks |
|---|---|---|
| 1 | `client_form.clear_field(Signing Name)` | the mandatory box is emptied |
| 2 | `client_form.save_is_disabled()`; if not disabled: `client_form.save()` then `client_form.expect_error(f)` | the app refuses: Save greyed out, or an error shows. Then the URL must still be the edit form `#/clients/<id>` |
| 3 | `open_for_edit(...)` + `expect_field_value(Signing Name, old value)` | the page is refreshed and the old value is still there |

### 5.14 `test_edit_leave_without_save_does_not_save`
Fixtures: `new_client`, `client_form`, `clients_page`, `dashboard_page`, `page`. Data: `edit_data["description"]`.
(The edit form has no Cancel button, so "leaving" = going to the Clients list from the sidebar.)

| Step | Call | Checks |
|---|---|---|
| 1 | `client_form.fill_field(Description, ...)` then `dashboard_page.go_to_clients()` | a Description is typed, then the form is left without Save; URL `#/clients` |
| 2 | `open_for_edit(...)` + `expect_field_value(Description, "")` | the Description was NOT saved (still empty) |

### 5.15 `test_cancel_returns_to_clients_list`
Fixtures: `create_page`, `client_form`, `clients_page`, `page`. Data: a unique name from `BY_LABEL["Client Name"]["value"]`.

| Step | Call | Checks |
|---|---|---|
| 1 | `client_form.fill_field(Client Name, name)`; `page.on("request", ...)` starts recording write requests | a name is typed |
| 2 | `client_form.cancel()` | Cancel clicked |
| 3 | `expect(page).to_have_url(#/clients)`, `expect(clients_page.create_btn)` visible, `expect(clients_page.rows.first)` visible | back on the Clients list |
| 4 | `assert not writes`; `expect(clients_page.rows.filter(has_text=name)).to_have_count(0)` | no request that saves anything was sent; the name is not in the list |

---------------------------------------------------------------------------------------------

## 6. How many tests and how many clients

26 tests = 14 single tests + 12 runs of `test_each_mandatory_field_is_enforced` (one per mandatory field).
Real clients created per run: 6 (`test_create_with_all_fields`, `test_create_with_mandatory_fields_only`, and one
for each of the four edit tests through `new_client`). All other tests fill the form but do not save.

## 7. Commands

```
pytest --headed                      # one test at a time, you see the browser
pytest --headed -n 3                 # 3 browsers in parallel
pytest tests/test_client_create.py::test_create_with_all_fields --headed
pytest --headed --slowmo 500         # slower, easier to watch
MOCK_SAVE=true pytest                # the two "create" tests do not really save a client
```