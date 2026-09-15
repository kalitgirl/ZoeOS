class CodingPreviewError(ValueError):
    """A safe, user-presentable rejection from the ZoeCode preview boundary."""


class CodingSchemaError(CodingPreviewError):
    """Structured model output did not satisfy the ZoeCode contract."""


class CodingRepositoryError(CodingPreviewError):
    """Requested repository context was unsafe, unavailable, or stale."""
