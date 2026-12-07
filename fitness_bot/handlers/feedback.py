# handlers/feedback.py — приём замечаний и идей из бота
from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

import database as db
import keyboards as kb
from states import Feedback

router = Router()

PROMPT = ("✍️ Напиши замечание или идею одним сообщением — что не так, чего не хватает, "
          "что улучшить. Я сохраню это и разберу при доработке.\n\n/cancel — отмена.")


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
    feedback_id = await db.add_feedback(message.from_user.id, text[:4000], "menu")
    await state.clear()
    await message.answer(
        f"✅ Записано замечание №{feedback_id}. Спасибо — учту при доработке.",
        reply_markup=kb.main_menu)


@router.message(Feedback.waiting)
async def non_text_feedback(message: Message) -> None:
    await message.answer("Пришли замечание текстом, пожалуйста.")
