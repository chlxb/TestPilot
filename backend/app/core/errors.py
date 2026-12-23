class ProjectError(Exception):
    def __init__(self, status: int, code: str, message: str, field: str | None = None):
        super().__init__(message)
        self.status = status
        self.detail = {"code": code, "message": message}
        if field is not None:
            self.detail["field"] = field
