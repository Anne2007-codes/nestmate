# Nestmate

**Find a compatible flatmate, and share tiffin only if you want to.**

[Live demo](https://nestmate-dzog.vercel.app/)

## The problem

Students and young professionals moving to a new city need a compatible flatmate and reliable daily food. Habits such as sleep, cleanliness and guests often surface only after moving in, strangers are hard to trust, and splitting food bills causes disputes.

## The solution

Nestmate is a swipe-style flatmate finder with an optional built-in tiffin service. It has four layers:

1. **Identity and compatibility:** OTP sign-up, ID or college-email verification, lifestyle tags and dealbreakers
2. **Discovery and connection:** swipe cards, filters and room listings, with chat after a mutual match
3. **Optional tiffin:** individual or shared plans, where each person keeps their own diet and pays their own share
4. **Trust and living together:** reviews, report and block, rent splitting and a roommate agreement

## What's in the demo

- Sign-up and verification
- Profile and lifestyle tags
- Swipe discovery and filters
- Chat
- Room listings and map
- Tiffin plans, weekly menu, skip and pause

## Planned

- Rent-split calculator and roommate agreement template
- Notifications
- Premium features
- Provider dashboard
- Delivery tracking and refunds

## How it works

```mermaid
flowchart LR
    A[Sign up and verify] --> B[Build profile]
    B --> C[Swipe and filter]
    C --> D{Mutual match?}
    D -- Yes --> E[Chat and meet]
    D -- No --> C
    E -. optional .-> F[Choose tiffin plan]
```

## Proposed tech stack

This is the stack for the full product and may differ from what the demo uses.

| Layer | Choice |
|---|---|
| Web and provider dashboard | React |
| Mobile app | React Native |
| Backend | Node.js, Express |
| Chat | Socket.IO |
| Database | PostgreSQL with PostGIS |
| Notifications | Firebase Cloud Messaging |
| Storage | Cloud object storage |
| Deployment | Docker on a cloud host |

## Privacy

- Phone numbers stay hidden until both people agree to share them.
- Identity documents, phone numbers, locations and allergy details are sensitive. The design collects them only where needed, restricts access and lets users delete them.
