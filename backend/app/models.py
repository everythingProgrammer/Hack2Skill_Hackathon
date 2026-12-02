"""Database tables."""

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[int] = mapped_column(primary_key=True)
    source_kind: Mapped[str] = mapped_column(String(20))  # "xer_file" today, "p6_api" later
    source_name: Mapped[str] = mapped_column(String(255))  # uploaded file name
    source_uid: Mapped[int] = mapped_column(Integer)  # P6 proj_id
    code: Mapped[str] = mapped_column(String(100))
    name: Mapped[str] = mapped_column(String(255))
    data_date: Mapped[Optional[datetime]] = mapped_column(DateTime)
    imported_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc))

    wbs_nodes: Mapped[list["WbsNode"]] = relationship(back_populates="project", cascade="all, delete-orphan")
    activities: Mapped[list["Activity"]] = relationship(back_populates="project", cascade="all, delete-orphan")
    relationships: Mapped[list["Relationship"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )


class WbsNode(Base):
    __tablename__ = "wbs_nodes"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    parent_id: Mapped[Optional[int]] = mapped_column(ForeignKey("wbs_nodes.id"))
    source_uid: Mapped[int] = mapped_column(Integer)
    code: Mapped[str] = mapped_column(String(255))
    name: Mapped[str] = mapped_column(String(255))

    project: Mapped[Project] = relationship(back_populates="wbs_nodes")


class Activity(Base):
    __tablename__ = "activities"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    wbs_id: Mapped[Optional[int]] = mapped_column(ForeignKey("wbs_nodes.id"))
    source_uid: Mapped[int] = mapped_column(Integer)
    activity_id: Mapped[str] = mapped_column(String(100), index=True)
    name: Mapped[str] = mapped_column(String(255))
    activity_type: Mapped[str] = mapped_column(String(30))
    status: Mapped[str] = mapped_column(String(20))
    percent_complete_type: Mapped[str] = mapped_column(String(20))
    percent_complete: Mapped[float] = mapped_column(Float)
    duration_percent_complete: Mapped[float] = mapped_column(Float)
    physical_percent_complete: Mapped[float] = mapped_column(Float)
    start: Mapped[Optional[datetime]] = mapped_column(DateTime)
    finish: Mapped[Optional[datetime]] = mapped_column(DateTime)
    actual_start: Mapped[Optional[datetime]] = mapped_column(DateTime)
    actual_finish: Mapped[Optional[datetime]] = mapped_column(DateTime)

    project: Mapped[Project] = relationship(back_populates="activities")
    wbs: Mapped[Optional[WbsNode]] = relationship()


class Relationship(Base):
    __tablename__ = "relationships"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    predecessor_id: Mapped[int] = mapped_column(ForeignKey("activities.id"))
    successor_id: Mapped[int] = mapped_column(ForeignKey("activities.id"))
    type: Mapped[str] = mapped_column(String(2))
    lag_hours: Mapped[float] = mapped_column(Float)

    project: Mapped[Project] = relationship(back_populates="relationships")
