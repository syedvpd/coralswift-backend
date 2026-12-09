import enum


class SectionStatus(enum.StrEnum):
    """Publication state for dynamic public website sections."""

    DRAFT = "draft"
    PUBLISHED = "published"
