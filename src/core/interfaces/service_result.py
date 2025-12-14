"""
Service result type for consistent service responses.
"""

from typing import Any, Optional, TypeVar, Generic

# Type variable for generic service result
T = TypeVar("T")


class ServiceResult(Generic[T]):
    """
    Standardized service result structure.

    This class provides a consistent way to return results from services,
    including success/failure status, data, and error information.
    """

    def __init__(
        self,
        success: bool,
        data: Optional[T] = None,
        error: Optional[str] = None,
        error_code: Optional[str] = None,
    ):
        self.success = success
        self.data = data
        self.error = error
        self.error_code = error_code

    def __repr__(self):
        return f"ServiceResult(success={self.success}, data={self.data}, error={self.error})"

    def __bool__(self):
        """Allow boolean evaluation of the result."""
        return self.success

    @classmethod
    def success_result(cls, data: T) -> "ServiceResult[T]":
        """Create a successful service result."""
        return cls(success=True, data=data)

    @classmethod
    def error_result(
        cls, error: str, error_code: Optional[str] = None
    ) -> "ServiceResult[Any]":
        """Create an error service result."""
        return cls(success=False, error=error, error_code=error_code)
