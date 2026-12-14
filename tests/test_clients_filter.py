import pytest

from utils.common_utils import filter_data      # test_data/clients_filter_data.json


@pytest.mark.regression
def test_filter_clients_by_delivery_manager(logged_in, dashboard_page, clients_page):
    """Scenario 2: Clients menu -> Add Filter -> Delivery Manager -> list shows only that manager."""
    # STEP 1  logged in (fixture `logged_in`) -> the dashboard is showing
    dashboard_page.verify_loaded()
    # STEP 2  open the Clients list
    dashboard_page.go_to_clients()

    # STEP 3  Add filter -> Delivery Manager -> pick the name from test_data/clients_filter_data.json
    #         adds the filter and picks the manager (refreshes the page and retries if a step fails)
    selected = clients_page.filter_by_delivery_manager(filter_data["delivery_manager"] or None)

    # STEP 4  every row of the list shows only that Delivery Manager
    clients_page.verify_only_delivery_manager(selected)
