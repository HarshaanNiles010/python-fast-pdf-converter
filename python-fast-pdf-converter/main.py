import logging

from fastapi import FastAPI
from config import setup_logging
from exception import AppException
from fastapi.exceptions import RequestValidationError
from sqlalchemy.exc import SQLAlchemyError
from exception_handler import (
    app_exception_handler,
    validation_exception_handler,
    sqlalchemy_exception_handler,
    generic_exception_handler,
)

setup_logging()
logger = logging.getLogger(__name__)

app = FastAPI()
app.add_exception_handler(AppException, app_exception_handler)
app.add_exception_handler(RequestValidationError, validation_exception_handler)
app.add_exception_handler(SQLAlchemyError, sqlalchemy_exception_handler)
app.add_exception_handler(Exception, generic_exception_handler)

@app.get("/")
def home():
    logger.info("Good to Go!")
    return {"message": "Hello World!"}