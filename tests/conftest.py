"""Shared test fixtures: a throwaway PostgreSQL schema per test (spec/06).

Point tests at a dedicated database via ``TEST_DATABASE_URL`` (defaults to
``digitaltwin_test`` on localhost). The schema is recreated per test so
idempotency and reboot tests start from a clean slate.
"""

import os

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

import digitaltwin.models  # noqa: F401  (register ORM tables on Base.metadata)
from digitaltwin.db.base import Base

TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+asyncpg://digitaltwin:digitaltwin@localhost:5432/digitaltwin_test",
)


@pytest.fixture
async def session_factory():
    engine = create_async_engine(TEST_DATABASE_URL)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        yield factory
    finally:
        await engine.dispose()
