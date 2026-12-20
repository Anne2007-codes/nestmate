from typing import List, Optional

from fastapi import APIRouter, Depends, Query
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import require_admin
from app.core.exceptions import NotFound
from app.models import IdentityDocument, Media, User
from app.schemas.misc import DocReview, FssaiReview, ReportAction, SuspendIn
from app.schemas.social import ReportOut
from app.schemas.tiffin import ProviderOut, RefundOut, RefundResolve
from app.schemas.billing import ManualConfirmIn, PaymentOut
from app.services import admin_service, catalog_service, payment_service, provider_service, scheduler, storage_service, subscription_service, verification_service

router = APIRouter(prefix="/admin", tags=["Admin"], dependencies=[Depends(require_admin)])


@router.get("/stats")
def stats(db: Session = Depends(get_db)):
    return admin_service.stats(db)


@router.get("/reports")
def reports(status: Optional[str] = Query(None, pattern="^(open|resolved|dismissed)$"), limit: int = Query(30, ge=1, le=100), offset: int = Query(0, ge=0),
            db: Session = Depends(get_db)):
    items, total = admin_service.list_reports(db, status, limit, offset)
    return {"items": [ReportOut.model_validate(r) for r in items], "total": total, "limit": limit, "offset": offset}


@router.post("/reports/{report_id}/resolve", response_model=ReportOut)
def resolve_report(report_id: int, body: ReportAction, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    return admin_service.resolve_report(db, admin, report_id, body.action, body.note)


@router.post("/users/{user_id}/suspend")
def suspend(user_id: int, body: SuspendIn, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    user = admin_service.set_suspension(db, admin, user_id, True, body.reason or "Suspended by admin")
    return {"user_id": user.id, "is_active": user.is_active}


@router.post("/users/{user_id}/unsuspend")
def unsuspend(user_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    user = admin_service.set_suspension(db, admin, user_id, False, None)
    return {"user_id": user.id, "is_active": user.is_active}


@router.get("/id-documents")
def pending_documents(db: Session = Depends(get_db)):
    return [{"id": d.id, "user_id": u.id, "full_name": u.full_name, "doc_type": d.doc_type, "created_at": d.created_at} for d, u in admin_service.pending_documents(db)]


@router.get("/id-documents/{doc_id}/file", summary="Download the private ID file for review")
def document_file(doc_id: int, db: Session = Depends(get_db)):
    doc = db.get(IdentityDocument, doc_id)
    media = db.get(Media, doc.media_id) if doc else None
    if not media:
        raise NotFound("Document not found")
    return FileResponse(storage_service.private_file_path(media), media_type=media.content_type)


@router.post("/id-documents/{doc_id}/review")
def review_document(doc_id: int, body: DocReview, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    doc = verification_service.review_document(db, admin, doc_id, body.approve, body.reason)
    return {"id": doc.id, "status": doc.status}


@router.post("/providers/{provider_id}/fssai-review", response_model=ProviderOut, summary="Verify FSSAI licence and set the hygiene badge")
def fssai(provider_id: int, body: FssaiReview, db: Session = Depends(get_db)):
    return catalog_service.provider_out(admin_service.review_fssai(db, provider_id, body.approve, body.hygiene_badge, body.note), private=True)


@router.post("/refunds/{refund_id}/resolve", response_model=RefundOut)
def resolve_refund(refund_id: int, body: RefundResolve, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    return subscription_service.refund_out(db, provider_service.resolve_refund(db, admin, refund_id, body.approve, body.note))


@router.post("/payments/{payment_id}/confirm", response_model=PaymentOut, summary="Confirm a manual payment (e.g. Premium)")
def confirm_payment(payment_id: int, body: ManualConfirmIn, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    return payment_service.payment_out(payment_service.confirm_manual(db, admin, payment_id, body.method_note))


@router.post("/jobs/run-maintenance", summary="Run the scheduler job now")
def run_jobs():
    return scheduler.run_maintenance()
