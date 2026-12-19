"""
Demonstrates MongoDB CRUD operations with PyMongo on the FixIt Hub data.

    python manage.py crud_demo

Every step prints the equivalent mongosh command and the result. The demo
creates its own documents (category "Pest Control" and two providers) and
removes them at the end, so the application data is left unchanged.
"""

from datetime import datetime, timezone
from decimal import Decimal
from pprint import pformat

from bson import Decimal128
from django.core.management.base import BaseCommand

from services.mongo_utils import get_db


class Command(BaseCommand):
    help = "Run a step-by-step CRUD demonstration against MongoDB."

    def section(self, title):
        self.stdout.write(self.style.MIGRATE_HEADING(f"\n=== {title} ==="))

    def shell(self, text):
        self.stdout.write(self.style.SUCCESS(f"fixithub> {text}"))

    def show(self, obj):
        self.stdout.write(pformat(obj, width=100, sort_dicts=False))

    def handle(self, *args, **options):
        db = get_db()
        categories, providers = db.services_category, db.services_provider
        now = datetime.now(timezone.utc)

        # ---------------- CREATE -------------------------------------------
        self.section("CREATE - insertOne()")
        cat_doc = {"name": "Pest Control", "slug": "pest-control", "icon": "bi-bug",
                   "description": "Insect and rodent control for homes."}
        self.shell("db.services_category.insertOne({name: 'Pest Control', slug: 'pest-control', ...})")
        res = categories.insert_one(cat_doc)
        self.show({"acknowledged": res.acknowledged, "insertedId": res.inserted_id})
        cat_id = res.inserted_id

        self.section("CREATE - insertMany()")
        docs = [
            {"name": "BugAway Services", "category_id": cat_id, "bio": "Licensed pest control.",
             "phone": "+973 33000001", "email": "bugaway@demo.local",
             "cities": ["Manama", "Muharraq"], "skills": ["cockroaches", "termites"],
             "hourly_rate": Decimal128(Decimal("12.500")), "years_experience": 6,
             "is_active": True, "rating_avg": 0.0, "rating_count": 0,
             "user_id": None, "created_at": now},
            {"name": "SafeNest Pest Control", "category_id": cat_id, "bio": "Eco-friendly treatments.",
             "phone": "+973 33000002", "email": "safenest@demo.local",
             "cities": ["Riffa"], "skills": ["rodents", "bed bugs"],
             "hourly_rate": Decimal128(Decimal("10.000")), "years_experience": 3,
             "is_active": True, "rating_avg": 0.0, "rating_count": 0,
             "user_id": None, "created_at": now},
        ]
        self.shell("db.services_provider.insertMany([{name: 'BugAway Services', ...}, "
                   "{name: 'SafeNest Pest Control', ...}])")
        res = providers.insert_many(docs)
        self.show({"acknowledged": res.acknowledged, "insertedIds": res.inserted_ids})

        # ---------------- READ ---------------------------------------------
        self.section("READ - find() with equality match")
        self.shell(f"db.services_provider.find({{category_id: ObjectId('{cat_id}')}})")
        for d in providers.find({"category_id": cat_id}):
            self.show(d)

        self.section("READ - field selection (projection) + array match + sort")
        self.shell("db.services_provider.find({cities: 'Manama', is_active: true}, "
                   "{_id: 0, name: 1, hourly_rate: 1, rating_avg: 1}).sort({rating_avg: -1})")
        for d in providers.find({"cities": "Manama", "is_active": True},
                                {"_id": 0, "name": 1, "hourly_rate": 1, "rating_avg": 1}
                                ).sort("rating_avg", -1):
            self.show(d)

        self.section("READ - comparison operator + embedded field (dot notation)")
        self.shell("db.services_servicerequest.find({'address.city': 'Riffa', 'review.rating': "
                   "{$gte: 5}}, {_id: 0, reference: 1, title: 1, 'review.rating': 1}).limit(3)")
        for d in db.services_servicerequest.find(
                {"address.city": "Riffa", "review.rating": {"$gte": 5}},
                {"_id": 0, "reference": 1, "title": 1, "review.rating": 1}).limit(3):
            self.show(d)

        self.section("READ - countDocuments()")
        self.shell("db.services_servicerequest.countDocuments({status: 'completed'})")
        self.show(db.services_servicerequest.count_documents({"status": "completed"}))

        # ---------------- UPDATE -------------------------------------------
        self.section("UPDATE - updateOne() with $set and $push")
        self.shell("db.services_provider.updateOne({name: 'BugAway Services'}, "
                   "{$set: {hourly_rate: NumberDecimal('13.000')}, $push: {skills: 'ants'}})")
        res = providers.update_one({"name": "BugAway Services"},
                                   {"$set": {"hourly_rate": Decimal128(Decimal("13.000"))},
                                    "$push": {"skills": "ants"}})
        self.show({"matchedCount": res.matched_count, "modifiedCount": res.modified_count})
        self.show(providers.find_one({"name": "BugAway Services"},
                                     {"_id": 0, "name": 1, "hourly_rate": 1, "skills": 1}))

        self.section("UPDATE - updateMany() with $inc")
        self.shell(f"db.services_provider.updateMany({{category_id: ObjectId('{cat_id}')}}, "
                   "{$inc: {years_experience: 1}})")
        res = providers.update_many({"category_id": cat_id}, {"$inc": {"years_experience": 1}})
        self.show({"matchedCount": res.matched_count, "modifiedCount": res.modified_count})

        self.section("UPDATE - replaceOne() (whole document replaced, _id kept)")
        old = providers.find_one({"name": "SafeNest Pest Control"})
        new_doc = {k: old[k] for k in old if k != "_id"}
        new_doc.update({"name": "SafeNest Pest Control W.L.L", "bio": "Rebranded company.",
                        "cities": ["Riffa", "Isa Town"], "skills": ["rodents", "bed bugs", "fumigation"]})
        self.shell("db.services_provider.replaceOne({name: 'SafeNest Pest Control'}, "
                   "{name: 'SafeNest Pest Control W.L.L', ...})")
        res = providers.replace_one({"_id": old["_id"]}, new_doc)
        self.show({"matchedCount": res.matched_count, "modifiedCount": res.modified_count})
        self.show(providers.find_one({"_id": old["_id"]}, {"_id": 1, "name": 1, "cities": 1, "skills": 1}))

        # ---------------- DELETE -------------------------------------------
        self.section("DELETE - deleteOne()")
        self.shell("db.services_provider.deleteOne({name: 'BugAway Services'})")
        res = providers.delete_one({"name": "BugAway Services"})
        self.show({"acknowledged": res.acknowledged, "deletedCount": res.deleted_count})

        self.section("DELETE - deleteMany()")
        self.shell(f"db.services_provider.deleteMany({{category_id: ObjectId('{cat_id}')}})")
        res = providers.delete_many({"category_id": cat_id})
        self.show({"acknowledged": res.acknowledged, "deletedCount": res.deleted_count})
        categories.delete_one({"_id": cat_id})
        self.stdout.write(self.style.SUCCESS("\nDemo complete - demo documents removed."))
