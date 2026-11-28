from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException


class AppError(Exception):
    def __init__(self, status_code: int, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


class BadRequestError(AppError):
    def __init__(self, detail: str) -> None:
        super().__init__(400, detail)


class UnauthorizedError(AppError):
    def __init__(self, detail: str = "Authentication required.") -> None:
        super().__init__(401, detail)


class NotFoundError(AppError):
    def __init__(self, detail: str = "Resource not found.") -> None:
        super().__init__(404, detail)


class ConflictError(AppError):
    def __init__(self, detail: str) -> None:
        super().__init__(409, detail)


class PayloadTooLargeError(AppError):
    def __init__(self, detail: str) -> None:
        super().__init__(413, detail)


class UnsupportedMediaTypeError(AppError):
    def __init__(self, detail: str) -> None:
        super().__init__(415, detail)


class QuotaExceededError(AppError):
    def __init__(self, detail: str = "Daily AI request quota reached. Try again tomorrow.") -> None:
        super().__init__(429, detail)


class BadGatewayError(AppError):
    def __init__(self, detail: str) -> None:
        super().__init__(502, detail)


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def handle_app_error(_request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(_request: Request, exc: RequestValidationError) -> JSONResponse:
        errors = exc.errors()
        if errors:
            first = errors[0]
            msg = str(first.get("msg", "Invalid input."))
            if msg.startswith("Value error, "):
                msg = msg[len("Value error, ") :]
            detail = msg
        else:
            detail = "Invalid request input."
        return JSONResponse(status_code=400, content={"detail": detail})

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(_request: Request, exc: StarletteHTTPException) -> JSONResponse:
        detail = exc.detail if isinstance(exc.detail, str) else "Request failed."
        return JSONResponse(status_code=exc.status_code, content={"detail": detail})
