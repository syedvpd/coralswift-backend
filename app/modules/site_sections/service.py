"""Service layer for the six dynamic public website sections."""

import uuid
from collections.abc import Sequence
from typing import Any, cast

from fastapi import UploadFile
from sqlalchemy import Select, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.common.utilities import utcnow
from app.core.config import Settings
from app.core.exceptions import AppError, NotFoundError
from app.integrations.storage import Storage, StorageError
from app.modules.auth.dependencies import StaffContext
from app.modules.documents.files import validate_upload
from app.modules.enquiries.activity import log_activity
from app.modules.enquiries.constants import ActorType
from app.modules.site_sections.constants import SectionStatus
from app.modules.site_sections.models import (
    CertificationCompliance,
    CompanyInfo,
    SectionListBase,
)


def _audit(
    db: Session,
    staff: StaffContext,
    record_type: str,
    record_id: uuid.UUID,
    action: str,
    meta: dict[str, Any] | None = None,
) -> None:
    log_activity(
        db,
        record_type,
        record_id,
        action,
        meta,
        ActorType.STAFF,
        actor_user_id=staff.user.id,
    )


def get_item[M: SectionListBase](
    db: Session,
    model_cls: type[M],
    item_id: uuid.UUID,
    label: str,
    *,
    lock: bool = False,
) -> M:
    stmt = select(model_cls).where(model_cls.id == item_id)
    row = db.execute(stmt.with_for_update() if lock else stmt).scalar_one_or_none()
    if row is None:
        raise NotFoundError(f"{label} not found")
    return row


def get_published_by_slug[M: SectionListBase](
    db: Session,
    model_cls: type[M],
    slug: str,
    label: str,
) -> M:
    stmt = select(model_cls).where(
        model_cls.slug == slug,  # type: ignore[attr-defined]
        model_cls.status == SectionStatus.PUBLISHED,
    )
    row = db.execute(stmt).scalar_one_or_none()
    if row is None:
        raise NotFoundError(f"{label} not found")
    return row


def create_item[M: SectionListBase](
    db: Session,
    model_cls: type[M],
    staff: StaffContext,
    data: dict[str, Any],
    *,
    record_type: str,
    conflict_message: str = "Slug or key already in use",
) -> M:
    row = model_cls(
        created_by=staff.user.id,
        updated_by=staff.user.id,
        status=SectionStatus.DRAFT,
        **data,
    )
    db.add(row)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise AppError(conflict_message, status_code=409, code="DUPLICATE_IDENTIFIER") from None
    _audit(db, staff, record_type, row.id, f"{record_type}.created")
    db.commit()
    db.refresh(row)
    return row


def update_item[M: SectionListBase](
    db: Session,
    model_cls: type[M],
    staff: StaffContext,
    item_id: uuid.UUID,
    changes: dict[str, Any],
    *,
    record_type: str,
    label: str,
    conflict_message: str = "Slug or key already in use",
) -> M:
    row = get_item(db, model_cls, item_id, label, lock=True)
    for k, v in changes.items():
        setattr(row, k, v)
    row.updated_by = staff.user.id
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise AppError(conflict_message, status_code=409, code="DUPLICATE_IDENTIFIER") from None
    _audit(db, staff, record_type, row.id, f"{record_type}.updated", {"fields": sorted(changes)})
    db.commit()
    db.refresh(row)
    return row


def publish_item[M: SectionListBase](
    db: Session,
    model_cls: type[M],
    staff: StaffContext,
    item_id: uuid.UUID,
    *,
    record_type: str,
    label: str,
) -> M:
    row = get_item(db, model_cls, item_id, label, lock=True)
    row.status = SectionStatus.PUBLISHED
    row.published_at = utcnow()
    row.updated_by = staff.user.id
    _audit(db, staff, record_type, row.id, f"{record_type}.published")
    db.commit()
    db.refresh(row)
    return row


def unpublish_item[M: SectionListBase](
    db: Session,
    model_cls: type[M],
    staff: StaffContext,
    item_id: uuid.UUID,
    *,
    record_type: str,
    label: str,
) -> M:
    row = get_item(db, model_cls, item_id, label, lock=True)
    row.status = SectionStatus.DRAFT
    row.updated_by = staff.user.id
    _audit(db, staff, record_type, row.id, f"{record_type}.unpublished")
    db.commit()
    db.refresh(row)
    return row


def delete_item[M: SectionListBase](
    db: Session,
    model_cls: type[M],
    staff: StaffContext,
    item_id: uuid.UUID,
    *,
    record_type: str,
    label: str,
) -> None:
    row = get_item(db, model_cls, item_id, label, lock=True)
    _audit(db, staff, record_type, row.id, f"{record_type}.deleted")
    db.delete(row)
    db.commit()


def reorder_items[M: SectionListBase](
    db: Session,
    model_cls: type[M],
    staff: StaffContext,
    ordered_ids: list[uuid.UUID],
    *,
    record_type: str,
    label: str,
) -> list[M]:
    rows = list(
        db.execute(select(model_cls).where(model_cls.id.in_(ordered_ids)).with_for_update())
        .scalars()
        .all()
    )
    by_id = {r.id: r for r in rows}
    missing = [str(i) for i in ordered_ids if i not in by_id]
    if missing:
        raise NotFoundError(f"{label} not found: {', '.join(missing)}")
    for idx, item_id in enumerate(ordered_ids):
        row = by_id[item_id]
        row.display_order = idx
        row.updated_by = staff.user.id
    if rows:
        _audit(
            db,
            staff,
            record_type,
            rows[0].id,
            f"{record_type}.reordered",
            {"count": len(ordered_ids)},
        )
    db.commit()
    return [by_id[i] for i in ordered_ids]


def _apply_filters[M: SectionListBase](
    stmt: Select[tuple[M]],
    model_cls: type[M],
    *,
    status: SectionStatus | None = None,
    category: str | None = None,
    featured_only: bool = False,
    q: str | None = None,
    search_cols: Sequence[Any] = (),
) -> Select[tuple[M]]:
    if status is not None:
        stmt = stmt.where(model_cls.status == status)
    if category is not None and hasattr(model_cls, "category"):
        stmt = stmt.where(model_cls.category == category)  # type: ignore[attr-defined]
    if featured_only and hasattr(model_cls, "is_featured"):
        stmt = stmt.where(model_cls.is_featured.is_(True))  # type: ignore[attr-defined]
    if q and search_cols:
        escaped = q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        pattern = f"%{escaped}%"
        stmt = stmt.where(or_(*[col.ilike(pattern) for col in search_cols]))
    return stmt


def list_items[M: SectionListBase](
    db: Session,
    model_cls: type[M],
    limit: int,
    offset: int,
    *,
    status: SectionStatus | None = None,
    category: str | None = None,
    featured_only: bool = False,
    q: str | None = None,
    search_cols: Sequence[Any] = (),
) -> tuple[list[M], int]:
    base = _apply_filters(
        select(model_cls),
        model_cls,
        status=status,
        category=category,
        featured_only=featured_only,
        q=q,
        search_cols=search_cols,
    )
    total = db.execute(select(func.count()).select_from(base.subquery())).scalar_one()
    rows = cast(
        list[M],
        list(
            db.scalars(
                base.order_by(model_cls.display_order.asc(), model_cls.created_at.desc())
                .limit(limit)
                .offset(offset)
            ).all()
        ),
    )
    return rows, int(total)


# ------------------------------------------------------------------ Company Info (singleton)
def get_company_info_admin(db: Session) -> CompanyInfo:
    row = db.execute(
        select(CompanyInfo).where(CompanyInfo.singleton_key == "default")
    ).scalar_one_or_none()
    if row is None:
        raise NotFoundError("Company information has not been configured yet")
    return row


def get_company_info_public(db: Session) -> CompanyInfo:
    row = db.execute(
        select(CompanyInfo).where(
            CompanyInfo.singleton_key == "default",
            CompanyInfo.status == SectionStatus.PUBLISHED,
        )
    ).scalar_one_or_none()
    if row is None:
        raise NotFoundError("Company information not found")
    return row


def upsert_company_info(db: Session, staff: StaffContext, data: dict[str, Any]) -> CompanyInfo:
    row = db.execute(
        select(CompanyInfo).where(CompanyInfo.singleton_key == "default").with_for_update()
    ).scalar_one_or_none()
    if row is None:
        row = CompanyInfo(
            singleton_key="default",
            created_by=staff.user.id,
            updated_by=staff.user.id,
            status=SectionStatus.DRAFT,
            **data,
        )
        db.add(row)
        try:
            db.flush()
            _audit(db, staff, "site_company_info", row.id, "site_company_info.created")
        except IntegrityError:
            # Concurrent first-time creation: roll back insert and update the winning row.
            db.rollback()
            row = db.execute(
                select(CompanyInfo).where(CompanyInfo.singleton_key == "default").with_for_update()
            ).scalar_one()
            for k, v in data.items():
                setattr(row, k, v)
            row.updated_by = staff.user.id
            _audit(db, staff, "site_company_info", row.id, "site_company_info.updated")
    else:
        for k, v in data.items():
            setattr(row, k, v)
        row.updated_by = staff.user.id
        _audit(db, staff, "site_company_info", row.id, "site_company_info.updated")
    db.commit()
    db.refresh(row)
    return row


def publish_company_info(db: Session, staff: StaffContext) -> CompanyInfo:
    row = db.execute(
        select(CompanyInfo).where(CompanyInfo.singleton_key == "default").with_for_update()
    ).scalar_one_or_none()
    if row is None:
        raise NotFoundError("Company information has not been configured yet")
    row.status = SectionStatus.PUBLISHED
    row.published_at = utcnow()
    row.updated_by = staff.user.id
    _audit(db, staff, "site_company_info", row.id, "site_company_info.published")
    db.commit()
    db.refresh(row)
    return row


def unpublish_company_info(db: Session, staff: StaffContext) -> CompanyInfo:
    row = db.execute(
        select(CompanyInfo).where(CompanyInfo.singleton_key == "default").with_for_update()
    ).scalar_one_or_none()
    if row is None:
        raise NotFoundError("Company information has not been configured yet")
    row.status = SectionStatus.DRAFT
    row.updated_by = staff.user.id
    _audit(db, staff, "site_company_info", row.id, "site_company_info.unpublished")
    db.commit()
    db.refresh(row)
    return row


# ------------------------------------------------------------------ Certification documents
def set_certification_document(
    db: Session,
    storage: Storage,
    settings: Settings,
    staff: StaffContext,
    item_id: uuid.UUID,
    file: UploadFile,
) -> CertificationCompliance:
    cert = get_item(db, CertificationCompliance, item_id, "Certification", lock=True)
    data = file.file.read(settings.max_upload_bytes + 1)
    checked = validate_upload(
        data=data,
        filename=file.filename,
        declared_type=file.content_type,
        max_bytes=settings.max_upload_bytes,
    )
    now = utcnow()
    key = f"cms/certifications/{now:%Y/%m}/{uuid.uuid4().hex}.{checked.kind.extension}"
    try:
        storage.put(key, data, checked.kind.content_type)
    except StorageError:
        raise AppError(
            "File storage is unavailable", status_code=503, code="STORAGE_UNAVAILABLE"
        ) from None
    cert.document_key = key
    cert.document_filename = checked.display_name
    cert.document_content_type = checked.kind.content_type
    cert.document_size = checked.size
    cert.document_checksum = checked.sha256
    cert.updated_by = staff.user.id
    _audit(
        db,
        staff,
        "site_certification",
        cert.id,
        "site_certification.document_uploaded",
        {"size": checked.size, "kind": checked.kind.extension},
    )
    db.commit()
    db.refresh(cert)
    return cert


def remove_certification_document(
    db: Session, staff: StaffContext, item_id: uuid.UUID
) -> CertificationCompliance:
    cert = get_item(db, CertificationCompliance, item_id, "Certification", lock=True)
    cert.document_key = None
    cert.document_filename = None
    cert.document_content_type = None
    cert.document_size = None
    cert.document_checksum = None
    cert.updated_by = staff.user.id
    _audit(db, staff, "site_certification", cert.id, "site_certification.document_removed")
    db.commit()
    db.refresh(cert)
    return cert


def read_certification_document(
    db: Session, storage: Storage, slug: str
) -> tuple[bytes, CertificationCompliance]:
    cert = get_published_by_slug(db, CertificationCompliance, slug, "Certification")
    if not cert.document_key:
        raise NotFoundError("Certification has no attached document")
    try:
        return storage.get(cert.document_key), cert
    except StorageError:
        raise AppError(
            "File storage is unavailable", status_code=503, code="STORAGE_UNAVAILABLE"
        ) from None
