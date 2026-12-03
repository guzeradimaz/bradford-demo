from aiogram.fsm.state import State, StatesGroup


class Flow(StatesGroup):
    """Один набор шагов на все сценарии; сценарий хранится в data['mode']:
    new - запись клиентом, quick - запись в освободившееся окно, move - перенос,
    admin - запись по телефону, block - закрыть время, bcast - разослать окно."""
    service = State()
    master = State()
    date = State()
    slot = State()
    film = State()
    film_custom = State()
    wishes = State()
    contact = State()
    confirm = State()
    block_dur = State()
    bcast_confirm = State()
