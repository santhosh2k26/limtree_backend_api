from typing import Any, Literal
from pydantic import BaseModel, Field


BusinessId = Literal["riyaa-trends", "glow-home", "earkart"]
ProductStatus = Literal["active", "draft", "archived"]
FulfillmentStatus = Literal["Confirmed", "Packed", "Shipped", "Out for Delivery", "Delivered", "Cancelled"]
PaymentStatus = Literal["Pending", "Paid", "Failed", "Refund Initiated", "Refunded"]
ReturnStatus = Literal["requested", "approved", "rejected", "refunded"]
DiscountType = Literal["percent", "flat"]


# ---------- Businesses ----------
class BusinessOut(BaseModel):
    id: str
    name: str
    tagline: str
    category: str
    description: str | None = None
    badge: str | None = None
    banner_img: str | None = None
    attributes: list[str] | None = None
    hsn_code: str
    gst_rate: float
    return_window_days: int
    created_at: str


# ---------- Products ----------
class ProductCreate(BaseModel):
    id: str | None = None
    business_id: BusinessId
    name: str = Field(min_length=1, max_length=200)
    category: str = Field(min_length=1, max_length=100)
    sku: str = Field(min_length=1, max_length=64)
    description: str | None = None
    base_price: float = Field(ge=0)
    sale_price: float = Field(ge=0)
    status: ProductStatus = "active"
    rating: float = Field(default=5.0, ge=0, le=5)
    reviews_count: int = Field(default=0, ge=0)
    hsn_code: str = ""
    images: list[str] = Field(default_factory=list)
    components: list[Any] | dict[str, Any] | None = None
    spin_360: list[str] | dict[str, Any] | None = None
    features: list[str] | dict[str, Any] | None = None


class ProductUpdate(BaseModel):
    business_id: BusinessId | None = None
    name: str | None = Field(default=None, min_length=1, max_length=200)
    category: str | None = Field(default=None, min_length=1, max_length=100)
    sku: str | None = None
    description: str | None = None
    base_price: float | None = Field(default=None, ge=0)
    sale_price: float | None = Field(default=None, ge=0)
    status: ProductStatus | None = None
    rating: float | None = Field(default=None, ge=0, le=5)
    reviews_count: int | None = Field(default=None, ge=0)
    hsn_code: str | None = None
    images: list[str] | None = None
    components: list[Any] | dict[str, Any] | None = None
    spin_360: list[str] | dict[str, Any] | None = None
    features: list[str] | dict[str, Any] | None = None


class ProductOut(BaseModel):
    id: str
    business_id: BusinessId
    name: str
    category: str
    sku: str
    description: str | None
    base_price: float
    sale_price: float
    status: ProductStatus
    rating: float
    reviews_count: int
    hsn_code: str
    images: list[str]
    components: Any = None
    spin_360: Any = None
    features: Any = None
    stock: int = 0
    created_at: str
    updated_at: str


# ---------- Customers ----------
class CustomerCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: str = Field(min_length=3, max_length=160)
    phone: str = Field(min_length=5, max_length=30)
    address_line1: str = Field(min_length=2, max_length=255)
    city: str = Field(min_length=1, max_length=100)
    state: str = Field(min_length=1, max_length=100)
    pincode: str = Field(min_length=3, max_length=20)
    country: str = "India"


class CustomerUpdate(BaseModel):
    name: str | None = None
    phone: str | None = None
    address_line1: str | None = None
    city: str | None = None
    state: str | None = None
    pincode: str | None = None
    country: str | None = None


class CustomerOut(BaseModel):
    id: int
    name: str
    email: str
    phone: str
    address_line1: str
    city: str
    state: str
    pincode: str
    country: str
    created_at: str


# ---------- Promo Codes ----------
class PromoCodeCreate(BaseModel):
    code: str = Field(min_length=2, max_length=50)
    discount_type: DiscountType
    discount_value: float = Field(gt=0)
    min_order_amount: float = Field(default=0, ge=0)
    max_discount: float | None = Field(default=None, gt=0)
    is_active: bool = True
    expires_at: str | None = None


class PromoCodeOut(BaseModel):
    code: str
    discount_type: DiscountType
    discount_value: float
    min_order_amount: float
    max_discount: float | None
    is_active: bool
    expires_at: str | None
    created_at: str


# ---------- Cart ----------
class CartItemUpsert(BaseModel):
    product_id: str
    quantity: int = Field(default=1, ge=1)
    selected_size: str = ""
    selected_variant: str = ""


class CartItemUpdate(BaseModel):
    quantity: int = Field(ge=1)


class CartItemOut(BaseModel):
    id: int
    session_id: str
    product_id: str
    product_name: str
    business_id: BusinessId
    unit_price: float
    gst_rate: float
    quantity: int
    selected_size: str
    selected_variant: str
    line_total: float
    images: list[str]


class CartSummaryOut(BaseModel):
    session_id: str
    items: list[CartItemOut]
    subtotal: float
    discount_amount: float
    gst_amount: float
    shipping_charge: float
    total_amount: float
    coupon_applied: str | None = None


# ---------- Wishlist ----------
class WishlistAdd(BaseModel):
    product_id: str


class WishlistItemOut(BaseModel):
    id: int
    session_id: str
    product_id: str
    product_name: str
    business_id: BusinessId
    sale_price: float
    images: list[str]
    created_at: str


# ---------- Orders ----------
class OrderItemIn(BaseModel):
    product_id: str
    quantity: int = Field(ge=1)
    selected_size: str | None = None
    selected_variant: str | None = None


class OrderItemOut(BaseModel):
    id: int
    order_id: str
    product_id: str
    business_id: BusinessId
    product_name: str
    selected_size: str | None
    selected_variant: str | None
    quantity: int
    unit_price: float
    gst_rate: float
    line_total: float


class OrderCreate(BaseModel):
    session_id: str = "default"
    customer_id: int | None = None
    customer_name: str = Field(min_length=1, max_length=120)
    customer_email: str = Field(min_length=3, max_length=160)
    customer_phone: str = Field(min_length=5, max_length=30)
    shipping_address: str = Field(min_length=3, max_length=500)
    city: str = ""
    state: str = ""
    pincode: str = ""
    items: list[OrderItemIn] | None = None
    coupon_applied: str | None = None
    shipping_method: str = "Standard Delivery"
    payment_method: str = "Razorpay Test Gateway"
    payment_transaction_id: str | None = None
    payment_status: PaymentStatus = "Paid"
    clear_cart: bool = True
    send_confirmation_email: bool = True


class OrderStatusUpdate(BaseModel):
    fulfillment_status: FulfillmentStatus
    payment_status: PaymentStatus | None = None
    tracking_number: str | None = None
    send_status_email: bool = False


class OrderOut(BaseModel):
    order_id: str
    invoice_number: str
    customer_id: int | None
    customer_snapshot: dict[str, Any]
    items: list[OrderItemOut]
    subtotal: float
    discount_amount: float
    coupon_applied: str | None
    shipping_charge: float
    shipping_method: str
    tax_breakdown: dict[str, Any]
    total_amount: float
    payment_status: PaymentStatus
    payment_method: str
    payment_transaction_id: str | None
    fulfillment_status: FulfillmentStatus
    tracking_number: str | None
    carrier: str | None
    tracking_url: str | None
    lifo_allocations: list[dict[str, Any]] | None = None
    created_at: str


# ---------- Returns ----------
class ReturnCreate(BaseModel):
    order_id: str
    product_id: str
    reason: str = Field(min_length=2, max_length=500)


class ReturnStatusUpdate(BaseModel):
    status: ReturnStatus
    refund_amount: float | None = Field(default=None, ge=0)
    restock: bool = True
    restock_quantity: int = Field(default=1, ge=1)


class ReturnOut(BaseModel):
    id: str
    order_id: str
    product_id: str
    reason: str
    status: ReturnStatus
    refund_amount: float
    created_at: str
    updated_at: str


# ---------- Inventory (LIFO Batches) ----------
class InventoryBatchCreate(BaseModel):
    product_id: str
    batch_code: str = Field(min_length=1, max_length=64)
    quantity: int = Field(ge=1)
    cost_price: float = Field(ge=0)
    expiry_date: str | None = None


class InventoryBatchOut(BaseModel):
    id: str
    product_id: str
    batch_code: str
    quantity: int
    cost_price: float
    expiry_date: str | None
    created_at: str


# ---------- Store Settings ----------
class StoreSettingsUpdate(BaseModel):
    store_name: str | None = None
    tagline: str | None = None
    support_email: str | None = None
    support_phone: str | None = None
    support_whatsapp: str | None = None
    support_hours: str | None = None
    free_shipping_threshold: float | None = Field(default=None, ge=0)
    standard_shipping_rate: float | None = Field(default=None, ge=0)
    express_shipping_rate: float | None = Field(default=None, ge=0)
    hide_out_of_stock: bool | None = None
    return_eligible_days: int | None = Field(default=None, ge=0)


# ---------- Email & OTP ----------
class EmailSendRequest(BaseModel):
    recipient: str = Field(min_length=3, max_length=254)
    subject: str | None = None
    template_key: str | None = None
    variables: dict[str, Any] = Field(default_factory=dict)
    html_body: str | None = None
    text_body: str | None = None
    email_type: str = "general"
    metadata: dict[str, Any] = Field(default_factory=dict)


class OtpSendRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    purpose: str = "otp_verification"


class OtpVerifyRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    otp: str = Field(min_length=4, max_length=12)
    purpose: str = "otp_verification"


class EmailTemplateCreate(BaseModel):
    template_key: str = Field(min_length=1, max_length=100)
    name: str = Field(min_length=1, max_length=150)
    subject: str = Field(min_length=1, max_length=300)
    html_body: str
    text_body: str | None = None
    variables: list[str] = Field(default_factory=list)
    is_active: bool = True


class EmailTemplateUpdate(BaseModel):
    name: str | None = None
    subject: str | None = None
    html_body: str | None = None
    text_body: str | None = None
    variables: list[str] | None = None
    is_active: bool | None = None
