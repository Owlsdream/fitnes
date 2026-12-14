# keyboards.py — инлайн-клавиатуры бота
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

main_menu = InlineKeyboardMarkup(inline_keyboard=[
    [InlineKeyboardButton(text="🏋️ Моя программа", callback_data="menu:program"),
     InlineKeyboardButton(text="▶️ Начать тренировку", callback_data="menu:start")],
    [InlineKeyboardButton(text="📊 Статистика", callback_data="menu:stats"),
     InlineKeyboardButton(text="⚙️ Профиль", callback_data="menu:profile")],
    [InlineKeyboardButton(text="🗓 План недели", callback_data="menu:plan"),
     InlineKeyboardButton(text="✍️ Замечание", callback_data="menu:feedback")],
    [InlineKeyboardButton(text="🏋️ Свободная тренировка", callback_data="menu:free")],
])


def choice_kb(prefix: str, options: list[tuple[str, str]]) -> InlineKeyboardMarkup:
    """Универсальная клавиатура выбора: [(текст, значение), ...]"""
    rows = [[InlineKeyboardButton(text=t, callback_data=f"{prefix}:{v}") for t, v in options]]
    return InlineKeyboardMarkup(inline_keyboard=rows)


gender_kb = choice_kb("ob:gender", [("👨 Мужской", "male"), ("👩 Женский", "female")])
level_kb = choice_kb("ob:level", [("🌱 Новичок", "beginner"),
                                  ("🚀 Средний", "intermediate"),
                                  ("🏆 Опытный", "advanced")])
goal_kb = choice_kb("ob:goal", [("🔥 Похудение", "lose_weight"),
                                ("💪 Набор массы", "gain_muscle"),
                                ("🏋️ Сила", "strength"),
                                ("✨ Общая форма", "general")])
days_kb = choice_kb("ob:days", [(str(n), str(n)) for n in range(2, 7)])
minutes_kb = choice_kb("ob:min", [("45 мин", "45"), ("60 мин", "60"), ("90 мин", "90")])
limits_kb = choice_kb("ob:lim", [("✅ Нет", "none"), ("🩹 Поясница", "back"),
                                 ("🦵 Колени", "knees"), ("💪 Плечи", "shoulders"),
                                 ("🦾 Локти", "elbows")])
zones_kb = choice_kb("ob:zone", [("🦵 Ноги", "legs"), ("🫁 Грудь+спина", "chest_back"),
                                 ("💪 Руки+плечи", "arms_shoulders"), ("🤷 Всё равно", "any")])

skip_kb = InlineKeyboardMarkup(inline_keyboard=[[
    InlineKeyboardButton(text="⏭ Пропустить", callback_data="wk:skip"),
    InlineKeyboardButton(text="🔄 Заменить", callback_data="wk:replace"),
    InlineKeyboardButton(text="🏁 Закончить", callback_data="wk:finish"),
]])

rpe_kb = choice_kb("wk:rpe", [(str(n), str(n)) for n in range(1, 11)])

confirm_import_kb = InlineKeyboardMarkup(inline_keyboard=[[
    InlineKeyboardButton(text="✅ Подтвердить", callback_data="imp:ok"),
    InlineKeyboardButton(text="✏️ Исправить", callback_data="imp:fix"),
]])


def start_workout_kb(scheduled_id: int) -> InlineKeyboardMarkup:
    """Кнопки под карточкой следующей запланированной тренировки."""
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="▶️ Начать", callback_data=f"wk:start:{scheduled_id}"),
        InlineKeyboardButton(text="⏭ Пропустить", callback_data=f"wk:skipday:{scheduled_id}"),
    ]])


new_month_kb = InlineKeyboardMarkup(inline_keyboard=[
    [InlineKeyboardButton(text="🔄 Программа на следующий месяц", callback_data="prog:new")],
    [InlineKeyboardButton(text="📋 Моя программа", callback_data="menu:program")],
])

rebuild_kb = InlineKeyboardMarkup(inline_keyboard=[
    [InlineKeyboardButton(text="🔄 Пересобрать программу (ИИ)", callback_data="prog:new")],
    [InlineKeyboardButton(text="📋 Моя программа", callback_data="menu:program")],
])

confirm_rebuild_kb = InlineKeyboardMarkup(inline_keyboard=[
    [InlineKeyboardButton(text="✅ Да, пересобрать", callback_data="prog:new_yes")],
    [InlineKeyboardButton(text="Отмена", callback_data="menu:program")],
])


def feedback_review_kb(feedback_id: int, status: str) -> InlineKeyboardMarkup | None:
    """Кнопки модерации замечания для админа."""
    if status == "new":
        rows = [[
            InlineKeyboardButton(text="✅ Принять", callback_data=f"fb:ok:{feedback_id}"),
            InlineKeyboardButton(text="❌ Отклонить", callback_data=f"fb:no:{feedback_id}"),
        ]]
    elif status == "approved":
        rows = [[InlineKeyboardButton(text="✅ Выполнено",
                                      callback_data=f"fb:done:{feedback_id}")]]
    else:
        return None
    return InlineKeyboardMarkup(inline_keyboard=rows)


def free_workout_kb(exercises: list[dict], selected: set[int]) -> InlineKeyboardMarkup:
    """Мультивыбор упражнений из справочника для свободной тренировки."""
    ordered = sorted(exercises, key=lambda e: (e.get("muscle_group") or "", e["name"]))
    rows: list[list[InlineKeyboardButton]] = []
    row: list[InlineKeyboardButton] = []
    for ex in ordered:
        mark = "✅ " if ex["id"] in selected else ""
        row.append(InlineKeyboardButton(
            text=f"{mark}{ex['name']}",
            callback_data=f"free:t:{ex['id']}"))
        if len(row) == 2:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    rows.append([
        InlineKeyboardButton(text=f"▶️ Начать ({len(selected)})", callback_data="free:start"),
        InlineKeyboardButton(text="🧹 Сбросить", callback_data="free:reset"),
    ])
    rows.append([InlineKeyboardButton(text="Отмена", callback_data="free:cancel")])
    return InlineKeyboardMarkup(inline_keyboard=rows)
