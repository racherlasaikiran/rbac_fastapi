from typing import Generic, TypeVar
from pydantic.generics import GenericModel
from fastapi.responses import JSONResponse

T = TypeVar("T")

class StandardDataResponse(GenericModel, Generic[T]):
    success: int
    data: T


def success_response(message, **kwargs):
    return {"success": 1, "message": message, **kwargs}


def success_created_response(message, **kwargs):
    return JSONResponse(
        status_code=201,
        content={"success": 1, "message": message, **kwargs}
    )


def error_response(status_code: int, error_message, **kwargs):
    return JSONResponse(
        status_code=status_code, 
        content={"success": 0, "message": error_message, **kwargs}
    )
