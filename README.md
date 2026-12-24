<div align="center">

# 🏠 Nestmate

### Find the right flatmate. Share meals only if you want to.

A swipe-style flatmate finder with an optional, pay-your-own-share tiffin service.

**[🚀 Live Demo](https://nestmate-dzog.vercel.app/)**

[Problem](#-the-problem) · [Solution](#-the-solution) · [Features](#-features) · [Architecture](#-architecture) · [Roadmap](#-build-status-and-roadmap)

</div>

---

## 🎯 The problem

Moving to a new city usually means solving two things at once: **whom to live with** and **what to eat**. Today these are arranged separately, through brokers, social media groups, listing sites and local vendors.

| Pain point | What goes wrong |
|---|---|
| Hidden habits | Sleep, cleanliness, smoking, pets and guests surface only after moving in |
| Trust | It is hard to tell whether a stranger or listing is genuine |
| Privacy | Sharing a number early can invite unwanted calls |
| Food | Flatmates eat differently, so one common order rarely suits everyone |
| Money | Splitting bills, skipped meals and absences by hand causes disputes |
| Providers | Tiffin vendors have little structured information on demand |

## 💡 The solution

| Layer | What it does |
|---|---|
| 🪪 **Identity and compatibility** | OTP sign-up, ID or college-email verification, lifestyle tags and dealbreakers |
| 🔍 **Discovery and connection** | Swipe cards, filters and room listings, with chat after a mutual match |
| 🍱 **Optional tiffin** | Solo or shared plans with individual diets and payments |
| 🛡️ **Trust and living together** | Reviews, report and block, rent splitting and a roommate agreement |

## ✨ What makes it different

- **Habits first:** matching uses daily habits and dealbreakers, not just rent and area.
- **Tiffin is never compulsory:** none, one person or the whole flat.
- **Fair billing:** a skip or pause affects only the person who makes it.
- **Private by default:** phone numbers stay hidden until both sides agree.

## 🧩 Features

The full product design is below. See [build status](#-build-status-and-roadmap) for what the demo includes.

<details open>
<summary><b>👤 Profile and compatibility</b></summary>

- Phone or email OTP sign-up with ID or college-email verification
- Photos, bio, budget, city, move-in date and gender preference
- Tags for sleep, cleanliness, smoking and drinking, pets, food, guests and work style
- Compatibility score from shared habits and dealbreakers
</details>

<details>
<summary><b>🔥 Discovery and chat</b></summary>

- Swipe right to like, left to skip
- "Has a room" and "Needs a room" modes
- Filters for area, rent, room type and furnishing
- In-app chat with icebreakers, plus video call or meet-up scheduling
</details>

<details>
<summary><b>🏘️ Room listings</b></summary>

- Photos, rent split, deposit and amenities
- Map view, favourites and shortlist
- "Tiffin included" tag and filter
</details>

<details>
<summary><b>🍱 Tiffin service</b></summary>

- Veg, non-veg, Jain or egg, with spice level and allergies
- Lunch, dinner or both, 6 or 7 days a week
- Weekly menu with skip or swap before the cutoff
- Pause without charge, a 3-day trial and one-off guest meals
- Provider ratings, hygiene and FSSAI-licence badges
</details>

<details>
<summary><b>🧑‍🍳 For providers</b></summary>

- Dashboard for plans, menus, delivery areas and prices
- Orders grouped by building or locality
- Discounts for flats with 3 or more subscribers
</details>

## 🔄 User journey

```mermaid
flowchart TD
    A[Sign up with OTP] --> B[Verify identity]
    B --> C[Set habits and dealbreakers]
    C --> D[Swipe, filter, browse rooms]
    D --> E{Mutual match?}
    E -- No --> D
    E -- Yes --> F[Chat and schedule a meet-up]
    F --> G{Want tiffin?}
    G -- No --> H[Live together]
    G -- Yes --> I[Choose solo or flat plan]
    I --> H
```

## 🧠 How compatibility works

1. Profiles that clash on a dealbreaker are excluded.
2. The remaining profiles are scored on shared habits.
3. A small boost applies only when both people want the same tiffin plan.

The design uses transparent, rule-based scoring.

## 🏗️ Architecture

This is the proposed design for the full product.

```mermaid
flowchart LR
    subgraph Clients
        W[React web app]
        M[React Native app]
        P[Provider dashboard]
    end
    W & M & P --> API[Node.js + Express API]
    W & M <--> S[Socket.IO chat]
    API --> DB[(PostgreSQL + PostGIS)]
    S --> DB
    API --> OS[(Object storage)]
    API --> J[Scheduled jobs]
    API --> PG[Payment gateway]
    API --> N[Firebase Cloud Messaging]
```

| Module | Input | Output |
|---|---|---|
| Authentication | Phone, email, ID | Verified account |
| Compatibility | Habits, dealbreakers, plan choice | Match score |
| Discovery | Mode, filters, swipes | Matches |
| Chat | Messages, consent | Conversation and number reveal |
| Listings | Room details, location | Nearby rooms |
| Tiffin plan | Diet, meals, skips, pauses | Daily order list |
| Billing | Plan, attendance, discounts | Individual charges and refunds |
| Trust and safety | Reports, reviews | Moderation and badges |

## 🛠️ Proposed tech stack

The demo may use a different stack.

| Layer | Choice |
|---|---|
| Frontend | React, React Native |
| Backend | Node.js, Express, Socket.IO |
| Database | PostgreSQL, PostGIS |
| Notifications | Firebase Cloud Messaging |
| Deployment | Docker on a cloud host |

## 🛡️ Safety and privacy

- Verified badges, report and block, and reviews from past flatmates
- Sensitive data is collected only where needed, access-restricted and deletable
- Unsafe behaviour reports go to admin review
- A missed meal cutoff is stated clearly in the app

## 🚦 Build status and roadmap

**In the demo**

- [x] Sign-up and verification
- [x] Profile and lifestyle tags
- [x] Swipe discovery and filters
- [x] Chat
- [x] Room listings and map
- [x] Tiffin plans, weekly menu, skip and pause

**Coming next**

- [ ] Rent-split calculator
- [ ] Roommate agreement template
- [ ] Notifications
- [ ] Provider dashboard
- [ ] Delivery tracking and refunds
- [ ] Premium: unlimited swipes, "Who liked me", boosted profile and special menus

## 📈 What we will measure

- Sign-ups that complete verification and a profile
- Matches that lead to a chat and a meet-up
- Trial-to-monthly tiffin conversion
- Missed-delivery and refund-request rates

User testing with students, working professionals and tiffin providers is planned.

---

<div align="center">

**Nestmate:** decide whom to live with and, if you wish, how to eat.

</div>
