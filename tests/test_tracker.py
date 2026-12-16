import json
from datetime import datetime
from pathlib import Path


def test_tracker() -> None:
    features = json.loads(Path("feature_list.json").read_text(encoding="utf-8"))
    assert features and sum(f["status"] == "in_progress" for f in features) <= 1
    seen: set[str] = set()
    passed: set[str] = set()
    for feature in features:
        key = feature["id"]
        assert key and key not in seen
        assert feature["acceptanceCriteria"] and feature["verificationCommands"]
        assert set(feature["dependencies"]) <= seen
        assert feature["status"] in {"pending", "blocked", "in_progress", "passed"}
        if feature["status"] in {"in_progress", "passed"}:
            assert set(feature["dependencies"]) <= passed
        if feature["status"] == "passed":
            assert feature["evidence"]
            assert datetime.fromisoformat(feature["testedAt"]).tzinfo
            passed.add(key)
        seen.add(key)
