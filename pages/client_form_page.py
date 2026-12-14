import re
import time
from typing import Iterable
import pytest
from playwright.sync_api import Page, Locator, expect
from playwright.sync_api import TimeoutError as PlaywrightTimeout
from pages.base_page import BasePage
from locators.client_form_locators import ClientFormLocators as F
from locators.common_locators import CommonLocators as C
from test_data.client_fields import BY_LABEL, FIELDS, REQUIRED, FILES_DIR
from utils.common_utils import (
    save_screenshot, open_for_edit,
    ERROR_WORDS_RE, error_kind, explain_create_failure, find_id, log, recent_bad_responses, recent_lookups, unique,
)

SUCCESS_MESSAGE_REGEX = r"client created|created successfully"   # text of the toast after Save (create)
UPDATED_MESSAGE_REGEX = r"client updated|updated successfully|saved successfully|changes saved"   # after Save (edit)


class ClientFormPage(BasePage):
    URL_RE = re.compile(r"#/clients/create/?$")
    PLACEHOLDER_RE = re.compile(r"^\s*(select|choose|please select|--)", re.I)
    # text of a dropdown that has nothing chosen (blank, "None", "Select ...")
    EMPTY_SELECT_RE = re.compile(r"^[\s\u200b]*(none|select.*|choose.*|please select.*|--.*)?[\s\u200b]*$", re.I)
    TRUE_WORDS = ("true", "on", "1", "yes")
    CLIENT_ID_RE = re.compile(r"#/clients/(?!create)([^/?#]+)")
    CREATE_URL_RE = re.compile(r"/clients/?(\?.*)?$")      # URL of the "create client" request

    def __init__(self, page: Page):
        super().__init__(page)
        self.save_btn = page.locator(F.SAVE_BTN).first
        self.cancel_btn = page.locator(F.CANCEL_BTN).first

    # ---------- locating ----------
    def control(self, f: dict) -> Locator:
        p, s = self.page, f['name']
        if f['type'] in ("text", "textarea"):
            return p.locator(F.text_or_textarea(s)).first
        if f['type'] == "date":
            return p.locator(F.date_input(s)).first
        if f['type'] == "checkbox":
            return p.locator(F.checkbox_input(s)).first
        if f['type'] == "richtext":
            return p.locator(F.RICH_TEXT_EDITOR).first
        if f['type'] == "file":
            return p.locator(F.BROWSE_FILES_BTN).first
        if f['type'] == "select":
            if s:  # has a name -> use MUI's hidden native input to find its dropdown
                return p.locator(F.select_by_name(s)).first
            # no name -> first dropdown that appears after the label/heading text
            return p.locator(C.text(f['near_text'])).first.locator(F.NEXT_COMBOBOX_AFTER)
        raise ValueError(f"Unknown field kind: {f['type']}")

    def error_for(self, f: dict) -> Locator:
        """The red helper text belonging to this field."""
        return self.control(f).locator(F.FIELD_ERROR_FROM_CONTROL).first

    # ---------- actions ----------
    def wait_loaded(self):
        expect(self.page).to_have_url(self.URL_RE)
        expect(self.save_btn).to_be_visible()

    def _open_and_wait_options(self, f: dict, timeout_ms: int = None) -> Locator:
        """Open the dropdown and wait until its real options have finished loading
        (ignores placeholder rows like 'Select Status')."""
        self.control(f).click()
        options = self.page.locator(C.OPTION)
        options.first.wait_for(state="visible", timeout=timeout_ms)
        real = options.filter(has_not_text=self.PLACEHOLDER_RE)
        last, since, deadline = -1, time.time(), time.time() + 8
        while time.time() < deadline:
            n = real.count()
            if n != last:
                last, since = n, time.time()
            elif n >= 1 and time.time() - since > 0.7:      # count stable -> loaded
                break
            time.sleep(0.1)
        return real

    def pick_option(self, f: dict, value: str, tries: int = 3):
        """Open the dropdown and choose `value` (the first real choice if value is blank).
        If the choice does not show up, close the dropdown and open it again (up to `tries`
        times): when the server is slow, a click can be lost while the page is refreshing."""
        pattern = re.compile(rf"^\s*{re.escape(value)}\s*$")
        seen, on_page = [], []
        state = "the dropdown did not open"
        for _ in range(tries):
            try:
                real = self._open_and_wait_options(f, timeout_ms=8000)
                seen = [t.strip() for t in real.all_inner_texts()]
                on_page = [t.strip() for t in self.page.locator(C.OPTION).all_inner_texts()]   # incl. "Select ..."
                state = f"the dropdown opened but '{value}' was not among its choices"
                if value and not seen:                      # only a placeholder: the choices never loaded
                    raise AssertionError("the dropdown has no real choices")
                opt = real.filter(has_text=pattern).first if value else real.first
                opt.wait_for(state="visible", timeout=4000)
                opt.click()
                expect(self.page.locator(C.LISTBOX_OPEN)).to_be_hidden()
                return
            except (PlaywrightTimeout, AssertionError):
                log.warning("Dropdown '%s': %s - closing it and trying again (%s/%s)", f['label'], state, _ + 1, tries)
                self.page.keyboard.press("Escape")                  # close it, then try again
                if value and not seen:
                    # Only the placeholder ("Select Status") was there: the app never loaded the choices.
                    # Closing and opening again does not make the app ask again - stop now, so the caller
                    # can REFRESH the page (saves the other tries, about 20 s each time).
                    log.warning("Dropdown '%s' has no real choices - not trying again here", f['label'])
                    tries = _ + 1
                    break
        raise AssertionError(f"Could not choose '{value}' in the dropdown '{f['label']}' "
                             f"after {tries} tries: {state}. Choices seen: {seen}. "
                             f"Everything the dropdown showed: {on_page}. "
                             f"Dropdown-data answers: {recent_lookups(self.page)}. "
                             f"Server errors seen: {recent_bad_responses(self.page)}")

    def fill_field(self, f: dict, value: str = None):
        value = unique(f['value']) if value is None else value
        ctl = self.control(f)
        if f['type'] in ("text", "textarea", "date"):
            ctl.fill(value)
        elif f['type'] == "select":
            self.pick_option(f, value)
        elif f['type'] == "checkbox":
            self.set_switch(ctl, str(value).strip().lower() in self.TRUE_WORDS)
        elif f['type'] == "richtext":
            ctl.click()
            ctl.fill(value)
        elif f['type'] == "file":
            with self.page.expect_file_chooser() as chooser:
                ctl.click()                             # "Browse Files"
            chooser.value.set_files(str(FILES_DIR / value))
            # let the upload finish BEFORE Save is clicked, otherwise the file is not attached
            try:
                expect(self.page.locator(C.text(value)).first).to_be_visible(timeout=5000)
            except AssertionError:
                pass                                   # UI may not echo the file name
            self.page.wait_for_load_state("networkidle")

    def set_switch(self, ctl, wanted: bool):
        """Turn a switch on/off. The real <input> is hidden, so try 3 ways in turn:
        click the visible switch, click the middle of the input, press Space on the input.
        After each way, check whether it really changed (and log what happened)."""
        visible_switch = ctl.locator("xpath=ancestor::*[contains(@class,'MuiSwitch-root')][1]")
        ways = ["click the visible switch", "click the middle of the input", "press Space"]
        for way in ways:
            if ctl.is_checked() == wanted:
                return
            log.info("Switch: wants %s, now %s - %s", wanted, ctl.is_checked(), way)
            try:
                if way == ways[0]:
                    (visible_switch if visible_switch.count() else ctl).click(force=True, timeout=5000)
                elif way == ways[1]:
                    box = ctl.bounding_box()
                    if box:
                        self.page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
                else:
                    ctl.focus()
                    self.page.keyboard.press("Space")
            except PlaywrightTimeout as problem:
                log.info("Switch: that way failed: %s", str(problem).splitlines()[0])
            self.page.wait_for_timeout(600)
        if ctl.is_disabled():
            raise AssertionError("The switch is disabled - the app does not let this be changed")
        expect(ctl, f"The switch did not become {wanted}").to_be_checked(checked=wanted, timeout=2000)

    def fill_fields(self, fields: Iterable[dict], attempts: int = 3) -> dict:
        """STEP 'type everything': fill every field of the form, one after the other.
        Returns {field label: value typed}.
        If a dropdown has no choices, or the page lost what was typed, the page is REFRESHED and
        everything is typed again with new values (up to `attempts` times)."""
        fields = list(fields)
        for attempt in range(1, attempts + 1):
            typed = {f['label']: unique(str(f['value'])) for f in fields}
            log.info("Filling the form, attempt %s/%s: name='%s' (%s fields)", attempt, attempts,
                     typed.get("Client Name"), len(fields))
            try:
                for f in fields:
                    self.fill_field(f, typed[f['label']])
            except AssertionError as problem:
                if "Could not choose" in str(problem) and attempt < attempts:
                    log.warning("A dropdown has no choices (%s) - refreshing the page and trying again",
                                str(problem)[:300])
                    self.page.reload()
                    self.wait_loaded()
                    continue
                raise
            lost = self.lost_values(fields, typed)
            if lost and attempt < attempts:
                log.warning("The form lost what was typed in %s - refreshing the page and trying again", lost)
                self.page.reload()
                self.wait_loaded()
                continue
            return typed
        raise AssertionError(f"The form could not be filled after {attempts} attempts")

    def clear_field(self, f: dict):
        """Empty a field the app pre-fills (e.g. the date)."""
        if f['type'] in ("text", "textarea", "date"):
            self.control(f).fill("")

    def save(self):
        self.click(self.save_btn)

    def save_is_disabled(self, timeout_ms: int = 2500) -> bool:
        """True if the Save button is greyed out (the app refuses to save an invalid form)."""
        try:
            expect(self.save_btn).to_be_disabled(timeout=timeout_ms)
            return True
        except AssertionError:
            return False

    def cancel(self):
        self.click(self.cancel_btn)

    def dropdown_options(self, f: dict) -> set:
        real = self._open_and_wait_options(f)
        texts = {t.strip() for t in real.all_inner_texts()}
        self.page.keyboard.press("Escape")
        expect(self.page.locator(C.LISTBOX_OPEN)).to_be_hidden()
        return texts

    # ---------- editing an existing client ----------
    def current_client_id(self):
        """The id in the address bar (#/clients/<id>), or None."""
        found = self.CLIENT_ID_RE.search(self.page.url)
        return found.group(1) if found else None

    def clear_select(self, f: dict):
        """Choose the empty entry of a dropdown. Fails if the dropdown has no empty entry."""
        self.control(f).click()
        options = self.page.locator(C.OPTION)
        options.first.wait_for(state="visible")
        self.page.wait_for_timeout(500)                       # let the list finish loading
        texts = [t.strip() for t in options.all_inner_texts()]
        for i, text in enumerate(texts):
            if self.EMPTY_SELECT_RE.match(text):
                options.nth(i).click()
                expect(self.page.locator(C.LISTBOX_OPEN)).to_be_hidden()
                return
        self.page.keyboard.press("Escape")
        raise AssertionError(f"Dropdown '{f['label']}' has no empty choice. Options: {texts}")

    def remove_attachment(self, file_name: str):
        """Click the remove button of an attached file."""
        name = self.page.locator(C.text(file_name)).first
        name.wait_for(state="visible")
        name.locator(F.ATTACHMENT_REMOVE_FROM_NAME).first.click()
        expect(self.page.locator(C.text(file_name))).to_have_count(0)

    def clear_value(self, f: dict):
        """Empty a field (for editing): text, date, rich text, dropdown, switch. Not files."""
        ctl, kind = self.control(f), f['type']
        if kind in ("text", "textarea", "date"):
            ctl.fill("")
        elif kind == "richtext":
            ctl.click()
            ctl.fill("")
        elif kind == "checkbox":
            self.set_switch(ctl, False)
        elif kind == "select":
            self.clear_select(f)
        else:
            raise ValueError(f"Use remove_attachment() for '{f['label']}'")

    def apply_edit(self, f: dict, new_value: str, old_value: str = ""):
        """Change ONE field on the edit form. Blank new value = empty the field
        (for the attachment: remove the old file). Anything else = type / pick / upload it."""
        if f['type'] == "file":
            if new_value == "":
                self.remove_attachment(old_value)
            else:
                self.fill_field(f, new_value)
        elif f['type'] != "checkbox" and new_value == "":
            self.clear_value(f)
        else:
            self.fill_field(f, new_value)

    def expect_field_value(self, f: dict, expected: str, previous: str = ""):
        """Check what the edit form shows for one field. `previous` = the old attachment name."""
        label, kind = f['label'], f['type']
        ctl = self.control(f)
        msg = f"Field '{label}' should show '{expected}'"
        if kind in ("text", "textarea", "date"):
            expect(ctl, msg).to_have_value(expected)
        elif kind == "richtext":
            if expected == "":
                expect(ctl, msg).to_have_text("")
            else:
                expect(ctl, msg).to_contain_text(expected)
        elif kind == "checkbox":
            expect(ctl, msg).to_be_checked(checked=str(expected).strip().lower() in self.TRUE_WORDS)
        elif kind == "select":
            if expected == "":
                expect(ctl, msg).to_have_text(self.EMPTY_SELECT_RE)
            else:
                expect(ctl, msg).to_have_text(re.compile(rf"^\s*{re.escape(expected)}\s*$"))
        elif kind == "file":
            if expected:
                expect(self.page.locator(C.text(expected)).first, msg).to_be_visible()
            elif previous:
                expect(self.page.locator(C.text(previous)), msg).to_have_count(0)

    def was_updated(self) -> bool:
        """True if the 'updated' message is showing right now."""
        return self.page.locator(C.text_regex(UPDATED_MESSAGE_REGEX)).first.is_visible()

    # ---------- checks ----------
    def expect_error(self, f: dict):
        expect(self.error_for(f), f"No validation error shown for '{f['label']}'").to_be_visible()

    def expect_file_name_visible(self, file_name: str):
        expect(self.page.locator(C.text(file_name)).first).to_be_visible()

    def visible_messages(self) -> str:
        """Any toast / alert text currently on screen (used for diagnostics)."""
        loc = self.page.locator(F.MESSAGE_CONTAINERS)
        return " | ".join(t.strip() for t in loc.all_inner_texts() if t.strip())

    def save_outcome(self, f: dict, timeout_s: int = 8):
        """After clicking Save, work out what the app did with this field.
        Returns (outcome, details):
          "rejected" - this field (or a length/limit message) shows an error
          "saved"    - the success toast appeared (the app accepted the data)
          "unknown"  - neither happened; `details` says what is on the screen"""
        limit_words = re.compile(r"2000|character|too long|max|limit|exceed|length", re.I)
        error_words = re.compile(r"fail|error|invalid|could not|unable|not valid", re.I)
        success = re.compile(SUCCESS_MESSAGE_REGEX, re.I)
        deadline = time.time() + timeout_s
        details = ""
        while time.time() < deadline:
            errors = [t.strip() for t in self.page.locator(F.ANY_FIELD_ERROR).all_inner_texts() if t.strip()]
            messages = self.visible_messages()
            details = f"url={self.page.url}  form errors={errors}  messages='{messages}'"
            if self.error_for(f).is_visible() or any(limit_words.search(e) for e in errors):
                return "rejected", details
            if limit_words.search(messages) or error_words.search(messages):
                return "rejected", details
            if success.search(messages) or not self.URL_RE.search(self.page.url):
                return "saved", details
            time.sleep(0.3)
        return "unknown", details

    def wait_edit_loaded(self, name_field: dict):
        """The edit form is open and its data has loaded (the Client Name box is not empty)."""
        expect(self.save_btn).to_be_visible()
        expect(self.control(name_field)).not_to_have_value("")

    def expect_updated(self, timeout_ms: int = 15000):
        """After Save on the EDIT form: the 'updated' message must appear within timeout_ms
        (default 15 s). If the app shows an error instead (e.g. a DUPLICATE client) the test
        fails at once and the app's own words are in the failure message."""
        self._wait_for_result(UPDATED_MESSAGE_REGEX, timeout_ms, "update", left_page_is_success=False)

    def _write_request_recorder(self):
        seen = []

        def handler(request):
            if request.method in ("POST", "PUT", "PATCH", "DELETE"):
                seen.append(f"{request.method} {request.url}")
                if request.method in ("PUT", "PATCH"):
                    log.info("Edit request body sent to the server: %s", (request.post_data or "")[:1500])
        return seen, handler

    def save_and_capture_create(self, timeout_ms: int = 15000):
        """Click Save on the CREATE form and capture the server's answer to the create request.
        Returns (http status or None, response body, list of write requests seen)."""
        seen, handler = self._write_request_recorder()
        answers = []

        def on_response(response):
            if response.request.method == "POST" and self.CREATE_URL_RE.search(response.url.split("#")[0]):
                answers.append(response)

        self.page.on("request", handler)
        self.page.on("response", on_response)
        try:
            self.save()
            deadline = time.time() + timeout_ms / 1000
            while time.time() < deadline and not answers:
                if self.app_error_text():                 # the form itself refused (e.g. "Client Name
                    self.page.wait_for_timeout(300)       # is required"): no request will be sent
                    break
                self.page.wait_for_timeout(200)
        finally:
            self.page.remove_listener("request", handler)
            self.page.remove_listener("response", on_response)
        if not answers:
            return None, "no create request was seen", seen
        response = answers[0]
        try:
            body = response.json()
        except Exception:
            body = response.text()[:300]
        return response.status, body, seen

    def lost_values(self, fields: Iterable[dict], typed: dict) -> list:
        """Labels of text boxes that do NOT show what was typed (the page reset the form)."""
        lost = []
        for f in fields:
            if f['type'] in ("text", "textarea", "date") and self.control(f).input_value() != typed[f['label']]:
                lost.append(f['label'])
        return lost

    def save_new_client(self, timeout_ms: int = 30000):
        """STEP 'Save the new client': click Save on the CREATE form and check that the client was
        really created. Returns the new client's id (or None if the server did not say).
        Fails with the app's own words if the server refuses (e.g. a DUPLICATE client)."""
        status, body, seen = self.save_and_capture_create(timeout_ms)
        log.info("Create request: status=%s answer=%s write requests=%s", status, str(body)[:200], seen)
        if status is not None and status >= 400:
            raise AssertionError(explain_create_failure(status, body))      # e.g. DUPLICATE client error
        if status is None:                       # no request was sent: look at what the form says
            problem = self.app_error_text()
            if problem:
                shot = save_screenshot(self.page, "create_failed")
                raise AssertionError(f"{error_kind(problem)} - the form refused to save: '{problem}'  "
                                     f"(screenshot: {shot})")
            log.info("Create result: %s", self.wait_for_create_result(BY_LABEL["Client Name"], timeout_ms))
        else:
            self.expect_saved(timeout_ms)
        return find_id(body)

    def save_recording_requests(self, timeout_ms: int = 15000):
        """Click Save on the EDIT form, wait for the 'updated' message, and return every
        write request (POST/PUT/PATCH/DELETE) that was sent meanwhile."""
        seen, handler = self._write_request_recorder()
        self.page.on("request", handler)
        try:
            self.save()
            self.expect_updated(timeout_ms)
        finally:
            self.page.remove_listener("request", handler)
        self.wait_for_redirect_after_save()
        return seen

    def wait_for_redirect_after_save(self, timeout_ms: int = 8000):
        """After a successful Save the app may send us back to the Clients list a moment AFTER the
        'updated' message. Wait for that, so the next page we open is not overwritten by the redirect.
        (If the app stays on the edit page, nothing happens and we go on after the wait.)"""
        try:
            expect(self.page).to_have_url(re.compile(r"#/clients/?$"), timeout=timeout_ms)
            log.info("After Save the app went back to the Clients list")
        except AssertionError:
            log.info("After Save the app stayed on %s", self.page.url)

    def create_requests_in(self, writes):
        """Which of these requests would CREATE a client (POST to /clients)."""
        return [w for w in writes
                if w.startswith("POST") and self.CREATE_URL_RE.search(w.split(" ", 1)[1].split("#")[0])]

    def page_hints(self) -> str:
        """Any visible text that looks like a result message (used in failure messages)."""
        loc = self.page.locator(C.text_regex(r"success|created|saved|updated|error|fail|invalid|exceed"))
        texts = [t.strip() for t in loc.all_inner_texts() if t.strip()]
        return " | ".join(t[:80] for t in texts[:6])

    def app_error_text(self) -> str:
        """Text of any error the app is showing right now (an error toast / alert / red text
        under a field), joined with ' | '. Empty if there is none."""
        texts = (self.page.locator(F.MESSAGE_CONTAINERS).all_inner_texts()
                 + self.page.locator(F.ANY_FIELD_ERROR).all_inner_texts())
        errors = [" ".join(t.split()) for t in texts if ERROR_WORDS_RE.search(t)]
        return " | ".join(dict.fromkeys(errors))                  # no repeats, same order

    def _wait_for_result(self, success_regex: str, timeout_ms: int, action: str,
                         left_page_is_success: bool):
        """Wait up to timeout_ms for the success message.  Fails AT ONCE (without waiting for
        the whole time) if the app shows an error, and quotes that error."""
        toast = self.page.locator(C.text_regex(success_regex)).first
        deadline = time.time() + timeout_ms / 1000
        while True:
            problem = self.app_error_text()
            if problem:
                shot = save_screenshot(self.page, f"{action}_failed")
                log.warning("The app shows an error while trying to %s the client: %s", action, problem)
                raise AssertionError(
                    f"{error_kind(problem)} while trying to {action} the client: '{problem}'  "
                    f"(screenshot: {shot})")
            if toast.is_visible():
                print(f"\n[{action.upper()} OK] message='{toast.inner_text().strip()}' url={self.page.url}")
                return
            if left_page_is_success and not self.URL_RE.search(self.page.url):
                print(f"\n[{action.upper()} OK] left the create page: {self.page.url}")
                return
            if time.time() >= deadline:
                break
            time.sleep(0.2)
        shot = save_screenshot(self.page, f"{action}_no_result")
        raise AssertionError(
            f"No success message /{success_regex}/ within {timeout_ms} ms. URL={self.page.url}  "
            f"Messages on screen: '{self.visible_messages()}'  "
            f"Result-like text: '{self.page_hints()}'  (screenshot: {shot})")

    def wait_for_create_result(self, name_field: dict, timeout_ms: int = 15000) -> str:
        """After Save on the CREATE form, wait for ANY sign that the client was saved:
        the success message, leaving the create page, or the form being cleared.
        Raises (quoting the app's error, e.g. a duplicate client) if the app shows an error.
        Returns what was seen, or says that nothing was seen."""
        toast = self.page.locator(C.text_regex(SUCCESS_MESSAGE_REGEX)).first
        deadline = time.time() + timeout_ms / 1000
        while time.time() < deadline:
            problem = self.app_error_text()
            if problem:
                shot = save_screenshot(self.page, "create_failed")
                raise AssertionError(
                    f"{error_kind(problem)} - the client was not saved: '{problem}'  (screenshot: {shot})")
            if toast.is_visible():
                return "success message shown"
            if not self.URL_RE.search(self.page.url):
                return "left the create page"
            try:
                if self.control(name_field).input_value() == "":
                    return "form was cleared"
            except Exception:
                return "page changed"
            time.sleep(0.3)
        shot = save_screenshot(self.page, "create_no_result")
        return (f"NO SIGN OF SAVING within {timeout_ms} ms (screenshot: {shot}; "
                f"result-like text on screen: '{self.page_hints()}')")

    def expect_saved(self, timeout_ms: int = 15000):
        """After Save on the CREATE form: the success message must appear within timeout_ms
        (default 15 s; pass another value to change it, e.g. expect_saved(timeout_ms=30000)).
        If the app shows an error instead (e.g. a DUPLICATE client, "code already exists")
        the test fails at once and the app's own words are in the failure message."""
        self._wait_for_result(SUCCESS_MESSAGE_REGEX, timeout_ms, "save", left_page_is_success=True)


@pytest.fixture
def client_form(page):
    return ClientFormPage(page)


@pytest.fixture
def new_client(create_page, client_form, clients_page):
    """Starting point of the EDIT scenarios: creates a client (mandatory fields only), then opens its
    EDIT form.  Returns {"name": ..., "id": ..., "typed": {label: value typed}}.
    (Every edit scenario creates its own client, so the scenarios do not depend on each other.)"""
    typed = client_form.fill_fields(REQUIRED)
    client_id = client_form.save_new_client()
    open_for_edit(clients_page, client_form, typed["Client Name"], client_id)
    return {"name": typed["Client Name"], "id": client_id, "typed": typed}
