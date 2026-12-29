"""The web application: the API, plus the built interface when it exists."""

import logging
import threading
from contextlib import asynccontextmanager
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles

from .. import __version__
from ..config import Config, load_config
from ..errors import SonoraError
from ..jobs.exporting import make_export, make_publish
from ..jobs.manager import JobManager
from ..jobs.narrate import make_narrate
from ..jobs.reading import make_read
from ..legacy import import_legacy
from ..logs import configure_logging
from ..painting.scene import make_animate
from ..storage import Storage
from ..tts.engine import SpeechEngine
from . import production, projects

log = logging.getLogger("sonora.api")
LOCAL_NAMES = {"localhost", "127.0.0.1", "::1", "testserver"}


def create_app(config: Config | None = None, engine: SpeechEngine | None = None) -> FastAPI:
    config = config or load_config()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        storage = Storage(config)
        configure_logging(config.logs_dir)
        app.state.storage = storage
        app.state.engine = engine or SpeechEngine(config)
        app.state.jobs = JobManager(storage, {
            "narrate": make_narrate(storage, app.state.engine),
            "export": make_export(storage),
            "publish": make_publish(storage),
            "read": make_read(storage),
            "animate": make_animate(storage),
        }, lanes=(("narrate",), ("export", "publish"), ("read",), ("animate",)))
        threading.Thread(target=import_legacy, args=(storage,), daemon=True, name="legacy-import").start()
        app.state.jobs.start()
        log.info("started", extra={"version": __version__, "data_dir": str(config.data_dir)})
        yield
        app.state.jobs.stop()

    app = FastAPI(title="Sonora", version=__version__, lifespan=lifespan)

    @app.middleware("http")
    async def local_only(request: Request, call_next):
        """Sonora has no accounts, so other websites open in the same browser must not be able to use it."""
        host = urlsplit(f"//{request.headers.get('host', '')}").hostname
        if host not in LOCAL_NAMES:
            return PlainTextResponse("Sonora only answers on this computer.", status_code=403)
        origin = request.headers.get("origin")
        if origin and request.method not in ("GET", "HEAD", "OPTIONS") and urlsplit(origin).hostname not in LOCAL_NAMES:
            return JSONResponse({"detail": "Requests from other websites are blocked."}, status_code=403)
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        return response

    @app.exception_handler(SonoraError)
    async def on_sonora_error(request: Request, error: SonoraError):
        return JSONResponse({"detail": error.message}, status_code=error.status)

    @app.exception_handler(RequestValidationError)
    async def on_invalid(request: Request, error: RequestValidationError):
        first = error.errors()[0]
        field = ".".join(str(part) for part in first["loc"] if part != "body")
        return JSONResponse({"detail": f"{field}: {first['msg']}" if field else first["msg"]}, status_code=422)

    @app.exception_handler(Exception)
    async def on_crash(request: Request, error: Exception):
        log.error("request crashed", exc_info=error, extra={"path": request.url.path})
        return JSONResponse({"detail": "Something unexpected went wrong. The details are in Sonora's log file."},
                            status_code=500)

    app.include_router(production.router)
    app.include_router(projects.router)

    @app.api_route("/api/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"], include_in_schema=False)
    def unknown(path: str):
        return JSONResponse({"detail": "There is nothing at this address."}, status_code=404)

    if (config.frontend_dir / "index.html").is_file():
        app.mount("/", StaticFiles(directory=config.frontend_dir, html=True), name="interface")
    else:
        @app.get("/", include_in_schema=False)
        def not_built():
            return PlainTextResponse("Sonora is running, but its interface hasn't been built yet.\n"
                                     "Run start.bat, or: cd frontend, npm install, npm run build\n")
    return app
