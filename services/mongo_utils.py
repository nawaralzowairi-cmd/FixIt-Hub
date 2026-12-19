"""
Helpers that talk to MongoDB directly through PyMongo.

Django's ORM (django-mongodb-backend) is used for normal CRUD in the app.
For analytics (aggregation pipelines) and query diagnosis (explain with
"executionStats") we use the underlying PyMongo database object that the
backend already holds, so both share the same connection settings.
"""

import json

from bson import ObjectId
from django.db import connection


def get_db():
    connection.ensure_connection()
    return connection.database


def provider_stats():
    """Aggregation pipeline: jobs, completed jobs and revenue per provider."""
    db = get_db()
    pipeline = [
        {"$group": {
            "_id": "$provider_id",
            "total": {"$sum": 1},
            "completed": {"$sum": {"$cond": [{"$eq": ["$status", "completed"]}, 1, 0]}},
            "pending": {"$sum": {"$cond": [{"$eq": ["$status", "pending"]}, 1, 0]}},
            "revenue": {"$sum": {"$cond": [
                {"$eq": ["$status", "completed"]},
                {"$toDouble": {"$ifNull": ["$estimated_cost", 0]}}, 0]}},
            "avg_rating": {"$avg": "$review.rating"},
        }},
        {"$lookup": {"from": "services_provider", "localField": "_id",
                     "foreignField": "_id", "as": "provider"}},
        {"$unwind": "$provider"},
        {"$project": {"_id": 0, "name": "$provider.name", "total": 1, "completed": 1,
                      "pending": 1, "revenue": {"$round": ["$revenue", 3]},
                      "avg_rating": {"$round": ["$avg_rating", 2]}}},
        {"$sort": {"total": -1, "name": 1}},
    ]
    return list(db.services_servicerequest.aggregate(pipeline)), pipeline


def status_breakdown():
    db = get_db()
    rows = db.services_servicerequest.aggregate([
        {"$group": {"_id": "$status", "count": {"$sum": 1}}},
        {"$sort": {"count": -1}},
    ])
    return {r["_id"].replace("_", " "): r["count"] for r in rows}


def list_indexes():
    db = get_db()
    result = []
    for coll in ("services_provider", "services_servicerequest", "services_category"):
        for idx in db[coll].list_indexes():
            result.append({"collection": coll, "name": idx["name"],
                           "keys": dict(idx["key"]), "unique": idx.get("unique", False)})
    return result


def _summarise(stats):
    """Extract the interesting parts of an explain('executionStats') document."""
    planner = stats["queryPlanner"]
    winning = planner["winningPlan"]
    # MongoDB 7+ (SBE engine) may nest the classic plan under "queryPlan"
    plan = winning.get("queryPlan", winning)

    stages, index_name, node = [], None, plan
    while node:
        stages.append(node.get("stage"))
        if node.get("indexName"):
            index_name = node["indexName"]
        node = node.get("inputStage") or (node.get("inputStages") or [None])[0]

    ex = stats["executionStats"]
    return {
        "stages": " \u2192 ".join(s for s in stages if s),
        "index": index_name or "none (collection scan)",
        "nReturned": ex["nReturned"],
        "totalKeysExamined": ex["totalKeysExamined"],
        "totalDocsExamined": ex["totalDocsExamined"],
        "executionTimeMillis": ex["executionTimeMillis"],
    }


def explain_find(collection, flt, sort=None, projection=None, hint=None):
    db = get_db()
    cmd = {"find": collection, "filter": flt}
    if sort:
        cmd["sort"] = sort
    if projection:
        cmd["projection"] = projection
    if hint:
        cmd["hint"] = hint
    stats = db.command("explain", cmd, verbosity="executionStats")
    return _summarise(stats), stats


def representative_queries():
    """
    The two representative queries analysed in the report.

    Q1 - Provider job queue: a provider's pending requests, newest first.
         Supported by index req_provider_status_created.
    Q2 - Browse providers: active providers of one category, best rated first.
         Supported by index provider_cat_active_rating.
    Each query is explained twice: with the index (normal plan) and forced to
    a collection scan ($natural hint) so the difference is visible.
    """
    db = get_db()
    provider = db.services_provider.find_one({"name": "AquaFix Plumbing"}) or \
        db.services_provider.find_one()
    category = db.services_category.find_one({"slug": "plumbing"}) or \
        db.services_category.find_one()
    if not provider or not category:
        return []

    q1_filter = {"provider_id": provider["_id"], "status": "pending"}
    q1_sort = {"created_at": -1}
    q2_filter = {"category_id": category["_id"], "is_active": True}
    q2_sort = {"rating_avg": -1}

    out = []
    for title, coll, flt, sort, proj in [
        ("Q1 - Provider job queue (pending, newest first)",
         "services_servicerequest", q1_filter, q1_sort,
         {"reference": 1, "title": 1, "status": 1, "created_at": 1}),
        ("Q2 - Active providers in a category, top rated first",
         "services_provider", q2_filter, q2_sort,
         {"name": 1, "rating_avg": 1, "hourly_rate": 1}),
    ]:
        with_idx, raw = explain_find(coll, flt, sort, proj)
        no_idx, _ = explain_find(coll, flt, sort, proj, hint={"$natural": 1})
        out.append({
            "title": title,
            "query": f"db.{coll}.find({to_shell(flt)}, {to_shell(proj)})"
                     f".sort({to_shell(sort)}).explain(\"executionStats\")",
            "with_index": with_idx,
            "without_index": no_idx,
            "raw": raw,
        })
    return out


def to_shell(doc):
    """Render a filter roughly the way mongosh prints it."""
    def default(o):
        if isinstance(o, ObjectId):
            return f"ObjectId('{o}')"
        return str(o)
    text = json.dumps(doc, default=default)
    return text.replace("\"ObjectId('", "ObjectId('").replace("')\"", "')")
