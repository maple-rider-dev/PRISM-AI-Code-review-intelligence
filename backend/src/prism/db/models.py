"""Imports every model so that Alembic sees the full schema."""

from prism.db.base import Base
from prism.jobs.models import Job

__all__ = ["Base", "Job"]
