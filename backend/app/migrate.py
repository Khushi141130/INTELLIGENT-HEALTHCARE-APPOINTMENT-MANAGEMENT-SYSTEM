"""Small, idempotent schema upgrades for databases created before a column existed.

The app builds tables with create_all, which adds missing tables but never missing columns.
Each step below checks first, so running it on every start is safe. For PostgreSQL in production,
replace this with Alembic migrations (planned in the report, FT15).
"""
from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine

# (table, column, SQL type) added after the first release
ADDED_COLUMNS = [
    ("scheduling_recommendations", "weight_urgency", "FLOAT"),
    ("scheduling_recommendations", "weight_waiting", "FLOAT"),
    ("scheduling_recommendations", "weight_fit", "FLOAT"),
    ("scheduling_recommendations", "algorithm_version", "VARCHAR(20)"),
]


def upgrade(engine: Engine) -> list[str]:
    done = []
    insp = inspect(engine)
    tables = set(insp.get_table_names())
    with engine.begin() as conn:
        for table, column, sql_type in ADDED_COLUMNS:
            if table not in tables:
                continue
            existing = {c["name"] for c in inspect(conn).get_columns(table)}
            if column not in existing:
                conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {sql_type}"))
                done.append(f"{table}.{column}")
        if "scheduling_recommendations" in tables:
            # Every recommendation made before weights were stored used the defaults and version 1.0.0.
            res = conn.execute(text(
                "UPDATE scheduling_recommendations SET weight_urgency = 0.5, weight_waiting = 0.3, "
                "weight_fit = 0.2, algorithm_version = '1.0.0' WHERE weight_urgency IS NULL"))
            if res.rowcount:
                done.append(f"backfilled weights on {res.rowcount} recommendations")
    return done
