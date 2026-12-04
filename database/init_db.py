"""Initialize FollowUpFinder MongoDB database: schemas, indexes, and optional seed data."""

from __future__ import annotations

import argparse
import os
from pathlib import Path

from dotenv import load_dotenv
from pymongo import MongoClient

from database.indexes.create_indexes import apply_indexes
from database.schemas.collections import apply_schemas
from database.seed.seed_data import seed_database


def main() -> None:
    parser = argparse.ArgumentParser(description="Initialize FollowUpFinder MongoDB database.")
    parser.add_argument("--seed", action="store_true", help="Insert sample development seed data.")
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parent.parent
    load_dotenv(repo_root / ".env")
    load_dotenv(repo_root / "backend" / ".env")

    uri = os.getenv("MONGODB_URI")
    db_name = os.getenv("MONGODB_DATABASE", "followupfinder")
    if not uri:
        raise SystemExit("MONGODB_URI environment variable is not set.")

    client: MongoClient = MongoClient(uri, serverSelectionTimeoutMS=10_000)
    try:
        client.admin.command("ping")
        print(f"Connected to MongoDB. Initializing database '{db_name}'...")
        db = client[db_name]

        schema_results = apply_schemas(db)
        print("Schemas applied:", ", ".join(schema_results))

        index_results = apply_indexes(db)
        for col_name, idx_names in index_results.items():
            print(f"Indexes for '{col_name}': {idx_names}")

        if args.seed:
            seeded = seed_database(db)
            print("Seed summary:", seeded)

        print("Database initialization complete.")
    finally:
        client.close()


if __name__ == "__main__":
    main()
