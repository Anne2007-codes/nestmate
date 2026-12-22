from datetime import date, datetime
from typing import List, Optional

from pydantic import BaseModel, Field, model_validator


class GenerateInvoiceIn(BaseModel):
    period_start: date
    period_end: date

    @model_validator(mode="after")
    def _check(self):
        if self.period_end < self.period_start:
            raise ValueError("period_end cannot be before period_start")
        if (self.period_end - self.period_start).days > 62:
            raise ValueError("An invoice can cover at most 62 days")
        return self


class InvoiceLine(BaseModel):
    description: str
    meal_type: str
    unit_price: float
    meals: int
    amount: float
    is_guest: bool
    is_trial: bool


class InvoiceOut(BaseModel):
    id: Optional[int] = None
    subscription_id: int
    provider_id: int
    period_start: date
    period_end: date
    line_items: List[InvoiceLine]
    subtotal: float
    discount_pct: float
    discount_amount: float
    credit_applied: float
    total: float
    currency: str
    status: str
    paid_at: Optional[datetime] = None


class CheckoutOut(BaseModel):
    payment_id: int
    gateway: str
    status: str
    amount: float
    currency: str
    gateway_order_id: Optional[str] = None
    gateway_key_id: Optional[str] = None
    instructions: Optional[str] = None


class RazorpayVerifyIn(BaseModel):
    razorpay_order_id: str
    razorpay_payment_id: str
    razorpay_signature: str


class PaymentOut(BaseModel):
    id: int
    purpose: str
    invoice_id: Optional[int]
    amount: float
    currency: str
    gateway: str
    status: str
    paid_at: Optional[datetime]
    created_at: datetime


class ManualConfirmIn(BaseModel):
    method_note: Optional[str] = Field(default=None, max_length=120, description="e.g. 'cash', 'UPI ref 12345'")


class ReceiptOut(BaseModel):
    receipt_number: str
    payment: PaymentOut
    payer: dict
    invoice: Optional[InvoiceOut]
    description: str
