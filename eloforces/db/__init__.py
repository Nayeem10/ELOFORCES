"""SQLite storage layer composed from focused domain mixins."""

from __future__ import annotations

from .matches import MatchesMixin
from .problems import ProblemsMixin
from .profiles import ProfilesMixin
from .queue import QueueMixin
from .schema import BaseDatabase, SCHEMA


class Database(ProfilesMixin, ProblemsMixin, MatchesMixin, QueueMixin, BaseDatabase):
    """High-level SQLite database interface for EloForces."""


__all__ = ["Database", "SCHEMA"]
