from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, String, Text, UniqueConstraint, Uuid, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, TimestampMixin, UUIDPrimaryKey


class DetectiveProfile(UUIDPrimaryKey, TimestampMixin, Base):
    """A local player account identified only by a unique nickname."""

    __tablename__ = "detective_profiles"
    __table_args__ = (UniqueConstraint("nickname_key", name="uq_detective_profiles_nickname_key"),)

    display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    # Case-insensitive form of the nickname: "Adam" and "adam" are the same account.
    nickname_key: Mapped[str] = mapped_column(String(120), nullable=False)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    stats: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)


class Achievement(UUIDPrimaryKey, TimestampMixin, Base):
    __tablename__ = "achievements"

    code: Mapped[str] = mapped_column(String(80), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    criteria: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)


class UserAchievement(UUIDPrimaryKey, Base):
    __tablename__ = "user_achievements"
    __table_args__ = (
        UniqueConstraint("profile_id", "achievement_id", name="uq_user_achievement_pair"),
    )

    profile_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("detective_profiles.id"), nullable=False
    )
    achievement_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("achievements.id"), nullable=False
    )
    awarded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class Setting(UUIDPrimaryKey, TimestampMixin, Base):
    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(String(120), nullable=False, unique=True)
    value: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
