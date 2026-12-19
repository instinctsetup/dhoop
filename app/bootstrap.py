"""Local dev bootstrap: create the table, then load every city once.

    python -m app.bootstrap
"""

from __future__ import annotations

import os
import sys

from . import cities, ingest, store


def main() -> int:
    created = store.create_table_if_missing()
    print(f"table {store.table_name()}: {'created' if created else 'already there'}")
    topic = os.environ.get("DHOOP_TOPIC_ARN", "")
    for city in cities.CITIES:
        try:
            result = ingest.ingest_city(city, topic)
            print(f"  {result['city']}: {result['hours']} hours, {result['avoid']} avoid")
        except Exception as exc:
            print(f"  {city['slug']}: FAILED {exc}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
