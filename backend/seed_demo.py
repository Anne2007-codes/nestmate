"""Idempotently seed the local Nestmate database with hackathon demo content.

Usage (defaults reproduce the original small dataset):
    python seed_demo.py
    python seed_demo.py --students 150 --rooms 80 --providers 40 --matches 40 --flats 30 --swipes 400
"""
from __future__ import annotations

import argparse
import html
import random
from datetime import timedelta

from app.core.database import SessionLocal, init_db
from app.core.timeutils import today_local, now_utc
from app.models import (
    Agreement, Flat, FlatMember, Listing, Match, Media, MenuItem, Message, Profile,
    ProviderReview, Swipe, TiffinPlan, TiffinProvider, User,
)
from app.services.storage_service import PUBLIC_DIR

DEMO_EMAIL = "demo@nestmate.test"
DEMO_PHONE = "+919900000001"
CITY = "Bengaluru"

# NOTE: new localities are appended so indexes of the original 25 stay stable.
LOCALITIES = [
    "Koramangala", "HSR Layout", "BTM Layout", "Indiranagar", "Jayanagar",
    "JP Nagar", "Marathahalli", "Whitefield", "Bellandur", "Electronic City",
    "Rajajinagar", "Malleshwaram", "Basavanagudi", "Hebbal", "Yelahanka",
    "Domlur", "Ulsoor", "Banashankari", "Sarjapur Road", "Kalyan Nagar",
    "Kengeri", "Vijayanagar", "CV Raman Nagar", "Thanisandra", "RT Nagar",
    "Bannerghatta Road", "Nagarbhavi", "Hennur", "KR Puram", "Bommanahalli",
    "Frazer Town", "Richmond Town", "Yeshwanthpur", "Mathikere", "Hosur Road",
]
STUDENTS = [
    ("Aarav Sharma", "Computer Science student who plays weekend cricket and makes excellent chai."),
    ("Meera Nair", "Design student, plant parent and enthusiastic Sunday dosa-maker."),
    ("Kabir Khan", "Engineering student into indie games, late-night coding and filter coffee."),
    ("Isha Patel", "MBA student looking for a calm, friendly place near campus."),
    ("Rohan Kulkarni", "Mechanical engineering student, cyclist and tidy shared-kitchen regular."),
    ("Tara Menon", "Psychology student who loves books, long walks and movie nights."),
    ("Dev Shah", "Data science student and amateur photographer; usually up early."),
    ("Ananya Rao", "Architecture student, sketchbook always in hand, happy to share chores."),
    ("Arjun Das", "Commerce student who follows football and cooks Bengali comfort food."),
    ("Sana Ahmed", "Biotech student, badminton player and big fan of weekend markets."),
    ("Vihaan Joshi", "Electronics student who enjoys music, board games and a quiet study corner."),
    ("Nisha Reddy", "Law student, coffee enthusiast and thoughtful communicator."),
    ("Aditya Bose", "Film student who likes old Hindi cinema and trying new food spots."),
    ("Diya Kapoor", "Nursing student with a busy schedule and a soft spot for rescue dogs."),
    ("Karthik Iyer", "Civil engineering student, runner and reliable grocery-list keeper."),
    ("Aditi Singh", "Economics student, enjoys baking and keeps common areas organised."),
    ("Neil Fernandes", "Media student and guitarist; always up for a neighbourhood gig."),
    ("Pooja Verma", "Pharmacy student who prefers a peaceful home and home-cooked meals."),
    ("Siddharth Roy", "Physics student, astronomy fan and weekend football player."),
    ("Kavya Pillai", "English literature student who collects novels and makes great playlists."),
    ("Rahul Bhat", "IT student, badminton regular and enthusiastic home chef."),
    ("Zoya Mirza", "Fashion student, loves thrifting and is considerate about shared spaces."),
    ("Manav Gupta", "Robotics student with a practical streak and a fondness for pets."),
    ("Ritika Ghosh", "Statistics student, yoga beginner and fan of neighbourhood cafés."),
    ("Omkar Jadhav", "Environmental science student who cycles and avoids food waste."),
]

# Pools used to generate extra students beyond the hand-written list.
FIRST_NAMES = [
    "Aarush", "Advik", "Anika", "Bhavya", "Chirag", "Darshan", "Eshaan", "Fatima", "Gauri", "Harsh",
    "Ishaan", "Jiya", "Kiran", "Lakshmi", "Mihir", "Navya", "Oviya", "Pranav", "Riya", "Samar",
    "Tanvi", "Uday", "Vaani", "Yash", "Zara", "Akash", "Bela", "Charu", "Deepak", "Esha",
    "Farhan", "Gayatri", "Hari", "Inaya", "Jatin", "Kritika", "Lokesh", "Mansi", "Nikhil", "Preeti",
]
LAST_NAMES = [
    "Agarwal", "Banerjee", "Chopra", "Desai", "Eswaran", "Fernandez", "Gowda", "Hegde", "Iqbal", "Jain",
    "Krishnan", "Lal", "Mehta", "Naidu", "Oberoi", "Prabhu", "Qureshi", "Rastogi", "Shetty", "Tiwari",
    "Upadhyay", "Venkatesh", "Warrier", "Yadav", "Zachariah", "Bhatt", "Chandra", "Dutta", "Gill", "Hussain",
]
FIELDS = [
    "Computer Science", "Mechanical engineering", "Design", "Commerce", "Biotech", "Law", "Architecture",
    "Psychology", "Economics", "Data science", "Media", "Pharmacy", "Statistics", "Civil engineering", "MBA",
]
HOBBIES = [
    "cricket", "filter coffee", "indie music", "football", "badminton", "baking", "photography", "cycling",
    "board games", "trekking", "reading", "yoga", "gaming", "cooking", "movies", "gardening",
]
BIO_TEMPLATES = [
    "{field} student who enjoys {h1} and {h2}; keeps shared spaces tidy.",
    "{field} student, big on {h1}, always up for {h2} on weekends.",
    "Easygoing {field} student looking for a friendly flat. Into {h1} and {h2}.",
    "{field} student who loves {h1}; quiet on weekdays, social on weekends.",
]

ROOMS = [
    ("Sunny private room with balcony", "private", "furnished", 12500, 38000),
    ("Shared room near college shuttle", "shared", "semi_furnished", 7600, 18000),
    ("Quiet study room in a 3BHK", "private", "furnished", 14500, 45000),
    ("Compact room, walk to metro", "private", "semi_furnished", 11000, 30000),
    ("Twin-share room with terrace access", "shared", "furnished", 8500, 20000),
    ("Bright room in a student-friendly flat", "private", "furnished", 13800, 42000),
    ("Affordable room near the bus stop", "private", "unfurnished", 9200, 25000),
    ("Garden-facing room in a calm lane", "private", "semi_furnished", 11700, 32000),
    ("Spacious shared room, work desk included", "shared", "furnished", 7900, 18000),
    ("Top-floor room with a large window", "private", "furnished", 15200, 50000),
    ("Cosy room near cafés and campus", "private", "semi_furnished", 10500, 28000),
    ("Two-bedroom flat, one room available", "private", "furnished", 16000, 50000),
    ("PG room with meals available nearby", "shared", "semi_furnished", 7200, 15000),
    ("Well-ventilated room, attached balcony", "private", "furnished", 14200, 40000),
    ("Budget room in a friendly 2BHK", "private", "unfurnished", 8800, 24000),
    ("Room by the park, furnished and sunny", "private", "furnished", 13200, 36000),
    ("Shared room with a dedicated study nook", "shared", "furnished", 8100, 17000),
    ("Independent room near the tech corridor", "private", "semi_furnished", 12000, 33000),
    ("Modern room with reliable Wi-Fi", "private", "furnished", 15500, 48000),
    ("Peaceful room in a family-run building", "private", "semi_furnished", 9800, 26000),
]
PROVIDERS = [
    ("Amma's Bengaluru Kitchen", "Koramangala", 92, 4.8),
    ("Campus Tiffin Co.", "HSR Layout", 105, 4.6),
    ("Namma Oota Meals", "BTM Layout", 88, 4.7),
    ("Dabba Diaries", "Indiranagar", 118, 4.9),
    ("Swaad Ghar Kitchen", "Jayanagar", 95, 4.5),
    ("FreshFork Tiffins", "JP Nagar", 125, 4.7),
    ("The Millet Box", "Marathahalli", 112, 4.6),
    ("Udupi Student Meals", "Whitefield", 85, 4.4),
    ("Green Leaf Tiffin", "Bellandur", 110, 4.8),
    ("Ghar Ka Khana", "Electronic City", 98, 4.5),
    ("Pepper & Curry", "Rajajinagar", 135, 4.9),
    ("Daily Dose Kitchen", "Malleshwaram", 102, 4.6),
    ("Thindi Express", "Domlur", 90, 4.3),
    ("Annapoorna Meal Service", "Sarjapur Road", 115, 4.7),
    ("Little Lunchbox", "Kalyan Nagar", 108, 4.5),
]
PROVIDER_PREFIXES = [
    "Sri", "Namma", "Home Plate", "Tasty Bites", "Spice Route", "Curry Leaf", "Ragi", "Masala Mane",
    "Fresh Dabba", "Southern Spoon", "Lunch Hub", "Rotti Ghar",
]
PROVIDER_SUFFIXES = ["Kitchen", "Tiffins", "Meals", "Foods", "Catering", "Dabba Service"]

MENU_BY_DIET = {
    "veg": [
        ("Rajma chawal", "Paneer bhurji with phulka"), ("Aloo gobi, dal and roti", "Veg pulao with raita"),
        ("Chole with jeera rice", "Palak paneer and roti"), ("Kadhi chawal", "Mixed veg paratha"),
        ("Sambar rice with poriyal", "Matar paneer and jeera rice"), ("Masala dosa and chutney", "Veg biryani with raita"),
        ("Dal khichdi and papad", "Seasonal veg thali"),
    ],
    "non_veg": [
        ("Chicken curry with rice", "Egg masala and phulka"), ("Pepper chicken with rice", "Chicken pulao"),
        ("Fish curry and steamed rice", "Chicken keema with roti"), ("Egg curry with jeera rice", "Chicken biryani"),
        ("Chicken sukka and rice", "Home-style chicken thali"), ("Boiled egg curry and roti", "Fish fry with lemon rice"),
        ("Chicken pulao with raita", "Egg bhurji and paratha"),
    ],
    "egg": [
        ("Masala omelette with roti", "Egg curry and jeera rice"), ("Egg bhurji with pav", "Veg pulao with raita"),
        ("Boiled egg curry and rice", "Paneer tikka wrap"), ("Egg dosa with chutney", "Dal tadka and rice"),
        ("Cheese omelette with toast", "Matar paneer with roti"), ("Egg fried rice", "Chole kulche"),
        ("Egg paratha with curd", "Veg thali"),
    ],
    "jain": [
        ("Jain dal and steamed rice", "Paneer curry without root vegetables"),
        ("Jain kadhi with rice", "Moong dal khichdi"), ("Paneer bhurji and roti", "Jain veg pulao"),
        ("Dahi rice with cucumber", "Jain chole with phulka"), ("Toor dal and rice", "Paneer tikka with roti"),
        ("Jain thali with seasonal veg", "Lemon rice and curd"), ("Moong khichdi and papad", "Paneer pulao"),
    ],
}
INTERESTS = [
    ["cricket", "chai", "music"], ["design", "plants", "cooking"], ["gaming", "coding", "football"],
    ["reading", "yoga", "coffee"], ["cycling", "photography", "food"], ["movies", "badminton", "books"],
]


# ----------------------------------------------------------------------------
# Deterministic data generators (same inputs -> same output, so re-runs stay idempotent)
# ----------------------------------------------------------------------------
def build_students(count: int) -> list[tuple[str, str]]:
    rng = random.Random(42)
    out = list(STUDENTS[:count])
    while len(out) < count:
        name = f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)}"
        h1, h2 = rng.sample(HOBBIES, 2)
        bio = rng.choice(BIO_TEMPLATES).format(field=rng.choice(FIELDS), h1=h1, h2=h2)
        out.append((name, bio))
    return out


def build_providers(count: int) -> list[tuple[str, str, int, float]]:
    rng = random.Random(99)
    out = list(PROVIDERS[:count])
    k = 0
    while len(out) < count:
        prefix = PROVIDER_PREFIXES[k % len(PROVIDER_PREFIXES)]
        suffix = PROVIDER_SUFFIXES[(k // len(PROVIDER_PREFIXES)) % len(PROVIDER_SUFFIXES)]
        area = LOCALITIES[(len(out) * 3) % len(LOCALITIES)]
        out.append((f"{prefix} {suffix}", area, rng.randint(80, 140), round(rng.uniform(4.2, 4.9), 1)))
        k += 1
    return out


def build_rooms(count: int) -> list[tuple[str, str, str, int, int]]:
    out = []
    for i in range(count):
        title, room_type, furnishing, rent, deposit = ROOMS[i % len(ROOMS)]
        if i >= len(ROOMS):  # vary rent/deposit on repeats so listings don't look cloned
            bump = ((i * 37) % 9) * 250
            rent, deposit = rent + bump, deposit + bump * 2
        out.append((title, room_type, furnishing, rent, deposit))
    return out


def _upsert_user(db, email: str, name: str, role: str = "user", phone: str | None = None) -> User:
    user = db.query(User).filter(User.email == email).first()
    if user is None:
        user = User(email=email, full_name=name, role=role)
        db.add(user)
    user.full_name = name
    user.role = role
    user.is_active = True
    user.college_email_verified = True
    user.college_email = email if role == "user" else None
    if phone:
        user.phone = phone
    db.flush()
    return user


def _put_photo(db, owner_id: int, entity_type: str, entity_id: int, path: str, svg: str) -> None:
    target = PUBLIC_DIR / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(svg, encoding="utf-8")
    media = db.query(Media).filter(Media.entity_type == entity_type, Media.entity_id == entity_id, Media.path == path).first()
    if media is None:
        db.add(Media(owner_id=owner_id, entity_type=entity_type, entity_id=entity_id, path=path,
                     content_type="image/svg+xml", size_bytes=target.stat().st_size, is_private=False))
    else:
        media.owner_id = owner_id
        media.content_type = "image/svg+xml"
        media.size_bytes = target.stat().st_size


def _avatar_svg(name: str, index: int) -> str:
    colors = ["#d5f65a", "#cfc4ff", "#ffd9a8", "#ffb4a2", "#9be3c1", "#8ec5ff"]
    initials = html.escape("".join(part[0] for part in name.split()[:2]))
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 400">'
        f'<rect width="400" height="400" rx="40" fill="{colors[index % len(colors)]}"/>'
        '<circle cx="200" cy="145" r="78" fill="#f3c6a5"/>'
        '<path d="M75 390c8-105 52-155 125-155s117 50 125 155" fill="#5b3df0"/>'
        '<path d="M119 143c0-70 34-104 83-104 57 0 85 43 79 112-23-18-43-42-53-66-22 35-58 52-109 58z" fill="#34254d"/>'
        f'<text x="200" y="350" text-anchor="middle" font-family="sans-serif" font-size="54" font-weight="700" fill="#15103a">{initials}</text>'
        '</svg>'
    )


def _room_svg(title: str, index: int) -> str:
    colors = ["#ffb347", "#ff8fa3", "#5fd3a6", "#8ec5ff", "#cfc4ff"]
    label = html.escape(title)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 480">'
        f'<rect width="800" height="480" fill="{colors[index % len(colors)]}"/>'
        '<rect x="500" y="54" width="210" height="190" rx="14" fill="#fff" opacity=".85"/>'
        '<path d="M605 54v190M500 148h210" stroke="#fff" stroke-width="12"/>'
        '<rect x="70" y="268" width="350" height="120" rx="30" fill="#fff"/>'
        '<rect x="95" y="225" width="120" height="75" rx="24" fill="#5b3df0"/>'
        '<rect y="405" width="800" height="75" fill="#15103a" opacity=".14"/>'
        f'<text x="400" y="455" text-anchor="middle" font-family="sans-serif" font-size="26" fill="#15103a">{label}</text>'
        '</svg>'
    )


def seed(n_students: int = 25, n_rooms: int = 20, n_providers: int = 15,
         n_matches: int = 15, n_flats: int | None = None, n_swipes: int = 0) -> dict[str, int]:
    init_db()
    n_students = max(n_students, 3)
    n_matches = min(n_matches, n_students)
    n_flats = n_rooms if n_flats is None else min(n_flats, n_rooms)
    student_defs = build_students(n_students)
    room_defs = build_rooms(n_rooms)
    provider_defs = build_providers(n_providers)
    L = len(LOCALITIES)

    db = SessionLocal()
    try:
        demo = _upsert_user(db, DEMO_EMAIL, "Nestmate Demo", phone=DEMO_PHONE)
        demo_profile = db.query(Profile).filter(Profile.user_id == demo.id).first()
        if demo_profile is None:
            demo_profile = Profile(user_id=demo.id)
            db.add(demo_profile)
        for key, value in {
            "bio": "Demo account for exploring Nestmate with Bengaluru college students.",
            "age": 21, "gender": "female", "gender_preference": "any", "city": CITY, "area": "Koramangala",
            "occupation": "Computer Science student", "room_status": "needs_room", "budget_min": 7000,
            "budget_max": 18000, "sleep_schedule": "flexible", "cleanliness": "average", "smoking": "never",
            "drinking": "never", "pets": "ok_with_pets", "food_habit": "veg", "guests": "sometimes",
            "work_mode": "hybrid", "dealbreakers": [], "tiffin_interest": "shared", "is_discoverable": True,
        }.items():
            setattr(demo_profile, key, value)
        db.flush()
        _put_photo(db, demo.id, "profile", demo_profile.id, "demo-profile-account.svg", _avatar_svg(demo.full_name, 25))

        students: list[tuple[User, Profile]] = []
        for i, (name, bio) in enumerate(student_defs):
            user = _upsert_user(db, f"student{i + 1:02d}@demo.nestmate.test", name, phone=f"+91990001{i + 1:04d}")
            profile = db.query(Profile).filter(Profile.user_id == user.id).first()
            if profile is None:
                profile = Profile(user_id=user.id)
                db.add(profile)
            area = LOCALITIES[i % L]
            has_room = (i < 12) if i < len(STUDENTS) else (i % 3 == 0)
            values = {
                "bio": f"{bio} (Sample profile)", "age": 18 + i % 8, "gender": ("female", "male", "female", "male", "non_binary")[i % 5],
                "gender_preference": "any", "city": CITY, "area": area,
                "occupation": f"{['Computer Science', 'Design', 'Commerce', 'Engineering', 'Biology'][i % 5]} student",
                "room_status": "has_room" if has_room else "needs_room",
                "budget_min": 7000 + (i % 4) * 1000,
                "budget_max": 14000 + (i % 5) * 1500,
                "sleep_schedule": ("early_bird", "night_owl", "flexible")[i % 3],
                "cleanliness": ("very_clean", "average", "relaxed")[i % 3],
                "smoking": ("never", "outside_only")[i % 4 == 3],
                "drinking": ("never", "socially")[i % 3 == 2],
                "pets": ("ok_with_pets", "no_pets", "has_pets")[i % 3],
                "food_habit": ("veg", "non_veg", "egg", "jain")[i % 4],
                "guests": ("rarely", "sometimes", "often")[i % 3],
                "work_mode": ("office", "hybrid", "wfh")[i % 3],
                "dealbreakers": [], "tiffin_interest": ("shared", "solo", "none")[i % 3],
                "is_discoverable": True,
            }
            for key, value in values.items():
                setattr(profile, key, value)
            db.flush()
            students.append((user, profile))
            _put_photo(db, user.id, "profile", profile.id, f"demo-student-{i + 1:02d}.svg", _avatar_svg(name, i))

        room_listings: list[Listing] = []
        today = today_local()
        for i, (title, room_type, furnishing, rent, deposit) in enumerate(room_defs):
            owner, _ = students[i % len(students)]
            locality = LOCALITIES[i % L]
            room_title = f"Demo room {i + 1:02d}: {title}"
            listing = db.query(Listing).filter(Listing.owner_id == owner.id, Listing.title == room_title).first()
            if listing is None:
                listing = Listing(owner_id=owner.id, title=room_title)
                db.add(listing)
            listing.description = f"{title} in {locality}, ideal for a student flatmate. Interests nearby: {', '.join(INTERESTS[i % len(INTERESTS)])}."
            listing.city, listing.area = CITY, locality
            listing.address = f"{i + 11}, {locality}, Bengaluru"
            listing.latitude, listing.longitude = 12.935 + (i % 8) * 0.008, 77.605 + (i % 7) * 0.009
            listing.room_type, listing.furnishing = room_type, furnishing
            listing.total_rent, listing.rent_per_person = rent * (2 if room_type == "shared" else 1), rent
            listing.deposit, listing.amenities = deposit, ["wifi", "laundry", "study desk", "water purifier"][:2 + i % 3]
            listing.available_from = today + timedelta(days=(i % 5) * 7)
            listing.vacancies, listing.gender_preference = (2 if room_type == "shared" else 1), "any"
            listing.tiffin_included = i % 3 == 0
            listing.status = "active"
            db.flush()
            room_listings.append(listing)
            _put_photo(db, owner.id, "listing", listing.id, f"demo-room-{i + 1:02d}.svg", _room_svg(title, i))

        matches: list[Match] = []
        for i, (student, profile) in enumerate(students[:n_matches]):
            first, second = sorted((demo.id, student.id))
            match = db.query(Match).filter(Match.user_a_id == first, Match.user_b_id == second).first()
            if match is None:
                match = Match(user_a_id=first, user_b_id=second)
                db.add(match)
            match.is_active = True
            match.compatibility_score = 72 + (i * 7) % 27
            db.flush()
            matches.append(match)
            if not db.query(Swipe.id).filter(Swipe.swiper_id == student.id, Swipe.target_id == demo.id).first():
                db.add(Swipe(swiper_id=student.id, target_id=demo.id, direction="like"))
            conversation = [
                (student.id, f"Hey! I saw we both like {INTERESTS[i % len(INTERESTS)][0]}. What are you studying?"),
                (demo.id, f"Hi {student.full_name.split()[0]}! I'm studying computer science. Are you still looking around {LOCALITIES[i % L]}?"),
                (student.id, "Yes! I like the area and I'm hoping to find a considerate flatmate. Want to compare notes over chai?"),
            ]
            for sender_id, body in conversation:
                if not db.query(Message.id).filter(Message.match_id == match.id, Message.sender_id == sender_id, Message.body == body).first():
                    db.add(Message(match_id=match.id, sender_id=sender_id, body=body))
            match.last_message_at = now_utc() - timedelta(minutes=i * 11)

        # Extra student-to-student likes so discovery feeds look busy (no demo account involved).
        if n_swipes > 0 and len(students) > 2:
            rng = random.Random(7)
            ids = [u.id for u, _ in students]
            existing = {(s, t) for s, t in db.query(Swipe.swiper_id, Swipe.target_id).filter(Swipe.swiper_id.in_(ids)).all()}
            added = 0
            for _ in range(n_swipes * 3):  # oversample; skip duplicates
                if added >= n_swipes:
                    break
                a, b = rng.sample(ids, 2)
                if (a, b) in existing:
                    continue
                db.add(Swipe(swiper_id=a, target_id=b, direction="like"))
                existing.add((a, b))
                added += 1

        providers: list[TiffinProvider] = []
        for i, (business, area, price, rating) in enumerate(provider_defs):
            provider_user = _upsert_user(db, f"tiffin{i + 1:02d}@demo.nestmate.test", f"{business} Team", role="provider")
            provider = db.query(TiffinProvider).filter(TiffinProvider.user_id == provider_user.id).first()
            if provider is None:
                provider = TiffinProvider(user_id=provider_user.id, business_name=business, city=CITY)
                db.add(provider)
            provider.business_name, provider.city = business, CITY
            provider.description = f"Fresh, homestyle Bengaluru meals delivered to students in {area} and nearby areas."
            provider.address, provider.service_areas = f"{i + 5}, {area}, Bengaluru", [area, LOCALITIES[(i + 1) % L]]
            provider.latitude, provider.longitude = 12.90 + (i % 25) * 0.004, 77.55 + (i % 20) * 0.006
            provider.delivery_radius_km = 7.5
            provider.fssai_license_number = f"2999900000{i + 1:04d}"
            provider.fssai_status = "verified" if i % 5 else "pending"
            provider.hygiene_badge = i % 5 != 0
            provider.hygiene_note = "Demo-verified hygiene badge" if provider.hygiene_badge else None
            provider.is_active = True
            db.flush()
            providers.append(provider)

            plan_name = f"Student {area} Meal Plan"
            plan = db.query(TiffinPlan).filter(TiffinPlan.provider_id == provider.id, TiffinPlan.name == plan_name).first()
            if plan is None:
                plan = TiffinPlan(provider_id=provider.id, name=plan_name)
                db.add(plan)
            plan.description = "Choose lunch or dinner, with veg, non-veg, egg and Jain options. Six or seven days a week."
            plan.diet_types, plan.meals_offered, plan.days_options = ["veg", "non_veg", "egg", "jain"], ["lunch", "dinner"], [6, 7]
            plan.price_per_meal, plan.trial_price_per_meal = price, price - 10
            plan.guest_meal_price, plan.group_discount_pct = price + 15, 10.0 if i % 2 == 0 else 5.0
            plan.group_min_subscribers, plan.cutoff_hours = 3, 6
            plan.is_high_protein, plan.is_active = i % 4 == 0, True
            db.flush()

            for day in range(7):
                menu_date = today + timedelta(days=day)
                for diet, week in MENU_BY_DIET.items():
                    for meal_index, meal_type in enumerate(("lunch", "dinner")):
                        title = week[(day + i) % len(week)][meal_index]
                        menu = db.query(MenuItem).filter(
                            MenuItem.provider_id == provider.id, MenuItem.menu_date == menu_date,
                            MenuItem.meal_type == meal_type, MenuItem.diet_type == diet, MenuItem.title == title,
                        ).first()
                        if menu is None:
                            menu = MenuItem(provider_id=provider.id, menu_date=menu_date, meal_type=meal_type, diet_type=diet, title=title)
                            db.add(menu)
                        menu.description = f"Freshly prepared {diet.replace('_', ' ')} {meal_type} from {business}."
                        menu.protein_g = 16 + (i + day + meal_index) % 20
                        menu.calories = 420 + (i * 13 + day * 17 + meal_index * 31) % 280
                        menu.allergens = ["dairy"] if diet in ("veg", "jain") else []
                        menu.is_festival = menu.is_fasting = False

            five_star = round((rating - 4) * 10)
            review_ratings = [5] * five_star + [4] * (10 - five_star)
            for review_index, review_rating in enumerate(review_ratings):
                reviewer = students[(i + review_index) % len(students)][0]
                review = db.query(ProviderReview).filter(
                    ProviderReview.provider_id == provider.id, ProviderReview.user_id == reviewer.id,
                ).first()
                if review is None:
                    review = ProviderReview(provider_id=provider.id, user_id=reviewer.id)
                    db.add(review)
                review.rating = review_rating
                review.comment = [
                    "Tasty home-style meals and dependable delivery.",
                    "Good portions and plenty of veg options.",
                    "The weekly menu is varied and student-budget friendly.",
                    "Loved the fresh rotis and quick service.",
                    "Reliable lunch option near campus.",
                ][review_index % 5]
            provider.rating_avg = rating
            provider.rating_count = len(review_ratings)

        db.flush()
        for i, listing in enumerate(room_listings[:n_flats]):
            flat_name = f"Demo flat {i + 1:02d}: {LOCALITIES[i % L]} student home"
            flat = db.query(Flat).filter(Flat.created_by == demo.id, Flat.name == flat_name).first()
            if flat is None:
                flat = Flat(created_by=demo.id, name=flat_name)
                db.add(flat)
            flat.listing_id, flat.city = listing.id, CITY
            flat.address, flat.monthly_rent = listing.address, float(listing.total_rent)
            flat.monthly_utilities, flat.deposit = 3000 + (i % 5) * 250, float(listing.deposit)
            db.flush()
            members = [demo.id, students[(i + 1) % len(students)][0].id, students[(i + 2) % len(students)][0].id]
            for j, member_id in enumerate(members):
                row = db.query(FlatMember).filter(FlatMember.flat_id == flat.id, FlatMember.user_id == member_id).first()
                if row is None:
                    row = FlatMember(flat_id=flat.id, user_id=member_id)
                    db.add(row)
                row.role = "owner" if j == 0 else "member"
                row.status = "active"
                row.room_weight = 1.0 + (0.25 if j == 1 and i % 3 == 0 else 0)
                row.joined_at = row.joined_at or now_utc()

            agreement = db.query(Agreement).filter(Agreement.flat_id == flat.id).first()
            if agreement is None:
                agreement = Agreement(flat_id=flat.id)
                db.add(agreement)
            agreement.chores = [
                {"title": "Kitchen clean-up rota", "assigned_to_user_id": None, "frequency": "weekly"},
                {"title": "Take out recycling", "assigned_to_user_id": None, "frequency": "rotating"},
            ]
            agreement.rules = ["No smoking indoors.", "Give flatmates notice before overnight guests."]
            agreement.bills = [{"name": "Wi-Fi", "split_method": "equal", "paid_by_user_id": None, "due_day": 5}]
            agreement.quiet_hours, agreement.guest_policy = "23:00 - 07:00", "Check with flatmates before overnight guests."
            agreement.notice_period_days, agreement.updated_by = 30, demo.id

        db.commit()
        return {
            "demo_account": 1,
            "student_profiles": db.query(Profile).join(User).filter(User.email.like("student%@demo.nestmate.test")).count(),
            "conversations": db.query(Match).filter(Match.user_a_id == demo.id).count(),
            "messages": db.query(Message).join(Match).filter(Match.user_a_id == demo.id).count(),
            "rooms": db.query(Listing).filter(Listing.title.like("Demo room %")).count(),
            "tiffin_providers": db.query(TiffinProvider).join(User).filter(User.email.like("tiffin%@demo.nestmate.test")).count(),
            "flats": db.query(Flat).filter(Flat.created_by == demo.id).count(),
        }
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Seed Nestmate demo data.")
    parser.add_argument("--students", type=int, default=25, help="student profiles (default 25)")
    parser.add_argument("--rooms", type=int, default=20, help="room listings (default 20)")
    parser.add_argument("--providers", type=int, default=15, help="tiffin providers (default 15)")
    parser.add_argument("--matches", type=int, default=15, help="demo-account matches with chats (default 15)")
    parser.add_argument("--flats", type=int, default=None, help="demo flats (default: same as --rooms)")
    parser.add_argument("--swipes", type=int, default=0, help="extra student-to-student likes (default 0)")
    args = parser.parse_args()

    counts = seed(args.students, args.rooms, args.providers, args.matches, args.flats, args.swipes)
    for label, count in counts.items():
        print(f"{label}: {count}")
    print(f"Demo login phone: {DEMO_PHONE} (request an OTP in the app)")