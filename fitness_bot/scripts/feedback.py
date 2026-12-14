#!/usr/bin/env python
"""Просмотр замечаний из бота.

    ..\\venv\\Scripts\\python.exe scripts\\feedback.py
    ..\\venv\\Scripts\\python.exe scripts\\feedback.py --all --limit 100
    ..\\venv\\Scripts\\python.exe scripts\\feedback.py --done 12
"""
import argparse
import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import database as db  # noqa: E402


async def main() -> None:
    parser = argparse.ArgumentParser(description="Замечания из бота")
    parser.add_argument("--all", action="store_true", help="показать и обработанные")
    parser.add_argument("--limit", type=int, default=50)
    parser.add_argument("--done", type=int, help="пометить замечание обработанным")
    args = parser.parse_args()

    if args.done:
        await db.mark_feedback_done(args.done)
        print(f"#{args.done} помечено как done")

    status = None if args.all else "new"
    counts = await db.feedback_counts()
    print(f"Всего: {counts['total']} | новых: {counts['new']} | "
          f"в работе: {counts['approved']} | выполнено: {counts['done']} | "
          f"отклонено: {counts['rejected']}\n")
    rows = await db.get_feedback(limit=args.limit, status=status)
    if not rows:
        print("Замечаний нет.")
        return
    for row in rows:
        print(f'#{row["id"]} [{row["status"]}] {row["created_at"]} user={row["user_id"]}')
        print(f'  {row["text"]}')
        print()


if __name__ == "__main__":
    asyncio.run(main())
