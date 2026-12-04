class CopernicusError(Exception):
    """Base exception for Copernicus service."""


class AudioProcessingError(CopernicusError):
    """Raised when audio preprocessing fails (e.g. ffmpeg error)."""


class ASRError(CopernicusError):
    """Raised when ASR inference fails."""


class ComplianceError(CopernicusError):
    """Raised when compliance audit fails."""


class DuplicateRuleIdError(ComplianceError):
    """同一次审核的规则编号重复。这是提交内容的问题，不是服务器内部故障。"""


class RuleFileTooLargeError(ComplianceError):
    """规则文件解压后超过大小上限。这是提交内容的问题，不是服务器内部故障。"""


class TaskNotFoundError(CopernicusError):
    """Raised when a requested task does not exist."""


class AudioNotFoundError(CopernicusError):
    """Raised when the audio file for a task is missing."""


class ServiceNotConfiguredError(CopernicusError):
    """Raised when a required service was not initialized."""


class InvalidIdentifierError(CopernicusError, ValueError):
    """Raised when a client-supplied identifier (task_id / file_hash) has an illegal format."""


class TaskBusyError(CopernicusError):
    """Raised when an operation requires a task that is currently running."""


class QueueFullError(CopernicusError):
    """Raised when too many media tasks are already queued or running."""


class FileTooLargeError(CopernicusError):
    """Raised when an uploaded file exceeds the configured size limit."""
