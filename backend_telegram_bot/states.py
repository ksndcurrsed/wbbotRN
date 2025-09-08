from aiogram.fsm.state import State, StatesGroup

class AuthStates(StatesGroup):
    phone = State()
    captcha = State()
    sms_code = State()

class TimeslotStates(StatesGroup):
    warehouse = State()
    supply_type = State()
    dates = State()
    custom_dates_input = State()
    custom_period_input = State()
    coefficient = State()

class DraftStates(StatesGroup):
    profile_selected = State()
    draft_selected = State()
    warehouse_selection = State()
    supply_type_selection = State()
    dates_selection = State()
    coefficient_selection = State()
    confirmation = State()

class AutobookStates(StatesGroup):
    draft_selection = State()
    warehouse = State()
    transit_warehouse = State()
    supply_type = State()
    dates = State()
    custom_dates_input = State()
    custom_period_input = State()
    coefficient = State()
    protection_choice = State()
    confirmation = State() 