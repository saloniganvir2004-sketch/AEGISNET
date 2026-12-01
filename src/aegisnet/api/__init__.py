"""FastAPI application and service state exports."""

from aegisnet.api.app import create_app
from aegisnet.api.state import PlatformState

__all__ = ["PlatformState", "create_app"]
