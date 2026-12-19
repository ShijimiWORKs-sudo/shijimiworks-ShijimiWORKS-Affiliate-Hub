import argparse
from pathlib import Path

from .backup import backup, restore
from .config import Config
from .db import migrate


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("migrate")
    sub.add_parser("backup")
    r = sub.add_parser("restore")
    r.add_argument("source", type=Path)
    r.add_argument("destination", type=Path)
    args = parser.parse_args()
    config = Config.from_env()
    if args.cmd == "migrate":
        migrate(config.db)
    elif args.cmd == "backup":
        print(backup(config.db, config.data_dir / "backups").name)
    else:
        restore(args.source, args.destination)


if __name__ == "__main__":
    main()
