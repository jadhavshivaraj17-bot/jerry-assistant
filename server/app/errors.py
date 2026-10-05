"""Expected identity failures.

Codes that write an audit row are returned as results by the service so the
request transaction can commit the log. Codes raised here are refused before
any write.
"""


class IdentityError(Exception):
    def __init__(self, code: str, message: str, detail: str | None = None):
        self.code = code
        self.detail = detail
        super().__init__(message)
