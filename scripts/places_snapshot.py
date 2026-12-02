"""Read-only aggregate snapshot for operator-run places comparisons."""
import argparse
import json
from types import SimpleNamespace

from sqlalchemy import select

from backend.places.ingest import report_for
from backend.places.storage import places


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--city', default='Lisbon')
    args = parser.parse_args()
    from backend.db.connect import engine
    with engine.connect() as connection:
        rows = list(connection.execute(select(places).where(places.c.city == args.city)).mappings())
    print(json.dumps(report_for(rows, SimpleNamespace(lag_observations=[]), args.city), indent=2))


if __name__ == '__main__':
    main()
