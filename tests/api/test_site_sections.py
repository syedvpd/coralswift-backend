"""API tests for the six dynamic public website sections (/admin/site/* and /site/*)."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.modules.auth.constants import StaffRole
from tests.fakes import RecordingEmail
from tests.helpers import bearer, login, make_staff, onboard_partner

ADM = "/api/v1/admin/site"
PUB = "/api/v1/site"
PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
    "0000000d49444154789c6360000002000001e221bc330000000049454e44ae426082"
)


def _staff_headers(
    client: TestClient, db: Session, settings: Settings, role: StaffRole
) -> dict[str, str]:
    user = make_staff(db, settings, role)
    return bearer(login(client, user.email)["access_token"])


@pytest.mark.parametrize(
    ("section", "create_payload", "update_payload", "slug_field"),
    [
        (
            "available-projects",
            {
                "slug": "cloud-migration-2026",
                "title": "Enterprise Cloud Migration",
                "category": "it",
                "summary": "Multi-region cloud modernization",
                "description": "Full lift-and-shift and Kubernetes re-platforming.",
                "required_capabilities": ["aws", "kubernetes"],
                "image_url": "/media/00000000-0000-0000-0000-000000000001/file",
                "is_featured": True,
            },
            {"title": "Enterprise Cloud Migration v2", "summary": None},
            "slug",
        ),
        (
            "certifications",
            {
                "slug": "iso-27001-2022",
                "name": "ISO/IEC 27001:2022",
                "code": "ISO-27001",
                "issuing_body": "BSI Assurance",
                "category": "information_security",
                "verification_url": "https://example.com/verify/iso27001",
            },
            {"name": "ISO/IEC 27001:2022 Updated", "summary": "Annual surveillance passed"},
            "slug",
        ),
        (
            "statistics",
            {
                "key": "projects-delivered",
                "label": "Projects Delivered",
                "value": "150+",
                "unit": "Projects",
                "category": "delivery",
                "source_note": "Verified Q4 2026 ledger",
            },
            {"value": "175+", "description": "Across 12 countries"},
            None,
        ),
        (
            "case-studies",
            {
                "slug": "fintech-core-modernization",
                "title": "FinTech Core Modernization",
                "client_name": "Acme Bank",
                "industry": "financial_services",
                "category": "it",
                "challenge": "Legacy monolith caused 4-hour batch windows.",
                "solution": "Event-driven microservices on managed Kubernetes.",
                "outcome": "Reduced batch processing to 12 minutes.",
                "metrics": [{"label": "Latency Reduction", "value": "95%"}],
                "tags": ["fintech", "cloud"],
            },
            {"title": "FinTech Core Modernization (Updated)", "is_featured": True},
            "slug",
        ),
        (
            "leadership",
            {
                "slug": "ananya-sharma",
                "full_name": "Ananya Sharma",
                "role_title": "Chief Executive Officer",
                "department": "Executive",
                "bio": "20+ years leading enterprise technology delivery.",
                "linkedin_url": "https://www.linkedin.com/in/ananya-sharma",
                "is_featured": True,
            },
            {"role_title": "Founder & CEO", "short_bio": "Enterprise delivery leader"},
            "slug",
        ),
        (
            "security",
            {
                "slug": "encryption-at-rest",
                "title": "Encryption at Rest & Transit",
                "category": "infrastructure",
                "description": "All customer data is encrypted with AES-256 and TLS 1.3.",
                "controls": ["AES-256 storage encryption", "TLS 1.3 enforced"],
                "compliance_frameworks": ["ISO 27001", "SOC 2"],
            },
            {"title": "End-to-End Encryption", "summary": "Zero-trust transport and storage"},
            "slug",
        ),
    ],
)
def test_list_section_crud_publish_reorder_and_public_visibility(
    client: TestClient,
    db: Session,
    settings: Settings,
    section: str,
    create_payload: dict[str, Any],
    update_payload: dict[str, Any],
    slug_field: str | None,
) -> None:
    ca = _staff_headers(client, db, settings, StaffRole.CONTENT_ADMINISTRATOR)

    # Create draft
    created = client.post(f"{ADM}/{section}", headers=ca, json=create_payload)
    assert created.status_code == 201, created.text
    item_id = created.json()["data"]["id"]
    assert created.json()["data"]["status"] == "draft"

    # Duplicate slug/key -> 409
    dup = client.post(f"{ADM}/{section}", headers=ca, json=create_payload)
    assert dup.status_code == 409

    # Draft is NOT visible on public API
    pub_list_before = client.get(f"{PUB}/{section}")
    assert pub_list_before.status_code == 200
    assert pub_list_before.json()["data"] == []
    if slug_field:
        assert client.get(f"{PUB}/{section}/{create_payload[slug_field]}").status_code == 404

    # Update draft
    patched = client.patch(f"{ADM}/{section}/{item_id}", headers=ca, json=update_payload)
    assert patched.status_code == 200, patched.text
    for k, v in update_payload.items():
        assert patched.json()["data"][k] == v

    # Publish
    published = client.post(f"{ADM}/{section}/{item_id}/publish", headers=ca)
    assert published.status_code == 200
    assert published.json()["data"]["status"] == "published"
    assert published.json()["data"]["published_at"] is not None

    # Public API now returns published item
    pub_list = client.get(f"{PUB}/{section}")
    assert pub_list.status_code == 200
    assert len(pub_list.json()["data"]) == 1
    assert pub_list.headers["cache-control"] == "public, max-age=300"
    if slug_field:
        detail = client.get(f"{PUB}/{section}/{create_payload[slug_field]}")
        assert detail.status_code == 200
        assert detail.json()["data"]["id"] == item_id

    # Reorder
    reordered = client.post(f"{ADM}/{section}/reorder", headers=ca, json={"ordered_ids": [item_id]})
    assert reordered.status_code == 200
    assert reordered.json()["data"][0]["display_order"] == 0

    # Unpublish hides it from public API again
    unpublished = client.post(f"{ADM}/{section}/{item_id}/unpublish", headers=ca)
    assert unpublished.status_code == 200
    assert unpublished.json()["data"]["status"] == "draft"
    assert client.get(f"{PUB}/{section}").json()["data"] == []

    # Delete
    deleted = client.delete(f"{ADM}/{section}/{item_id}", headers=ca)
    assert deleted.status_code == 200
    assert client.get(f"{ADM}/{section}/{item_id}", headers=ca).status_code == 404


def test_company_info_singleton_lifecycle(
    client: TestClient, db: Session, settings: Settings
) -> None:
    sa = _staff_headers(client, db, settings, StaffRole.SUPER_ADMINISTRATOR)

    assert client.get(f"{PUB}/company-info").status_code == 404
    empty_adm = client.get(f"{ADM}/company-info", headers=sa)
    assert empty_adm.status_code == 200
    assert empty_adm.json()["data"] is None

    payload = {
        "company_name": "Coral Swift Technologies",
        "tagline": "Trusted Enterprise Delivery Partners",
        "overview": "Coral Swift connects enterprises with vetted delivery partners.",
        "mission": "Deliver predictable outcomes.",
        "vision": "Global partner ecosystem excellence.",
        "values": [{"title": "Integrity", "description": "Transparent governance"}],
        "founded_year": 2021,
        "headquarters": "Bengaluru, India",
        "website_url": "https://coralswift.com",
        "contact_email": "info@coralswift.com",
        "contact_phone": "+918012345678",
    }
    upserted = client.put(f"{ADM}/company-info", headers=sa, json=payload)
    assert upserted.status_code == 200, upserted.text
    assert upserted.json()["data"]["status"] == "draft"

    # Still hidden publicly until published
    assert client.get(f"{PUB}/company-info").status_code == 404

    published = client.post(f"{ADM}/company-info/publish", headers=sa)
    assert published.status_code == 200
    assert published.json()["data"]["status"] == "published"

    pub = client.get(f"{PUB}/company-info")
    assert pub.status_code == 200
    assert pub.json()["data"]["company_name"] == "Coral Swift Technologies"

    unpublished = client.post(f"{ADM}/company-info/unpublish", headers=sa)
    assert unpublished.status_code == 200
    assert client.get(f"{PUB}/company-info").status_code == 404


def test_site_sections_rbac_and_validation_guards(
    client: TestClient, db: Session, settings: Settings, email: RecordingEmail
) -> None:
    reviewer = _staff_headers(client, db, settings, StaffRole.PARTNER_REVIEWER)
    ca = _staff_headers(client, db, settings, StaffRole.CONTENT_ADMINISTRATOR)

    # Unauthenticated & wrong role
    assert client.get(f"{ADM}/available-projects").status_code == 401
    assert client.get(f"{ADM}/available-projects", headers=reviewer).status_code == 403
    assert client.get(f"{ADM}/company-info", headers=reviewer).status_code == 403

    # Unsafe URL & invalid slug rejected
    bad_url = client.post(
        f"{ADM}/available-projects",
        headers=ca,
        json={
            "slug": "valid-slug",
            "title": "Test",
            "category": "it",
            "description": "Desc",
            "image_url": "javascript:alert(1)",
        },
    )
    assert bad_url.status_code == 422

    # Null on required PATCH field -> 422 (not 500)
    created = client.post(
        f"{ADM}/security",
        headers=ca,
        json={"slug": "sec-test", "title": "Sec Test", "description": "Details"},
    )
    assert created.status_code == 201
    sec_id = created.json()["data"]["id"]
    bad_patch = client.patch(f"{ADM}/security/{sec_id}", headers=ca, json={"title": None})
    assert bad_patch.status_code == 422

    # Partner account cannot access admin site endpoints
    partner = onboard_partner(client, db, settings, email, email="partner-site@example.com")
    partner_hdr = partner.headers
    assert client.get(f"{ADM}/available-projects", headers=partner_hdr).status_code == 403
    assert client.post(f"{ADM}/statistics", headers=partner_hdr, json={}).status_code == 403

    # Other staff roles (BDM, Sourcing Manager, Auditor) cannot access admin site endpoints
    for denied_role in (
        StaffRole.BUSINESS_DEVELOPMENT_MANAGER,
        StaffRole.SOURCING_MANAGER,
        StaffRole.AUDITOR,
    ):
        hdr = _staff_headers(client, db, settings, denied_role)
        assert client.get(f"{ADM}/available-projects", headers=hdr).status_code == 403

    # Duplicate IDs in reorder -> 422; unknown ID in reorder -> 404
    assert (
        client.post(
            f"{ADM}/security/reorder", headers=ca, json={"ordered_ids": [sec_id, sec_id]}
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"{ADM}/security/reorder",
            headers=ca,
            json={"ordered_ids": ["00000000-0000-0000-0000-000000000099"]},
        ).status_code
        == 404
    )

    # Certification valid_until < issued_date -> 422
    bad_cert = client.post(
        f"{ADM}/certifications",
        headers=ca,
        json={
            "slug": "bad-dates-cert",
            "name": "Bad Dates",
            "issuing_body": "BSI",
            "issued_date": "2026-06-01",
            "valid_until": "2026-01-01",
        },
    )
    assert bad_cert.status_code == 422

    # NUL byte in body -> 422
    nul_body = client.post(
        f"{ADM}/security",
        headers=ca,
        json={"slug": "nul-sec", "title": "Nul", "description": "bad\x00text"},
    )
    assert nul_body.status_code == 422


def test_site_sections_media_integration_and_public_schema_isolation(
    client: TestClient, db: Session, settings: Settings
) -> None:
    ca = _staff_headers(client, db, settings, StaffRole.CONTENT_ADMINISTRATOR)

    # Upload and publish an image via existing CMS media library
    up = client.post(
        "/api/v1/admin/media",
        headers=ca,
        files={"file": ("leader.png", PNG, "image/png")},
        data={"alt_text": "CEO headshot"},
    )
    assert up.status_code == 201, up.text
    asset_id = up.json()["data"]["id"]
    pub_media = client.post(f"/api/v1/admin/media/{asset_id}/publish", headers=ca)
    assert pub_media.status_code == 200
    public_url_path = pub_media.json()["data"]["public_url_path"]
    assert public_url_path == f"/api/v1/media/{asset_id}/file"

    # Reference the published media path in leadership member and publish
    leader = client.post(
        f"{ADM}/leadership",
        headers=ca,
        json={
            "slug": "rahul-verma",
            "full_name": "Rahul Verma",
            "role_title": "CTO",
            "bio": "Architecture and cloud security leader.",
            "photo_url": public_url_path,
        },
    )
    assert leader.status_code == 201, leader.text
    leader_id = leader.json()["data"]["id"]
    assert client.post(f"{ADM}/leadership/{leader_id}/publish", headers=ca).status_code == 200

    # Public leadership endpoint returns photo_url without internal audit fields
    pub_res = client.get(f"{PUB}/leadership/rahul-verma")
    assert pub_res.status_code == 200
    pub_data = pub_res.json()["data"]
    assert pub_data["photo_url"] == public_url_path
    for private_key in ("created_by", "updated_by", "created_at", "updated_at", "status"):
        assert private_key not in pub_data

    # Public media serving works directly at the returned public_url_path
    assert client.get(public_url_path).status_code == 200


def test_site_sections_redis_cache_invalidation_and_ordering(
    client: TestClient, db: Session, settings: Settings
) -> None:
    ca = _staff_headers(client, db, settings, StaffRole.CONTENT_ADMINISTRATOR)
    cache = client.app.state.cache  # type: ignore[attr-defined]

    # Create and publish two projects
    p1 = client.post(
        f"{ADM}/available-projects",
        headers=ca,
        json={
            "slug": "proj-alpha",
            "title": "Project Alpha",
            "category": "it",
            "description": "Alpha delivery",
            "is_featured": True,
            "display_order": 0,
        },
    ).json()["data"]["id"]
    p2 = client.post(
        f"{ADM}/available-projects",
        headers=ca,
        json={
            "slug": "proj-beta",
            "title": "Project Beta",
            "category": "non_it",
            "description": "Beta delivery",
            "is_featured": False,
            "display_order": 1,
        },
    ).json()["data"]["id"]
    assert client.post(f"{ADM}/available-projects/{p1}/publish", headers=ca).status_code == 200
    assert client.post(f"{ADM}/available-projects/{p2}/publish", headers=ca).status_code == 200

    # 1st public read -> cache miss; 2nd public read -> cache hit (when Redis is active)
    misses_before = cache.misses
    hits_before = cache.hits
    r1 = client.get(f"{PUB}/available-projects")
    assert r1.status_code == 200
    assert [x["slug"] for x in r1.json()["data"]] == ["proj-alpha", "proj-beta"]
    r2 = client.get(f"{PUB}/available-projects")
    assert r2.status_code == 200
    if cache.active:
        assert cache.misses == misses_before + 1
        assert cache.hits == hits_before + 1

    # Editing an already-published record updates live output and invalidates cache
    assert (
        client.patch(
            f"{ADM}/available-projects/{p1}",
            headers=ca,
            json={"title": "Project Alpha Updated"},
        ).status_code
        == 200
    )
    r3 = client.get(f"{PUB}/available-projects/proj-alpha")
    assert r3.status_code == 200
    assert r3.json()["data"]["title"] == "Project Alpha Updated"

    # Reordering published records updates public deterministic order
    assert (
        client.post(
            f"{ADM}/available-projects/reorder",
            headers=ca,
            json={"ordered_ids": [p2, p1]},
        ).status_code
        == 200
    )
    r4 = client.get(f"{PUB}/available-projects")
    assert [x["slug"] for x in r4.json()["data"]] == ["proj-beta", "proj-alpha"]

    # Filtering by category and featured_only
    feat = client.get(f"{PUB}/available-projects", params={"featured_only": "true"})
    assert [x["slug"] for x in feat.json()["data"]] == ["proj-alpha"]
    cat = client.get(f"{PUB}/available-projects", params={"category": "non_it"})
    assert [x["slug"] for x in cat.json()["data"]] == ["proj-beta"]

    # Failed write (duplicate slug 409) rolls back and preserves existing published data
    dup_patch = client.patch(
        f"{ADM}/available-projects/{p2}", headers=ca, json={"slug": "proj-alpha"}
    )
    assert dup_patch.status_code == 409
    assert client.get(f"{PUB}/available-projects/proj-beta").status_code == 200


def test_certification_document_upload_replace_delete_and_download(
    client: TestClient, db: Session, settings: Settings
) -> None:
    ca = _staff_headers(client, db, settings, StaffRole.CONTENT_ADMINISTRATOR)
    pdf_v1 = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\n"
    pdf_v2 = b"%PDF-1.7\n1 0 obj\n<< /Title (v2) >>\nendobj\ntrailer\n<<>>\n%%EOF\n"

    cert = client.post(
        f"{ADM}/certifications",
        headers=ca,
        json={
            "slug": "soc2-type2",
            "name": "SOC 2 Type II",
            "issuing_body": "AICPA",
        },
    )
    assert cert.status_code == 201
    cert_id = cert.json()["data"]["id"]

    # Unsupported file type rejected with 415
    bad = client.post(
        f"{ADM}/certifications/{cert_id}/document",
        headers=ca,
        files={"file": ("malware.exe", b"MZ\x90\x00", "application/octet-stream")},
    )
    assert bad.status_code == 415

    # Upload PDF v1 while draft
    up1 = client.post(
        f"{ADM}/certifications/{cert_id}/document",
        headers=ca,
        files={"file": ("soc2-v1.pdf", pdf_v1, "application/pdf")},
    )
    assert up1.status_code == 200, up1.text
    assert up1.json()["data"]["document"]["filename"] == "soc2-v1.pdf"
    assert (
        up1.json()["data"]["document"]["download_url"]
        == "/api/v1/site/certifications/soc2-type2/document"
    )
    assert "document_key" not in up1.json()["data"]

    # Draft document cannot be downloaded publicly
    assert client.get(f"{PUB}/certifications/soc2-type2/document").status_code == 404

    # Publish -> public detail & download work
    assert client.post(f"{ADM}/certifications/{cert_id}/publish", headers=ca).status_code == 200
    pub_detail = client.get(f"{PUB}/certifications/soc2-type2")
    assert pub_detail.status_code == 200
    assert pub_detail.json()["data"]["document"]["filename"] == "soc2-v1.pdf"

    dl1 = client.get(f"{PUB}/certifications/soc2-type2/document")
    assert dl1.status_code == 200
    assert dl1.headers["content-type"] == "application/pdf"
    assert dl1.content == pdf_v1

    # Replace with PDF v2
    up2 = client.post(
        f"{ADM}/certifications/{cert_id}/document",
        headers=ca,
        files={"file": ("soc2-v2.pdf", pdf_v2, "application/pdf")},
    )
    assert up2.status_code == 200
    assert up2.json()["data"]["document"]["filename"] == "soc2-v2.pdf"
    dl2 = client.get(f"{PUB}/certifications/soc2-type2/document")
    assert dl2.status_code == 200
    assert dl2.content == pdf_v2

    # Delete document attachment
    removed = client.delete(f"{ADM}/certifications/{cert_id}/document", headers=ca)
    assert removed.status_code == 200
    assert removed.json()["data"]["document"] is None
    assert client.get(f"{PUB}/certifications/soc2-type2/document").status_code == 404


def test_anonymized_case_study_strips_client_name_and_permissions_matrix(
    client: TestClient, db: Session, settings: Settings
) -> None:
    ca = _staff_headers(client, db, settings, StaffRole.CONTENT_ADMINISTRATOR)

    cs = client.post(
        f"{ADM}/case-studies",
        headers=ca,
        json={
            "slug": "secret-bank-case",
            "title": "Core Banking Transformation",
            "client_name": "Confidential MegaBank",
            "is_client_anonymized": True,
            "challenge": "Legacy core",
            "solution": "Cloud native",
            "outcome": "2x throughput",
        },
    )
    assert cs.status_code == 201
    cs_id = cs.json()["data"]["id"]
    assert cs.json()["data"]["client_name"] == "Confidential MegaBank"
    assert client.post(f"{ADM}/case-studies/{cs_id}/publish", headers=ca).status_code == 200

    # Public list and detail must strip client_name
    pub_list = client.get(f"{PUB}/case-studies")
    assert pub_list.status_code == 200
    assert pub_list.json()["data"][0]["client_name"] is None
    pub_detail = client.get(f"{PUB}/case-studies/secret-bank-case")
    assert pub_detail.status_code == 200
    assert pub_detail.json()["data"]["client_name"] is None

    # Content administrator /auth/permissions includes admin/site and admin/media publish
    perms = client.get("/api/v1/auth/permissions", headers=ca)
    assert perms.status_code == 200
    by_mod = {m["module"]: m["endpoints"] for m in perms.json()["data"]["modules"]}
    site_eps = {(e["method"], e["path"]) for e in by_mod["admin/site"]}
    assert ("POST", "/api/v1/admin/site/certifications/{item_id}/document") in site_eps
    assert ("DELETE", "/api/v1/admin/site/certifications/{item_id}/document") in site_eps
    assert ("POST", "/api/v1/admin/site/available-projects/reorder") in site_eps
    assert ("POST", "/api/v1/admin/site/available-projects/{item_id}/publish") in site_eps
    media_eps = {(e["method"], e["path"]) for e in by_mod["admin/media"]}
    assert ("POST", "/api/v1/admin/media/{asset_id}/publish") in media_eps
