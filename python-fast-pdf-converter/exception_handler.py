from fastapi import Request
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from sqlalchemy.exc import SQLAlchemyError
import logging

from exception import AppException

logger = logging.getLogger(__name__)

async def app_exception_handler(request: Request, exc: AppException):
    logger.warning(
        "Application error | Path: %s | Message: %s",
        request.url.path,
        exc.message,
    )
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "success": False,
            "error":exc.message,
        }
    )

async def validation_exception_handler(request: Request, exc: RequestValidationError):
    logger.warning(
        f"Request Validation Error | Path: {request.url.path} | Message: {exc} "
    )
    
    return JSONResponse(
        status_code=422,
        content={
            "success": False,
            "error": "Invalid request data",
            "details": exc.errors(),
        },
    )

async def sqlalchemy_exception_handler(request: Request, exc: SQLAlchemyError):
    logger.warning(
        f"Database Error | Path: {request.url.path} | Message: {exc}"
    )
    
    return JSONResponse(
        status_code=500,
        content={
            "success": False,
            "error": "Internal Database Error",
        },
    )

async def generic_exception_handler(request: Request, exc: Exception):
    logger.warning(
        f"Unhandled Error | Path: {request.url.path} | Message: {exc}"
    )
    
    return JSONResponse(
        status_code=500,
        content={
            "success": False,
            "error": "Internal Server Error",
        },
    )