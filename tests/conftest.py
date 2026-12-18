from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import pytest

from auratracer_companion.corpus import AuraTracerCorpus


def run(coro: Any) -> Any:
    return asyncio.run(coro)


def assert_no_content_text(obj: Any, path: str = "$") -> None:
    if isinstance(obj, dict):
        for key, value in obj.items():
            assert str(key).lower() != "content_text", f"content_text leaked at {path}.{key}"
            assert not str(key).lower().endswith("_content_text"), f"private text key at {path}.{key}"
            assert_no_content_text(value, f"{path}.{key}")
    elif isinstance(obj, list):
        for i, item in enumerate(obj):
            assert_no_content_text(item, f"{path}[{i}]")


@pytest.fixture(scope="session")
def seed_raw_payload() -> dict[str, Any]:
    seed_path = Path(__file__).resolve().parents[1] / "data" / "seed_events.json"
    return json.loads(seed_path.read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def corpus() -> AuraTracerCorpus:
    return AuraTracerCorpus()


@pytest.fixture()
def b529(corpus: AuraTracerCorpus):
    ev = corpus.get_event("ce-b529285c262b")
    assert ev is not None
    return ev


@pytest.fixture()
def it_home_version(b529):
    versions = [v for v in b529.event_versions if v["up_to_source_name"] == "IT之家"]
    assert len(versions) == 1
    return versions[0]
