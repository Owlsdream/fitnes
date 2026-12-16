# database.py — схема SQLite и асинхронные функции доступа к данным
import aiosqlite
from datetime import date, datetime, timedelta
from typing import Any, Optional

from config import DB_PATH

# ---------- Схема БД ----------
SCHEMA = """
PRAGMA foreign_keys = ON;

-- Профили пользователей. telegram_id — первичный ключ:
-- каждый аккаунт Telegram = отдельная строка, данные не пересекаются.
CREATE TABLE IF NOT EXISTS users (
    telegram_id      INTEGER PRIMARY KEY,
    username         TEXT,
    first_name       TEXT,
    gender           TEXT,            -- male / female
    birth_year       INTEGER,         -- 1930–2015
    height_cm        REAL,            -- 100–230
    weight_kg        REAL,            -- 30–250
    level            TEXT,            -- beginner / intermediate / advanced
    goal             TEXT,            -- lose_weight / gain_muscle / strength / general
    days_per_week    INTEGER,         -- 2–6
    session_minutes  INTEGER,         -- 45 / 60 / 90
    limitations      TEXT,            -- none / back / knees / shoulders / elbows
    priority_zones   TEXT,            -- legs / chest_back / arms_shoulders / any
    created_at       TEXT DEFAULT (datetime('now')),
    is_active        INTEGER DEFAULT 1
);

-- Программы тренировок пользователя
CREATE TABLE IF NOT EXISTS programs (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL REFERENCES users(telegram_id),
    name        TEXT NOT NULL,
    source      TEXT DEFAULT 'generated',   -- generated / imported
    created_at  TEXT DEFAULT (datetime('now')),
    is_current  INTEGER DEFAULT 1
);

-- Дни внутри программы (День A, День B, ...)
CREATE TABLE IF NOT EXISTS workout_days (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    program_id  INTEGER NOT NULL REFERENCES programs(id) ON DELETE CASCADE,
    day_name    TEXT NOT NULL,
    day_order   INTEGER NOT NULL,
    focus       TEXT                       -- ноги / верх / низ / фулбоди ...
);

-- Упражнения в дне
CREATE TABLE IF NOT EXISTS day_exercises (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    day_id          INTEGER NOT NULL REFERENCES workout_days(id) ON DELETE CASCADE,
    exercise_id     INTEGER REFERENCES exercises(id),
    custom_name     TEXT,                  -- для импортированных/новых упражнений
    sets            INTEGER NOT NULL,
    reps_min        INTEGER NOT NULL,
    reps_max        INTEGER NOT NULL,
    rest_seconds    INTEGER DEFAULT 90,
    target_weight   REAL,                  -- рекомендуемый вес (прогрессия)
    order_num       INTEGER NOT NULL,
    is_compound     INTEGER DEFAULT 0
);

-- Справочник упражнений
CREATE TABLE IF NOT EXISTS exercises (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL UNIQUE,
    muscle_group TEXT NOT NULL,
    equipment   TEXT,
    is_compound INTEGER DEFAULT 0,
    limitation_safe TEXT   -- через запятую: какие ограничения «безопасно» учитывать
);

-- Проведённые тренировки
CREATE TABLE IF NOT EXISTS workouts (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id         INTEGER NOT NULL REFERENCES users(telegram_id),
    program_id      INTEGER REFERENCES programs(id),
    day_id          INTEGER REFERENCES workout_days(id),
    started_at      TEXT NOT NULL,
    finished_at     TEXT,
    duration_min    INTEGER,
    total_tonnage   REAL DEFAULT 0,
    rpe             INTEGER,               -- субъективная оценка 1–10
    notes           TEXT
);

-- Подходы (лог каждой выполненной серии)
CREATE TABLE IF NOT EXISTS sets (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    workout_id  INTEGER NOT NULL REFERENCES workouts(id) ON DELETE CASCADE,
    day_exercise_id INTEGER REFERENCES day_exercises(id),
    exercise_name   TEXT NOT NULL,
    set_number  INTEGER NOT NULL,
    weight_kg   REAL NOT NULL,
    reps        INTEGER NOT NULL,
    skipped     INTEGER DEFAULT 0,
    done_at     TEXT DEFAULT (datetime('now'))
);

-- План тренировок на месяц: что уже проведено, а что ещё предстоит
CREATE TABLE IF NOT EXISTS scheduled_workouts (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id      INTEGER NOT NULL REFERENCES users(telegram_id),
    program_id   INTEGER NOT NULL REFERENCES programs(id) ON DELETE CASCADE,
    day_id       INTEGER NOT NULL REFERENCES workout_days(id) ON DELETE CASCADE,
    planned_date TEXT NOT NULL,              -- YYYY-MM-DD
    status       TEXT NOT NULL DEFAULT 'pending',  -- pending / done / skipped
    skipped_on   TEXT,                       -- день, на который тренировка отложена
    workout_id   INTEGER REFERENCES workouts(id),
    created_at   TEXT DEFAULT (datetime('now')),
    UNIQUE(program_id, day_id, planned_date)
);

-- Метрики здоровья из Apple Health
CREATE TABLE IF NOT EXISTS health_metrics (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL REFERENCES users(telegram_id),
    date        TEXT NOT NULL,             -- YYYY-MM-DD
    hrv_ms      REAL,                      -- вариабельность сердечного ритма
    resting_hr  REAL,                      -- пульс покоя
    sleep_hours REAL,
    steps       INTEGER,
    source      TEXT DEFAULT 'shortcuts',
    UNIQUE(user_id, date)
);

-- Рекомендации ИИ
CREATE TABLE IF NOT EXISTS ai_recommendations (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL REFERENCES users(telegram_id),
    created_at  TEXT DEFAULT (datetime('now')),
    kind        TEXT,                      -- post_workout / weekly / anomaly
    summary     TEXT,
    payload_json TEXT,
    confidence  REAL,
    applied     INTEGER DEFAULT 0,
    valid       INTEGER DEFAULT 1          -- результат двойной валидации
);

-- Планы по горизонтам: месяц (программа) → неделя → день
CREATE TABLE IF NOT EXISTS plans (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id       INTEGER NOT NULL REFERENCES users(telegram_id),
    scope         TEXT NOT NULL,             -- block | week | day (month — это program)
    period_start  TEXT NOT NULL,             -- YYYY-MM-DD
    period_end    TEXT NOT NULL,
    parent_id     INTEGER REFERENCES plans(id),
    markdown_text TEXT NOT NULL,
    created_at    TEXT DEFAULT (datetime('now')),
    UNIQUE(user_id, scope, period_start)
);

-- Целевые показатели программы на 2 месяца (основные движения)
CREATE TABLE IF NOT EXISTS program_goals (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    program_id   INTEGER NOT NULL REFERENCES programs(id) ON DELETE CASCADE,
    exercise     TEXT NOT NULL,
    start_weight REAL,
    target_weight REAL,
    created_at   TEXT DEFAULT (datetime('now')),
    UNIQUE(program_id, exercise)
);

-- Личные максимумы: 1ПМ считается только для приседа/жима/становой,
-- для остальных упражнений хранится рабочий вес
CREATE TABLE IF NOT EXISTS exercise_maxes (
    user_id        INTEGER NOT NULL,
    exercise       TEXT NOT NULL,
    e1rm           REAL,
    working_weight REAL,
    updated_at     TEXT DEFAULT (datetime('now')),
    PRIMARY KEY (user_id, exercise)
);

-- Замечания и идеи из бота (для доработки)
CREATE TABLE IF NOT EXISTS feedback (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL,
    text       TEXT NOT NULL,
    context    TEXT,
    status     TEXT NOT NULL DEFAULT 'new',   -- new | done
    created_at TEXT DEFAULT (datetime('now'))
);
"""


async def init_db() -> None:
    """Создаёт все таблицы при первом запуске."""
    async with aiosqlite.connect(DB_PATH) as db:
        await db.executescript(SCHEMA)
        cur = await db.execute("PRAGMA table_info(scheduled_workouts)")
        columns = {r[1] for r in await cur.fetchall()}
        if "skipped_on" not in columns:
            await db.execute("ALTER TABLE scheduled_workouts ADD COLUMN skipped_on TEXT")
        await db.commit()


# ---------- Пользователи ----------
async def upsert_user(telegram_id: int, username: str | None, first_name: str | None) -> None:
    """Создаёт пользователя или обновляет его имя. Дубликатов не будет:
    telegram_id — PRIMARY KEY + ON CONFLICT DO UPDATE."""
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """INSERT INTO users (telegram_id, username, first_name)
               VALUES (?, ?, ?)
               ON CONFLICT(telegram_id)
               DO UPDATE SET username=excluded.username, first_name=excluded.first_name""",
            (telegram_id, username, first_name),
        )
        await db.commit()


async def get_user(telegram_id: int) -> Optional[dict[str, Any]]:
    """Возвращает данные ТОЛЬКО одного пользователя по его telegram_id."""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM users WHERE telegram_id = ?", (telegram_id,))
        row = await cur.fetchone()
        return dict(row) if row else None


async def save_onboarding(telegram_id: int, data: dict[str, Any]) -> None:
    """Сохраняет результаты 10-шагового опроса онбординга."""
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """UPDATE users SET gender=?, birth_year=?, height_cm=?, weight_kg=?, level=?,
               goal=?, days_per_week=?, session_minutes=?, limitations=?, priority_zones=?
               WHERE telegram_id=?""",
            (data["gender"], data["birth_year"], data["height_cm"], data["weight_kg"],
             data["level"], data["goal"], data["days_per_week"], data["session_minutes"],
             data["limitations"], data["priority_zones"], telegram_id),
        )
        await db.commit()


# ---------- Программа ----------
async def set_current_program_none(user_id: int) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE programs SET is_current=0 WHERE user_id=?", (user_id,))
        await db.commit()


async def create_program(user_id: int, name: str, source: str = "generated",
                         is_current: bool = True) -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        if is_current:
            await db.execute("UPDATE programs SET is_current=0 WHERE user_id=?", (user_id,))
        cur = await db.execute(
            "INSERT INTO programs (user_id, name, source, is_current) VALUES (?, ?, ?, ?)",
            (user_id, name, source, 1 if is_current else 0),
        )
        await db.commit()
        return cur.lastrowid


async def add_day(program_id: int, day_name: str, day_order: int, focus: str) -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "INSERT INTO workout_days (program_id, day_name, day_order, focus) VALUES (?, ?, ?, ?)",
            (program_id, day_name, day_order, focus),
        )
        await db.commit()
        return cur.lastrowid


async def add_day_exercise(day_id: int, exercise_id: int | None, custom_name: str | None,
                           sets: int, reps_min: int, reps_max: int,
                           rest_seconds: int, order_num: int, is_compound: bool,
                           target_weight: float | None = None) -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            """INSERT INTO day_exercises
               (day_id, exercise_id, custom_name, sets, reps_min, reps_max,
                rest_seconds, order_num, is_compound, target_weight)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (day_id, exercise_id, custom_name, sets, reps_min, reps_max,
             rest_seconds, order_num, int(is_compound), target_weight),
        )
        await db.commit()
        return cur.lastrowid


async def get_current_program(user_id: int) -> Optional[dict[str, Any]]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT * FROM programs WHERE user_id=? AND is_current=1 LIMIT 1", (user_id,))
        row = await cur.fetchone()
        return dict(row) if row else None


async def get_days(program_id: int) -> list[dict[str, Any]]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT * FROM workout_days WHERE program_id=? ORDER BY day_order", (program_id,))
        return [dict(r) for r in await cur.fetchall()]


async def get_day_exercises(day_id: int) -> list[dict[str, Any]]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            """SELECT de.*, e.name AS real_name, e.muscle_group, e.limitation_safe
               FROM day_exercises de LEFT JOIN exercises e ON de.exercise_id = e.id
               WHERE de.day_id=? ORDER BY de.order_num""", (day_id,))
        return [dict(r) for r in await cur.fetchall()]


async def seed_exercises(rows: list[tuple]) -> None:
    """Заполняет справочник упражнений (идемпотентно)."""
    async with aiosqlite.connect(DB_PATH) as db:
        await db.executemany(
            """INSERT OR IGNORE INTO exercises (name, muscle_group, equipment, is_compound, limitation_safe)
               VALUES (?, ?, ?, ?, ?)""", rows)
        await db.commit()


# ---------- Тренировки ----------
async def start_workout(user_id: int, program_id: int | None, day_id: int | None) -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "INSERT INTO workouts (user_id, program_id, day_id, started_at) VALUES (?, ?, ?, ?)",
            (user_id, program_id, day_id, datetime.now().isoformat(timespec="seconds")),
        )
        await db.commit()
        return cur.lastrowid


async def get_unfinished_workouts(user_id: int) -> list[dict[str, Any]]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT * FROM workouts WHERE user_id=? AND finished_at IS NULL "
            "ORDER BY id DESC", (user_id,))
        return [dict(r) for r in await cur.fetchall()]


async def get_workout_sets(workout_id: int) -> list[dict[str, Any]]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT * FROM sets WHERE workout_id=? ORDER BY id", (workout_id,))
        return [dict(r) for r in await cur.fetchall()]


async def log_set(workout_id: int, day_exercise_id: int | None, exercise_name: str,
                  set_number: int, weight_kg: float, reps: int, skipped: bool = False) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """INSERT INTO sets (workout_id, day_exercise_id, exercise_name,
                                 set_number, weight_kg, reps, skipped)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (workout_id, day_exercise_id, exercise_name, set_number, weight_kg, reps, int(skipped)),
        )
        await db.commit()


async def finish_workout(workout_id: int, duration_min: int, tonnage: float, rpe: int | None) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """UPDATE workouts SET finished_at=?, duration_min=?, total_tonnage=?, rpe=?
               WHERE id=?""",
            (datetime.now().isoformat(timespec="seconds"), duration_min, tonnage, rpe, workout_id),
        )
        await db.commit()


async def last_exercise_result(user_id: int, exercise_name: str) -> Optional[dict[str, Any]]:
    """Последний результат по упражнению — для показа прогресса и рекордов."""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            """SELECT s.weight_kg, s.reps, s.done_at FROM sets s
               JOIN workouts w ON w.id = s.workout_id
               WHERE w.user_id=? AND s.exercise_name=? AND s.skipped=0
               ORDER BY s.done_at DESC LIMIT 1""", (user_id, exercise_name))
        row = await cur.fetchone()
        return dict(row) if row else None


async def exercise_history(user_id: int, exercise_name: str, limit: int = 20) -> list[dict[str, Any]]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            """SELECT w.started_at, SUM(s.weight_kg * s.reps) AS volume,
                      MAX(s.weight_kg) AS top_weight
               FROM sets s JOIN workouts w ON w.id=s.workout_id
               WHERE w.user_id=? AND s.exercise_name=? AND s.skipped=0
               GROUP BY w.id ORDER BY w.started_at DESC LIMIT ?""",
            (user_id, exercise_name, limit))
        rows = [dict(r) for r in await cur.fetchall()]
        return list(reversed(rows))


async def recent_workouts(user_id: int, limit: int = 8) -> list[dict[str, Any]]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT * FROM workouts WHERE user_id=? AND finished_at IS NOT NULL "
            "ORDER BY started_at DESC LIMIT ?", (user_id, limit))
        return [dict(r) for r in await cur.fetchall()]


# ---------- Здоровье ----------
async def save_health_metric(user_id: int, date: str, **fields: Any) -> None:
    """UPSERT метрик за день: обновляем только присланные поля."""
    cols = ", ".join(k for k in fields if k != "date")
    updates = ", ".join(f"{k}=excluded.{k}" for k in fields if k != "date")
    params = [user_id, date] + [v for k, v in fields.items() if k != "date"]
    placeholders = ", ".join(["?"] * len(params))
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            f"""INSERT INTO health_metrics (user_id, date, {cols})
                VALUES ({placeholders})
                ON CONFLICT(user_id, date) DO UPDATE SET {updates}""",
            tuple(params),
        )
        await db.commit()


async def get_health_latest(user_id: int, limit: int = 14) -> list[dict[str, Any]]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT * FROM health_metrics WHERE user_id=? ORDER BY date DESC LIMIT ?",
            (user_id, limit))
        return [dict(r) for r in await cur.fetchall()]


# ---------- План на месяц ----------
async def create_schedule(user_id: int, program_id: int, day_ids: list[int],
                          days_per_week: int, start: date, weeks: int = 4) -> int:
    """Раскладывает дни программы по календарю на `weeks` недель.

    Тренировки распределяются равномерно: первая — в день старта,
    последняя — в последний день периода, между ними равные промежутки.
    """
    total = max(1, weeks * days_per_week)
    span = weeks * 7
    offsets = [round(i * (span - 1) / (total - 1)) if total > 1 else 0 for i in range(total)]
    async with aiosqlite.connect(DB_PATH) as db:
        # новый план заменяет прежний календарь (сами тренировки остаются в истории)
        await db.execute("DELETE FROM scheduled_workouts WHERE user_id=?", (user_id,))
        # планы недели/дня устаревают; план блока (2 месяца) живёт до пересборки программы
        await db.execute("DELETE FROM plans WHERE user_id=? AND scope IN ('week','day')", (user_id,))
        await db.executemany(
            """INSERT OR IGNORE INTO scheduled_workouts
               (user_id, program_id, day_id, planned_date)
               VALUES (?, ?, ?, ?)""",
            [(user_id, program_id, day_ids[i % len(day_ids)],
              (start + timedelta(days=offsets[i])).isoformat()) for i in range(total)])
        await db.commit()
    return total


async def has_schedule(user_id: int) -> bool:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "SELECT 1 FROM scheduled_workouts WHERE user_id=? LIMIT 1", (user_id,))
        return await cur.fetchone() is not None


async def _reactivate_skipped(db, user_id: int) -> None:
    """Возвращает в план тренировки, отложенные в предыдущие дни."""
    await db.execute(
        "UPDATE scheduled_workouts SET status='pending', skipped_on=NULL "
        "WHERE user_id=? AND status='skipped' AND skipped_on IS NOT NULL "
        "AND skipped_on < date('now')", (user_id,))


async def get_schedule(user_id: int, status: str | None = None) -> list[dict[str, Any]]:
    """Все запланированные тренировки пользователя с названием дня программы."""
    sql = """SELECT s.*, d.day_name, d.focus, d.day_order
             FROM scheduled_workouts s JOIN workout_days d ON d.id = s.day_id
             WHERE s.user_id=?"""
    params: list[Any] = [user_id]
    if status:
        sql += " AND s.status=?"
        params.append(status)
    sql += " ORDER BY s.planned_date, s.id"
    async with aiosqlite.connect(DB_PATH) as db:
        await _reactivate_skipped(db, user_id)
        await db.commit()
        db.row_factory = aiosqlite.Row
        cur = await db.execute(sql, tuple(params))
        return [dict(r) for r in await cur.fetchall()]


async def get_next_scheduled(user_id: int) -> Optional[dict[str, Any]]:
    """Ближайшая непройденная тренировка (просроченные идут первыми)."""
    async with aiosqlite.connect(DB_PATH) as db:
        await _reactivate_skipped(db, user_id)
        await db.commit()
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            """SELECT s.*, d.day_name, d.focus, d.day_order, p.name AS program_name
               FROM scheduled_workouts s
               JOIN workout_days d ON d.id = s.day_id
               JOIN programs p ON p.id = s.program_id
               WHERE s.user_id=? AND s.status='pending'
               ORDER BY s.planned_date, s.id LIMIT 1""", (user_id,))
        row = await cur.fetchone()
        return dict(row) if row else None


async def get_scheduled(scheduled_id: int) -> Optional[dict[str, Any]]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            """SELECT s.*, d.day_name, d.focus, p.name AS program_name
               FROM scheduled_workouts s
               JOIN workout_days d ON d.id = s.day_id
               JOIN programs p ON p.id = s.program_id
               WHERE s.id=?""", (scheduled_id,))
        row = await cur.fetchone()
        return dict(row) if row else None


async def complete_scheduled(scheduled_id: int, workout_id: int | None = None,
                             status: str = "done") -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE scheduled_workouts SET status=?, workout_id=COALESCE(?, workout_id) WHERE id=?",
            (status, workout_id, scheduled_id))
        await db.commit()


async def reschedule_scheduled(scheduled_id: int) -> Optional[str]:
    """Переносит тренировку на следующий свободный день вместо удаления."""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT user_id, planned_date FROM scheduled_workouts WHERE id=?",
            (scheduled_id,))
        row = await cur.fetchone()
        if not row:
            return None
        current = date.fromisoformat(row["planned_date"])
        start = max(current, date.today())
        cur = await db.execute(
            "SELECT planned_date FROM scheduled_workouts WHERE user_id=?",
            (row["user_id"],))
        existing = {r[0] for r in await cur.fetchall()}
        new_date = start + timedelta(days=1)
        while new_date.isoformat() in existing:
            new_date += timedelta(days=1)
        await db.execute(
            "UPDATE scheduled_workouts SET planned_date=?, status='pending' WHERE id=?",
            (new_date.isoformat(), scheduled_id))
        await db.commit()
        return new_date.isoformat()


async def shift_pending_from(user_id: int, from_date: str, days: int) -> int:
    """Сдвигает все непройденные тренировки начиная с даты на `days` дней вперёд."""
    if days <= 0:
        return 0
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "UPDATE scheduled_workouts SET planned_date=date(planned_date,'+1000 day') "
            "WHERE user_id=? AND status='pending' AND planned_date>=?",
            (user_id, from_date))
        moved = cur.rowcount
        if moved:
            await db.execute(
                "UPDATE scheduled_workouts SET planned_date=date(planned_date, ?) "
                "WHERE user_id=? AND status='pending' AND planned_date>=date(?, '+1000 day')",
                (f'-{1000 - days} day', user_id, from_date))
        await db.commit()
        return moved


async def skip_scheduled_and_pull(user_id: int, scheduled_id: int) -> tuple[str, int]:
    """Помечает тренировку пропущенной и подтягивает следующие на её место."""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT planned_date FROM scheduled_workouts WHERE id=? AND user_id=?",
            (scheduled_id, user_id))
        row = await cur.fetchone()
        if not row:
            return "", 0
        skipped_date = row["planned_date"]
        await db.execute(
            "UPDATE scheduled_workouts SET status='skipped' WHERE id=?", (scheduled_id,))
        cur = await db.execute(
            "SELECT id, planned_date FROM scheduled_workouts "
            "WHERE user_id=? AND status='pending' AND planned_date>? "
            "ORDER BY planned_date, id", (user_id, skipped_date))
        pending = [dict(r) for r in await cur.fetchall()]
        prev = skipped_date
        for p in pending:
            await db.execute(
                "UPDATE scheduled_workouts SET planned_date=? WHERE id=?",
                (prev, p["id"]))
            prev = p["planned_date"]
        await db.commit()
        return skipped_date, len(pending)


async def skip_scheduled_today(user_id: int, scheduled_id: int) -> Optional[str]:
    """Откладывает тренировку только на сегодня; завтра она снова в плане."""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT planned_date FROM scheduled_workouts WHERE id=? AND user_id=?",
            (scheduled_id, user_id))
        row = await cur.fetchone()
        if not row:
            return None
        today = date.today()
        today_iso = today.isoformat()
        new_date = row["planned_date"]
        if new_date <= today_iso:
            new_date = (today + timedelta(days=1)).isoformat()
        try:
            await db.execute(
                "UPDATE scheduled_workouts SET status='skipped', skipped_on=?, planned_date=? "
                "WHERE id=?", (today_iso, new_date, scheduled_id))
        except aiosqlite.IntegrityError:
            await db.execute(
                "UPDATE scheduled_workouts SET status='skipped', skipped_on=? WHERE id=?",
                (today_iso, scheduled_id))
        await db.commit()
        return new_date


async def feedback_counts() -> dict[str, int]:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("SELECT status, COUNT(*) FROM feedback GROUP BY status")
        rows = await cur.fetchall()
    counts = {status: n for status, n in rows}
    counts["total"] = sum(counts.values())
    for key in ("new", "approved", "rejected", "done"):
        counts.setdefault(key, 0)
    return counts


async def count_scheduled(user_id: int) -> dict[str, int]:
    """Счётчики по статусам: pending / done / skipped."""
    async with aiosqlite.connect(DB_PATH) as db:
        await _reactivate_skipped(db, user_id)
        await db.commit()
        cur = await db.execute(
            "SELECT status, COUNT(*) FROM scheduled_workouts WHERE user_id=? GROUP BY status",
            (user_id,))
        counts = {status: n for status, n in await cur.fetchall()}
        # отложенные на сегодня остаются в плане и считаются непройденными
        cur = await db.execute(
            "SELECT COUNT(*) FROM scheduled_workouts "
            "WHERE user_id=? AND status='skipped' AND skipped_on=date('now')", (user_id,))
        skipped_today = (await cur.fetchone())[0]
        if skipped_today:
            counts["pending"] = counts.get("pending", 0) + skipped_today
            counts["skipped"] = max(0, counts.get("skipped", 0) - skipped_today)
        return counts


# ---------- Планы по горизонтам (week / day) ----------
async def save_plan(user_id: int, scope: str, period_start: str, period_end: str,
                    text: str, parent_id: int | None = None) -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """INSERT INTO plans (user_id, scope, period_start, period_end, parent_id, markdown_text)
               VALUES (?, ?, ?, ?, ?, ?)
               ON CONFLICT(user_id, scope, period_start) DO UPDATE SET
                 period_end=excluded.period_end,
                 parent_id=excluded.parent_id,
                 markdown_text=excluded.markdown_text,
                 created_at=datetime('now')""",
            (user_id, scope, period_start, period_end, parent_id, text))
        await db.commit()
        cur = await db.execute(
            "SELECT id FROM plans WHERE user_id=? AND scope=? AND period_start=?",
            (user_id, scope, period_start))
        row = await cur.fetchone()
        return int(row[0]) if row else 0


async def get_plan(user_id: int, scope: str, period_start: str) -> Optional[dict[str, Any]]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT * FROM plans WHERE user_id=? AND scope=? AND period_start=?",
            (user_id, scope, period_start))
        row = await cur.fetchone()
        return dict(row) if row else None


# ---------- Прогресс по упражнениям (для генерации весов) ----------
async def exercise_progress(user_id: int, limit: int = 60) -> list[dict[str, Any]]:
    """Лучший и последний вес/повторы по упражнению — база для прогрессии."""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            """WITH ranked AS (
                   SELECT s.exercise_name AS name, s.weight_kg, s.reps, s.done_at,
                          ROW_NUMBER() OVER (PARTITION BY s.exercise_name
                                             ORDER BY s.done_at DESC, s.id DESC) AS rn_last,
                          ROW_NUMBER() OVER (PARTITION BY s.exercise_name
                                             ORDER BY s.weight_kg DESC, s.reps DESC) AS rn_best
                   FROM sets s JOIN workouts w ON w.id = s.workout_id
                   WHERE w.user_id=? AND s.skipped=0
               )
               SELECT ranked.name,
                      MAX(ranked.weight_kg) AS best_weight,
                      MAX(CASE WHEN ranked.rn_best=1 THEN ranked.reps END) AS best_reps,
                      MAX(CASE WHEN ranked.rn_last=1 THEN ranked.weight_kg END) AS last_weight,
                      MAX(CASE WHEN ranked.rn_last=1 THEN ranked.reps END) AS last_reps,
                      MAX(CASE WHEN ranked.done_at >= date('now','-180 day')
                               THEN ranked.weight_kg*(1.0+ranked.reps/30.0) END) AS recent_e1rm,
                      MAX(m.e1rm) AS tracked_e1rm,
                      MAX(m.working_weight) AS tracked_working,
                      COUNT(*) AS sets,
                      MAX(ranked.done_at) AS last_date
               FROM ranked
               LEFT JOIN exercise_maxes m ON m.user_id=? AND m.exercise=ranked.name
               GROUP BY ranked.name
               ORDER BY last_date DESC LIMIT ?""",
            (user_id, user_id, limit))
        return [dict(r) for r in await cur.fetchall()]


# ---------- Личные максимумы ----------
async def update_exercise_max(user_id: int, exercise: str, weight_kg: float, reps: int,
                              is_main: bool) -> None:
    """Обновляет 1ПМ (только для основных движений) и рабочий вес после подхода."""
    e1rm = None
    if is_main and weight_kg and reps:
        e1rm = float(weight_kg) * (1 + reps / 30)
    working = weight_kg if weight_kg and weight_kg > 0 else None
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """INSERT INTO exercise_maxes (user_id, exercise, e1rm, working_weight)
               VALUES (?, ?, ?, ?)
               ON CONFLICT(user_id, exercise) DO UPDATE SET
                 e1rm = CASE
                   WHEN excluded.e1rm IS NOT NULL
                    AND (exercise_maxes.e1rm IS NULL OR excluded.e1rm > exercise_maxes.e1rm)
                   THEN excluded.e1rm ELSE exercise_maxes.e1rm END,
                 working_weight = CASE
                   WHEN excluded.working_weight IS NOT NULL
                    AND (exercise_maxes.working_weight IS NULL
                         OR excluded.working_weight > exercise_maxes.working_weight)
                   THEN excluded.working_weight ELSE exercise_maxes.working_weight END,
                 updated_at = datetime('now')""",
            (user_id, exercise, e1rm, working))
        await db.commit()


async def get_exercise_max(user_id: int, exercise: str) -> Optional[dict[str, Any]]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT * FROM exercise_maxes WHERE user_id=? AND exercise=?",
            (user_id, exercise))
        row = await cur.fetchone()
        return dict(row) if row else None


async def get_exercise_maxes(user_id: int) -> list[dict[str, Any]]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT * FROM exercise_maxes WHERE user_id=? ORDER BY updated_at DESC",
            (user_id,))
        return [dict(r) for r in await cur.fetchall()]


async def find_exercise(name: str) -> Optional[dict[str, Any]]:
    """Ищет упражнение в справочнике по точному названию (для импорта)."""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM exercises WHERE name=?", (name,))
        row = await cur.fetchone()
        return dict(row) if row else None


# ---------- Замечания из бота ----------
async def add_feedback(user_id: int, text: str, context: str | None = None,
                       status: str = "new") -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "INSERT INTO feedback (user_id, text, context, status) VALUES (?, ?, ?, ?)",
            (user_id, text, context, status))
        await db.commit()
        return int(cur.lastrowid)


async def get_feedback_by_id(feedback_id: int) -> Optional[dict[str, Any]]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM feedback WHERE id=?", (feedback_id,))
        row = await cur.fetchone()
        return dict(row) if row else None


async def set_feedback_status(feedback_id: int, status: str) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE feedback SET status=? WHERE id=?", (status, feedback_id))
        await db.commit()


async def get_feedback(limit: int = 50, status: str | None = None) -> list[dict[str, Any]]:
    sql = "SELECT * FROM feedback"
    params: list[Any] = []
    if status:
        sql += " WHERE status=?"
        params.append(status)
    sql += " ORDER BY id DESC LIMIT ?"
    params.append(limit)
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(sql, tuple(params))
        return [dict(r) for r in await cur.fetchall()]


async def mark_feedback_done(feedback_id: int) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE feedback SET status='done' WHERE id=?", (feedback_id,))
        await db.commit()


# ---------- Цели программы на 2 месяца ----------
async def save_goals(program_id: int, goals: list[dict[str, Any]]) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.executemany(
            """INSERT INTO program_goals (program_id, exercise, start_weight, target_weight)
               VALUES (?, ?, ?, ?)
               ON CONFLICT(program_id, exercise) DO UPDATE SET
                 start_weight=excluded.start_weight,
                 target_weight=excluded.target_weight""",
            [(program_id, g["exercise"], g.get("start_weight"), g.get("target_weight"))
             for g in goals])
        await db.commit()


async def get_goals(program_id: int) -> list[dict[str, Any]]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT * FROM program_goals WHERE program_id=? ORDER BY id", (program_id,))
        return [dict(r) for r in await cur.fetchall()]


async def latest_plan(user_id: int, scope: str) -> Optional[dict[str, Any]]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT * FROM plans WHERE user_id=? AND scope=? ORDER BY period_start DESC LIMIT 1",
            (user_id, scope))
        row = await cur.fetchone()
        return dict(row) if row else None


async def delete_plans(user_id: int, scope: str) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("DELETE FROM plans WHERE user_id=? AND scope=?", (user_id, scope))
        await db.commit()
