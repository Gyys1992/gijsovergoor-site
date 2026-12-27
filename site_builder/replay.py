"""Run with Python 3.10+ and the two adjacent example files. No installation required.

The search example replays rank fusion on a public subset of three saved queries.
The graph example audits one focal reviewer against three fixed fictional profiles.
These small examples omit the underlying corpus, model weights and research software.
"""

from __future__ import annotations

import csv
import json
import logging
from collections.abc import Iterable
from pathlib import Path
from typing import Any

LOGGER = logging.getLogger(__name__)
NEIGHBORS = ("Theo", "Noa", "Iris")
WINDOWS = (7, 28, 56)
MODES = ("hybrid", "fts", "vector")


def fusion_score(positions: Iterable[int | None], k: int) -> float:
    """Reciprocal rank fusion uses one-based positions. Absent items contribute zero."""
    return sum(1 / (k + pos) for pos in positions if pos is not None)


def rankings(path: Path) -> list[dict[str, Any]]:
    """Recompute the three leading results using the union of the saved top threes."""
    data = json.loads(path.read_text(encoding="utf-8"))
    for question in data["questions"]:
        papers = question["papers"]
        for paper in papers:
            paper["score"] = fusion_score([paper["fts_rank"], paper["vector_rank"]], data["k"])
        combined = sorted(papers, key=lambda p: (-p["score"], -p["cosine"], p["cite_key"]))
        if [p["hybrid_rank"] for p in combined[:3]] != [1, 2, 3]:
            raise ValueError("Saved fusion ranks do not match the replay")
        question["hybrid"] = combined[:3]
        for source in ("fts", "vector"):
            key = f"{source}_rank"
            ordered = sorted(papers, key=lambda p: p[key] or float("inf"))
            if [p[key] for p in ordered[:3]] != [1, 2, 3]:
                raise ValueError(f"Incomplete {source} ranking")
            question[source] = ordered[:3]
    return data["questions"]


def overlap(path: Path, window: int, opened: int = 3) -> dict[str, Any]:
    """Inspect a fixed sequence of profiles. Count each matching profile once."""
    with path.open(encoding="utf-8", newline="") as handle:
        reviews = [row for row in csv.DictReader(handle) if int(row["rating"]) == 5]
    focal = {r["product"]: int(r["day"]) for r in reviews if r["reviewer"] == "Mina"}
    profiles = []
    for index, name in enumerate(NEIGHBORS):
        items = [r for r in reviews if r["reviewer"] == name]
        pairs = []
        for item in items:
            product = item["product"]
            if product in focal:
                gap = abs(focal[product] - int(item["day"]))
                pairs.append({"product": product, "gap": gap, "near": gap <= window})
        active = index < opened
        matches = [p for p in pairs if active and p["near"] and len(items) >= 2]
        profiles.append(
            {"name": name, "active": active, "pairs": pairs, "matches": len(matches)}
        )
    return {
        "window": window,
        "opened": opened,
        "profiles": profiles,
        "pairs": sum(p["matches"] for p in profiles),
        "count": sum(p["matches"] > 0 for p in profiles),
    }


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    folder = Path(__file__).parent
    if not (folder / "retrieval.json").is_file():
        folder = folder.parent / "static" / "examples"
    for question in rankings(folder / "retrieval.json"):
        LOGGER.info("\n%s", question["query"])
        for mode in MODES:
            LOGGER.info("%s  %s", mode, ", ".join(p["cite_key"] for p in question[mode]))
    for window in WINDOWS:
        for opened in range(1, 4):
            case = overlap(folder / "reviews.csv", window, opened)
            LOGGER.info(
                "±%d days, %d profiles → %d pairs, count %d",
                window, opened, case["pairs"], case["count"],
            )


if __name__ == "__main__":
    main()
