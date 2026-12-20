# Nestmate API reference

Base URL: `http://localhost:8000/api/v1` (interactive docs at `/docs`).

Endpoints need `Authorization: Bearer <access_token>` unless listed under public. Role rules (provider, admin, premium) are enforced server-side.

Errors always look like `{"error": {"code": "...", "message": "...", "details": ...}}`. List endpoints return `{items, total, limit, offset}`.

## Auth & account

| Method | Path | Description |
|---|---|---|
| POST | `/api/v1/auth/request-otp` | Send a sign-up / login OTP to a phone or email |
| POST | `/api/v1/auth/verify-otp` | Verify the OTP; creates the account on first use |
| POST | `/api/v1/auth/refresh` | Exchange a refresh token for new tokens |
| POST | `/api/v1/auth/logout-all` | Invalidate every session of the current user |
| POST | `/api/v1/auth/link-identifier/request` | Add the missing phone/email to your account (step 1) |
| POST | `/api/v1/auth/link-identifier/confirm` | Add the missing phone/email to your account (step 2) |
| GET | `/api/v1/users/me` | Me |
| DELETE | `/api/v1/users/me` | Delete your account and personal data |
| PATCH | `/api/v1/users/me` | Update Me |
| POST | `/api/v1/users/me/devices` | Register a push-notification device token |
| DELETE | `/api/v1/users/me/devices` | Unregister Device |

## Verification

| Method | Path | Description |
|---|---|---|
| POST | `/api/v1/verification/college-email/request` | College Request |
| POST | `/api/v1/verification/college-email/confirm` | College Confirm |
| POST | `/api/v1/verification/id-document` | Upload an ID document for admin review (JPEG/PNG/WebP/PDF) |
| GET | `/api/v1/verification/id-documents` | My Documents |
| DELETE | `/api/v1/verification/id-documents/{doc_id}` | Delete an uploaded ID document and its file |

## Profiles

| Method | Path | Description |
|---|---|---|
| GET | `/api/v1/profiles/me` | My Profile |
| PUT | `/api/v1/profiles/me` | Create or update your profile, lifestyle tags and dealbreakers |
| POST | `/api/v1/profiles/me/photos` | Upload Photo |
| DELETE | `/api/v1/profiles/me/photos/{photo_id}` | Delete Photo |
| GET | `/api/v1/profiles/{user_id}` | View someone's profile card (with compatibility if you have a profile) |
| GET | `/api/v1/profiles/{user_id}/compatibility` | Compatibility |

## Discovery & swiping

| Method | Path | Description |
|---|---|---|
| GET | `/api/v1/discovery` | Swipe cards ranked by compatibility; dealbreaker clashes are excluded |
| POST | `/api/v1/discovery/swipes` | Swipe right (like) or left (skip) |
| GET | `/api/v1/discovery/quota` | Quota |
| GET | `/api/v1/discovery/likes-me` | Premium: who liked me |

## Matches & chat

| Method | Path | Description |
|---|---|---|
| GET | `/api/v1/matches` | My Matches |
| GET | `/api/v1/matches/{match_id}` | Get Match |
| GET | `/api/v1/chat/icebreakers` | Icebreakers |
| GET | `/api/v1/matches/{match_id}/messages` | Messages |
| POST | `/api/v1/matches/{match_id}/messages` | Send Message |
| PUT | `/api/v1/matches/{match_id}/phone-consent` | Agree (or withdraw) to share your phone number |
| GET | `/api/v1/matches/{match_id}/contact` | The other person's phone number, only once both agreed |
| POST | `/api/v1/matches/{match_id}/meetups` | Propose a video call or in-person meet-up |
| GET | `/api/v1/matches/{match_id}/meetups` | Meetups |
| POST | `/api/v1/meetups/{meetup_id}/respond` | Respond |

## Room listings

| Method | Path | Description |
|---|---|---|
| POST | `/api/v1/listings` | Post a room |
| GET | `/api/v1/listings` | Search rooms, optionally around a point (lat/lng/radius_km) |
| GET | `/api/v1/listings/map` | Map view: markers inside a bounding box |
| GET | `/api/v1/listings/mine` | Mine |
| GET | `/api/v1/listings/favorites` | Your shortlist |
| GET | `/api/v1/listings/{listing_id}` | Get One |
| PATCH | `/api/v1/listings/{listing_id}` | Update |
| DELETE | `/api/v1/listings/{listing_id}` | Delete |
| PUT | `/api/v1/listings/{listing_id}/favorite` | Favorite |
| DELETE | `/api/v1/listings/{listing_id}/favorite` | Unfavorite |
| POST | `/api/v1/listings/{listing_id}/photos` | Add Photo |
| DELETE | `/api/v1/listings/{listing_id}/photos/{photo_id}` | Delete Photo |

## Flats, rent split & agreement

| Method | Path | Description |
|---|---|---|
| GET | `/api/v1/flats` | My Flats |
| POST | `/api/v1/flats` | Create a flat with matched flatmates |
| GET | `/api/v1/flats/{flat_id}` | Get Flat |
| PATCH | `/api/v1/flats/{flat_id}` | Update |
| POST | `/api/v1/flats/{flat_id}/invite` | Invite |
| POST | `/api/v1/flats/{flat_id}/accept` | Accept |
| POST | `/api/v1/flats/{flat_id}/decline` | Decline |
| POST | `/api/v1/flats/{flat_id}/leave` | Leave |
| PUT | `/api/v1/flats/{flat_id}/members/{member_id}/weight` | Room weight used by weighted rent splits |
| GET | `/api/v1/flats/{flat_id}/rent-split` | Split the flat's rent/utilities between its members |
| POST | `/api/v1/tools/rent-split` | Stand-alone rent-split calculator (no account data needed) |
| GET | `/api/v1/tools/agreement-template` | Roommate agreement template (chores, rules, bills) |
| GET | `/api/v1/flats/{flat_id}/agreement` | Get Agreement |
| PUT | `/api/v1/flats/{flat_id}/agreement` | Create/update the agreement (editing resets signatures) |
| POST | `/api/v1/flats/{flat_id}/agreement/sign` | Sign |
| GET | `/api/v1/flats/{flat_id}/tiffin` | Who in the flat takes tiffin, each person's own cost and group discount status |
| POST | `/api/v1/flats/{flat_id}/tiffin/invite` | Suggest a tiffin plan to your flatmates |

## Tiffin (customer)

| Method | Path | Description |
|---|---|---|
| GET | `/api/v1/tiffin/providers` | Search tiffin providers |
| GET | `/api/v1/tiffin/providers/suggestions` | Providers ranked for your food habits and area |
| GET | `/api/v1/tiffin/providers/{provider_id}` | Provider |
| GET | `/api/v1/tiffin/providers/{provider_id}/menu` | Weekly menu in advance (festival/fasting items need Premium) |
| GET | `/api/v1/tiffin/providers/{provider_id}/reviews` | Provider Reviews |
| PUT | `/api/v1/tiffin/providers/{provider_id}/reviews` | Rate a provider (after at least one delivered meal) |
| GET | `/api/v1/tiffin/plans` | Plans |
| POST | `/api/v1/tiffin/subscriptions` | Subscribe alone or inside a flat; own diet, spice level and allergies |
| GET | `/api/v1/tiffin/subscriptions` | My Subscriptions |
| GET | `/api/v1/tiffin/subscriptions/{sub_id}` | Get Subscription |
| PATCH | `/api/v1/tiffin/subscriptions/{sub_id}` | Update Subscription |
| POST | `/api/v1/tiffin/subscriptions/{sub_id}/activate` | Convert the 3-day trial to the monthly plan |
| POST | `/api/v1/tiffin/subscriptions/{sub_id}/pause` | Pause for a date range; no charge while paused |
| POST | `/api/v1/tiffin/subscriptions/{sub_id}/resume` | Resume |
| POST | `/api/v1/tiffin/subscriptions/{sub_id}/cancel` | Cancel |
| GET | `/api/v1/tiffin/orders` | Your upcoming/past meals |
| GET | `/api/v1/tiffin/orders/{order_id}` | Get Order |
| POST | `/api/v1/tiffin/orders/{order_id}/skip` | Skip a meal before the cutoff (affects only you) |
| POST | `/api/v1/tiffin/orders/{order_id}/unskip` | Unskip |
| GET | `/api/v1/tiffin/orders/{order_id}/alternatives` | Dishes you can swap this meal with |
| POST | `/api/v1/tiffin/orders/{order_id}/swap` | Swap the dish before the cutoff |
| GET | `/api/v1/tiffin/orders/{order_id}/tracking` | Tracking |
| POST | `/api/v1/tiffin/guest-meals` | Book a one-off guest meal |
| POST | `/api/v1/tiffin/orders/{order_id}/refund-request` | 'Didn't arrive' refund request |
| GET | `/api/v1/tiffin/refunds` | My Refunds |
| GET | `/api/v1/tiffin/subscriptions/{sub_id}/estimate` | Estimated bill for a month (your own share only) |
| POST | `/api/v1/tiffin/subscriptions/{sub_id}/invoices` | Generate the invoice for a completed period |
| GET | `/api/v1/tiffin/invoices` | Invoices |
| GET | `/api/v1/tiffin/invoices/{invoice_id}` | Invoice |
| GET | `/api/v1/tiffin/credits` | Wallet credit from approved refunds |

## Tiffin provider dashboard

| Method | Path | Description |
|---|---|---|
| GET | `/api/v1/providers/me` | My Profile |
| POST | `/api/v1/providers/me` | Create or update your provider profile (FSSAI licence is checked by an admin) |
| GET | `/api/v1/providers/me/dashboard` | Dashboard |
| GET | `/api/v1/providers/me/plans` | My Plans |
| POST | `/api/v1/providers/me/plans` | Create Plan |
| PATCH | `/api/v1/providers/me/plans/{plan_id}` | Update Plan |
| PUT | `/api/v1/providers/me/menu` | Publish/update menu items (bulk, idempotent) |
| DELETE | `/api/v1/providers/me/menu/{item_id}` | Delete Menu Item |
| GET | `/api/v1/providers/me/orders` | Daily order board grouped by building or locality |
| POST | `/api/v1/providers/me/orders/status` | Update delivery status for one or many orders |
| GET | `/api/v1/providers/me/subscribers` | Subscribers |
| GET | `/api/v1/providers/me/refunds` | Refunds |
| POST | `/api/v1/providers/me/refunds/{refund_id}/resolve` | Resolve Refund |
| GET | `/api/v1/providers/me/invoices` | Invoices |

## Payments

| Method | Path | Description |
|---|---|---|
| POST | `/api/v1/payments/invoices/{invoice_id}/checkout` | Start paying your own invoice |
| POST | `/api/v1/payments/premium/checkout` | Start buying Nestmate Premium |
| POST | `/api/v1/payments/razorpay/verify` | Verify the Razorpay checkout result |
| POST | `/api/v1/payments/razorpay/webhook` | Razorpay server-to-server webhook |
| POST | `/api/v1/payments/{payment_id}/confirm` | Provider/admin confirms a cash or UPI payment (manual mode) |
| GET | `/api/v1/payments` | My Payments |
| GET | `/api/v1/payments/{payment_id}/receipt` | Receipt |

## Premium

| Method | Path | Description |
|---|---|---|
| GET | `/api/v1/premium` | Status |
| POST | `/api/v1/premium/boost` | Premium: boost your profile in discovery |

## Trust, safety & notifications

| Method | Path | Description |
|---|---|---|
| GET | `/api/v1/blocks` | Blocks |
| POST | `/api/v1/blocks` | Block |
| DELETE | `/api/v1/blocks/{user_id}` | Unblock |
| POST | `/api/v1/reports` | Report a user, listing or tiffin provider for admin review |
| PUT | `/api/v1/users/{user_id}/reviews` | Review a past flatmate |
| GET | `/api/v1/users/{user_id}/reviews` | Reviews |
| GET | `/api/v1/notifications` | Notifications |
| POST | `/api/v1/notifications/read-all` | Read All |
| POST | `/api/v1/notifications/{notification_id}/read` | Read One |

## Admin

| Method | Path | Description |
|---|---|---|
| GET | `/api/v1/admin/stats` | Stats |
| GET | `/api/v1/admin/reports` | Reports |
| POST | `/api/v1/admin/reports/{report_id}/resolve` | Resolve Report |
| POST | `/api/v1/admin/users/{user_id}/suspend` | Suspend |
| POST | `/api/v1/admin/users/{user_id}/unsuspend` | Unsuspend |
| GET | `/api/v1/admin/id-documents` | Pending Documents |
| GET | `/api/v1/admin/id-documents/{doc_id}/file` | Download the private ID file for review |
| POST | `/api/v1/admin/id-documents/{doc_id}/review` | Review Document |
| POST | `/api/v1/admin/providers/{provider_id}/fssai-review` | Verify FSSAI licence and set the hygiene badge |
| POST | `/api/v1/admin/refunds/{refund_id}/resolve` | Resolve Refund |
| POST | `/api/v1/admin/payments/{payment_id}/confirm` | Confirm a manual payment (e.g. Premium) |
| POST | `/api/v1/admin/jobs/run-maintenance` | Run the scheduler job now |

## Health

| Method | Path | Description |
|---|---|---|
| GET | `/health` | Health |
