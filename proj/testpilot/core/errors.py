class OperationError(Exception):
    pass


class Rejected(OperationError):
    """An explicit API refusal, as opposed to an ambiguous transport failure."""
