"""
Populate MongoDB with realistic demo data.

    python manage.py seed_data            # add data (keeps existing)
    python manage.py seed_data --reset    # wipe app collections first
    python manage.py seed_data --bulk 1500  # extra historic requests for explain()
"""

import random
from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from django.utils import timezone

from services.models import (
    Address,
    Category,
    Provider,
    Review,
    ServiceRequest,
    StatusChange,
)

DEMO_PASSWORD = "Demo@12345"

CATEGORIES = [
    ("Plumbing", "bi-droplet", "Leaks, blocked drains, water heaters and pumps."),
    ("Electrical", "bi-lightning-charge", "Wiring, sockets, lighting and DB boards."),
    ("AC & Cooling", "bi-snow", "AC servicing, gas refill and duct cleaning."),
    ("Carpentry", "bi-hammer", "Doors, cabinets, furniture assembly and repair."),
    ("Painting", "bi-palette", "Interior and exterior painting and touch-ups."),
    ("Cleaning", "bi-stars", "Deep cleaning, sofa and carpet shampooing."),
]

PROVIDERS = [
    # name, category, cities, skills, rate, years, username
    ("AquaFix Plumbing", "Plumbing", ["Manama", "Muharraq", "Isa Town"],
     ["leak repair", "drain unblocking", "water heaters"], "8.500", 9, "aquafix"),
    ("FlowRight Pipes", "Plumbing", ["Riffa", "Hamad Town", "Sitra"],
     ["pipe replacement", "water pumps", "bathroom fittings"], "7.000", 5, None),
    ("BrightSpark Electric", "Electrical", ["Manama", "Riffa", "Isa Town"],
     ["rewiring", "lighting", "DB boards"], "9.000", 11, "brightspark"),
    ("VoltCare Services", "Electrical", ["Muharraq", "Sitra"],
     ["socket repair", "fans", "inverters"], "6.500", 4, None),
    ("CoolBreeze AC", "AC & Cooling", ["Manama", "Muharraq", "Riffa", "Hamad Town"],
     ["split AC", "gas refill", "duct cleaning"], "10.000", 12, "coolbreeze"),
    ("Arctic Air Bahrain", "AC & Cooling", ["Isa Town", "Sitra", "Riffa"],
     ["central AC", "AC installation"], "11.500", 8, None),
    ("WoodCraft Carpentry", "Carpentry", ["Manama", "Isa Town", "Hamad Town"],
     ["kitchen cabinets", "door repair", "furniture assembly"], "7.500", 7, None),
    ("ColourPro Painters", "Painting", ["Riffa", "Manama", "Muharraq"],
     ["interior painting", "wallpaper", "waterproofing"], "6.000", 6, None),
    ("SparkleHome Cleaning", "Cleaning", ["Manama", "Muharraq", "Riffa", "Sitra"],
     ["deep cleaning", "sofa shampoo", "move-out cleaning"], "5.000", 3, None),
]

CUSTOMERS = [
    ("nawar", "Nawar", "Alzowairi", "nawar@example.com"),
    ("sara", "Sara", "Ahmed", "sara@example.com"),
    ("ali", "Ali", "Hasan", "ali@example.com"),
]

JOBS = {
    "Plumbing": ["Kitchen sink is leaking", "Bathroom drain blocked",
                 "Water heater not heating", "Low water pressure upstairs"],
    "Electrical": ["Living room sockets not working", "Install 6 LED ceiling lights",
                   "Main breaker keeps tripping", "Fix ceiling fan wobble"],
    "AC & Cooling": ["Bedroom AC not cooling", "Annual service for 4 split ACs",
                     "AC leaking water inside", "Install new 2-ton split AC"],
    "Carpentry": ["Wardrobe door off hinge", "Assemble IKEA bed and desk",
                  "Repair kitchen cabinet drawer"],
    "Painting": ["Paint two bedrooms", "Touch-up after moving out", "Fix damp patch and repaint"],
    "Cleaning": ["Deep clean 3-bedroom flat", "Shampoo L-shaped sofa", "Move-out cleaning"],
}
AREAS = {"Manama": ["Adliya", "Juffair", "Seef"], "Muharraq": ["Arad", "Busaiteen"],
         "Riffa": ["East Riffa", "Bukuwara"], "Hamad Town": ["Roundabout 17"],
         "Isa Town": ["Block 806"], "Sitra": ["Wadyan", "Mahaza"]}
COMMENTS = {5: "Excellent work, on time and very professional.",
            4: "Good job, fair price. Arrived a little late.",
            3: "Job done but had to call twice.",
            2: "Took longer than promised.",
            1: "Problem came back the next day."}


class Command(BaseCommand):
    help = "Seed FixIt Hub with demo categories, providers, users and requests."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Delete existing app data first")
        parser.add_argument("--bulk", type=int, default=0,
                            help="Also generate N historic requests (for index analysis)")

    def handle(self, *args, **opts):
        rnd = random.Random(7405)
        if opts["reset"]:
            ServiceRequest.objects.all().delete()
            Provider.objects.all().delete()
            Category.objects.all().delete()
            User.objects.filter(is_superuser=False).delete()
            self.stdout.write("Existing app data removed.")

        # --- users -----------------------------------------------------------
        if not User.objects.filter(username="admin").exists():
            User.objects.create_superuser("admin", "admin@fixithub.local", "Admin@12345",
                                          first_name="Site", last_name="Admin")
        customers = []
        for username, first, last, email in CUSTOMERS:
            user, created = User.objects.get_or_create(
                username=username, defaults={"first_name": first, "last_name": last, "email": email})
            if created:
                user.set_password(DEMO_PASSWORD)
                user.save()
            customers.append(user)

        # --- categories & providers -------------------------------------------
        cats = {}
        for name, icon, desc in CATEGORIES:
            cats[name], _ = Category.objects.get_or_create(
                name=name, defaults={"icon": icon, "description": desc})
        providers = []
        for name, cat, cities, skills, rate, years, username in PROVIDERS:
            account = None
            if username:
                account, created = User.objects.get_or_create(
                    username=username, defaults={"first_name": name.split()[0], "last_name": "Team"})
                if created:
                    account.set_password(DEMO_PASSWORD)
                    account.save()
            provider, _ = Provider.objects.get_or_create(
                name=name,
                defaults=dict(user=account, category=cats[cat], cities=cities, skills=skills,
                              hourly_rate=Decimal(rate), years_experience=years,
                              phone=f"+973 3{rnd.randint(1000000, 9999999)}",
                              email=f"{name.split()[0].lower()}@fixithub.local",
                              bio=f"{name} has {years} years of experience in "
                                  f"{cat.lower()} across {', '.join(cities)}."))
            providers.append(provider)

        # --- requests ------------------------------------------------------------
        if not ServiceRequest.objects.exists():
            self._make_requests(rnd, customers, providers, 36, recent=True)
        if opts["bulk"]:
            self._make_requests(rnd, customers, providers, opts["bulk"], recent=False)

        for p in providers:
            p.refresh_rating()
        self.stdout.write(self.style.SUCCESS(
            f"Done: {Category.objects.count()} categories, {Provider.objects.count()} providers, "
            f"{ServiceRequest.objects.count()} requests, {User.objects.count()} users."))

    # ------------------------------------------------------------------------
    def _make_requests(self, rnd, customers, providers, n, recent):
        S = ServiceRequest.Status
        flow = [S.ACCEPTED, S.IN_PROGRESS, S.COMPLETED]
        last = ServiceRequest.objects.order_by("-reference").first()
        number = int(last.reference.split("-")[1]) + 1 if last else 1001
        now = timezone.now()
        objs = []
        for i in range(n):
            provider = rnd.choice(providers)
            customer = customers[i % len(customers)] if recent else rnd.choice(customers)
            if recent:
                status = rnd.choice([S.PENDING, S.PENDING, S.ACCEPTED, S.IN_PROGRESS,
                                     S.COMPLETED, S.COMPLETED, S.COMPLETED, S.REJECTED, S.CANCELLED])
                created = now - timedelta(days=rnd.randint(0, 30), hours=rnd.randint(0, 23))
            else:
                status = rnd.choice([S.COMPLETED] * 6 + [S.CANCELLED, S.REJECTED, S.PENDING])
                created = now - timedelta(days=rnd.randint(31, 720), hours=rnd.randint(0, 23))
            city = rnd.choice(provider.cities)
            history = [StatusChange(status="pending", note="Request submitted",
                                    changed_by=customer.username, changed_at=created)]
            if status in flow:
                for step, st in enumerate(flow[: flow.index(status) + 1], start=1):
                    history.append(StatusChange(status=st, changed_by=provider.name,
                                                changed_at=created + timedelta(hours=6 * step)))
            elif status != S.PENDING:
                history.append(StatusChange(status=status, changed_by=customer.username
                                            if status == S.CANCELLED else provider.name,
                                            note="Not available on that date"
                                            if status == S.REJECTED else "Plans changed",
                                            changed_at=created + timedelta(hours=3)))
            review = None
            if status == S.COMPLETED and rnd.random() < 0.8:
                rating = rnd.choice([5, 5, 5, 4, 4, 4, 3, 2])
                review = Review(rating=rating, comment=COMMENTS[rating],
                                created_at=created + timedelta(days=1))
            cost = None
            if status in (S.ACCEPTED, S.IN_PROGRESS, S.COMPLETED):
                cost = (provider.hourly_rate * rnd.randint(1, 5)).quantize(Decimal("0.001"))
            objs.append(ServiceRequest(
                reference=f"FX-{number + i}", customer=customer, provider=provider,
                title=rnd.choice(JOBS[provider.category.name]),
                description="Customer description: the issue started recently. "
                            "Please bring the necessary tools and spare parts.",
                urgency=rnd.choice(["low", "normal", "normal", "urgent"]),
                preferred_date=(created + timedelta(days=rnd.randint(1, 6))).date()
                if not recent or status != S.PENDING else date.today() + timedelta(days=rnd.randint(1, 7)),
                address=Address(city=city, area=rnd.choice(AREAS[city]),
                                building=str(rnd.randint(1, 2400)), road=str(rnd.randint(1, 3999)),
                                block=str(rnd.randint(100, 999))),
                status=status, estimated_cost=cost, history=history, review=review,
                created_at=created))
        ServiceRequest.objects.bulk_create(objs, batch_size=500)
        self.stdout.write(f"Created {len(objs)} service requests.")
