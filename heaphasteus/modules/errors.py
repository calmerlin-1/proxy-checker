"""Exception hierarchy for heaphasteus.

Every user-facing failure should be one of these so the TUI can show a clean
message instead of a traceback.
"""


class HeapError(Exception):
    """Base class for all heaphasteus errors."""


class SpecError(HeapError):
    """A payload spec or template is malformed."""


class OptionError(HeapError):
    """A payload option is missing or invalid."""


class RenderError(HeapError):
    """A template could not be rendered."""


class BuildError(HeapError):
    """A payload could not be assembled."""


class OutputError(HeapError):
    """A payload or manifest could not be written."""
