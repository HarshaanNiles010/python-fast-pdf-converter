
class AppException(Exception):
    def __init__(self, message: str, status_code: int = 500) -> None:
        self.message = message
        self.status_code = status_code
        super().__init__(message)

class FileConversionError(AppException):
    def __init__(self, message: str = "File Conversion Failed") -> None:
        super().__init__(message, status_code = 500)

class DatabaseError(AppException):
    def __init__(self, message: str = "Database operation Failed") -> None:
        super().__init__(message, status_code = 500)
