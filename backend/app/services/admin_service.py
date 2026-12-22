"""Moderation and platform administration."""
from datetime import datetime
from typing import Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.exceptions import BadRequest, Conflict, NotFound
from app.core.timeutils import now_utc
from app.models import (
    IdentityDocument, Invoice, Listing, MealOrder, Match, Payment, Report, TiffinProvider, TiffinSubscription, User,
)
from app.services import notification_service


def stats(db: Session) -> dict:
    return {
        "users": db.query(User).count(), "providers": db.query(TiffinProvider).count(), "matches": db.query(Match).count(),
        "active_listings": db.query(Listing).filter(Listing.status == "active").count(),
        "active_subscriptions": db.query(TiffinSubscription).filter(TiffinSubscription.status.in_(["trial", "active", "paused"])).count(),
        "open_reports": db.query(Report).filter(Report.status == "open").count(),
        "pending_id_reviews": db.query(IdentityDocument).filter(IdentityDocument.status == "pending").count(),
        "pending_fssai": db.query(TiffinProvider).filter(TiffinProvider.fssai_status == "pending", TiffinProvider.fssai_license_number.isnot(None)).count(),
        "paid_invoices_total": float(db.query(func.coalesce(func.sum(Invoice.total), 0)).filter(Invoice.status == "paid").scalar()),
    }


def list_reports(db: Session, status: Optional[str], limit: int, offset: int):
    query = db.query(Report)
    if status:
        query = query.filter(Report.status == status)
    total = query.count()
    return query.order_by(Report.id.desc()).offset(offset).limit(limit).all(), total


def resolve_report(db: Session, admin: User, report_id: int, action: str, note: Optional[str]) -> Report:
    report = db.get(Report, report_id)
    if not report:
        raise NotFound("Report not found")
    if report.status != "open":
        raise Conflict("Report already handled", code="already_resolved")
    if action in ("suspend_user", "deactivate_listing", "deactivate_provider", "warn_user"):
        if action in ("suspend_user", "warn_user") and report.target_user_id is None:
            raise BadRequest("This report does not target a user", code="invalid_action")
        if action == "deactivate_listing" and report.listing_id is None:
            raise BadRequest("This report does not target a listing", code="invalid_action")
        if action == "deactivate_provider" and report.provider_id is None:
            raise BadRequest("This report does not target a provider", code="invalid_action")
    if action == "suspend_user":
        set_suspension(db, admin, report.target_user_id, True, note or "Violation of community rules", commit=False)
    elif action == "warn_user":
        notification_service.notify(db, report.target_user_id, "warning", "Community warning", note or "A report about your behaviour was reviewed. Please follow the community rules.", {})
    elif action == "deactivate_listing":
        db.get(Listing, report.listing_id).status = "closed"
    elif action == "deactivate_provider":
        db.get(TiffinProvider, report.provider_id).is_active = False
    report.status = "dismissed" if action == "dismiss" else "resolved"
    report.resolution_note, report.resolved_by, report.resolved_at = note or action, admin.id, now_utc()
    notification_service.notify(db, report.reporter_id, "report_update", "Your report was reviewed", "Thanks for helping keep Nestmate safe.", {"report_id": report.id})
    db.commit()
    return report


def set_suspension(db: Session, admin: User, user_id: int, suspend: bool, reason: Optional[str], commit: bool = True) -> User:
    user = db.get(User, user_id)
    if not user:
        raise NotFound("User not found")
    if user.id == admin.id:
        raise BadRequest("You cannot suspend yourself")
    user.is_active = not suspend
    user.suspended_reason = reason if suspend else None
    if suspend:
        user.token_version += 1
    if commit:
        db.commit()
    return user


def pending_documents(db: Session):
    return db.query(IdentityDocument, User).join(User, User.id == IdentityDocument.user_id).filter(IdentityDocument.status == "pending").order_by(IdentityDocument.id).all()


def review_fssai(db: Session, provider_id: int, approve: bool, hygiene_badge: Optional[bool], note: Optional[str]) -> TiffinProvider:
    provider = db.get(TiffinProvider, provider_id)
    if not provider:
        raise NotFound("Provider not found")
    if not provider.fssai_license_number:
        raise BadRequest("Provider has not submitted a licence number", code="no_license")
    provider.fssai_status = "verified" if approve else "rejected"
    provider.fssai_verified_at = now_utc() if approve else None
    if hygiene_badge is not None:
        provider.hygiene_badge, provider.hygiene_note = hygiene_badge, note
    notification_service.notify(db, provider.user_id, "fssai", "FSSAI licence " + ("verified" if approve else "rejected"),
                                "Your FSSAI badge is now visible to customers." if approve else (note or "Please check your licence number."), {})
    db.commit()
    return provider
