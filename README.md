# Lifeline UI Automation (Playwright + Python + Pytest)

## Where things are
| What | Where |
|---|---|
| URL, email, password | `.env`  ->  read at the top of the root `conftest.py` |
| Login / browser fixtures | root `conftest.py` (the test files contain only tests) |
| Page fixtures (`login_page`, `dashboard_page`, `clients_page`, `client_form`) and the scenario starting point (`create_page`) | in their page files: `pages/clients_page.py`, `pages/client_form_page.py` |
| Common methods | `utils/common_utils.py` (one file, sections inside) |
| Selectors (one class per page) | `locators/` |
| Page actions | `pages/` |
| Create-form VALUES (plain key: value) | `test_data/client_data.json` |
| Create-form field list (one line per field) | `test_data/client_fields.py` |
| Delivery Manager for the Clients filter test | `test_data/clients_filter_data.json` |
| Value used by the edit step of the create test | `test_data/client_edit_data.json` |
| Tests | `tests/` |

## Setup
```bash
python3 -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
playwright install chromium
cp .env.example .env      # fill in BASE_URL, APP_USERNAME, APP_PASSWORD
```

## Run
```bash
pytest --headed --slowmo 500
pytest -m smoke
pytest tests/test_client_create.py -k mandatory_fields_only
MOCK_SAVE=true pytest tests/test_client_create.py -k mandatory_fields_only   # one run with the fake Save (or set MOCK_SAVE = True in conftest.py)
```

## Run in parallel
```bash
pytest -n 4              # 4 browsers at once
pytest -n auto           # one worker per CPU core
pytest -n 3 --headed     # watch 3 windows
```
Each worker logs in once and reuses that session for its tests.

## Selector broke?  Edit the string in `locators/<page>_locators.py`.
## New form field?  Copy one line in `test_data/client_fields.py` and one `"key": "value"` in `test_data/client_data.json`.
## Change a value (status, industry, delivery manager...)?  Edit it in the same JSON.

## Parallel runs
```bash
pytest -n 2                       # 2 browsers
pytest -n 3 --reruns 2 --reruns-delay 3     # 3 browsers, a failed test is tried again up to 2 times
```
The dev server is shared and slow. The MORE browsers run at once, the slower every page answers,
and some waits time out. Start with `-n 2`; go higher only while the results stay green.
`--reruns` needs `pip install pytest-rerunfailures` (it is in requirements.txt).

### If parallel runs fail with empty dropdowns or a missing Create button
Check once by hand: log in with your account in Chrome, then log in again with the SAME account in a
private window, and refresh the first window. If the first one is logged out (or shows no data), the
app allows only ONE active login per account. Then give every parallel browser its own account in `.env`
(`APP_USERNAME_2`, `APP_PASSWORD_2`, `APP_USERNAME_3` ...) - see `.env.example` - or run without `-n`.

## Logs (for failures)
Every important step writes a line to the log: each login attempt, each filter attempt, each dropdown
retry, every refresh, every error answer from the server (`HTTP 401 GET ...`) and the create request.
For a FAILED test pytest prints them under **"Captured log call"** (or "Captured log setup" when the
failure happened while the test was being prepared), and `reports/report.html` shows them too.
To watch the log live while the tests run:  `pytest -o log_cli=true --headed`

## Refresh and try again
Three places refresh the page and try again by themselves (up to 3 attempts, each one logged):
- **Login** - the dashboard did not open -> refresh -> log in again
- **Delivery Manager filter** - the manager is not in the dropdown (or the wrong dropdown) -> refresh -> again
- **Create client** - the form lost what was typed ("Client Name is required") -> refresh -> fill and save again
A *duplicate client* error is NOT retried - it is reported at once.

## Log file
Every run writes ALL the details (login steps, dropdown choices, server answers, create/edit requests,
each test's start / result / failure text) to `reports/lifeline.log`.
In a parallel run each worker has its own file: `reports/lifeline_gw0.log`, `lifeline_gw1.log` ...
The file is replaced at the start of every run - copy it if you want to keep it.
