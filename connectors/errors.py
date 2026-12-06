class AlarmAPIError(Exception):
    def __init__(
        self,
        message: str,
        *,
        code: str,
        status_code: int | None = None,
    ) -> None:

        super().__init__(message)

        self.code = code
        self.status_code = status_code
