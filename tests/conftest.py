"""Shared pytest fixtures."""

from __future__ import annotations

import os
import shutil
from collections.abc import Iterator

import pytest

from src.config.settings import PROJECT_ROOT, get_settings
from src.ingestion.indexer import collection_count, index_chunks
from src.retrieval.retriever import Retriever


@pytest.fixture(scope="session", autouse=True)
def _isolated_data_dirs(tmp_path_factory: pytest.TempPathFactory) -> Iterator[None]:
    """Point processed corpus and Chroma at temp copies so tests never rewrite tracked data/."""
    tmp = tmp_path_factory.mktemp("rag-data")
    processed = tmp / "processed"
    shutil.copytree(PROJECT_ROOT / "data" / "processed", processed)

    overrides = {
        "PROCESSED_DATA_DIR": str(processed),
        "CHROMA_PERSIST_DIR": str(tmp / "index"),
    }
    previous = {key: os.environ.get(key) for key in overrides}
    os.environ.update(overrides)
    get_settings.cache_clear()
    yield
    for key, value in previous.items():
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value
    get_settings.cache_clear()


@pytest.fixture(scope="session")
def indexed_retriever() -> Retriever:
    result = index_chunks(rebuild=True)
    assert result.indexed_count == 31
    assert collection_count() == 31
    return Retriever()
