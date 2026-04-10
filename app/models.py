"""ORM models for the blog server."""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


class Blog(Base):
    __tablename__ = "blogs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    slug: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    # On-disk folder name under CONTENT_DIR. Usually equal to slug, but can
    # differ when the author sets a custom slug: in frontmatter. Needed by
    # the image endpoint to locate the folder.
    folder_name: Mapped[str] = mapped_column(String(512), nullable=False)
    date_posted: Mapped[date] = mapped_column(Date, nullable=False)
    date_updated: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    head_image: Mapped[str | None] = mapped_column(String(512), nullable=True)
    view_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)

    translations: Mapped[list["BlogTranslation"]] = relationship(
        back_populates="blog",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    tags: Mapped[list["BlogTag"]] = relationship(
        back_populates="blog",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    app_hooks: Mapped[list["BlogAppHook"]] = relationship(
        back_populates="blog",
        cascade="all, delete-orphan",
        lazy="selectin",
    )


class BlogTranslation(Base):
    __tablename__ = "blog_translations"
    __table_args__ = (UniqueConstraint("blog_id", "lang", name="uq_translation_blog_lang"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    blog_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("blogs.id", ondelete="CASCADE"), nullable=False
    )
    lang: Mapped[str] = mapped_column(String(8), nullable=False)
    title: Mapped[str] = mapped_column(String(512), nullable=False)
    description: Mapped[str] = mapped_column(String(2048), nullable=False, default="")
    translated_by_ai: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    md_path: Mapped[str] = mapped_column(String(512), nullable=False)
    content_md: Mapped[str] = mapped_column(Text, nullable=False, default="")

    blog: Mapped[Blog] = relationship(back_populates="translations")


class BlogTag(Base):
    __tablename__ = "blog_tags"

    blog_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("blogs.id", ondelete="CASCADE"), primary_key=True
    )
    tag: Mapped[str] = mapped_column(String(64), primary_key=True)

    blog: Mapped[Blog] = relationship(back_populates="tags")


class BlogAppHook(Base):
    __tablename__ = "blog_app_hooks"

    blog_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("blogs.id", ondelete="CASCADE"), primary_key=True
    )
    app_hook: Mapped[str] = mapped_column(String(64), primary_key=True)

    blog: Mapped[Blog] = relationship(back_populates="app_hooks")


class CollectionMeta(Base):
    """Tiny key-value store for cross-collection metadata (last_modified, views_version)."""

    __tablename__ = "collection_meta"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(String(128), nullable=False)
