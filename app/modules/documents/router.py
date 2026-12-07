from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile

from app.common.responses import ApiResponse, ErrorResponse, ok
from app.core.config import Settings, get_settings
from app.core.protection import rate_limit, require_human
from app.database.dependencies import DbSession
from app.modules.documents.constants import EvidenceCategory, UploadPurpose
from app.modules.documents.scan import ScanStatusMixin
from app.modules.documents.service import upload_document

router = APIRouter(prefix="/documents", tags=["documents"])


class DocumentOut(ScanStatusMixin):
    document_id: str
    original_filename: str
    content_type: str
    file_size: int
    checksum_sha256: str
    upload_status: str


@router.post(
    "/upload",
    status_code=201,
    response_model=ApiResponse[DocumentOut],
    dependencies=[Depends(rate_limit("upload", 2)), Depends(require_human)],
    responses={
        403: {"model": ErrorResponse},
        413: {"model": ErrorResponse},
        415: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        429: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
    summary="Upload a supporting document (private storage, quarantined)",
)
def upload(
    request: Request,
    db: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
    file: Annotated[
        UploadFile,
        File(
            description="Allowed: PDF, PNG, JPG/JPEG, DOCX, XLSX (magic-byte verified). Max 10 MB."
        ),
    ],
    purpose: Annotated[UploadPurpose, Form()],
    category: Annotated[EvidenceCategory | None, Form()] = None,
) -> ApiResponse[DocumentOut]:
    """Returns a `document_id` to pass in `document_ids` when submitting an enquiry.
    Allowed types: PDF, PNG, JPG/JPEG, DOCX, XLSX (content-verified). Max 10 MB per file,
    max 12 MB request body. Errors: 403 (`BOT_CHECK_FAILED`), 413 (`FILE_TOO_LARGE` /
    `PAYLOAD_TOO_LARGE`), 415 (`UNSUPPORTED_FILE_TYPE`), 422 (`EMPTY_FILE`),
    429 (`RATE_LIMITED`), 503 (`STORAGE_UNAVAILABLE`).
    Files are stored privately and are never downloadable via the public API."""
    doc = upload_document(
        db, request.app.state.storage, settings, upload=file, purpose=purpose, category=category
    )
    return ok(
        DocumentOut(
            document_id=str(doc.id),
            original_filename=doc.original_filename,
            content_type=doc.content_type,
            file_size=doc.file_size,
            checksum_sha256=doc.checksum,
            upload_status=doc.upload_status.value,
        ),
        "Document uploaded",
    )
