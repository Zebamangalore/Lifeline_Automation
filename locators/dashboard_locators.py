class DashboardLocators:
    SIDEBAR_ITEM = "a.sidebar-menu-item"
    # The sidebar has TWO "Clients" entries:
    #   #/dashboard/clients  (dashboard group)  <- not this one
    #   #/clients            (main menu)        <- this one
    CLIENTS_MENU = "a.sidebar-menu-item[href='#/clients']"
