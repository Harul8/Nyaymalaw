"""The web server's addresses."""
from __future__ import annotations

from fastapi import FastAPI

from nm.front_door import files
from nm.front_door.headers import Headers


def build() -> FastAPI:
    # The framework's own pages, which would list every address to anyone, are off.
    app = FastAPI(title="NM", docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(Headers)
    app.include_router(files.routes())

    @app.get("/are-you-there")
    def are_you_there() -> dict[str, bool]:
        """H37, for the check outside the computer: whether NM is working, and nothing else."""
        return {"working": True}

    return app
