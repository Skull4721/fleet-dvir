from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from .domain import ChecklistError, PermissionDenied, TransitionError


class NotFound(Exception):
    pass


class Conflict(Exception):
    pass


def register(app: FastAPI) -> None:
    def handler(status: int):
        async def _handle(_: Request, exc: Exception) -> JSONResponse:
            return JSONResponse(status_code=status, content={"detail": str(exc)})

        return _handle

    app.add_exception_handler(NotFound, handler(404))
    app.add_exception_handler(Conflict, handler(409))
    app.add_exception_handler(TransitionError, handler(409))
    app.add_exception_handler(PermissionDenied, handler(403))
    app.add_exception_handler(ChecklistError, handler(422))
