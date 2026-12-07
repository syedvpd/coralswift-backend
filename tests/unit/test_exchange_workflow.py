"""Unit and RBAC tests for the 10-step Project Exchange Platform workflow."""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI

from app.core.config import Settings
from app.core.exceptions import AppError
from app.main import create_app
from app.modules.auth.constants import StaffRole, UserType
from app.modules.auth.dependencies import StaffContext
from app.modules.auth.permissions import permissions_for, role_matrix
from app.modules.delivery_governance import service as deliv_service
from app.modules.delivery_governance.constants import ContractStatus
from app.modules.delivery_governance.schemas import ContractSignIn
from app.modules.opportunities import service as opp_service
from app.modules.opportunities.constants import OpportunityStatus, OpportunityVisibility
from app.modules.opportunities.models import ProjectOpportunity
from app.modules.opportunities.schemas import (
    CriteriaMatrixIn,
    CriterionIn,
    OpportunityPublishIn,
    OpportunityStructureIn,
)


@pytest.fixture(scope="session", autouse=True)
def migrated_database() -> None:
    """Override DB migration fixture for isolated unit testing."""
    return None


def _staff_ctx(role: StaffRole) -> StaffContext:
    user = MagicMock()
    user.id = uuid.uuid4()
    user.staff_role = role
    user.user_type = UserType.STAFF
    session = MagicMock()
    return StaffContext(user=user, session=session)


def _test_app() -> FastAPI:
    settings = Settings(
        _env_file=None,
        app_env="testing",
        database_url="postgresql+psycopg://x:x@localhost:5432/x_test",
        secret_key="x" * 50,
        allowed_hosts=["testserver"],
        cors_allowed_origins=["http://localhost:3000"],
    )
    return create_app(settings)


def test_new_staff_roles_and_permission_matrix() -> None:
    app = _test_app()
    matrix = role_matrix(app)

    # All 10 roles exist in matrix
    for role in StaffRole:
        assert role.value in matrix

    # Sourcing Manager has opportunities & contracts, not invoices or audit
    sourcing_eps = {
        (e["method"], e["path"])
        for m in permissions_for(app, UserType.STAFF, StaffRole.SOURCING_MANAGER)["modules"]
        for e in m["endpoints"]
    }
    assert ("POST", "/api/v1/admin/opportunities") in sourcing_eps
    assert ("POST", "/api/v1/admin/opportunities/{opp_id}/publish") in sourcing_eps
    assert ("POST", "/api/v1/admin/opportunities/{opp_id}/shortlist") in sourcing_eps
    assert ("POST", "/api/v1/admin/opportunities/{opp_id}/shortlist/decision") not in sourcing_eps
    assert ("GET", "/api/v1/admin/invoices") not in sourcing_eps
    assert ("GET", "/api/v1/admin/audit") not in sourcing_eps

    # Approver has shortlist decision & award, not criteria creation or invoices
    approver_eps = {
        (e["method"], e["path"])
        for m in permissions_for(app, UserType.STAFF, StaffRole.APPROVER)["modules"]
        for e in m["endpoints"]
    }
    assert ("POST", "/api/v1/admin/opportunities/{opp_id}/shortlist/decision") in approver_eps
    assert ("POST", "/api/v1/admin/opportunities/{opp_id}/award") in approver_eps
    assert ("POST", "/api/v1/admin/opportunities") not in approver_eps
    assert ("GET", "/api/v1/admin/invoices") not in approver_eps

    # Delivery Manager has deliverable review, milestone comments, and project closure
    delivery_eps = {
        (e["method"], e["path"])
        for m in permissions_for(app, UserType.STAFF, StaffRole.DELIVERY_MANAGER)["modules"]
        for e in m["endpoints"]
    }
    assert ("POST", "/api/v1/admin/deliverables/{deliverable_id}/review") in delivery_eps
    assert ("POST", "/api/v1/admin/milestones/{milestone_id}/comments") in delivery_eps
    assert ("POST", "/api/v1/admin/projects/{project_id}/close") in delivery_eps

    # Finance has invoice list & status update, not opportunities
    finance_eps = {
        (e["method"], e["path"])
        for m in permissions_for(app, UserType.STAFF, StaffRole.FINANCE)["modules"]
        for e in m["endpoints"]
    }
    assert ("GET", "/api/v1/admin/invoices") in finance_eps
    assert ("POST", "/api/v1/admin/invoices/{invoice_id}/status") in finance_eps
    assert ("POST", "/api/v1/admin/opportunities") not in finance_eps

    # Auditor has read-only access to /admin/audit*
    auditor_eps = {
        (e["method"], e["path"])
        for m in permissions_for(app, UserType.STAFF, StaffRole.AUDITOR)["modules"]
        for e in m["endpoints"]
    }
    assert ("GET", "/api/v1/admin/audit") in auditor_eps
    assert ("GET", "/api/v1/admin/audit/actions") in auditor_eps
    assert ("GET", "/api/v1/admin/audit/{activity_id}") in auditor_eps
    assert ("GET", "/api/v1/admin/audit.csv") in auditor_eps
    assert ("POST", "/api/v1/admin/invoices/{invoice_id}/status") not in auditor_eps

    # Compliance Officer has compliance screening & reviewer routes
    compliance_eps = {
        (e["method"], e["path"])
        for m in permissions_for(app, UserType.STAFF, StaffRole.COMPLIANCE_OFFICER)["modules"]
        for e in m["endpoints"]
    }
    assert (
        "PUT",
        "/api/v1/admin/compliance/organizations/{organization_id}/screening",
    ) in compliance_eps
    assert ("GET", "/api/v1/reviewer/applications") in compliance_eps

    # Partner has discovery, proposals, contracts, deliverables, closure, invoices
    partner_eps = {
        (e["method"], e["path"])
        for m in permissions_for(app, UserType.PARTNER, None)["modules"]
        for e in m["endpoints"]
    }
    assert ("GET", "/api/v1/partner/opportunities") in partner_eps
    assert ("PUT", "/api/v1/partner/opportunities/{opp_id}/proposals") in partner_eps
    assert ("POST", "/api/v1/partner/proposals/{proposal_id}/submit") in partner_eps
    assert ("POST", "/api/v1/partner/contracts/{contract_id}/sign") in partner_eps
    assert ("POST", "/api/v1/partner/milestones/{milestone_id}/deliverables") in partner_eps
    assert ("POST", "/api/v1/partner/invoices") in partner_eps
    assert ("GET", "/api/v1/partner/projects/{project_id}/closure") in partner_eps


def test_opportunity_structuring_budget_validation() -> None:
    db = MagicMock()
    opp = ProjectOpportunity(
        id=uuid.uuid4(),
        reference="OPP-2026-0001",
        title="ERP Rollout",
        category="it_services",
        status=OpportunityStatus.INTAKE,
        created_by=uuid.uuid4(),
    )
    db.execute.return_value.scalar_one_or_none.return_value = opp
    staff = _staff_ctx(StaffRole.SOURCING_MANAGER)

    with pytest.raises(AppError) as exc:
        opp_service.structure_opportunity(
            db,
            staff,
            opp.id,
            OpportunityStructureIn(
                scope="Full SAP rollout",
                required_skills=["SAP", "Python"],
                budget_min=Decimal("500000"),
                budget_max=Decimal("100000"),
                expected_timeline="6 months",
                submission_deadline=datetime.now(UTC) + timedelta(days=14),
            ),
        )
    assert exc.value.code == "INVALID_BUDGET"


def test_opportunity_publish_visibility_rules() -> None:
    db = MagicMock()
    opp = ProjectOpportunity(
        id=uuid.uuid4(),
        reference="OPP-2026-0002",
        title="Cloud Migration",
        category="cloud",
        status=OpportunityStatus.STRUCTURING,
        created_by=uuid.uuid4(),
    )
    db.execute.return_value.scalar_one_or_none.return_value = opp
    staff = _staff_ctx(StaffRole.SOURCING_MANAGER)

    with pytest.raises(AppError) as exc1:
        opp_service.publish_opportunity(
            db,
            staff,
            opp.id,
            OpportunityPublishIn(visibility=OpportunityVisibility.INVITE_ONLY),
        )
    assert exc1.value.code == "INVITATIONS_REQUIRED"

    with pytest.raises(AppError) as exc2:
        opp_service.publish_opportunity(
            db,
            staff,
            opp.id,
            OpportunityPublishIn(visibility=OpportunityVisibility.CATEGORY_TARGETED),
        )
    assert exc2.value.code == "TARGET_CATEGORIES_REQUIRED"


def test_criteria_weights_must_sum_to_100() -> None:
    db = MagicMock()
    opp = ProjectOpportunity(
        id=uuid.uuid4(),
        reference="OPP-2026-0003",
        title="KYC Ops",
        category="banking_kyc",
        status=OpportunityStatus.PUBLISHED,
        created_by=uuid.uuid4(),
    )
    db.execute.return_value.scalar_one_or_none.return_value = opp
    staff = _staff_ctx(StaffRole.SOURCING_MANAGER)

    with pytest.raises(AppError) as exc:
        opp_service.set_criteria_matrix(
            db,
            staff,
            opp.id,
            CriteriaMatrixIn(
                criteria=[
                    CriterionIn(name="Technical", weight_percent=60),
                    CriterionIn(name="Cost", weight_percent=30),
                ]
            ),
        )
    assert exc.value.code == "INVALID_WEIGHTS_SUM"


def test_proposal_deadline_enforcement() -> None:
    opp = ProjectOpportunity(
        id=uuid.uuid4(),
        reference="OPP-2026-0004",
        title="Data Processing",
        category="data_entry",
        status=OpportunityStatus.PUBLISHED,
        submission_deadline=datetime.now(UTC) - timedelta(hours=1),
        created_by=uuid.uuid4(),
    )
    with pytest.raises(AppError) as exc:
        opp_service._ensure_deadline_open(opp)
    assert exc.value.code == "DEADLINE_PASSED"


def test_contract_signature_hash_and_terms_validation() -> None:
    h1 = deliv_service._sig_hash(uuid.uuid4(), uuid.uuid4(), "Alice", "2026-11-25T09:00:00Z")
    assert len(h1) == 64

    db = MagicMock()
    contract = MagicMock()
    contract.status = ContractStatus.SENT_FOR_SIGNATURE
    db.execute.return_value.scalar_one_or_none.return_value = contract
    partner = MagicMock()
    partner.organization_id = uuid.uuid4()
    partner.user.id = uuid.uuid4()

    with pytest.raises(AppError) as exc:
        deliv_service.partner_sign_contract(
            db,
            partner,
            uuid.uuid4(),
            ContractSignIn(signer_name="Alice", accepted_terms=False),
        )
    assert exc.value.code == "TERMS_NOT_ACCEPTED"


def test_be1_be2_writes_call_commit() -> None:
    from app.modules.delivery_governance.constants import ScreeningStatus
    from app.modules.delivery_governance.schemas import ComplianceScreeningIn
    from app.modules.opportunities.schemas import OpportunityIntakeIn

    db = MagicMock()
    staff = _staff_ctx(StaffRole.SOURCING_MANAGER)
    opp_service.create_opportunity(
        db, staff, OpportunityIntakeIn(title="ERP", category="erp_implementation")
    )
    assert db.commit.call_count == 1

    db2 = MagicMock()
    db2.get.return_value = MagicMock()
    db2.execute.return_value.scalar_one_or_none.return_value = None
    comp = _staff_ctx(StaffRole.COMPLIANCE_OFFICER)
    deliv_service.upsert_compliance_screening(
        db2,
        comp,
        uuid.uuid4(),
        ComplianceScreeningIn(
            kyc_status=ScreeningStatus.PENDING,
            kyb_status=ScreeningStatus.PENDING,
            sanctions_status=ScreeningStatus.PENDING,
        ),
    )
    assert db2.commit.call_count == 1


def test_be4_be6_be9_be10_guards() -> None:
    from app.modules.applications import service as app_service
    from app.modules.notifications.constants import TemplateKey
    from app.modules.notifications.templates import default_template_preview
    from app.modules.opportunities.schemas import ShortlistDecisionIn

    # BE-4: submit & resubmit without consent=True rejected
    with pytest.raises(AppError) as exc_consent:
        app_service.submit(MagicMock(), MagicMock(), MagicMock(), uuid.uuid4(), consent=False)
    assert exc_consent.value.code == "CONSENT_REQUIRED"
    with pytest.raises(AppError) as exc_resubmit:
        app_service.resubmit(MagicMock(), MagicMock(), MagicMock(), uuid.uuid4(), consent=False)
    assert exc_resubmit.value.code == "CONSENT_REQUIRED"

    # BE-9: submitter cannot approve own shortlist
    db = MagicMock()
    staff = _staff_ctx(StaffRole.APPROVER)
    opp = ProjectOpportunity(
        id=uuid.uuid4(),
        reference="OPP-2026-0005",
        title="Test",
        category="cloud",
        status=OpportunityStatus.SHORTLISTING,
        shortlisted_by=staff.user.id,
        created_by=uuid.uuid4(),
    )
    db.execute.return_value.scalar_one_or_none.return_value = opp
    with pytest.raises(AppError) as exc_self:
        opp_service.decide_shortlist(
            db, staff, opp.id, ShortlistDecisionIn(approved=True, notes="ok")
        )
    assert exc_self.value.code == "SELF_APPROVAL_FORBIDDEN"

    # BE-10: default template preview includes $link for password_reset
    subj, text, _html, req = default_template_preview(TemplateKey.PASSWORD_RESET)
    assert "Reset" in subj and "$link" in text and req == ["link"]


def test_deliverable_download_org_and_attachment_guards() -> None:
    from app.core.exceptions import NotFoundError
    from app.modules.delivery_governance.models import MilestoneDeliverable
    from app.modules.delivery_governance.router import _download_deliverable_document
    from app.modules.enquiries.constants import ActorType

    deliv_id = uuid.uuid4()
    doc_id = uuid.uuid4()
    other_org = uuid.uuid4()
    deliv = MilestoneDeliverable(
        id=deliv_id,
        milestone_id=uuid.uuid4(),
        organization_id=uuid.uuid4(),
        submitted_by=uuid.uuid4(),
        title="D1",
        document_ids=[doc_id],
    )
    db = MagicMock()
    db.get.return_value = deliv

    # Partner from another org gets 404
    with pytest.raises(NotFoundError):
        _download_deliverable_document(
            db,
            MagicMock(),
            deliverable_id=deliv_id,
            document_id=doc_id,
            version=None,
            actor_type=ActorType.PARTNER,
            actor_user_id=uuid.uuid4(),
            partner_organization_id=other_org,
        )

    # Staff requesting unattached document gets 404
    with pytest.raises(NotFoundError):
        _download_deliverable_document(
            db,
            MagicMock(),
            deliverable_id=deliv_id,
            document_id=uuid.uuid4(),
            version=None,
            actor_type=ActorType.STAFF,
            actor_user_id=uuid.uuid4(),
        )

    # Matching UUID in deliv.document_ids passes attachment check and returns bytes
    from unittest.mock import patch

    fake_ver = MagicMock(content_type="application/pdf", version_no=1)
    with (
        patch("app.modules.delivery_governance.router.doc_service.get_owned") as get_owned,
        patch(
            "app.modules.delivery_governance.router.doc_service.read_version",
            return_value=(b"%PDF-1.4", fake_ver),
        ),
    ):
        resp = _download_deliverable_document(
            db,
            MagicMock(),
            deliverable_id=deliv_id,
            document_id=doc_id,
            version=None,
            actor_type=ActorType.PARTNER,
            actor_user_id=uuid.uuid4(),
            partner_organization_id=deliv.organization_id,
        )
        assert get_owned.called and resp.body == b"%PDF-1.4"


def test_partner_messages_openapi_has_project_id_filter() -> None:
    from app.main import create_app

    schema = create_app().openapi()
    params = schema["paths"]["/api/v1/reviewer/partner-messages"]["get"]["parameters"]
    assert any(p["name"] == "project_id" and p["in"] == "query" for p in params)


def test_be2_cors_on_413_body_size_limit() -> None:
    from starlette.testclient import TestClient

    from app.core.config import Settings
    from app.main import create_app

    settings = Settings(
        cors_allowed_origins=["https://cs-iota-lake.vercel.app"],
        max_request_body_bytes=1024,
    )
    client = TestClient(create_app(settings))
    # Approved origin gets CORS header on 413
    r_ok_origin = client.post(
        "/api/v1/enquiries/contact",
        content=b"x" * 2048,
        headers={
            "Origin": "https://cs-iota-lake.vercel.app",
            "Content-Type": "application/json",
            "Content-Length": "2048",
        },
    )
    assert r_ok_origin.status_code == 413
    assert (
        r_ok_origin.headers.get("access-control-allow-origin") == "https://cs-iota-lake.vercel.app"
    )
    assert r_ok_origin.json()["error"]["code"] == "PAYLOAD_TOO_LARGE"

    # Unapproved origin does not get CORS header
    r_bad_origin = client.post(
        "/api/v1/enquiries/contact",
        content=b"x" * 2048,
        headers={
            "Origin": "https://evil.example.com",
            "Content-Type": "application/json",
            "Content-Length": "2048",
        },
    )
    assert r_bad_origin.status_code == 413
    assert "access-control-allow-origin" not in r_bad_origin.headers


def test_be3_be4_be5_be6_regression() -> None:
    from datetime import datetime, timedelta

    from pydantic import ValidationError

    from app.main import create_app
    from app.modules.applications.constants import PortalStatus
    from app.modules.applications.transitions import Actor, find_rule
    from app.modules.delivery_governance.schemas import DeliverableSubmitIn
    from app.modules.engagement import service as eng_service
    from app.modules.engagement.models import MeetingRequest, MeetingStatus
    from app.modules.engagement.schemas import MeetingRescheduleIn
    from app.modules.enquiries.constants import EnquiryStatus

    # BE-3: missing, empty, and >20 document_ids rejected
    with pytest.raises(ValidationError):
        DeliverableSubmitIn.model_validate({"title": "Missing docs"})
    with pytest.raises(ValidationError):
        DeliverableSubmitIn.model_validate({"title": "Empty docs", "document_ids": []})
    with pytest.raises(ValidationError):
        DeliverableSubmitIn.model_validate(
            {"title": "Too many", "document_ids": [uuid.uuid4() for _ in range(21)]}
        )
    valid = DeliverableSubmitIn(title="OK", document_ids=[uuid.uuid4()])
    assert len(valid.document_ids) == 1

    # BE-4: reschedule_meeting checks state & future time, updates schedule, audits & notifies
    now = datetime.now(UTC)
    with pytest.raises(ValidationError):
        MeetingRescheduleIn(
            start=now + timedelta(hours=2),
            end=now + timedelta(hours=3),
            calendar_checked=False,
            reason="Need to move",
        )
    db = MagicMock()
    db.get.return_value = MagicMock(business_email="client@example.com", full_name="Alice")
    staff = _staff_ctx(StaffRole.SUPER_ADMINISTRATOR)
    enq = MagicMock(id=uuid.uuid4(), status=EnquiryStatus.IN_REVIEW, reference_number="CS-ENQ-1")
    enq.contact_id = uuid.uuid4()
    meeting = MeetingRequest(
        enquiry_id=enq.id,
        purpose="Scope",
        preferred_slots=[],
        timezone="UTC",
        status=MeetingStatus.CANCELLED,
    )
    db.execute.return_value.scalar_one_or_none.return_value = meeting
    with pytest.raises(AppError) as exc_closed:
        eng_service.reschedule_meeting(
            db, staff, enq, now + timedelta(days=1), now + timedelta(days=1, hours=1), "Move"
        )
    assert exc_closed.value.code == "INVALID_TRANSITION"

    meeting.status = MeetingStatus.CONFIRMED
    meeting.confirmed_start = now + timedelta(days=1)
    meeting.confirmed_end = now + timedelta(days=1, hours=1)
    with pytest.raises(AppError) as exc_past:
        eng_service.reschedule_meeting(
            db, staff, enq, now - timedelta(hours=2), now - timedelta(hours=1), "Past"
        )
    assert exc_past.value.code == "INVALID_SCHEDULE"

    new_start = now + timedelta(days=2)
    new_end = now + timedelta(days=2, hours=1)
    updated = eng_service.reschedule_meeting(db, staff, enq, new_start, new_end, "Client requested")
    assert updated.confirmed_start == new_start and updated.confirmed_end == new_end

    # BE-5: OpenAPI documents upload rules & reschedule endpoint
    schema = create_app().openapi()
    assert "/api/v1/admin/meetings/{enquiry_id}/reschedule" in schema["paths"]
    upload_desc = schema["paths"]["/api/v1/partner/documents"]["post"]["description"]
    assert "10 MB" in upload_desc and "UNSUPPORTED_FILE_TYPE" in upload_desc

    # BE-6: partner withdrawal blocked at pilot_onboarding and scale_up
    for blocked in (PortalStatus.PILOT_ONBOARDING, PortalStatus.SCALE_UP):
        with pytest.raises(AppError) as exc_w:
            find_rule(Actor.PARTNER, blocked, PortalStatus.WITHDRAWN)
        assert exc_w.value.code == "INVALID_TRANSITION"


def test_be13_be14_be17_helpers() -> None:
    from app.modules.admin.feed import notify_staff_or_admins
    from app.modules.notifications.constants import TemplateKey
    from app.modules.notifications.templates import default_template_preview
    from app.modules.partner_documents.constants import REQUIRED_CATEGORIES, PartnerDocCategory

    # BE-13: deliverable category is excluded from evidence readiness
    assert PartnerDocCategory.DELIVERABLE not in REQUIRED_CATEGORIES

    # BE-14: notify_staff_or_admins notifies assigned user directly
    db = MagicMock()
    uid = uuid.uuid4()
    notify_staff_or_admins(db, assigned_user_id=uid, kind="application", title="Submitted")
    assert db.add.call_count == 1

    # BE-17: award template renders cleanly
    subj, text, _html, req = default_template_preview(TemplateKey.OPPORTUNITY_AWARDED)
    assert "awarded" in subj.lower() and "awarded" in text.lower() and req == []
