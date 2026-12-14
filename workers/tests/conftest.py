import os
from pathlib import Path

import psycopg
import pytest

FIXTURES = Path(__file__).parent / "fixtures"


def fixture(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


@pytest.fixture
def conn():
    """A migrated test database (db/test.sh); every table is emptied before each test."""
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL is not set")
    c = psycopg.connect(url, autocommit=True)
    c.execute(
        "TRUNCATE post_images, posts, refinements, digests, ideas, scrape_runs, raw_items, sources, pipeline_runs "
        "RESTART IDENTITY CASCADE"
    )
    yield c
    c.close()
