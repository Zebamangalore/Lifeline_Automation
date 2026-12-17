class ClientsLocators:
    """Clients LIST page (#/clients): filters, table, Create button."""

    ADD_FILTER_BTN = "button.add-filter"
    # The Create button is a normal "Create" button on a wide screen and a round "+" button on a narrow one.
    # Their CSS classes differ, but both are a link to #/clients/create, so the link address is what we use.
    CREATE_BTN = "a[href='#/clients/create']"
    # "next page" arrow under the table (MUI / react-admin pagination)
    NEXT_PAGE_BTN = (
        "button[aria-label='Go to next page'], button[aria-label='Next page'], "
        "button[aria-label='Next']"
    )
    EDIT_BTN = "a.RaEditButton-root, a[aria-label='Edit'], button[aria-label='Edit']"

    TABLE_ROWS = "table tbody tr"
    TABLE_HEADERS = "table thead th"
    ROW_CELLS = "td"

    @staticmethod
    def filter_menu_item(key: str) -> str:
        """Entry in the 'Add filter' menu, e.g. key='delivery_manager'."""
        return f"li[role='menuitemcheckbox'][data-key='{key}']"

    @staticmethod
    def filter_dropdown(key: str) -> str:
        """The dropdown of a filter that has been added."""
        return f"[data-source='{key}'] [role='combobox']"

    @staticmethod
    def column_cells(key: str) -> str:
        """react-admin gives every cell a class column-<source>."""
        return f"table tbody td.column-{key}"