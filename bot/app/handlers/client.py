"""Клиентское меню: старт, цены, мои записи, как добраться, подписка, напоминания, отмена."""
from __future__ import annotations

from aiogram import Bot, F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from .. import keyboards as kb
from .. import texts
from ..config import Config
from ..db import Repo
from ..services import broadcast_window, is_admin, notify_admins, show

router = Router(name="client")


def _menu(cfg: Config, repo: Repo, uid: int):
    row = repo.get_user(uid)
    return kb.main_menu(bool(row and row["subscribed"]), is_admin(cfg, repo, uid))


def _register(cfg: Config, repo: Repo, user) -> None:
    visits = int(cfg.demo.get("seed_user_visits", 0)) if cfg.demo_mode else 0
    repo.ensure_user(user.id, user.username, visits=visits)


@router.message(CommandStart())
async def start(message: Message, state: FSMContext, cfg: Config, repo: Repo) -> None:
    await state.clear()
    _register(cfg, repo, message.from_user)
    await message.answer(texts.welcome(cfg, message.from_user.first_name), reply_markup=_menu(cfg, repo, message.from_user.id))


@router.message(Command("menu"))
async def menu_cmd(message: Message, state: FSMContext, cfg: Config, repo: Repo) -> None:
    await start(message, state, cfg, repo)


@router.callback_query(F.data == "menu:main")
async def menu_main(cb: CallbackQuery, state: FSMContext, cfg: Config, repo: Repo) -> None:
    await state.clear()
    _register(cfg, repo, cb.from_user)
    await show(cb, texts.welcome(cfg, cb.from_user.first_name), _menu(cfg, repo, cb.from_user.id))
    await cb.answer()


@router.callback_query(F.data == "menu:prices")
async def menu_prices(cb: CallbackQuery, cfg: Config) -> None:
    await show(cb, texts.prices(cfg), kb.back_to_menu())
    await cb.answer()


@router.callback_query(F.data == "menu:route")
async def menu_route(cb: CallbackQuery, cfg: Config) -> None:
    s = cfg.salon
    await cb.message.answer_venue(
        latitude=s["location"]["lat"], longitude=s["location"]["lon"],
        title=f"{s['name']} · студия красоты", address=s["address"],
    )
    await cb.message.answer(texts.route(cfg), reply_markup=kb.route_kb(cfg))
    await cb.answer()


@router.callback_query(F.data == "menu:sub")
async def menu_sub(cb: CallbackQuery, cfg: Config, repo: Repo) -> None:
    _register(cfg, repo, cb.from_user)
    row = repo.get_user(cb.from_user.id)
    new = 0 if row["subscribed"] else 1
    repo.update_user(cb.from_user.id, subscribed=new)
    await cb.message.edit_reply_markup(reply_markup=_menu(cfg, repo, cb.from_user.id))
    await cb.answer("Пришлём, если сегодня освободится окно 🔔" if new else "Больше не беспокоим 🔕", show_alert=False)


async def render_my(target, cfg: Config, repo: Repo, uid: int) -> None:
    items = repo.user_bookings(uid)
    visits, n, bonus = repo.loyalty(uid)
    lines = ["<b>Мои записи</b>\n"]
    if items:
        for b in items:
            sv = cfg.services[b.service_id]
            mark = " ✅" if b.confirmed else ""
            disc = f" · скидка {b.discount}%" if b.discount else ""
            lines.append(f"🗓 {texts.when(cfg, b.start)}{mark}\n   {sv.name}, {cfg.masters[b.master_id].name}\n"
                         f"   🎬 {cfg.film_title(b.film)}{disc}")
    else:
        lines.append("Пока записей нет. Выберите удобное время - это минута.")
    lines.append(f"\nВизитов у нас: {visits}\n{texts.loyalty_line(cfg, visits, n, bonus)}")
    await show(target, "\n".join(lines), kb.my_bookings_kb(items))


@router.callback_query(F.data == "menu:my")
async def menu_my(cb: CallbackQuery, state: FSMContext, cfg: Config, repo: Repo) -> None:
    await state.clear()
    _register(cfg, repo, cb.from_user)
    await render_my(cb, cfg, repo, cb.from_user.id)
    await cb.answer()


@router.message(Command("my"))
async def my_cmd(message: Message, cfg: Config, repo: Repo) -> None:
    _register(cfg, repo, message.from_user)
    await render_my(message, cfg, repo, message.from_user.id)


def _own(repo: Repo, bid: int, uid: int):
    b = repo.get_booking(bid)
    return b if b and b.user_id == uid else None


@router.callback_query(F.data.startswith("rm:ok:"))
async def reminder_ok(cb: CallbackQuery, bot: Bot, cfg: Config, repo: Repo) -> None:
    b = _own(repo, int(cb.data.split(":")[2]), cb.from_user.id)
    if not b or b.status != "active":
        await cb.answer("Запись уже неактуальна", show_alert=True)
        return
    repo.confirm(b.id)
    await show(cb, texts.booking_card(cfg, repo.get_booking(b.id), "✅ Отлично, ждём вас!"), kb.back_to_menu())
    await notify_admins(bot, cfg, repo, f"✅ {b.client_name} подтвердила визит {texts.when(cfg, b.start)}")
    await cb.answer()


@router.callback_query(F.data.startswith("my:cancel:"))
async def cancel_ask(cb: CallbackQuery, cfg: Config, repo: Repo) -> None:
    b = _own(repo, int(cb.data.split(":")[2]), cb.from_user.id)
    if not b or b.status != "active":
        await cb.answer("Запись уже неактуальна", show_alert=True)
        return
    await show(cb, texts.booking_card(cfg, b, "Отменить эту запись?"), kb.cancel_confirm_kb(b.id))
    await cb.answer()


@router.callback_query(F.data.startswith("my:cancel_yes:"))
async def cancel_yes(cb: CallbackQuery, bot: Bot, cfg: Config, repo: Repo) -> None:
    b = _own(repo, int(cb.data.split(":")[2]), cb.from_user.id)
    if not b or b.status != "active":
        await cb.answer("Запись уже неактуальна", show_alert=True)
        return
    repo.cancel(b.id)
    await show(cb, "Запись отменена. Будем рады видеть вас в другой раз 💛", kb.back_to_menu())
    await notify_admins(bot, cfg, repo, texts.admin_card(cfg, repo.get_booking(b.id), "✖ Клиент отменил запись"))
    # окно на сегодня освободилось - сразу предлагаем подписчикам
    now = cfg.now()
    if b.start.date() == now.date() and (b.start - now).total_seconds() > cfg.min_lead * 60:
        # в демо не исключаем отменившего, чтобы на показе с одного аккаунта было видно предложение
        n = await broadcast_window(bot, cfg, repo, b.start, exclude=None if cfg.demo_mode else cb.from_user.id)
        await notify_admins(bot, cfg, repo, f"📣 Окно {b.start:%H:%M} автоматически предложено {n} подписчикам")
    await cb.answer("Отменено")


@router.callback_query(F.data == "noop")
async def noop(cb: CallbackQuery) -> None:
    await cb.answer()


@router.message()
async def fallback(message: Message, cfg: Config, repo: Repo) -> None:
    """Любой текст вне сценария - показываем меню, а не молчим."""
    _register(cfg, repo, message.from_user)
    await message.answer("Я бот записи в Bradford 💅 Выберите, что нужно:", reply_markup=_menu(cfg, repo, message.from_user.id))
