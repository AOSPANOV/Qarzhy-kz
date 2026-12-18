from __future__ import annotations

import argparse
from pathlib import Path
import sys

from qarzhy.server import serve


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Локальный финансовый помощник Qarzhy KZ")
    parser.add_argument("--host", default="127.0.0.1", help="по умолчанию доступен только на этом компьютере")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument(
        "--db",
        type=Path,
        default=Path(__file__).parent / "data" / "qarzhy.sqlite3",
        help="путь к локальной базе SQLite",
    )
    parser.add_argument(
        "--edition",
        choices=(
            "beta",
            "full",
            "week1",
            "week2",
            "week3",
            "week4",
            "week5",
            "week6",
            "week7",
            "week8",
        ),
        metavar="MODE",
        default="full",
        help="режим функций проекта",
    )
    args = parser.parse_args()
    if args.host not in {"127.0.0.1", "localhost"}:
        parser.error("для защиты финансовых данных можно слушать только localhost")
    serve(args.host, args.port, args.db, args.edition)


if __name__ == "__main__":
    main()
