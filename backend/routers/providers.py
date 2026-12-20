from datetime import date
from typing import List, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_provider, get_current_user
from app.core.timeutils import today_local
from app.models import TiffinProvider, User
from app.models.enums import MealType, RefundStatus
from app.schemas.billing import InvoiceOut
from app.schemas.common import Message
from app.schemas.tiffin import (
    MenuBulkIn, MenuItemOut, OrderStatusUpdate, PlanIn, PlanOut, PlanUpdate, ProviderIn, ProviderOut, RefundOut, RefundResolve,
)
from app.services import billing_service, catalog_service, provider_service, subscription_service

router = APIRouter(prefix="/providers", tags=["Tiffin provider dashboard"])


@router.post("/me", response_model=ProviderOut, summary="Create or update your provider profile (FSSAI licence is checked by an admin)")
def save_profile(body: ProviderIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return catalog_service.provider_out(catalog_service.upsert_provider(db, user, body), private=True)


@router.get("/me", response_model=ProviderOut)
def my_profile(provider: TiffinProvider = Depends(get_current_provider)):
    return catalog_service.provider_out(provider, private=True)


@router.get("/me/dashboard")
def dashboard(provider: TiffinProvider = Depends(get_current_provider), db: Session = Depends(get_db)):
    return provider_service.dashboard(db, provider)


@router.post("/me/plans", response_model=PlanOut, status_code=201)
def create_plan(body: PlanIn, provider: TiffinProvider = Depends(get_current_provider), db: Session = Depends(get_db)):
    return catalog_service.plan_out(catalog_service.create_plan(db, provider, body), provider)


@router.get("/me/plans", response_model=List[PlanOut])
def my_plans(provider: TiffinProvider = Depends(get_current_provider)):
    return [catalog_service.plan_out(p, provider) for p in provider.plans]


@router.patch("/me/plans/{plan_id}", response_model=PlanOut)
def update_plan(plan_id: int, body: PlanUpdate, provider: TiffinProvider = Depends(get_current_provider), db: Session = Depends(get_db)):
    return catalog_service.plan_out(catalog_service.update_plan(db, provider, plan_id, body), provider)


@router.put("/me/menu", response_model=List[MenuItemOut], summary="Publish/update menu items (bulk, idempotent)")
def upsert_menu(body: MenuBulkIn, provider: TiffinProvider = Depends(get_current_provider), db: Session = Depends(get_db)):
    return [catalog_service.menu_out(i) for i in catalog_service.bulk_upsert_menu(db, provider, body.items)]


@router.delete("/me/menu/{item_id}", response_model=Message)
def delete_menu_item(item_id: int, provider: TiffinProvider = Depends(get_current_provider), db: Session = Depends(get_db)):
    catalog_service.delete_menu_item(db, provider, item_id)
    return {"message": "Menu item deleted"}


@router.get("/me/orders", summary="Daily order board grouped by building or locality")
def orders_board(service_date: Optional[date] = None, meal_type: Optional[MealType] = None, group_by: str = Query("building", pattern="^(building|locality)$"),
                 provider: TiffinProvider = Depends(get_current_provider), db: Session = Depends(get_db)):
    return provider_service.orders_board(db, provider, service_date or today_local(), meal_type.value if meal_type else None, group_by)


@router.post("/me/orders/status", summary="Update delivery status for one or many orders")
def update_status(body: OrderStatusUpdate, user: User = Depends(get_current_user), provider: TiffinProvider = Depends(get_current_provider), db: Session = Depends(get_db)):
    return provider_service.update_status(db, provider, body.order_ids, body.status.value, body.note, user)


@router.get("/me/subscribers")
def subscribers(provider: TiffinProvider = Depends(get_current_provider), db: Session = Depends(get_db)):
    return provider_service.subscribers(db, provider)


@router.get("/me/refunds", response_model=List[RefundOut])
def refunds(status: Optional[RefundStatus] = None, provider: TiffinProvider = Depends(get_current_provider), db: Session = Depends(get_db)):
    return [subscription_service.refund_out(db, r) for r in provider_service.list_refunds(db, provider, status.value if status else None)]


@router.post("/me/refunds/{refund_id}/resolve", response_model=RefundOut)
def resolve_refund(refund_id: int, body: RefundResolve, user: User = Depends(get_current_user), provider: TiffinProvider = Depends(get_current_provider),
                   db: Session = Depends(get_db)):
    return subscription_service.refund_out(db, provider_service.resolve_refund(db, user, refund_id, body.approve, body.note))


@router.get("/me/invoices", response_model=List[InvoiceOut])
def invoices(status: Optional[str] = Query(None, pattern="^(open|paid|void)$"), provider: TiffinProvider = Depends(get_current_provider), db: Session = Depends(get_db)):
    return [billing_service.invoice_out(i) for i in provider_service.provider_invoices(db, provider, status)]
