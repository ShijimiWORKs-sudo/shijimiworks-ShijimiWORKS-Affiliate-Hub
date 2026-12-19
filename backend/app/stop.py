import time

from .config import Config
from .server import request_stop


def main():
    root = Config.from_env().data_dir
    request_stop(root)
    for _ in range(60):
        if not (root / "server.json").exists():
            print("Server stopped.")
            return
        time.sleep(.25)
    raise RuntimeError("Server did not stop; verify the process manually.")


if __name__ == "__main__":
    main()
