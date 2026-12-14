"""
Create Client form - plain version.

  client_data.json  -> the values to type (edit values THERE)
  this file         -> the list of form fields

Every field is one line (a dictionary):
  label      the name shown on the screen
  name       the name="" of the box in the page HTML ("" for dropdowns that have none)
  type       text | textarea | select (dropdown) | date | checkbox | richtext | file
  required   True = mandatory field
  value      what to type / pick  (taken from client_data.json)
  near_text  (dropdowns without a name only) the text printed just before the dropdown
  prefilled  True = the app fills this field itself (e.g. today's date)

To add a field: add "key": "value" to client_data.json and copy one line below.
"""
import json
from pathlib import Path

DATA_FILE = Path(__file__).parent / "client_data.json"     # found wherever pytest is started
FILES_DIR = Path(__file__).parent / "files"                # files used by the attachment field

# Read data from the JSON file
with open(DATA_FILE, "r", encoding="utf-8") as file:
    client_data = json.load(file)                          # the values to type


# ---------------- Mandatory fields ----------------
REQUIRED = [
    {"label": "Client Name", "name": "name", "type": "text", "required": True, "value": client_data["client_name"]},
    {"label": "Client Code", "name": "code", "type": "text", "required": True, "value": client_data["client_code"]},
    {"label": "Status", "name": "status", "type": "select", "required": True, "value": client_data["status"]},
    {"label": "Client Size", "name": "", "type": "select", "required": True, "value": client_data["client_size"], "near_text": "Client Size"},
    {"label": "Industry", "name": "", "type": "select", "required": True, "value": client_data["industry"], "near_text": "Industry"},
    {"label": "Website", "name": "website", "type": "text", "required": True, "value": client_data["website"]},
    {"label": "Signing Name", "name": "signing_name", "type": "text", "required": True, "value": client_data["signing_name"]},
    {"label": "Planned Start Date", "name": "planned_start_date", "type": "date", "required": True, "value": client_data["planned_start_date"], "prefilled": True},
    {"label": "Newpage Account Manager", "name": "", "type": "select", "required": True, "value": client_data["newpage_account_manager"], "near_text": "Newpage Account Manager"},
    {"label": "Delivery Manager", "name": "", "type": "select", "required": True, "value": client_data["delivery_manager"], "near_text": "Delivery Manager"},
    {"label": "Sales POC", "name": "", "type": "select", "required": True, "value": client_data["sales_poc"], "near_text": "Sales POC"},
    {"label": "Billing Name", "name": "billing_name", "type": "text", "required": True, "value": client_data["billing_name"]},
]

# ---------------- Optional fields ----------------
OPTIONAL = [
    {"label": "Internal", "name": "is_internal", "type": "checkbox", "required": False, "value": client_data["internal"]},
    {"label": "Description", "name": "description", "type": "textarea", "required": False, "value": client_data["description"]},
    {"label": "Client Manager Name", "name": "point_of_contact.name", "type": "text", "required": False, "value": client_data["client_manager_name"]},
    {"label": "Client Manager Email", "name": "point_of_contact.email", "type": "text", "required": False, "value": client_data["client_manager_email"]},
    {"label": "Office Street", "name": "address.address_line1", "type": "text", "required": False, "value": client_data["office_street"]},
    {"label": "Office City", "name": "address.city", "type": "text", "required": False, "value": client_data["office_city"]},
    {"label": "Office State", "name": "address.state", "type": "text", "required": False, "value": client_data["office_state"]},
    {"label": "Office Country", "name": "", "type": "select", "required": False, "value": client_data["office_country"], "near_text": "Office Address"},
    {"label": "Office Zip", "name": "address.zip", "type": "text", "required": False, "value": client_data["office_zip"]},
    {"label": "Billing Street", "name": "billing_address.address_line1", "type": "text", "required": False, "value": client_data["billing_street"]},
    {"label": "Billing City", "name": "billing_address.city", "type": "text", "required": False, "value": client_data["billing_city"]},
    {"label": "Billing State", "name": "billing_address.state", "type": "text", "required": False, "value": client_data["billing_state"]},
    {"label": "Billing Country", "name": "", "type": "select", "required": False, "value": client_data["billing_country"], "near_text": "Billing Details"},
    {"label": "Billing Zip", "name": "billing_address.zip", "type": "text", "required": False, "value": client_data["billing_zip"]},
    {"label": "Contact Name", "name": "contact_information.0.name", "type": "text", "required": False, "value": client_data["contact_name"]},
    {"label": "Contact Email", "name": "contact_information.0.email", "type": "text", "required": False, "value": client_data["contact_email"]},
    {"label": "Agreement Highlights", "name": "", "type": "richtext", "required": False, "value": client_data["agreement_highlights"]},
    {"label": "Attachment", "name": "attachment", "type": "file", "required": False, "value": client_data["attachment"]},
]

FIELDS = REQUIRED + OPTIONAL
BY_LABEL = {f["label"]: f for f in FIELDS}          # find a field by its label

# ---------------- other values used by the tests ----------------
STATUS_OPTIONS = set(client_data["status_options"])
INVALID_EMAIL = client_data["invalid_email"]
DESCRIPTION_MAX_LENGTH = int(client_data["description_max_length"])
