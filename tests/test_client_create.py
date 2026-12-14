import re
import pytest
from playwright.sync_api import expect
from utils.common_utils import unique, edit_data, open_for_edit
from test_data.client_fields import (
    FIELDS, REQUIRED, BY_LABEL, STATUS_OPTIONS, DESCRIPTION_MAX_LENGTH,
)


# ---------------- form structure ----------------
@pytest.mark.smoke
def test_create_form_has_all_fields(create_page, client_form):
    # (create_page already did: login -> dashboard check -> Clients -> click Create -> empty form open)

    # STEP 1  every field of the list must exist on the form
    missing = [f['label'] for f in FIELDS if client_form.control(f).count() == 0]
    assert not missing, f"Fields not found on the form: {missing}"


def test_status_dropdown_options(create_page, client_form):
    # (create_page already did: login -> dashboard check -> Clients -> click Create -> empty form open)

    # STEP 1  open the Status dropdown: it must offer exactly the expected choices
    assert client_form.dropdown_options(BY_LABEL["Status"]) == STATUS_OPTIONS


# ---------------- mandatory-field validation ----------------
@pytest.mark.regression
def test_empty_submit_flags_all_mandatory_fields(create_page, client_form, page):
    # (create_page already did: login -> dashboard check -> Clients -> click Create -> empty form open)

    # STEP 1  click Save without typing anything
    client_form.save()
    # STEP 2  every mandatory field must show a 'required' error
    no_error = [f['label'] for f in REQUIRED
                if not f.get('prefilled') and not client_form.error_for(f).is_visible()]
    assert not no_error, f"No 'required' error shown for: {no_error}"
    # STEP 3  nothing was saved: still on the Create form
    expect(page).to_have_url(client_form.URL_RE)


@pytest.mark.regression
@pytest.mark.parametrize("missing", REQUIRED, ids=lambda f: f['label'])
def test_each_mandatory_field_is_enforced(create_page, client_form, page, missing: dict):
    """Fill every mandatory field EXCEPT one -> that field must show an error, nothing saved."""
    # (create_page already did: login -> dashboard check -> Clients -> click Create -> empty form open)

    # STEP 1  fill every mandatory field except the one under test
    client_form.fill_fields([f for f in REQUIRED if f is not missing])
    client_form.clear_field(missing)                      # clears pre-filled ones (date)
    # STEP 2  click Save
    client_form.save()
    # STEP 3  that field shows its error, and nothing was saved
    client_form.expect_error(missing)
    expect(page).to_have_url(client_form.URL_RE)


# ---------------- field rules ----------------
@pytest.mark.regression
def test_description_max_length(create_page, client_form, page):
    # (create_page already did: login -> dashboard check -> Clients -> click Create -> empty form open)

    # STEP 1  type one character more than the limit into Description
    desc = BY_LABEL["Description"]
    ctl = client_form.control(desc)
    ctl.fill("x" * (DESCRIPTION_MAX_LENGTH + 1))
    if len(ctl.input_value()) <= DESCRIPTION_MAX_LENGTH:
        return                                    # the box cut the text at the limit -> limit enforced
    # STEP 2  the box accepted the extra character -> fill the mandatory fields and click Save
    client_form.fill_fields(REQUIRED)
    client_form.save()
    # STEP 3  the app must refuse it
    outcome, details = client_form.save_outcome(desc)
    print(f"\n[DESCRIPTION LIMIT] outcome={outcome}  {details}")
    assert outcome == "rejected", (
        f"Description with {DESCRIPTION_MAX_LENGTH + 1} characters was NOT rejected "
        f"(outcome: {outcome}). {details}"
    )


@pytest.mark.regression
def test_attachment_shows_file_name(create_page, client_form, page):
    # (create_page already did: login -> dashboard check -> Clients -> click Create -> empty form open)

    # STEP 1  upload the sample file
    f = BY_LABEL["Attachment"]
    client_form.fill_field(f)
    # STEP 2  the file name is shown on the form
    client_form.expect_file_name_visible(f['value'])


# ---------------- happy paths ----------------
# RUN ORDER: 1) test_create_with_all_fields   2) test_create_with_mandatory_fields_only
# (pytest runs the tests of a file from top to bottom; the xdist_group keeps both on ONE worker in a parallel run)
@pytest.mark.regression
@pytest.mark.saves_client
@pytest.mark.xdist_group(name="create_order")     # same worker, so they run one after the other
def test_create_with_all_fields(create_page, client_form, clients_page):
    # (create_page already did: login -> dashboard check -> Clients -> click Create -> empty form open)

    # STEP 1  type ALL fields: mandatory + optional + switch + rich text + attachment
    typed = client_form.fill_fields(FIELDS)
    name = typed["Client Name"]

    # STEP 2  click Save -> the server must create the client (HTTP 2xx) and the app must say so
    client_id = client_form.save_new_client()
    assert client_id, "The server created the client but its answer has no id"

    # STEP 3  the new client is really saved: open it again (by its id)
    open_for_edit(clients_page, client_form, name, client_id)

    # STEP 4  ASSERT: every field shows what was typed (all fields are checked, then reported together)
    wrong = []
    for f in FIELDS:
        try:
            client_form.expect_field_value(f, typed[f["label"]])
        except AssertionError:
            wrong.append(f["label"])
    assert not wrong, (f"Client '{name}' (id {client_id}) was created, but these fields do not show "
                       f"the values that were typed: {wrong}")


@pytest.mark.smoke
@pytest.mark.saves_client
@pytest.mark.xdist_group(name="create_order")     # same worker, so they run one after the other
@pytest.mark.depends_on("test_create_with_all_fields")     # skipped if the all-fields test did not pass
def test_create_with_mandatory_fields_only(create_page, client_form, clients_page):
    # (create_page already did: login -> dashboard check -> Clients -> click Create -> empty form open)

    # STEP 1  type the 12 mandatory fields
    typed = client_form.fill_fields(REQUIRED)
    name = typed["Client Name"]

    # STEP 2  click Save -> the server must create the client and the app must say so
    client_id = client_form.save_new_client()

    # STEP 3  open the new client again to EDIT it
    open_for_edit(clients_page, client_form, name, client_id)

    # STEP 4  add a Description (value from test_data/client_edit_data.json) and Save
    new_description = unique(str(edit_data["description"]))
    client_form.fill_field(BY_LABEL["Description"], new_description)
    writes = client_form.save_recording_requests(timeout_ms=30000)

    # STEP 5  editing must NOT create a second client
    assert not client_form.create_requests_in(writes), f"Editing created a NEW client: {writes}"

    # STEP 6  open the client once more: the new Description must be there
    open_for_edit(clients_page, client_form, name, client_id)
    client_form.expect_field_value(BY_LABEL["Description"], new_description)


# ---------------- edit scenarios (each one creates its own client first: fixture new_client) ----------------
@pytest.mark.regression
def test_edit_text_fields(new_client, client_form, clients_page):
    # (new_client already did: create a client with the mandatory fields -> its EDIT form is open)
    f_sign, f_bill, f_desc = BY_LABEL["Signing Name"], BY_LABEL["Billing Name"], BY_LABEL["Description"]
    changes = [(f_sign, unique(str(edit_data["signing_name"]))),
               (f_bill, unique(str(edit_data["billing_name"]))),
               (f_desc, unique(str(edit_data["description"])))]

    # STEP 1  change two mandatory text fields and add a description
    for f, value in changes:
        client_form.fill_field(f, value)

    # STEP 2  Save -> "updated"; the request sent must be an update, NOT a new client
    writes = client_form.save_recording_requests(timeout_ms=30000)
    assert not client_form.create_requests_in(writes), f"Editing created a NEW client: {writes}"

    # STEP 3  open the client again: the new values are shown
    open_for_edit(clients_page, client_form, new_client["name"], new_client["id"])
    for f, value in changes:
        client_form.expect_field_value(f, value)


@pytest.mark.regression
def test_edit_status(new_client, client_form, clients_page):
    status = BY_LABEL["Status"]
    new_status = edit_data["status"]
    assert new_status != new_client["typed"]["Status"], "client_edit_data.json must use a different status"

    # STEP 1  pick a different Status and Save
    client_form.fill_field(status, new_status)
    writes = client_form.save_recording_requests(timeout_ms=30000)
    assert not client_form.create_requests_in(writes), f"Editing created a NEW client: {writes}"

    # STEP 2  open the client again: the new Status is shown
    open_for_edit(clients_page, client_form, new_client["name"], new_client["id"])
    client_form.expect_field_value(status, new_status)


@pytest.mark.regression
def test_edit_mandatory_field_cannot_be_emptied(new_client, client_form, clients_page, page):
    f = BY_LABEL["Signing Name"]

    # STEP 1  empty a mandatory field
    client_form.clear_field(f)

    # STEP 2  the app must refuse: Save is greyed out, or an error appears after clicking Save
    if not client_form.save_is_disabled():
        client_form.save()
        client_form.expect_error(f)
    expect(page).to_have_url(re.compile(rf"#/clients/{new_client['id']}/?$"))      # still on the edit form

    # STEP 3  open the client again: the old value is still there
    open_for_edit(clients_page, client_form, new_client["name"], new_client["id"])
    client_form.expect_field_value(f, new_client["typed"]["Signing Name"])


@pytest.mark.regression
def test_edit_leave_without_save_does_not_save(new_client, client_form, clients_page, dashboard_page, page):
    # (the edit form has no Cancel button, so "leaving without Save" = going to the Clients list from the menu)
    desc = BY_LABEL["Description"]

    # STEP 1  type a description, then leave the form WITHOUT clicking Save
    client_form.fill_field(desc, unique(str(edit_data["description"])))
    dashboard_page.go_to_clients()
    expect(page).to_have_url(re.compile(r"#/clients/?$"))

    # STEP 2  open the client again: the description was NOT saved (it is still empty)
    open_for_edit(clients_page, client_form, new_client["name"], new_client["id"])
    client_form.expect_field_value(desc, "")


# ---------------- navigation ----------------
def test_cancel_returns_to_clients_list(create_page, client_form, clients_page, page):
    # (create_page already did: login -> dashboard check -> Clients -> click Create -> empty form open)

    # STEP 1  type a name (we remember every request the browser sends from now on)
    name = unique(str(BY_LABEL["Client Name"]["value"]))
    client_form.fill_field(BY_LABEL["Client Name"], name)
    writes = []
    page.on("request", lambda r: writes.append(f"{r.method} {r.url}")
            if r.method in ("POST", "PUT", "PATCH", "DELETE") else None)

    # STEP 2  click Cancel
    client_form.cancel()

    # STEP 3  ASSERT: back on the Clients list (URL, Create button and the table are showing)
    expect(page).to_have_url(re.compile(r"#/clients/?$"))
    expect(clients_page.create_btn).to_be_visible()
    expect(clients_page.rows.first).to_be_visible()

    # STEP 4  ASSERT: nothing was saved - no write request was sent and the name is not in the list
    assert not writes, f"Cancel must not save anything, but these requests were sent: {writes}"
    expect(clients_page.rows.filter(has_text=name)).to_have_count(0)
