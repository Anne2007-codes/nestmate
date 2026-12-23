"""Background maintenance: order generation, trial expiry, pause status, monthly invoices."""
import asyncio
import logging
from datetime import timedelta

from fastapi.concurrency import run_in_threadpool

from app.core.config import settings
from app.core.database import SessionLocal
from app.core.timeutils import month_bounds, now_utc, today_local
from app.models import MealOrder, TiffinSubscription
from app.services import billing_service, notification_service, subscription_service

logger = logging.getLogger("nestmate.scheduler")


def run_maintenance() -> dict:
    db = SessionLocal()
    stats = {"orders_created": 0, "trials_expired": 0, "invoices_created": 0, "menus_synced": 0}
    try:
        today = today_local()
        subs = db.query(TiffinSubscription).filter(TiffinSubscription.status.in_(["trial", "active", "paused"])).all()
        for sub in subs:
            if sub.status == "trial" and sub.trial_ends_on and today > sub.trial_ends_on + timedelta(days=1):
                sub.status = "expired"
                for order in db.query(MealOrder).filter(MealOrder.subscription_id == sub.id, MealOrder.service_date >= today,
                                                        MealOrder.status.in_(["scheduled", "paused"])).all():
                    order.status = "cancelled"
                notification_service.notify(db, sub.user_id, "trial_ended", "Your tiffin trial has ended",
                                            "Convert to a monthly plan to keep receiving meals.", {"subscription_id": sub.id})
                stats["trials_expired"] += 1
                continue
            subscription_service.refresh_status(sub)
            stats["orders_created"] += subscription_service.generate_orders(db, sub, max(today, sub.start_date), subscription_service.horizon_end())
        db.flush()
        provider_dates: dict[int, set] = {}
        for order in db.query(MealOrder.provider_id, MealOrder.service_date).filter(MealOrder.menu_item_id.is_(None), MealOrder.service_date >= today,
                                                                                    MealOrder.status.in_(["scheduled", "paused"])).distinct().all():
            provider_dates.setdefault(order[0], set()).add(order[1])
        for provider_id, dates in provider_dates.items():
            stats["menus_synced"] += subscription_service.sync_menu_to_orders(db, provider_id, dates)

        prev_end = today.replace(day=1) - timedelta(days=1)
        prev_start, prev_end = month_bounds(prev_end.year, prev_end.month)
        for sub in db.query(TiffinSubscription).filter(TiffinSubscription.status != "trial").all():
            invoice = billing_service.generate_invoice(db, sub, prev_start, prev_end, strict=False)
            if invoice and invoice.status == "open" and invoice.created_at >= now_utc() - timedelta(minutes=1):
                notification_service.notify(db, sub.user_id, "invoice", "Your tiffin invoice is ready",
                                            f"Invoice for {prev_start:%B %Y}: {invoice.currency} {invoice.total}", {"invoice_id": invoice.id})
                stats["invoices_created"] += 1
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("Maintenance run failed")
        raise
    finally:
        db.close()
    return stats


async def scheduler_loop() -> None:
    interval = settings.SCHEDULER_INTERVAL_MINUTES * 60
    while True:
        try:
            stats = await run_in_threadpool(run_maintenance)
            logger.info("Maintenance complete: %s", stats)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Scheduler iteration failed")
        await asyncio.sleep(interval)
