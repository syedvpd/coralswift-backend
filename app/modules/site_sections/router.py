"""Public (/site/*) and Admin (/admin/site/*) routers for the six dynamic website sections."""

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, File, Query, Request, Response, UploadFile
from pydantic import BaseModel

from app.common.pagination import PageDep, page_meta
from app.common.responses import ApiResponse, ErrorResponse, ok
from app.core.cache_hooks import NS_PUBLIC_SITE
from app.core.cache_http import cached_read
from app.core.config import Settings, get_settings
from app.core.exceptions import AppError
from app.core.protection import rate_limit
from app.database.dependencies import DbSession
from app.modules.auth.constants import StaffRole
from app.modules.auth.dependencies import StaffContext, require_staff
from app.modules.site_sections import service
from app.modules.site_sections.constants import SectionStatus
from app.modules.site_sections.models import (
    AvailableProject,
    CaseStudy,
    CertificationCompliance,
    CompanyStatistic,
    LeadershipMember,
    SecurityHandlingItem,
)
from app.modules.site_sections.schemas import (
    AvailableProjectAdminOut,
    AvailableProjectIn,
    AvailableProjectPublicOut,
    AvailableProjectUpdate,
    CaseStudyAdminOut,
    CaseStudyIn,
    CaseStudyPublicOut,
    CaseStudyUpdate,
    CertificationAdminOut,
    CertificationDocumentOut,
    CertificationIn,
    CertificationPublicOut,
    CertificationUpdate,
    CompanyInfoAdminOut,
    CompanyInfoPublicOut,
    CompanyInfoUpsertIn,
    LeadershipMemberAdminOut,
    LeadershipMemberIn,
    LeadershipMemberPublicOut,
    LeadershipMemberUpdate,
    ReorderIn,
    SecurityHandlingAdminOut,
    SecurityHandlingIn,
    SecurityHandlingPublicOut,
    SecurityHandlingUpdate,
    StatisticAdminOut,
    StatisticIn,
    StatisticPublicOut,
    StatisticUpdate,
)

public = APIRouter(prefix="/site", tags=["site-sections"])
admin = APIRouter(prefix="/admin/site", tags=["admin-site-sections"])

ContentAdminDep = Annotated[
    StaffContext,
    Depends(require_staff(StaffRole.CONTENT_ADMINISTRATOR, StaffRole.SUPER_ADMINISTRATOR)),
]
SettingsDep = Annotated[Settings, Depends(get_settings)]

_ERR: dict[int | str, dict[str, Any]] = {
    401: {"model": ErrorResponse},
    403: {"model": ErrorResponse},
    404: {"model": ErrorResponse},
    409: {"model": ErrorResponse},
    422: {"model": ErrorResponse},
}
_PUB_ERR: dict[int | str, dict[str, Any]] = {404: {"model": ErrorResponse}}


def _http_cache(response: Response) -> None:
    response.headers["Cache-Control"] = "public, max-age=300"


def _patch_data(payload: BaseModel, required_fields: frozenset[str]) -> dict[str, Any]:
    data = payload.model_dump(mode="json", exclude_unset=True)
    for field in required_fields:
        if field in data and data[field] is None:
            raise AppError(f"{field} cannot be null", status_code=422, code="VALIDATION_ERROR")
    return data


def _cert_doc(c: CertificationCompliance) -> CertificationDocumentOut | None:
    if not c.document_key:
        return None
    return CertificationDocumentOut(
        filename=c.document_filename or "certificate",
        content_type=c.document_content_type,
        size=c.document_size,
        download_url=f"/api/v1/site/certifications/{c.slug}/document",
    )


def _cert_public(c: CertificationCompliance) -> CertificationPublicOut:
    out = CertificationPublicOut.model_validate(c)
    out.document = _cert_doc(c)
    return out


def _cert_admin(c: CertificationCompliance) -> CertificationAdminOut:
    out = CertificationAdminOut.model_validate(c)
    out.document = _cert_doc(c)
    return out


def _case_study_public(r: CaseStudy) -> CaseStudyPublicOut:
    out = CaseStudyPublicOut.model_validate(r)
    if out.is_client_anonymized:
        out.client_name = None
    return out


# ==================================================================
# 1. AVAILABLE PROJECTS
# ==================================================================
_PROJECT_REQ = frozenset(
    {"slug", "title", "category", "description", "is_featured", "display_order"}
)


@public.get(
    "/available-projects",
    response_model=ApiResponse[list[AvailableProjectPublicOut]],
    summary="List published available projects",
)
@cached_read(
    NS_PUBLIC_SITE,
    "cache_public_content_ttl_seconds",
    ApiResponse[list[AvailableProjectPublicOut]],
)
def list_public_available_projects(
    request: Request,
    response: Response,
    db: DbSession,
    page: PageDep,
    category: Annotated[str | None, Query(max_length=80)] = None,
    featured_only: bool = False,
    q: Annotated[str | None, Query(max_length=100)] = None,
) -> ApiResponse[list[AvailableProjectPublicOut]]:
    _http_cache(response)
    rows, total = service.list_items(
        db,
        AvailableProject,
        page.page_size,
        page.offset,
        status=SectionStatus.PUBLISHED,
        category=category,
        featured_only=featured_only,
        q=q,
        search_cols=(
            AvailableProject.title,
            AvailableProject.summary,
            AvailableProject.description,
        ),
    )
    return ok(
        [AvailableProjectPublicOut.model_validate(r) for r in rows], meta=page_meta(page, total)
    )


@public.get(
    "/available-projects/{slug}",
    response_model=ApiResponse[AvailableProjectPublicOut],
    responses=_PUB_ERR,
    summary="Get a published available project by slug",
)
@cached_read(
    NS_PUBLIC_SITE,
    "cache_public_content_ttl_seconds",
    ApiResponse[AvailableProjectPublicOut],
)
def get_public_available_project(
    slug: str, request: Request, response: Response, db: DbSession
) -> ApiResponse[AvailableProjectPublicOut]:
    _http_cache(response)
    row = service.get_published_by_slug(db, AvailableProject, slug, "Available project")
    return ok(AvailableProjectPublicOut.model_validate(row))


@admin.post(
    "/available-projects",
    status_code=201,
    response_model=ApiResponse[AvailableProjectAdminOut],
    responses=_ERR,
    summary="Create an available project (draft)",
)
def create_available_project(
    payload: AvailableProjectIn, staff: ContentAdminDep, db: DbSession
) -> ApiResponse[AvailableProjectAdminOut]:
    row = service.create_item(
        db,
        AvailableProject,
        staff,
        payload.model_dump(mode="json"),
        record_type="site_available_project",
    )
    return ok(AvailableProjectAdminOut.model_validate(row))


@admin.get(
    "/available-projects",
    response_model=ApiResponse[list[AvailableProjectAdminOut]],
    responses=_ERR,
)
def list_admin_available_projects(
    staff: ContentAdminDep,
    db: DbSession,
    page: PageDep,
    status: SectionStatus | None = None,
    category: Annotated[str | None, Query(max_length=80)] = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
) -> ApiResponse[list[AvailableProjectAdminOut]]:
    rows, total = service.list_items(
        db,
        AvailableProject,
        page.page_size,
        page.offset,
        status=status,
        category=category,
        q=q,
        search_cols=(
            AvailableProject.title,
            AvailableProject.summary,
            AvailableProject.description,
        ),
    )
    return ok(
        [AvailableProjectAdminOut.model_validate(r) for r in rows], meta=page_meta(page, total)
    )


@admin.post(
    "/available-projects/reorder",
    response_model=ApiResponse[list[AvailableProjectAdminOut]],
    responses=_ERR,
)
def reorder_available_projects(
    payload: ReorderIn, staff: ContentAdminDep, db: DbSession
) -> ApiResponse[list[AvailableProjectAdminOut]]:
    rows = service.reorder_items(
        db,
        AvailableProject,
        staff,
        payload.ordered_ids,
        record_type="site_available_project",
        label="Available project",
    )
    return ok([AvailableProjectAdminOut.model_validate(r) for r in rows])


@admin.get(
    "/available-projects/{item_id}",
    response_model=ApiResponse[AvailableProjectAdminOut],
    responses=_ERR,
)
def get_admin_available_project(
    item_id: uuid.UUID, staff: ContentAdminDep, db: DbSession
) -> ApiResponse[AvailableProjectAdminOut]:
    row = service.get_item(db, AvailableProject, item_id, "Available project")
    return ok(AvailableProjectAdminOut.model_validate(row))


@admin.patch(
    "/available-projects/{item_id}",
    response_model=ApiResponse[AvailableProjectAdminOut],
    responses=_ERR,
)
def update_available_project(
    item_id: uuid.UUID, payload: AvailableProjectUpdate, staff: ContentAdminDep, db: DbSession
) -> ApiResponse[AvailableProjectAdminOut]:
    row = service.update_item(
        db,
        AvailableProject,
        staff,
        item_id,
        _patch_data(payload, _PROJECT_REQ),
        record_type="site_available_project",
        label="Available project",
    )
    return ok(AvailableProjectAdminOut.model_validate(row))


@admin.post(
    "/available-projects/{item_id}/publish",
    response_model=ApiResponse[AvailableProjectAdminOut],
    responses=_ERR,
)
def publish_available_project(
    item_id: uuid.UUID, staff: ContentAdminDep, db: DbSession
) -> ApiResponse[AvailableProjectAdminOut]:
    row = service.publish_item(
        db,
        AvailableProject,
        staff,
        item_id,
        record_type="site_available_project",
        label="Available project",
    )
    return ok(AvailableProjectAdminOut.model_validate(row))


@admin.post(
    "/available-projects/{item_id}/unpublish",
    response_model=ApiResponse[AvailableProjectAdminOut],
    responses=_ERR,
)
def unpublish_available_project(
    item_id: uuid.UUID, staff: ContentAdminDep, db: DbSession
) -> ApiResponse[AvailableProjectAdminOut]:
    row = service.unpublish_item(
        db,
        AvailableProject,
        staff,
        item_id,
        record_type="site_available_project",
        label="Available project",
    )
    return ok(AvailableProjectAdminOut.model_validate(row))


@admin.delete(
    "/available-projects/{item_id}",
    response_model=ApiResponse[dict[str, str]],
    responses=_ERR,
)
def delete_available_project(
    item_id: uuid.UUID, staff: ContentAdminDep, db: DbSession
) -> ApiResponse[dict[str, str]]:
    service.delete_item(
        db,
        AvailableProject,
        staff,
        item_id,
        record_type="site_available_project",
        label="Available project",
    )
    return ok({"deleted": str(item_id)})


# ==================================================================
# 2. CERTIFICATIONS & COMPLIANCE
# ==================================================================
_CERT_REQ = frozenset({"slug", "name", "issuing_body", "display_order"})


@public.get(
    "/certifications",
    response_model=ApiResponse[list[CertificationPublicOut]],
    summary="List published certifications & compliance items",
)
@cached_read(
    NS_PUBLIC_SITE,
    "cache_public_content_ttl_seconds",
    ApiResponse[list[CertificationPublicOut]],
)
def list_public_certifications(
    request: Request,
    response: Response,
    db: DbSession,
    page: PageDep,
    category: Annotated[str | None, Query(max_length=80)] = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
) -> ApiResponse[list[CertificationPublicOut]]:
    _http_cache(response)
    rows, total = service.list_items(
        db,
        CertificationCompliance,
        page.page_size,
        page.offset,
        status=SectionStatus.PUBLISHED,
        category=category,
        q=q,
        search_cols=(
            CertificationCompliance.name,
            CertificationCompliance.code,
            CertificationCompliance.issuing_body,
        ),
    )
    return ok([_cert_public(r) for r in rows], meta=page_meta(page, total))


@public.get(
    "/certifications/{slug}",
    response_model=ApiResponse[CertificationPublicOut],
    responses=_PUB_ERR,
    summary="Get a published certification by slug",
)
@cached_read(
    NS_PUBLIC_SITE,
    "cache_public_content_ttl_seconds",
    ApiResponse[CertificationPublicOut],
)
def get_public_certification(
    slug: str, request: Request, response: Response, db: DbSession
) -> ApiResponse[CertificationPublicOut]:
    _http_cache(response)
    row = service.get_published_by_slug(db, CertificationCompliance, slug, "Certification")
    return ok(_cert_public(row))


@public.get(
    "/certifications/{slug}/document",
    responses={**_PUB_ERR, 200: {"content": {"application/octet-stream": {}}}},
    dependencies=[Depends(rate_limit("content-download", 3))],
    summary="Download the attached certificate document of a published certification",
)
def download_public_certification_document(slug: str, request: Request, db: DbSession) -> Response:
    data, cert = service.read_certification_document(db, request.app.state.storage, slug)
    safe_name = (cert.document_filename or "certificate").replace('"', "")
    return Response(
        content=data,
        media_type=cert.document_content_type or "application/octet-stream",
        headers={
            "Content-Disposition": f'attachment; filename="{safe_name}"',
            "Cache-Control": "public, max-age=300",
            "X-Content-Type-Options": "nosniff",
        },
    )


@admin.post(
    "/certifications",
    status_code=201,
    response_model=ApiResponse[CertificationAdminOut],
    responses=_ERR,
)
def create_certification(
    payload: CertificationIn, staff: ContentAdminDep, db: DbSession
) -> ApiResponse[CertificationAdminOut]:
    row = service.create_item(
        db,
        CertificationCompliance,
        staff,
        payload.model_dump(mode="json"),
        record_type="site_certification",
    )
    return ok(_cert_admin(row))


@admin.get(
    "/certifications",
    response_model=ApiResponse[list[CertificationAdminOut]],
    responses=_ERR,
)
def list_admin_certifications(
    staff: ContentAdminDep,
    db: DbSession,
    page: PageDep,
    status: SectionStatus | None = None,
    category: Annotated[str | None, Query(max_length=80)] = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
) -> ApiResponse[list[CertificationAdminOut]]:
    rows, total = service.list_items(
        db,
        CertificationCompliance,
        page.page_size,
        page.offset,
        status=status,
        category=category,
        q=q,
        search_cols=(
            CertificationCompliance.name,
            CertificationCompliance.code,
            CertificationCompliance.issuing_body,
        ),
    )
    return ok([_cert_admin(r) for r in rows], meta=page_meta(page, total))


@admin.post(
    "/certifications/reorder",
    response_model=ApiResponse[list[CertificationAdminOut]],
    responses=_ERR,
)
def reorder_certifications(
    payload: ReorderIn, staff: ContentAdminDep, db: DbSession
) -> ApiResponse[list[CertificationAdminOut]]:
    rows = service.reorder_items(
        db,
        CertificationCompliance,
        staff,
        payload.ordered_ids,
        record_type="site_certification",
        label="Certification",
    )
    return ok([_cert_admin(r) for r in rows])


@admin.get(
    "/certifications/{item_id}",
    response_model=ApiResponse[CertificationAdminOut],
    responses=_ERR,
)
def get_admin_certification(
    item_id: uuid.UUID, staff: ContentAdminDep, db: DbSession
) -> ApiResponse[CertificationAdminOut]:
    row = service.get_item(db, CertificationCompliance, item_id, "Certification")
    return ok(_cert_admin(row))


@admin.patch(
    "/certifications/{item_id}",
    response_model=ApiResponse[CertificationAdminOut],
    responses=_ERR,
)
def update_certification(
    item_id: uuid.UUID, payload: CertificationUpdate, staff: ContentAdminDep, db: DbSession
) -> ApiResponse[CertificationAdminOut]:
    row = service.update_item(
        db,
        CertificationCompliance,
        staff,
        item_id,
        _patch_data(payload, _CERT_REQ),
        record_type="site_certification",
        label="Certification",
    )
    return ok(_cert_admin(row))


@admin.post(
    "/certifications/{item_id}/document",
    response_model=ApiResponse[CertificationAdminOut],
    responses={**_ERR, 413: {"model": ErrorResponse}, 415: {"model": ErrorResponse}},
    summary="Upload or replace a certification document (PDF, PNG, JPG, DOCX, XLSX; max 10 MB)",
)
def upload_certification_document(
    item_id: uuid.UUID,
    request: Request,
    staff: ContentAdminDep,
    db: DbSession,
    settings: SettingsDep,
    file: Annotated[UploadFile, File()],
) -> ApiResponse[CertificationAdminOut]:
    row = service.set_certification_document(
        db, request.app.state.storage, settings, staff, item_id, file
    )
    return ok(_cert_admin(row))


@admin.delete(
    "/certifications/{item_id}/document",
    response_model=ApiResponse[CertificationAdminOut],
    responses=_ERR,
    summary="Remove the attached document from a certification",
)
def delete_certification_document(
    item_id: uuid.UUID, staff: ContentAdminDep, db: DbSession
) -> ApiResponse[CertificationAdminOut]:
    row = service.remove_certification_document(db, staff, item_id)
    return ok(_cert_admin(row))


@admin.post(
    "/certifications/{item_id}/publish",
    response_model=ApiResponse[CertificationAdminOut],
    responses=_ERR,
)
def publish_certification(
    item_id: uuid.UUID, staff: ContentAdminDep, db: DbSession
) -> ApiResponse[CertificationAdminOut]:
    row = service.publish_item(
        db,
        CertificationCompliance,
        staff,
        item_id,
        record_type="site_certification",
        label="Certification",
    )
    return ok(_cert_admin(row))


@admin.post(
    "/certifications/{item_id}/unpublish",
    response_model=ApiResponse[CertificationAdminOut],
    responses=_ERR,
)
def unpublish_certification(
    item_id: uuid.UUID, staff: ContentAdminDep, db: DbSession
) -> ApiResponse[CertificationAdminOut]:
    row = service.unpublish_item(
        db,
        CertificationCompliance,
        staff,
        item_id,
        record_type="site_certification",
        label="Certification",
    )
    return ok(_cert_admin(row))


@admin.delete(
    "/certifications/{item_id}",
    response_model=ApiResponse[dict[str, str]],
    responses=_ERR,
)
def delete_certification(
    item_id: uuid.UUID, staff: ContentAdminDep, db: DbSession
) -> ApiResponse[dict[str, str]]:
    service.delete_item(
        db,
        CertificationCompliance,
        staff,
        item_id,
        record_type="site_certification",
        label="Certification",
    )
    return ok({"deleted": str(item_id)})


# ==================================================================
# 3. COMPANY STATISTICS
# ==================================================================
_STAT_REQ = frozenset({"key", "label", "value", "display_order"})


@public.get(
    "/statistics",
    response_model=ApiResponse[list[StatisticPublicOut]],
    summary="List published company statistics",
)
@cached_read(
    NS_PUBLIC_SITE,
    "cache_public_content_ttl_seconds",
    ApiResponse[list[StatisticPublicOut]],
)
def list_public_statistics(
    request: Request,
    response: Response,
    db: DbSession,
    page: PageDep,
    category: Annotated[str | None, Query(max_length=80)] = None,
) -> ApiResponse[list[StatisticPublicOut]]:
    _http_cache(response)
    rows, total = service.list_items(
        db,
        CompanyStatistic,
        page.page_size,
        page.offset,
        status=SectionStatus.PUBLISHED,
        category=category,
    )
    return ok([StatisticPublicOut.model_validate(r) for r in rows], meta=page_meta(page, total))


@admin.post(
    "/statistics",
    status_code=201,
    response_model=ApiResponse[StatisticAdminOut],
    responses=_ERR,
)
def create_statistic(
    payload: StatisticIn, staff: ContentAdminDep, db: DbSession
) -> ApiResponse[StatisticAdminOut]:
    row = service.create_item(
        db,
        CompanyStatistic,
        staff,
        payload.model_dump(mode="json"),
        record_type="site_statistic",
    )
    return ok(StatisticAdminOut.model_validate(row))


@admin.get(
    "/statistics",
    response_model=ApiResponse[list[StatisticAdminOut]],
    responses=_ERR,
)
def list_admin_statistics(
    staff: ContentAdminDep,
    db: DbSession,
    page: PageDep,
    status: SectionStatus | None = None,
    category: Annotated[str | None, Query(max_length=80)] = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
) -> ApiResponse[list[StatisticAdminOut]]:
    rows, total = service.list_items(
        db,
        CompanyStatistic,
        page.page_size,
        page.offset,
        status=status,
        category=category,
        q=q,
        search_cols=(CompanyStatistic.label, CompanyStatistic.key, CompanyStatistic.description),
    )
    return ok([StatisticAdminOut.model_validate(r) for r in rows], meta=page_meta(page, total))


@admin.post(
    "/statistics/reorder",
    response_model=ApiResponse[list[StatisticAdminOut]],
    responses=_ERR,
)
def reorder_statistics(
    payload: ReorderIn, staff: ContentAdminDep, db: DbSession
) -> ApiResponse[list[StatisticAdminOut]]:
    rows = service.reorder_items(
        db,
        CompanyStatistic,
        staff,
        payload.ordered_ids,
        record_type="site_statistic",
        label="Statistic",
    )
    return ok([StatisticAdminOut.model_validate(r) for r in rows])


@admin.get(
    "/statistics/{item_id}",
    response_model=ApiResponse[StatisticAdminOut],
    responses=_ERR,
)
def get_admin_statistic(
    item_id: uuid.UUID, staff: ContentAdminDep, db: DbSession
) -> ApiResponse[StatisticAdminOut]:
    row = service.get_item(db, CompanyStatistic, item_id, "Statistic")
    return ok(StatisticAdminOut.model_validate(row))


@admin.patch(
    "/statistics/{item_id}",
    response_model=ApiResponse[StatisticAdminOut],
    responses=_ERR,
)
def update_statistic(
    item_id: uuid.UUID, payload: StatisticUpdate, staff: ContentAdminDep, db: DbSession
) -> ApiResponse[StatisticAdminOut]:
    row = service.update_item(
        db,
        CompanyStatistic,
        staff,
        item_id,
        _patch_data(payload, _STAT_REQ),
        record_type="site_statistic",
        label="Statistic",
    )
    return ok(StatisticAdminOut.model_validate(row))


@admin.post(
    "/statistics/{item_id}/publish",
    response_model=ApiResponse[StatisticAdminOut],
    responses=_ERR,
)
def publish_statistic(
    item_id: uuid.UUID, staff: ContentAdminDep, db: DbSession
) -> ApiResponse[StatisticAdminOut]:
    row = service.publish_item(
        db, CompanyStatistic, staff, item_id, record_type="site_statistic", label="Statistic"
    )
    return ok(StatisticAdminOut.model_validate(row))


@admin.post(
    "/statistics/{item_id}/unpublish",
    response_model=ApiResponse[StatisticAdminOut],
    responses=_ERR,
)
def unpublish_statistic(
    item_id: uuid.UUID, staff: ContentAdminDep, db: DbSession
) -> ApiResponse[StatisticAdminOut]:
    row = service.unpublish_item(
        db, CompanyStatistic, staff, item_id, record_type="site_statistic", label="Statistic"
    )
    return ok(StatisticAdminOut.model_validate(row))


@admin.delete(
    "/statistics/{item_id}",
    response_model=ApiResponse[dict[str, str]],
    responses=_ERR,
)
def delete_statistic(
    item_id: uuid.UUID, staff: ContentAdminDep, db: DbSession
) -> ApiResponse[dict[str, str]]:
    service.delete_item(
        db, CompanyStatistic, staff, item_id, record_type="site_statistic", label="Statistic"
    )
    return ok({"deleted": str(item_id)})


# ==================================================================
# 4. CASE STUDIES / PROJECT SUCCESS STORIES
# ==================================================================
_CASE_REQ = frozenset(
    {
        "slug",
        "title",
        "challenge",
        "solution",
        "outcome",
        "is_client_anonymized",
        "is_featured",
        "display_order",
    }
)


@public.get(
    "/case-studies",
    response_model=ApiResponse[list[CaseStudyPublicOut]],
    summary="List published case studies",
)
@cached_read(
    NS_PUBLIC_SITE,
    "cache_public_content_ttl_seconds",
    ApiResponse[list[CaseStudyPublicOut]],
)
def list_public_case_studies(
    request: Request,
    response: Response,
    db: DbSession,
    page: PageDep,
    category: Annotated[str | None, Query(max_length=80)] = None,
    featured_only: bool = False,
    q: Annotated[str | None, Query(max_length=100)] = None,
) -> ApiResponse[list[CaseStudyPublicOut]]:
    _http_cache(response)
    rows, total = service.list_items(
        db,
        CaseStudy,
        page.page_size,
        page.offset,
        status=SectionStatus.PUBLISHED,
        category=category,
        featured_only=featured_only,
        q=q,
        search_cols=(CaseStudy.title, CaseStudy.summary, CaseStudy.industry),
    )
    return ok([_case_study_public(r) for r in rows], meta=page_meta(page, total))


@public.get(
    "/case-studies/{slug}",
    response_model=ApiResponse[CaseStudyPublicOut],
    responses=_PUB_ERR,
    summary="Get a published case study by slug",
)
@cached_read(
    NS_PUBLIC_SITE,
    "cache_public_content_ttl_seconds",
    ApiResponse[CaseStudyPublicOut],
)
def get_public_case_study(
    slug: str, request: Request, response: Response, db: DbSession
) -> ApiResponse[CaseStudyPublicOut]:
    _http_cache(response)
    row = service.get_published_by_slug(db, CaseStudy, slug, "Case study")
    return ok(_case_study_public(row))


@admin.post(
    "/case-studies",
    status_code=201,
    response_model=ApiResponse[CaseStudyAdminOut],
    responses=_ERR,
)
def create_case_study(
    payload: CaseStudyIn, staff: ContentAdminDep, db: DbSession
) -> ApiResponse[CaseStudyAdminOut]:
    row = service.create_item(
        db, CaseStudy, staff, payload.model_dump(mode="json"), record_type="site_case_study"
    )
    return ok(CaseStudyAdminOut.model_validate(row))


@admin.get(
    "/case-studies",
    response_model=ApiResponse[list[CaseStudyAdminOut]],
    responses=_ERR,
)
def list_admin_case_studies(
    staff: ContentAdminDep,
    db: DbSession,
    page: PageDep,
    status: SectionStatus | None = None,
    category: Annotated[str | None, Query(max_length=80)] = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
) -> ApiResponse[list[CaseStudyAdminOut]]:
    rows, total = service.list_items(
        db,
        CaseStudy,
        page.page_size,
        page.offset,
        status=status,
        category=category,
        q=q,
        search_cols=(CaseStudy.title, CaseStudy.summary, CaseStudy.industry),
    )
    return ok([CaseStudyAdminOut.model_validate(r) for r in rows], meta=page_meta(page, total))


@admin.post(
    "/case-studies/reorder",
    response_model=ApiResponse[list[CaseStudyAdminOut]],
    responses=_ERR,
)
def reorder_case_studies(
    payload: ReorderIn, staff: ContentAdminDep, db: DbSession
) -> ApiResponse[list[CaseStudyAdminOut]]:
    rows = service.reorder_items(
        db, CaseStudy, staff, payload.ordered_ids, record_type="site_case_study", label="Case study"
    )
    return ok([CaseStudyAdminOut.model_validate(r) for r in rows])


@admin.get(
    "/case-studies/{item_id}",
    response_model=ApiResponse[CaseStudyAdminOut],
    responses=_ERR,
)
def get_admin_case_study(
    item_id: uuid.UUID, staff: ContentAdminDep, db: DbSession
) -> ApiResponse[CaseStudyAdminOut]:
    row = service.get_item(db, CaseStudy, item_id, "Case study")
    return ok(CaseStudyAdminOut.model_validate(row))


@admin.patch(
    "/case-studies/{item_id}",
    response_model=ApiResponse[CaseStudyAdminOut],
    responses=_ERR,
)
def update_case_study(
    item_id: uuid.UUID, payload: CaseStudyUpdate, staff: ContentAdminDep, db: DbSession
) -> ApiResponse[CaseStudyAdminOut]:
    row = service.update_item(
        db,
        CaseStudy,
        staff,
        item_id,
        _patch_data(payload, _CASE_REQ),
        record_type="site_case_study",
        label="Case study",
    )
    return ok(CaseStudyAdminOut.model_validate(row))


@admin.post(
    "/case-studies/{item_id}/publish",
    response_model=ApiResponse[CaseStudyAdminOut],
    responses=_ERR,
)
def publish_case_study(
    item_id: uuid.UUID, staff: ContentAdminDep, db: DbSession
) -> ApiResponse[CaseStudyAdminOut]:
    row = service.publish_item(
        db, CaseStudy, staff, item_id, record_type="site_case_study", label="Case study"
    )
    return ok(CaseStudyAdminOut.model_validate(row))


@admin.post(
    "/case-studies/{item_id}/unpublish",
    response_model=ApiResponse[CaseStudyAdminOut],
    responses=_ERR,
)
def unpublish_case_study(
    item_id: uuid.UUID, staff: ContentAdminDep, db: DbSession
) -> ApiResponse[CaseStudyAdminOut]:
    row = service.unpublish_item(
        db, CaseStudy, staff, item_id, record_type="site_case_study", label="Case study"
    )
    return ok(CaseStudyAdminOut.model_validate(row))


@admin.delete(
    "/case-studies/{item_id}",
    response_model=ApiResponse[dict[str, str]],
    responses=_ERR,
)
def delete_case_study(
    item_id: uuid.UUID, staff: ContentAdminDep, db: DbSession
) -> ApiResponse[dict[str, str]]:
    service.delete_item(
        db, CaseStudy, staff, item_id, record_type="site_case_study", label="Case study"
    )
    return ok({"deleted": str(item_id)})


# ==================================================================
# 5A. LEADERSHIP TEAM
# ==================================================================
_LEADER_REQ = frozenset({"slug", "full_name", "role_title", "bio", "is_featured", "display_order"})


@public.get(
    "/leadership",
    response_model=ApiResponse[list[LeadershipMemberPublicOut]],
    summary="List published leadership team members",
)
@cached_read(
    NS_PUBLIC_SITE,
    "cache_public_content_ttl_seconds",
    ApiResponse[list[LeadershipMemberPublicOut]],
)
def list_public_leadership(
    request: Request,
    response: Response,
    db: DbSession,
    page: PageDep,
    featured_only: bool = False,
    q: Annotated[str | None, Query(max_length=100)] = None,
) -> ApiResponse[list[LeadershipMemberPublicOut]]:
    _http_cache(response)
    rows, total = service.list_items(
        db,
        LeadershipMember,
        page.page_size,
        page.offset,
        status=SectionStatus.PUBLISHED,
        featured_only=featured_only,
        q=q,
        search_cols=(
            LeadershipMember.full_name,
            LeadershipMember.role_title,
            LeadershipMember.department,
        ),
    )
    return ok(
        [LeadershipMemberPublicOut.model_validate(r) for r in rows], meta=page_meta(page, total)
    )


@public.get(
    "/leadership/{slug}",
    response_model=ApiResponse[LeadershipMemberPublicOut],
    responses=_PUB_ERR,
    summary="Get a published leadership member by slug",
)
@cached_read(
    NS_PUBLIC_SITE,
    "cache_public_content_ttl_seconds",
    ApiResponse[LeadershipMemberPublicOut],
)
def get_public_leadership_member(
    slug: str, request: Request, response: Response, db: DbSession
) -> ApiResponse[LeadershipMemberPublicOut]:
    _http_cache(response)
    row = service.get_published_by_slug(db, LeadershipMember, slug, "Leadership member")
    return ok(LeadershipMemberPublicOut.model_validate(row))


@admin.post(
    "/leadership",
    status_code=201,
    response_model=ApiResponse[LeadershipMemberAdminOut],
    responses=_ERR,
)
def create_leadership_member(
    payload: LeadershipMemberIn, staff: ContentAdminDep, db: DbSession
) -> ApiResponse[LeadershipMemberAdminOut]:
    row = service.create_item(
        db, LeadershipMember, staff, payload.model_dump(mode="json"), record_type="site_leadership"
    )
    return ok(LeadershipMemberAdminOut.model_validate(row))


@admin.get(
    "/leadership",
    response_model=ApiResponse[list[LeadershipMemberAdminOut]],
    responses=_ERR,
)
def list_admin_leadership(
    staff: ContentAdminDep,
    db: DbSession,
    page: PageDep,
    status: SectionStatus | None = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
) -> ApiResponse[list[LeadershipMemberAdminOut]]:
    rows, total = service.list_items(
        db,
        LeadershipMember,
        page.page_size,
        page.offset,
        status=status,
        q=q,
        search_cols=(
            LeadershipMember.full_name,
            LeadershipMember.role_title,
            LeadershipMember.department,
        ),
    )
    return ok(
        [LeadershipMemberAdminOut.model_validate(r) for r in rows], meta=page_meta(page, total)
    )


@admin.post(
    "/leadership/reorder",
    response_model=ApiResponse[list[LeadershipMemberAdminOut]],
    responses=_ERR,
)
def reorder_leadership(
    payload: ReorderIn, staff: ContentAdminDep, db: DbSession
) -> ApiResponse[list[LeadershipMemberAdminOut]]:
    rows = service.reorder_items(
        db,
        LeadershipMember,
        staff,
        payload.ordered_ids,
        record_type="site_leadership",
        label="Leadership member",
    )
    return ok([LeadershipMemberAdminOut.model_validate(r) for r in rows])


@admin.get(
    "/leadership/{item_id}",
    response_model=ApiResponse[LeadershipMemberAdminOut],
    responses=_ERR,
)
def get_admin_leadership_member(
    item_id: uuid.UUID, staff: ContentAdminDep, db: DbSession
) -> ApiResponse[LeadershipMemberAdminOut]:
    row = service.get_item(db, LeadershipMember, item_id, "Leadership member")
    return ok(LeadershipMemberAdminOut.model_validate(row))


@admin.patch(
    "/leadership/{item_id}",
    response_model=ApiResponse[LeadershipMemberAdminOut],
    responses=_ERR,
)
def update_leadership_member(
    item_id: uuid.UUID, payload: LeadershipMemberUpdate, staff: ContentAdminDep, db: DbSession
) -> ApiResponse[LeadershipMemberAdminOut]:
    row = service.update_item(
        db,
        LeadershipMember,
        staff,
        item_id,
        _patch_data(payload, _LEADER_REQ),
        record_type="site_leadership",
        label="Leadership member",
    )
    return ok(LeadershipMemberAdminOut.model_validate(row))


@admin.post(
    "/leadership/{item_id}/publish",
    response_model=ApiResponse[LeadershipMemberAdminOut],
    responses=_ERR,
)
def publish_leadership_member(
    item_id: uuid.UUID, staff: ContentAdminDep, db: DbSession
) -> ApiResponse[LeadershipMemberAdminOut]:
    row = service.publish_item(
        db,
        LeadershipMember,
        staff,
        item_id,
        record_type="site_leadership",
        label="Leadership member",
    )
    return ok(LeadershipMemberAdminOut.model_validate(row))


@admin.post(
    "/leadership/{item_id}/unpublish",
    response_model=ApiResponse[LeadershipMemberAdminOut],
    responses=_ERR,
)
def unpublish_leadership_member(
    item_id: uuid.UUID, staff: ContentAdminDep, db: DbSession
) -> ApiResponse[LeadershipMemberAdminOut]:
    row = service.unpublish_item(
        db,
        LeadershipMember,
        staff,
        item_id,
        record_type="site_leadership",
        label="Leadership member",
    )
    return ok(LeadershipMemberAdminOut.model_validate(row))


@admin.delete(
    "/leadership/{item_id}",
    response_model=ApiResponse[dict[str, str]],
    responses=_ERR,
)
def delete_leadership_member(
    item_id: uuid.UUID, staff: ContentAdminDep, db: DbSession
) -> ApiResponse[dict[str, str]]:
    service.delete_item(
        db,
        LeadershipMember,
        staff,
        item_id,
        record_type="site_leadership",
        label="Leadership member",
    )
    return ok({"deleted": str(item_id)})


# ==================================================================
# 5B. COMPANY INFORMATION (SINGLETON)
# ==================================================================
@public.get(
    "/company-info",
    response_model=ApiResponse[CompanyInfoPublicOut],
    responses=_PUB_ERR,
    summary="Get published company information",
)
@cached_read(
    NS_PUBLIC_SITE,
    "cache_public_content_ttl_seconds",
    ApiResponse[CompanyInfoPublicOut],
)
def get_public_company_info(
    request: Request, response: Response, db: DbSession
) -> ApiResponse[CompanyInfoPublicOut]:
    _http_cache(response)
    row = service.get_company_info_public(db)
    return ok(CompanyInfoPublicOut.model_validate(row))


@admin.get(
    "/company-info",
    response_model=ApiResponse[CompanyInfoAdminOut | None],
    responses=_ERR,
)
def get_admin_company_info(
    staff: ContentAdminDep, db: DbSession
) -> ApiResponse[CompanyInfoAdminOut | None]:
    row = service.get_company_info_admin(db)
    return ok(CompanyInfoAdminOut.model_validate(row) if row is not None else None)


@admin.put(
    "/company-info",
    response_model=ApiResponse[CompanyInfoAdminOut],
    responses=_ERR,
    summary="Create or update company information",
)
def upsert_company_info(
    payload: CompanyInfoUpsertIn, staff: ContentAdminDep, db: DbSession
) -> ApiResponse[CompanyInfoAdminOut]:
    row = service.upsert_company_info(db, staff, payload.model_dump(mode="json"))
    return ok(CompanyInfoAdminOut.model_validate(row))


@admin.post(
    "/company-info/publish",
    response_model=ApiResponse[CompanyInfoAdminOut],
    responses=_ERR,
)
def publish_company_info(staff: ContentAdminDep, db: DbSession) -> ApiResponse[CompanyInfoAdminOut]:
    return ok(CompanyInfoAdminOut.model_validate(service.publish_company_info(db, staff)))


@admin.post(
    "/company-info/unpublish",
    response_model=ApiResponse[CompanyInfoAdminOut],
    responses=_ERR,
)
def unpublish_company_info(
    staff: ContentAdminDep, db: DbSession
) -> ApiResponse[CompanyInfoAdminOut]:
    return ok(CompanyInfoAdminOut.model_validate(service.unpublish_company_info(db, staff)))


# ==================================================================
# 6. SECURITY & DATA HANDLING
# ==================================================================
_SEC_REQ = frozenset({"slug", "title", "description", "display_order"})


@public.get(
    "/security",
    response_model=ApiResponse[list[SecurityHandlingPublicOut]],
    summary="List published security & data handling practices",
)
@cached_read(
    NS_PUBLIC_SITE,
    "cache_public_content_ttl_seconds",
    ApiResponse[list[SecurityHandlingPublicOut]],
)
def list_public_security_items(
    request: Request,
    response: Response,
    db: DbSession,
    page: PageDep,
    category: Annotated[str | None, Query(max_length=80)] = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
) -> ApiResponse[list[SecurityHandlingPublicOut]]:
    _http_cache(response)
    rows, total = service.list_items(
        db,
        SecurityHandlingItem,
        page.page_size,
        page.offset,
        status=SectionStatus.PUBLISHED,
        category=category,
        q=q,
        search_cols=(
            SecurityHandlingItem.title,
            SecurityHandlingItem.summary,
            SecurityHandlingItem.description,
        ),
    )
    return ok(
        [SecurityHandlingPublicOut.model_validate(r) for r in rows], meta=page_meta(page, total)
    )


@public.get(
    "/security/{slug}",
    response_model=ApiResponse[SecurityHandlingPublicOut],
    responses=_PUB_ERR,
    summary="Get a published security & data handling item by slug",
)
@cached_read(
    NS_PUBLIC_SITE,
    "cache_public_content_ttl_seconds",
    ApiResponse[SecurityHandlingPublicOut],
)
def get_public_security_item(
    slug: str, request: Request, response: Response, db: DbSession
) -> ApiResponse[SecurityHandlingPublicOut]:
    _http_cache(response)
    row = service.get_published_by_slug(db, SecurityHandlingItem, slug, "Security item")
    return ok(SecurityHandlingPublicOut.model_validate(row))


@admin.post(
    "/security",
    status_code=201,
    response_model=ApiResponse[SecurityHandlingAdminOut],
    responses=_ERR,
)
def create_security_item(
    payload: SecurityHandlingIn, staff: ContentAdminDep, db: DbSession
) -> ApiResponse[SecurityHandlingAdminOut]:
    row = service.create_item(
        db,
        SecurityHandlingItem,
        staff,
        payload.model_dump(mode="json"),
        record_type="site_security_item",
    )
    return ok(SecurityHandlingAdminOut.model_validate(row))


@admin.get(
    "/security",
    response_model=ApiResponse[list[SecurityHandlingAdminOut]],
    responses=_ERR,
)
def list_admin_security_items(
    staff: ContentAdminDep,
    db: DbSession,
    page: PageDep,
    status: SectionStatus | None = None,
    category: Annotated[str | None, Query(max_length=80)] = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
) -> ApiResponse[list[SecurityHandlingAdminOut]]:
    rows, total = service.list_items(
        db,
        SecurityHandlingItem,
        page.page_size,
        page.offset,
        status=status,
        category=category,
        q=q,
        search_cols=(
            SecurityHandlingItem.title,
            SecurityHandlingItem.summary,
            SecurityHandlingItem.description,
        ),
    )
    return ok(
        [SecurityHandlingAdminOut.model_validate(r) for r in rows], meta=page_meta(page, total)
    )


@admin.post(
    "/security/reorder",
    response_model=ApiResponse[list[SecurityHandlingAdminOut]],
    responses=_ERR,
)
def reorder_security_items(
    payload: ReorderIn, staff: ContentAdminDep, db: DbSession
) -> ApiResponse[list[SecurityHandlingAdminOut]]:
    rows = service.reorder_items(
        db,
        SecurityHandlingItem,
        staff,
        payload.ordered_ids,
        record_type="site_security_item",
        label="Security item",
    )
    return ok([SecurityHandlingAdminOut.model_validate(r) for r in rows])


@admin.get(
    "/security/{item_id}",
    response_model=ApiResponse[SecurityHandlingAdminOut],
    responses=_ERR,
)
def get_admin_security_item(
    item_id: uuid.UUID, staff: ContentAdminDep, db: DbSession
) -> ApiResponse[SecurityHandlingAdminOut]:
    row = service.get_item(db, SecurityHandlingItem, item_id, "Security item")
    return ok(SecurityHandlingAdminOut.model_validate(row))


@admin.patch(
    "/security/{item_id}",
    response_model=ApiResponse[SecurityHandlingAdminOut],
    responses=_ERR,
)
def update_security_item(
    item_id: uuid.UUID, payload: SecurityHandlingUpdate, staff: ContentAdminDep, db: DbSession
) -> ApiResponse[SecurityHandlingAdminOut]:
    row = service.update_item(
        db,
        SecurityHandlingItem,
        staff,
        item_id,
        _patch_data(payload, _SEC_REQ),
        record_type="site_security_item",
        label="Security item",
    )
    return ok(SecurityHandlingAdminOut.model_validate(row))


@admin.post(
    "/security/{item_id}/publish",
    response_model=ApiResponse[SecurityHandlingAdminOut],
    responses=_ERR,
)
def publish_security_item(
    item_id: uuid.UUID, staff: ContentAdminDep, db: DbSession
) -> ApiResponse[SecurityHandlingAdminOut]:
    row = service.publish_item(
        db,
        SecurityHandlingItem,
        staff,
        item_id,
        record_type="site_security_item",
        label="Security item",
    )
    return ok(SecurityHandlingAdminOut.model_validate(row))


@admin.post(
    "/security/{item_id}/unpublish",
    response_model=ApiResponse[SecurityHandlingAdminOut],
    responses=_ERR,
)
def unpublish_security_item(
    item_id: uuid.UUID, staff: ContentAdminDep, db: DbSession
) -> ApiResponse[SecurityHandlingAdminOut]:
    row = service.unpublish_item(
        db,
        SecurityHandlingItem,
        staff,
        item_id,
        record_type="site_security_item",
        label="Security item",
    )
    return ok(SecurityHandlingAdminOut.model_validate(row))


@admin.delete(
    "/security/{item_id}",
    response_model=ApiResponse[dict[str, str]],
    responses=_ERR,
)
def delete_security_item(
    item_id: uuid.UUID, staff: ContentAdminDep, db: DbSession
) -> ApiResponse[dict[str, str]]:
    service.delete_item(
        db,
        SecurityHandlingItem,
        staff,
        item_id,
        record_type="site_security_item",
        label="Security item",
    )
    return ok({"deleted": str(item_id)})
