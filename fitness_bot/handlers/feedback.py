# handlers/feedback.py — замечания из бота и модерация админом
from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

import config
import database as db
import keyboards as kb
from states import Feedback

router = Router()

PROMPT = ("✍️ Напиши замечание или идею одним сообщением — что не так, чего не хватает, "
          "что улучшить. \n\n/cancel — отмена.")


def _author_line(user: dict | None, user_id: int) -> str:
    if not user:
        return f"id {user_id}"
    name = user.get("first_name") or "без имени"
    username = user.get("username")
    return f"{name} (@{username}, {user_id})" if username else f"{name} ({user_id})"


@router.callback_query(F.data == "menu:feedback")
async def ask_feedback(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(Feedback.waiting)
    await callback.message.answer(PROMPT)
    await callback.answer()


@router.message(Command("feedback"))
async def cmd_feedback(message: Message, state: FSMContext) -> None:
    await state.set_state(Feedback.waiting)
    await message.answer(PROMPT)


@router.message(Command("cancel"))
async def cancel(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer("Отменено.", reply_markup=kb.main_menu)


@router.message(Feedback.waiting, F.text)
async def save_feedback(message: Message, state: FSMContext) -> None:
    text = (message.text or "").strip()
    if len(text) < 3:
        await message.answer("Слишком коротко — напиши хотя бы пару слов.")
        return

    is_admin = message.from_user.id in config.ADMIN_IDS
    status = "approved" if is_admin else "new"
    feedback_id = await db.add_feedback(message.from_user.id, text[:4000], "menu", status=status)

    if not is_admin and config.ADMIN_IDS:
        author = message.from_user
        admin_text = (f"📝 Новое замечание №{feedback_id}\n"
                      f"От: {author.full_name} (@{author.username}, {author.id})\n\n"
                      f"{text[:3000]}")
        for admin_id in config.ADMIN_IDS:
            try:
                await message.bot.send_message(
                    admin_id, admin_text,
                    reply_markup=kb.feedback_review_kb(feedback_id, "new"))
            except Exception:
                pass

    await state.clear()
    tail = "Спасибо!" if is_admin else "Передал на подтверждение."
    await message.answer(f"✅ Записано замечание №{feedback_id}. {tail}",
                         reply_markup=kb.main_menu)


@router.message(Feedback.waiting)
async def non_text_feedback(message: Message) -> None:
    await message.answer("Пришли замечание текстом, пожалуйста.")


# ---------- модерация ----------
@router.message(Command("remarks"))
async def cmd_remarks(message: Message) -> None:
    if message.from_user.id not in config.ADMIN_IDS:
        return
    counts = await db.feedback_counts()
    await message.answer(
        f"📝 Замечания: новых {counts['new']}, в работе {counts['approved']}, "
        f"выполнено {counts['done']}, отклонено {counts['rejected']}")

    sent = 0
    for status in ("new", "approved"):
        for row in await db.get_feedback(limit=10, status=status):
            author = await db.get_user(row["user_id"])
            text = (f"№{row['id']} [{row['status']}] {row['created_at']}\n"
                    f"От: {_author_line(author, row['user_id'])}\n\n{row['text']}")
            await message.answer(text,
                                 reply_markup=kb.feedback_review_kb(row["id"], row["status"]))
            sent += 1
    if not sent:
        await message.answer("Нет замечаний, требующих решения.")


@router.callback_query(F.data.startswith("fb:"))
async def review_feedback(callback: CallbackQuery) -> None:
    if callback.from_user.id not in config.ADMIN_IDS:
        await callback.answer("Только для админа.", show_alert=True)
        return
    try:
        _, action, feedback_id = callback.data.split(":")
        feedback_id = int(feedback_id)
    except ValueError:
        await callback.answer()
        return

    row = await db.get_feedback_by_id(feedback_id)
    if not row:
        await callback.answer("Замечание не найдено.", show_alert=True)
        return

    status = {"ok": "approved", "no": "rejected", "done": "done"}.get(action)
    if not status:
        await callback.answer()
        return

    await db.set_feedback_status(feedback_id, status)
    label = {"approved": "✅ Принято в работу",
             "rejected": "❌ Отклонено",
             "done": "✅ Выполнено"}[status]

    old_text = callback.message.text or callback.message.caption or ""
    try:
        await callback.message.edit_text(f"{old_text}\n\n— {label}", reply_markup=None)
    except Exception:
        pass

    if row["user_id"] != callback.from_user.id:
        author_text = {
            "approved": f"✅ Замечание №{feedback_id} принято в работу.",
            "rejected": f"❌ Замечание №{feedback_id} отклонено.",
            "done": f"✅ Замечание №{feedback_id} реализовано.",
        }[status]
        try:
            await callback.bot.send_message(row["user_id"], author_text)
        except Exception:
            pass

    await callback.answer(label)
