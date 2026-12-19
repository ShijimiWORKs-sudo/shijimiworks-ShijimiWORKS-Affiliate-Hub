"""Retry policy for deterministic offline operations only; never network I/O."""


class MockRateLimited(Exception):
    pass


class MockAmbiguous(Exception):
    pass


class OfflineFailure(Exception):
    def __init__(self, code: str, attempts: int):
        super().__init__(code)
        self.code=code
        self.attempts=attempts


def retry_offline(operation):
    for attempt in range(1,4):
        try:
            return operation(),attempt
        except (MockRateLimited,TimeoutError):
            if attempt==3:
                raise OfflineFailure("MOCK_RETRY_EXHAUSTED",attempt) from None
        except MockAmbiguous:
            raise OfflineFailure("MOCK_AMBIGUOUS",attempt) from None
    raise AssertionError("unreachable")
