"""
Common helper functions, all in this ONE file.
Used by conftest.py, the page files and the tests.

  1. data helpers       load_json, unique, json_key
  2. .env helper        is_missing
  3. message helpers    error_kind (spots a "duplicate client" error)
  4. fake Save          install_mock_save  (switched on by MOCK_SAVE in conftest.py)
  5. client scenarios   edit/filter data, find_id, open_for_edit ...
  6. screenshots        save_screenshot (used by every page file to show the screen at a failure)
"""
import json
import logging
import os
import re
import time
import uuid
from pathlib import Path

from test_data.client_fields import BY_LABEL, FIELDS, client_data

log = logging.getLogger("lifeline")     # every step / failure is logged here; pytest shows it for failed tests


# =============================================================== 1. data helpers
def load_json(path):
    """Read a JSON file:  data = load_json("file.json")."""
    with open(path, "r", encoding="utf-8") as file:
        return json.load(file)


def unique(text):
    """Replace {uid} in a value with a new unique id (so every client gets a different name/code)."""
    uid = time.strftime("%m%d%H%M%S") + uuid.uuid4().hex[:3]
    return str(text).replace("{uid}", uid)      # str(): some values are true/false (checkbox)


def json_key(label):
    """Label -> key in the JSON files:  "Client Name" -> "client_name"."""
    return re.sub(r"[^a-z0-9]+", "_", label.lower()).strip("_")


# =============================================================== 2. .env helper
PLACEHOLDERS = ("your_email@example.com", "your_password")      # values from .env.example


def is_missing(value: str, name: str) -> bool:
    """True if an env value is not set, blank, or still the placeholder from .env.example.
    (os.path.expandvars leaves the text "$NAME" in place when the variable is not set.)"""
    return value in ("", f"${name}") or value in PLACEHOLDERS


# =============================================================== 3. message helpers
# any text that says something went wrong
ERROR_WORDS_RE = re.compile(
    r"duplicate|already|exists|not unique|must be unique|conflict|taken|error|fail|invalid|"
    r"could not|unable|not valid|required|exceed", re.I)

# the part of it that means "this client is already there"
DUPLICATE_RE = re.compile(
    r"duplicate|already|exists|not unique|must be unique|conflict|taken", re.I)


def error_kind(text: str) -> str:
    """"DUPLICATE client error" for duplicate messages, otherwise "Error"."""
    return "DUPLICATE client error" if DUPLICATE_RE.search(text or "") else "Error"


BAD_RESPONSES = {}      # page -> list of the error answers the server gave it
LOOKUP_ANSWERS = {}     # page -> list of the answers to "lookup" requests (they fill the dropdowns)
WRITE_ANSWERS = {}      # page -> list of the answers to POST/PUT/PATCH/DELETE requests (login, save ...)
PENDING_WRITES = {}     # page -> {request: text} of write requests that were SENT but have no answer yet


def log_bad_responses(page):
    """Remember and print every error answer from the server (status 400 or more, pictures and
    script files left out). The lines show up in the failure report, e.g.
        [HTTP 401 GET https://.../lookup?type=reports_status ...]
    A 401 means the login stopped being valid."""
    BAD_RESPONSES[id(page)] = []
    LOOKUP_ANSWERS[id(page)] = []
    WRITE_ANSWERS[id(page)] = []
    PENDING_WRITES[id(page)] = {}

    def on_request(request):
        if request.method in ("POST", "PUT", "PATCH", "DELETE"):
            PENDING_WRITES[id(page)][request] = f"{request.method} {request.url}"
            log.info("Write request sent: %s %s", request.method, request.url)

    def on_done(request):                                  # answered, or failed
        PENDING_WRITES[id(page)].pop(request, None)

    def on_failed(request):
        if request.method in ("POST", "PUT", "PATCH", "DELETE"):
            log.warning("Write request FAILED: %s %s (%s)", request.method, request.url, request.failure)
        PENDING_WRITES[id(page)].pop(request, None)

    def on_response(response):
        if response.request.method in ("POST", "PUT", "PATCH", "DELETE") and not re.search(
                r"\.(png|jpe?g|gif|svg|ico|js|css|map|woff2?)(\?|$)", response.url):
            # keep only the status and the field NAMES / message of the answer (never tokens or passwords)
            try:
                data = response.json()
                note = ({k: (v if k in ("message", "error", "detail", "status", "code") else "...")
                         for k, v in data.items()} if isinstance(data, dict) else "")
            except Exception:
                note = ""
            line = f"HTTP {response.status} {response.request.method} {response.url} {str(note)[:200]}".strip()
            WRITE_ANSWERS[id(page)].append(line)
            log.info("Write answer: %s", line)
        is_lookup = "lookup" in response.url.lower()           # the requests that fill the dropdowns
        if (response.status < 400 and not is_lookup) or re.search(
                r"\.(png|jpe?g|gif|svg|ico|js|css|map|woff2?)(\?|$)", response.url):
            return
        try:
            body = " ".join(response.text().split())[:100]
        except Exception:
            body = ""
        line = f"HTTP {response.status} {response.request.method} {response.url} {body}".strip()
        if response.status >= 400:
            BAD_RESPONSES[id(page)].append(line)
            log.warning("Server error: %s", line)
        else:
            LOOKUP_ANSWERS[id(page)].append(line)
            log.info("Lookup answer: %s", line)

    page.on("request", on_request)
    page.on("requestfinished", on_done)
    page.on("requestfailed", on_failed)
    page.on("response", on_response)

    # Browser console: errors and warnings only. A request that dies with net::ERR_FAILED usually has the
    # real reason here, e.g. "blocked by CORS policy" (the server answered with an error but without CORS headers).
    def on_console(msg):
        if msg.type in ("error", "warning"):
            log.warning("Browser console %s: %s", msg.type, " ".join(msg.text.split())[:300])

    def on_page_error(error):
        log.warning("Browser JavaScript error: %s", " ".join(str(error).split())[:300])

    page.on("console", on_console)
    page.on("pageerror", on_page_error)


def pending_writes(page) -> list:
    """Write requests (login, save ...) that were sent but the server has NOT answered yet."""
    return list(PENDING_WRITES.get(id(page), {}).values())


def recent_lookups(page, count=4) -> str:
    """The last few answers to dropdown-data ("lookup") requests, as text (for failure messages)."""
    lines = LOOKUP_ANSWERS.get(id(page), [])[-count:]
    return " || ".join(lines) if lines else "no lookup request was seen"


def recent_writes(page, count=3) -> str:
    """The last few answers to POST/PUT/PATCH/DELETE requests (e.g. the login request), as text."""
    lines = WRITE_ANSWERS.get(id(page), [])[-count:]
    return " || ".join(lines) if lines else "no write request was seen"


def recent_bad_responses(page, count=3) -> str:
    """The last few error answers the server gave this page, as text (for failure messages)."""
    lines = BAD_RESPONSES.get(id(page), [])[-count:]
    return " || ".join(lines) if lines else "none seen"


# =============================================================== 4. fake Save (MOCK_SAVE in conftest.py)
def install_mock_save(ctx, url_regex=r"/clients/?(\?.*)?$"):
    """Answer the 'create client' request with a fake success (nothing is saved)."""
    pattern = re.compile(url_regex)

    def handler(route, request):
        if request.method == "POST" and pattern.search(request.url.split("#")[0]):
            print(f"\n[MOCK SAVE] intercepted POST {request.url}")
            origin = request.headers.get("origin", "*")
            route.fulfill(
                status=201,
                content_type="application/json",
                headers={"access-control-allow-origin": origin,
                         "access-control-allow-credentials": "true"},
                body='{"id": 999999}',
            )
        else:
            route.continue_()

    ctx.route("**/*", handler)


# =============================================================== 5. client scenarios
TEST_DATA_DIR = Path(__file__).parent.parent / "test_data"
edit_data = load_json(TEST_DATA_DIR / "client_edit_data.json")        # values for the edit scenarios
filter_data = load_json(TEST_DATA_DIR / "clients_filter_data.json")   # values for the filter scenario

NAME = BY_LABEL["Client Name"]


def find_id(body):
    """The new client's id from the create response ({"id": 5} or {"data": {"id": 5}})."""
    if isinstance(body, dict):
        for source in (body, body.get("data") if isinstance(body.get("data"), dict) else {}):
            if source.get("id") not in (None, ""):
                return str(source["id"])
    return None


def explain_create_failure(status, body) -> str:
    """Words for a failed 'create client' request, e.g. a duplicate client (HTTP 409/400)."""
    text = " ".join(str(v) for v in body.values()) if isinstance(body, dict) else str(body)
    kind = "DUPLICATE client error" if status == 409 else error_kind(text)
    return f"{kind}: the server did not create the client (HTTP {status}): {text[:300]}"


def open_for_edit(clients_page, client_form, name, client_id=None):
    """Open the client's edit form: straight from its id when known, otherwise by searching
    the Clients list (all pages) for its name."""
    for attempt in (1, 2):
        if client_id:
            clients_page.open_client_by_id(client_id)
        else:
            clients_page.open_client(name)
        try:
            client_form.wait_edit_loaded(NAME)
            return
        except AssertionError:
            if attempt == 2:
                raise
            # e.g. the app sent us back to the Clients list after the page was opened: open it again
            log.warning("The edit form did not open (page: %s) - opening the client again",
                        clients_page.page.url)


# =============================================================== 6. screenshots
REPORTS_DIR = Path("reports")


def save_screenshot(page, name: str, add_time: bool = False) -> str:
    """Take a screenshot of `page`, save it as reports/<name>.png and return the path
    (put the path in the failure message).  add_time=True adds the time to the file name, so
    several failures with the same name do not overwrite each other."""
    REPORTS_DIR.mkdir(exist_ok=True)
    path = REPORTS_DIR / (f"{name}_{int(time.time())}.png" if add_time else f"{name}.png")
    try:
        page.screenshot(path=str(path))
    except Exception as problem:                      # a screenshot must never hide the real failure
        log.warning("Could not take the screenshot '%s': %s", name, problem)
    return path.as_posix()