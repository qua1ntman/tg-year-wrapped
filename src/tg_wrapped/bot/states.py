"""FSM states for Telegram bot workflows."""

from aiogram.fsm.state import State, StatesGroup


class UploadStates(StatesGroup):
    """States for Telegram Desktop JSON/ZIP upload and owner disambiguation."""

    waiting_for_export = State()
    choosing_owner = State()


class MTProtoStates(StatesGroup):
    """States for optional Telethon MTProto login flow."""

    choosing_method = State()
    waiting_phone = State()
    waiting_code = State()
    waiting_password = State()
