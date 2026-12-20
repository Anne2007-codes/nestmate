from datetime import date, timedelta
from typing import List, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user, get_optional_user
from app.core.timeutils import today_local
from app.models import User
from app.models.enums import MealType, OrderStatus, FoodHabit
from app.schemas.billing import GenerateInvoiceIn, InvoiceOut
from app.schemas.common import Message
from app.schemas.social import ReviewIn, ReviewPage
from app.schemas.tiffin import (
    ChangeResult, GuestMealIn, MenuItemOut, MenuResult, OrderOut, PauseIn, PlanOut, ProviderOut, RefundIn, RefundOut, ResumeIn,
    SubscriptionIn, SubscriptionOut, SubscriptionUpdate, SwapIn, TrackingOut,
)
from app.services import billing_service, catalog_service, subscription_service

router = APIRouter(prefix="/tiffin", tags=["Tiffin (customer)"])


# ---- discovery of providers and plans
@router.get("/providers", summary="Search tiffin providers")
def providers(city: Optional[str] = None, area: Optional[str] = None, diet: Optional[FoodHabit] = None, fssai_verified: Optional[bool] = None,
              min_rating: Optional[float] = Query(None, ge=0, le=5), limit: int = Query(20, ge=1, le=50), offset: int = Query(0, ge=0), db: Session = Depends(get_db)):
    return catalog_service.search_providers(db, city=city, area=area, diet=diet.value if diet else None, fssai_verified=fssai_verified,
                                            min_rating=min_rating, limit=limit, offset=offset)


@router.get("/providers/suggestions", summary="Providers ranked for your food habits and area")
def suggestions(diet: Optional[FoodHabit] = None, meal_type: Optional[MealType] = None, locality: Optional[str] = None,
                lat: Optional[float] = Query(None, ge=-90, le=90), lng: Optional[float] = Query(None, ge=-180, le=180), city: Optional[str] = None,
                limit: int = Query(10, ge=1, le=30), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return catalog_service.suggest_providers(db, user, diet=diet.value if diet else None, meal_type=meal_type.value if meal_type else None,
                                             locality=locality, lat=lat, lng=lng, city=city, limit=limit)


@router.get("/providers/{provider_id}", response_model=ProviderOut)
def provider(provider_id: int, db: Session = Depends(get_db)):
    return catalog_service.provider_out(catalog_service.get_provider(db, provider_id))


@router.get("/providers/{provider_id}/menu", response_model=MenuResult, summary="Weekly menu in advance (festival/fasting items need Premium)")
def menu(provider_id: int, start: Optional[date] = None, end: Optional[date] = None, diet: Optional[FoodHabit] = None, meal_type: Optional[MealType] = None,
         user: Optional[User] = Depends(get_optional_user), db: Session = Depends(get_db)):
    start = start or today_local()
    end = end or start + timedelta(days=6)
    return catalog_service.public_menu(db, provider_id, start, end, diet.value if diet else None, meal_type.value if meal_type else None, user)


@router.get("/providers/{provider_id}/reviews", response_model=ReviewPage)
def provider_reviews(provider_id: int, limit: int = Query(20, ge=1, le=50), offset: int = Query(0, ge=0), db: Session = Depends(get_db)):
    return catalog_service.list_provider_reviews(db, provider_id, limit, offset)


@router.put("/providers/{provider_id}/reviews", response_model=Message, summary="Rate a provider (after at least one delivered meal)")
def review_provider(provider_id: int, body: ReviewIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    catalog_service.review_provider(db, user, provider_id, body.rating, body.comment)
    return {"message": "Review saved"}


@router.get("/plans", response_model=List[PlanOut])
def plans(provider_id: Optional[int] = None, diet: Optional[FoodHabit] = None, meal_type: Optional[MealType] = None, high_protein: Optional[bool] = None,
          city: Optional[str] = None, user: Optional[User] = Depends(get_optional_user), db: Session = Depends(get_db)):
    return catalog_service.list_plans(db, provider_id=provider_id, diet=diet.value if diet else None, meal_type=meal_type.value if meal_type else None,
                                      high_protein=high_protein, city=city, viewer=user)


# ---- subscriptions
@router.post("/subscriptions", response_model=SubscriptionOut, status_code=201, summary="Subscribe alone or inside a flat; own diet, spice level and allergies")
def subscribe(body: SubscriptionIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return subscription_service.subscription_out(subscription_service.create_subscription(db, user, body))


@router.get("/subscriptions", response_model=List[SubscriptionOut])
def my_subscriptions(include_closed: bool = False, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return [subscription_service.subscription_out(s) for s in subscription_service.list_subscriptions(db, user, include_closed)]


@router.get("/subscriptions/{sub_id}", response_model=SubscriptionOut)
def get_subscription(sub_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return subscription_service.subscription_out(subscription_service.get_subscription(db, user, sub_id))


@router.patch("/subscriptions/{sub_id}", response_model=SubscriptionOut)
def update_subscription(sub_id: int, body: SubscriptionUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return subscription_service.subscription_out(subscription_service.update_subscription(db, user, sub_id, body))


@router.post("/subscriptions/{sub_id}/activate", response_model=SubscriptionOut, summary="Convert the 3-day trial to the monthly plan")
def activate(sub_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return subscription_service.subscription_out(subscription_service.activate_subscription(db, user, sub_id))


@router.post("/subscriptions/{sub_id}/pause", response_model=ChangeResult, summary="Pause for a date range; no charge while paused")
def pause(sub_id: int, body: PauseIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return subscription_service.pause_subscription(db, user, sub_id, body.start_date, body.end_date)


@router.post("/subscriptions/{sub_id}/resume", response_model=ChangeResult)
def resume(sub_id: int, body: ResumeIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return subscription_service.resume_subscription(db, user, sub_id, body.resume_from)


@router.post("/subscriptions/{sub_id}/cancel", response_model=ChangeResult)
def cancel(sub_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return subscription_service.cancel_subscription(db, user, sub_id)


# ---- orders
@router.get("/orders", summary="Your upcoming/past meals")
def orders(subscription_id: Optional[int] = None, start: Optional[date] = None, end: Optional[date] = None, status: Optional[OrderStatus] = None,
           limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return subscription_service.list_orders(db, user, subscription_id=subscription_id, start=start, end=end, status=status.value if status else None, limit=limit, offset=offset)


@router.get("/orders/{order_id}", response_model=OrderOut)
def get_order(order_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return subscription_service.order_out(db, subscription_service.get_order(db, user, order_id))


@router.post("/orders/{order_id}/skip", response_model=OrderOut, summary="Skip a meal before the cutoff (affects only you)")
def skip(order_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return subscription_service.order_out(db, subscription_service.skip_order(db, user, order_id, True))


@router.post("/orders/{order_id}/unskip", response_model=OrderOut)
def unskip(order_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return subscription_service.order_out(db, subscription_service.skip_order(db, user, order_id, False))


@router.get("/orders/{order_id}/alternatives", response_model=List[MenuItemOut], summary="Dishes you can swap this meal with")
def alternatives(order_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return subscription_service.alternatives_for(db, user, order_id)


@router.post("/orders/{order_id}/swap", response_model=OrderOut, summary="Swap the dish before the cutoff")
def swap(order_id: int, body: SwapIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return subscription_service.order_out(db, subscription_service.swap_order(db, user, order_id, body.menu_item_id))


@router.get("/orders/{order_id}/tracking", response_model=TrackingOut)
def tracking(order_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return subscription_service.tracking(db, user, order_id)


@router.post("/guest-meals", response_model=OrderOut, status_code=201, summary="Book a one-off guest meal")
def guest_meal(body: GuestMealIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return subscription_service.order_out(db, subscription_service.add_guest_meal(db, user, body))


@router.post("/orders/{order_id}/refund-request", response_model=RefundOut, status_code=201, summary="'Didn't arrive' refund request")
def refund_request(order_id: int, body: RefundIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return subscription_service.refund_out(db, subscription_service.request_refund(db, user, order_id, body.reason))


@router.get("/refunds", response_model=List[RefundOut])
def my_refunds(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return [subscription_service.refund_out(db, r) for r in subscription_service.list_refunds(db, user)]


# ---- billing
@router.get("/subscriptions/{sub_id}/estimate", response_model=InvoiceOut, summary="Estimated bill for a month (your own share only)")
def estimate(sub_id: int, year: Optional[int] = Query(None, ge=2024, le=2100), month: Optional[int] = Query(None, ge=1, le=12),
             user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    sub = subscription_service.get_subscription(db, user, sub_id)
    today = today_local()
    return billing_service.estimate_month(db, sub, year or today.year, month or today.month)


@router.post("/subscriptions/{sub_id}/invoices", response_model=InvoiceOut, status_code=201, summary="Generate the invoice for a completed period")
def generate_invoice(sub_id: int, body: GenerateInvoiceIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return billing_service.invoice_out(billing_service.create_invoice_for_user(db, user, sub_id, body.period_start, body.period_end))


@router.get("/invoices", response_model=List[InvoiceOut])
def invoices(status: Optional[str] = Query(None, pattern="^(open|paid|void)$"), subscription_id: Optional[int] = None,
             user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return [billing_service.invoice_out(i) for i in billing_service.list_invoices(db, user, status, subscription_id)]


@router.get("/invoices/{invoice_id}", response_model=InvoiceOut)
def invoice(invoice_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return billing_service.invoice_out(billing_service.get_invoice(db, user, invoice_id))


@router.get("/credits", summary="Wallet credit from approved refunds")
def credits(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return billing_service.credit_balance(db, user)
