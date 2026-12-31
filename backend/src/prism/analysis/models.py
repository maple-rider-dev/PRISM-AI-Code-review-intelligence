import uuid
from enum import StrEnum

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from prism.db.base import Base, TimestampMixin

MAX_EVIDENCE_LENGTH = 2000
MAX_EVIDENCE_LINES = 10


class FindingSource(StrEnum):
    STATIC = "static"  # reported by a static-analysis tool
    AI = "ai"  # a hypothesis from a language model


class Category(StrEnum):
    BUG = "bug"
    SECURITY = "security"


class Severity(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


def _one_of(column: str, values: type[StrEnum]) -> CheckConstraint:
    allowed = ", ".join(f"'{value}'" for value in values)
    return CheckConstraint(f"{column} IN ({allowed})", name=column)


class Analysis(TimestampMixin, Base):
    """One user's analysis of a pull request at a fixed commit.

    Progress is the status of its job, so the two can never disagree.
    """

    __tablename__ = "analyses"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    job_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("jobs.id"), unique=True)
    # The owner and name can change on GitHub; the ID cannot.
    repository_id: Mapped[int] = mapped_column(BigInteger)
    owner: Mapped[str] = mapped_column(String(100))
    repository: Mapped[str] = mapped_column(String(100))
    pull_number: Mapped[int] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(Text)
    base_sha: Mapped[str] = mapped_column(String(64))
    head_sha: Mapped[str] = mapped_column(String(64))
    # What was not analysed and why, as [{"path": ..., "reason": ...}].
    skipped: Mapped[list[dict[str, str]]] = mapped_column(JSONB, default=list)


class Finding(Base):
    """A possible problem in the new version of a file, at the analysis's head commit."""

    __tablename__ = "findings"
    __table_args__ = (
        _one_of("source", FindingSource),
        _one_of("category", Category),
        _one_of("severity", Severity),
        CheckConstraint("start_line >= 1 AND end_line >= start_line", name="lines"),
        CheckConstraint(
            f"char_length(evidence) BETWEEN 1 AND {MAX_EVIDENCE_LENGTH}", name="evidence"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    analysis_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("analyses.id", ondelete="CASCADE"), index=True
    )
    source: Mapped[str] = mapped_column(String(16))
    # The tool or model that reported it, and the tool's rule code if it has one.
    reporter: Mapped[str] = mapped_column(String(100))
    rule: Mapped[str | None] = mapped_column(String(200))
    category: Mapped[str] = mapped_column(String(16))
    severity: Mapped[str] = mapped_column(String(16))
    path: Mapped[str] = mapped_column(Text)
    start_line: Mapped[int] = mapped_column(Integer)
    end_line: Mapped[int] = mapped_column(Integer)
    # The code at those lines. A short snippet, never the whole file.
    evidence: Mapped[str] = mapped_column(Text)
    title: Mapped[str] = mapped_column(String(200))
    explanation: Mapped[str] = mapped_column(Text)
    suggestion: Mapped[str | None] = mapped_column(Text)
