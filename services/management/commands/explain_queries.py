"""
Query diagnosis with explain("executionStats").

    python manage.py explain_queries          # summary table
    python manage.py explain_queries --raw    # also print the raw winning plans
"""

import json

from django.core.management.base import BaseCommand

from services.mongo_utils import list_indexes, representative_queries


class Command(BaseCommand):
    help = "Explain the two representative queries with and without their index."

    def add_arguments(self, parser):
        parser.add_argument("--raw", action="store_true")

    def handle(self, *args, **opts):
        self.stdout.write(self.style.MIGRATE_HEADING("=== Indexes ==="))
        for i in list_indexes():
            self.stdout.write(f"{i['collection']:<26} {i['name']:<30} {i['keys']}")

        for q in representative_queries():
            self.stdout.write(self.style.MIGRATE_HEADING(f"\n=== {q['title']} ==="))
            self.stdout.write(self.style.SUCCESS(f"fixithub> {q['query']}"))
            w, n = q["with_index"], q["without_index"]
            rows = [("winning plan", w["stages"], n["stages"]),
                    ("index used", w["index"], n["index"]),
                    ("nReturned", w["nReturned"], n["nReturned"]),
                    ("totalKeysExamined", w["totalKeysExamined"], n["totalKeysExamined"]),
                    ("totalDocsExamined", w["totalDocsExamined"], n["totalDocsExamined"]),
                    ("executionTimeMillis", w["executionTimeMillis"], n["executionTimeMillis"])]
            self.stdout.write(f"{'metric':<22}{'WITH INDEX':<38}COLLECTION SCAN ($natural)")
            for label, a, b in rows:
                self.stdout.write(f"{label:<22}{str(a):<38}{b}")
            if opts["raw"]:
                plan = q["raw"]["queryPlanner"]["winningPlan"]
                self.stdout.write(json.dumps(plan, indent=2, default=str))
                ex = q["raw"]["executionStats"]
                self.stdout.write(json.dumps({k: ex[k] for k in (
                    "executionSuccess", "nReturned", "executionTimeMillis",
                    "totalKeysExamined", "totalDocsExamined")}, indent=2))
