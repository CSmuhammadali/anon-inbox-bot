from aiogram.fsm.state import State, StatesGroup


class ComposeStates(StatesGroup):
    waiting_for_anonymous_message = State()


class ReplyStates(StatesGroup):
    waiting_for_reply = State()


class ReportStates(StatesGroup):
    waiting_for_reason = State()


class AdminStates(StatesGroup):
    waiting_for_broadcast = State()
    confirming_broadcast = State()
