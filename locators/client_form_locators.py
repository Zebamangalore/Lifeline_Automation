class ClientFormLocators:
    """Create Client form (#/clients/create)."""

    # ---- buttons ----
    SAVE_BTN = "button[type='submit'][aria-label='Save']"
    CANCEL_BTN = "button[aria-label='Cancel']"
    BROWSE_FILES_BTN = "[role='button']:has-text('Browse Files')"

    # ---- special controls ----
    RICH_TEXT_EDITOR = "div.tiptap.ProseMirror"

    # ---- validation / messages ----
    # relative to a control: the red helper text of the same form field
    FIELD_ERROR_FROM_CONTROL = (
        "xpath=ancestor::*[contains(@class,'MuiFormControl-root')][1]"
        "//p[contains(@class,'Mui-error')]"
    )
    ANY_FIELD_ERROR = "p.Mui-error"
    # any toast / alert / error box, wherever it is on the page (top, bottom, corner)
    MESSAGE_CONTAINERS = (
        "[role='alert'], [role='status'], .MuiSnackbar-root, .MuiAlert-root, "
        "[class*='toast' i], [class*='snack' i], [class*='notif' i], [class*='Toastify' i], "
        "[class*='error' i]"
    )

    # relative to the attached file's name: the remove / delete button of that file
    ATTACHMENT_REMOVE_FROM_NAME = (
        "xpath=ancestor::*[.//button[not(contains(., 'Browse'))]][1]"
        "//button[not(contains(., 'Browse'))]"
    )

    # relative to a label/heading: the first dropdown that appears after it
    NEXT_COMBOBOX_AFTER = "xpath=following::*[@role='combobox'][1]"

    # ---- inputs found by their name="" attribute ----
    @staticmethod
    def text_or_textarea(source: str) -> str:
        return f"input[name='{source}'], textarea[name='{source}']"

    @staticmethod
    def date_input(source: str) -> str:
        return f"input[name='{source}'][type='date']"

    @staticmethod
    def checkbox_input(source: str) -> str:
        return f"input[type='checkbox'][name='{source}']"

    @staticmethod
    def select_by_name(source: str) -> str:
        """MUI Select: its hidden native <input name=...> sits next to the dropdown."""
        return f"div.MuiSelect-root:has(input[name='{source}']) [role='combobox']"
