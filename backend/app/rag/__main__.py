"""Build the optional PostgreSQL pgvector index from the deployed catalog."""

import argparse
import os

from . import index_catalog


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    dsn = os.environ.get("CUSTODIAN_POLICY_VECTOR_DSN")
    if not dsn:
        parser.error("Set CUSTODIAN_POLICY_VECTOR_DSN to the indexing identity's database URL.")
    print(f"Indexed {index_catalog(dsn)} policy clauses.")


if __name__ == "__main__":
    main()
