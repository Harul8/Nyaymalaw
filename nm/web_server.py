"""The web server program: the front door, the owner's console and export (docs/02_architecture.md, AD-7). It does no model work.

    python -m nm.web_server [--port 8080] [--data FOLDER]
"""
from __future__ import annotations

import sys
import threading

import uvicorn

from nm import program
from nm.front_door.server import build

NAME = "web server"
PORT = 8080
#: How long a planned stop waits for answers being sent.
FINISH_ANSWERS_SECONDS = 10


def port() -> int:
    return int(sys.argv[sys.argv.index("--port") + 1]) if "--port" in sys.argv else PORT


def work(stopping: threading.Event) -> None:
    # Only this computer can reach it. The tunnel, which runs here too, brings everyone else (02, section 9).
    server = uvicorn.Server(uvicorn.Config(build(), host="127.0.0.1", port=port(), log_level="warning", server_header=False,
                                           timeout_graceful_shutdown=FINISH_ANSWERS_SECONDS))

    def stop_when_asked() -> None:
        stopping.wait()
        server.should_exit = True

    threading.Thread(target=stop_when_asked, name="stop", daemon=True).start()
    try:
        server.run()
    except SystemExit as error:
        # How uvicorn says that it could not start, for example because another program holds the port.
        raise RuntimeError("the web server could not start") from error


if __name__ == "__main__":
    sys.exit(program.run(NAME, work))
