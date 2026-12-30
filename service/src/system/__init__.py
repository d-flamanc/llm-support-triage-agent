"""The system under test: one LLM triage call, held fixed while it is evaluated."""
from .triage import DEFAULT_MODEL, POLICY, triage  # noqa: F401
