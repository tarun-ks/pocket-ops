"""Fails if anything pinned by the freeze changes (see pocketops/freeze.py). The held-out gold choices are deliberately not pinned: they never reach a model."""
import json
from pathlib import Path

from pocketops.freeze import compute

F = json.loads((Path(__file__).resolve().parent.parent / "pocketops" / "freeze.json").read_text())


def test_frozen_hashes_unchanged():
    now = compute()
    for k in ("files", "runner", "prompt_version", "baseline_prompt_version", "example_prompt_hash_dash2", "example_baseline_prompt_hash_dash2"):
        assert now[k] == F[k], f"freeze violated in {k}: change = new freeze + new held-out run (see docs/DECISIONS.md)"


def test_heldout_gold_not_in_the_prompt():
    from pocketops.gold_heldout import TEST
    from pocketops.prompts import FEWSHOT_IDS
    assert not set(FEWSHOT_IDS) & set(TEST)
