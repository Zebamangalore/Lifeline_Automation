class CommonLocators:
    """Locators shared by more than one page (MUI dropdowns, text helpers)."""

    COMBOBOX = "[role='combobox']"
    OPTION = "li[role='option']"
    LISTBOX_OPEN = "[role='listbox']:visible"

    @staticmethod
    def text(value: str) -> str:
        """Smallest element containing this text (case-insensitive)."""
        return f"text={value}"

    @staticmethod
    def text_regex(pattern: str) -> str:
        """Smallest element whose text matches the regex (case-insensitive)."""
        return "text=/%s/i" % pattern.replace("/", r"\/")
