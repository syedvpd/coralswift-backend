"""API tests for message attachments, claim evidence, project doc upload, and invoice proof."""

from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.modules.auth.constants import StaffRole
from tests.fakes import RecordingEmail
from tests.helpers import bearer, login, make_staff, onboard_partner

PDF = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\n"


def _staff_headers(
    client: TestClient, db: Session, settings: Settings, role: StaffRole
) -> dict[str, str]:
    user = make_staff(db, settings, role)
    return bearer(login(client, user.email)["access_token"])


def test_claim_evidence_upload_and_private_download(
    client: TestClient, db: Session, settings: Settings
) -> None:
    ca = _staff_headers(client, db, settings, StaffRole.CONTENT_ADMINISTRATOR)
    bdm = _staff_headers(client, db, settings, StaffRole.BUSINESS_DEVELOPMENT_MANAGER)

    claim = client.post(
        "/api/v1/admin/content-claims",
        headers=ca,
        json={"claim_text": "99.9% uptime SLA", "category": "company"},
    )
    assert claim.status_code == 201
    cid = claim.json()["data"]["id"]
    assert claim.json()["data"]["has_evidence_file"] is False

    # Unsupported file rejected
    assert (
        client.post(
            f"/api/v1/admin/content-claims/{cid}/evidence",
            headers=ca,
            files={"file": ("bad.exe", b"MZ\x90\x00", "application/octet-stream")},
        ).status_code
        == 415
    )

    # Unauthorized staff rejected
    assert (
        client.post(
            f"/api/v1/admin/content-claims/{cid}/evidence",
            headers=bdm,
            files={"file": ("sla.pdf", PDF, "application/pdf")},
        ).status_code
        == 403
    )

    up = client.post(
        f"/api/v1/admin/content-claims/{cid}/evidence",
        headers=ca,
        files={"file": ("sla-report.pdf", PDF, "application/pdf")},
    )
    assert up.status_code == 200, up.text
    assert up.json()["data"]["evidence_filename"] == "sla-report.pdf"
    assert up.json()["data"]["has_evidence_file"] is True

    dl = client.get(f"/api/v1/admin/content-claims/{cid}/evidence", headers=ca)
    assert dl.status_code == 200
    assert dl.content == PDF
    assert dl.headers["cache-control"] == "private, no-store"


def test_message_attachments_and_one_step_project_document_upload(
    client: TestClient, db: Session, settings: Settings, email: RecordingEmail
) -> None:
    sa = _staff_headers(client, db, settings, StaffRole.SUPER_ADMINISTRATOR)
    partner = onboard_partner(client, db, settings, email, email="collab-attach@example.com")

    # Create and share a project for this organization
    proj = client.post(
        "/api/v1/reviewer/projects",
        headers=sa,
        json={
            "organization_id": str(partner.organization_id),
            "title": "Cloud Migration Brief",
            "category": "it",
            "summary": "Initial scope",
        },
    )
    assert proj.status_code == 201, proj.text
    pid = proj.json()["data"]["id"]
    assert client.post(f"/api/v1/reviewer/projects/{pid}/share", headers=sa).status_code == 200

    # Staff uploads and links a project document in one step
    proj_up = client.post(
        f"/api/v1/reviewer/projects/{pid}/documents/upload",
        headers=sa,
        files={"file": ("project-brief.pdf", PDF, "application/pdf")},
    )
    assert proj_up.status_code == 201, proj_up.text
    linked_docs = proj_up.json()["data"]["documents"]
    assert len(linked_docs) == 1
    brief_doc_id = linked_docs[0]["id"]
    assert (
        client.get(
            f"/api/v1/partner/documents/{brief_doc_id}/download", headers=partner.headers
        ).status_code
        == 200
    )

    # Partner uploads a message attachment and sends a message + information response
    p_up = client.post(
        "/api/v1/partner/messages/attachments",
        headers=partner.headers,
        files={"file": ("partner-note.pdf", PDF, "application/pdf")},
    )
    assert p_up.status_code == 201, p_up.text
    p_doc_id = p_up.json()["data"]["id"]

    msg = client.post(
        "/api/v1/partner/messages",
        headers=partner.headers,
        json={
            "project_id": pid,
            "subject": "Attached proposal",
            "body": "Please find attached.",
            "document_ids": [p_doc_id],
        },
    )
    assert msg.status_code == 201, msg.text
    assert len(msg.json()["data"]["attachments"]) == 1

    info_res = client.post(
        f"/api/v1/partner/projects/{pid}/submit-information",
        headers=partner.headers,
        json={"body": "Supporting doc attached", "document_ids": [p_doc_id]},
    )
    assert info_res.status_code == 200, info_res.text

    # Staff uploads a message attachment and sends to partner; partner can download it
    s_up = client.post(
        "/api/v1/reviewer/partner-messages/attachments",
        headers=sa,
        data={"organization_id": str(partner.organization_id)},
        files={"file": ("staff-reply.pdf", PDF, "application/pdf")},
    )
    assert s_up.status_code == 201, s_up.text
    s_doc_id = s_up.json()["data"]["id"]

    s_msg = client.post(
        "/api/v1/reviewer/partner-messages",
        headers=sa,
        json={
            "organization_id": str(partner.organization_id),
            "project_id": pid,
            "subject": "Feedback",
            "body": "See attached feedback.",
            "document_ids": [s_doc_id],
            "partner_visible": True,
        },
    )
    assert s_msg.status_code == 201, s_msg.text
    dl = client.get(f"/api/v1/partner/documents/{s_doc_id}/download", headers=partner.headers)
    assert dl.status_code == 200
    assert dl.content == PDF


def test_invoice_payment_proof_upload_and_tenant_isolated_download(
    client: TestClient, db: Session, settings: Settings, email: RecordingEmail
) -> None:
    sa = _staff_headers(client, db, settings, StaffRole.SUPER_ADMINISTRATOR)
    fin = _staff_headers(client, db, settings, StaffRole.FINANCE)
    ca = _staff_headers(client, db, settings, StaffRole.CONTENT_ADMINISTRATOR)
    p1 = onboard_partner(client, db, settings, email, email="inv-p1@example.com")
    p2 = onboard_partner(
        client, db, settings, email, email="inv-p2@example.com", org_name="Other Org Pvt Ltd"
    )

    proj = client.post(
        "/api/v1/reviewer/projects",
        headers=sa,
        json={
            "organization_id": str(p1.organization_id),
            "title": "Invoice Project",
            "category": "it",
        },
    )
    assert proj.status_code == 201
    pid = proj.json()["data"]["id"]
    assert client.post(f"/api/v1/reviewer/projects/{pid}/share", headers=sa).status_code == 200

    inv = client.post(
        "/api/v1/partner/invoices",
        headers=p1.headers,
        json={
            "project_id": pid,
            "amount": str(Decimal("1000.00")),
            "tax_amount": str(Decimal("180.00")),
            "currency": "INR",
            "description": "Milestone 1",
        },
    )
    assert inv.status_code == 201, inv.text
    inv_id = inv.json()["data"]["id"]
    assert inv.json()["data"]["has_proof"] is False

    # Non-finance staff cannot upload proof
    assert (
        client.post(
            f"/api/v1/admin/invoices/{inv_id}/proof",
            headers=ca,
            files={"file": ("utr.pdf", PDF, "application/pdf")},
        ).status_code
        == 403
    )

    up = client.post(
        f"/api/v1/admin/invoices/{inv_id}/proof",
        headers=fin,
        files={"file": ("utr-receipt.pdf", PDF, "application/pdf")},
    )
    assert up.status_code == 200, up.text
    assert up.json()["data"]["has_proof"] is True
    assert up.json()["data"]["proof_filename"] == "utr-receipt.pdf"

    # Finance and owning partner can download; other org gets 404
    assert client.get(f"/api/v1/admin/invoices/{inv_id}/proof", headers=fin).content == PDF
    assert client.get(f"/api/v1/partner/invoices/{inv_id}/proof", headers=p1.headers).content == PDF
    assert (
        client.get(f"/api/v1/partner/invoices/{inv_id}/proof", headers=p2.headers).status_code
        == 404
    )
