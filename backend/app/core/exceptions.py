"""Custom exception hierarchy for DriftLens."""


class DriftLensError(Exception):
    """Base exception for all DriftLens errors."""


class ConfigurationError(DriftLensError):
    """Raised when configuration or data contract parameters are invalid."""


class DataIngestionError(DriftLensError):
    """Base exception for errors occurring during dataset ingestion."""


class DatasetNotFoundError(DataIngestionError):
    """Raised when a dataset file path does not exist or is not a file."""


class EmptyFileError(DataIngestionError):
    """Raised when a dataset file is 0 bytes or contains only whitespace."""


class EmptyDatasetError(DataIngestionError):
    """Raised when a parsed dataset contains zero data rows."""


class MalformedCSVError(DataIngestionError):
    """Raised when a CSV file cannot be parsed cleanly."""


class DuplicateColumnError(DataIngestionError):
    """Raised when a dataset header contains duplicate column names."""


class MissingRequiredColumnsError(DataIngestionError):
    """Raised when required columns from the data contract are absent."""


class FileSizeLimitError(DataIngestionError):
    """Raised when a dataset file exceeds the configured byte limit."""


class RowCountLimitError(DataIngestionError):
    """Raised when a dataset exceeds the configured maximum row count."""


class ResourceLimitError(DataIngestionError):
    """Raised when column, field, cell, or estimated memory limits are exceeded."""


class StorageError(DriftLensError):
    """Base exception for database and persistence failures."""


class ResourceNotFoundError(StorageError):
    """Raised when a requested model, version, or monitoring run does not exist."""


class ConflictError(StorageError):
    """Raised when registering a duplicate model or model version."""


class CapacityExceededError(DriftLensError):
    """Raised when concurrent monitoring execution capacity is exhausted."""
