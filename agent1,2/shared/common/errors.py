from __future__ import annotations


class ServiceError(Exception):
    """A domain error that can be safely mapped to a public API response."""

    def __init__(self, message: str, *, code: str, http_status: int) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.http_status = http_status


class BadRequestError(ServiceError):
    def __init__(self, message: str, *, code: str = "bad_request") -> None:
        super().__init__(message, code=code, http_status=400)


class NotFoundError(ServiceError):
    def __init__(self, message: str, *, code: str = "not_found") -> None:
        super().__init__(message, code=code, http_status=404)


class ConflictError(ServiceError):
    def __init__(self, message: str, *, code: str = "conflict") -> None:
        super().__init__(message, code=code, http_status=409)
