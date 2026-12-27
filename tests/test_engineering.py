"""Contracts for the public replays, cross-links and source-free build."""

import json
import subprocess
import sys
from dataclasses import replace
from pathlib import Path
from urllib.parse import urlsplit
from zipfile import ZipFile

import pytest
from bs4 import BeautifulSoup

from site_builder.build import build_site
from site_builder.config import load_config
from site_builder.replay import WINDOWS, fusion_score, overlap, rankings
from site_builder.validate import validate_site

EXAMPLES = Path("static/examples")


@pytest.fixture(scope="module")
def output(tmp_path_factory: pytest.TempPathFactory) -> Path:
    path = tmp_path_factory.mktemp("release") / "dist"
    config = replace(load_config(), output_dir=path, vault_root=path / "absent")
    build_site(config)
    validate_site(config)
    return path


def test_each_project_has_a_canonical_path_and_navigation(output: Path) -> None:
    def page(route: str) -> BeautifulSoup:
        return BeautifulSoup((output / route / "index.html").read_bytes(), "html.parser")

    nav = page("").select('nav[aria-label="Primary"] a')
    assert [a.get_text(strip=True) for a in nav] == ["Home", "Research", "CV", "ML Engineering"]
    assert nav[-1]["href"] == "engineering/"
    assert not page("").select(".project-link")
    studies = page("engineering").select(".project-link")
    assert len(studies) == 3
    for slug in ("neurovit", "knowledge-base", "public-traces"):
        route = f"engineering/{slug}"
        study = page(route)
        assert any(a["href"] == f"../{route}/" for a in studies)
        assert study.select_one("a.site-name")["href"] == "../../"
        assert study.select_one('nav a[aria-current="location"]')["href"] == "../../engineering/"
        assert study.select_one('link[rel="canonical"]')["href"] == f"https://gijsovergoor.com/{route}/"
        assert f"/{route}/</loc>" in (output / "sitemap.xml").read_text()
        assert len(study.select("h1")) == 1
        assert not study.select("script[src], form, iframe")
        assert "job search" not in study.main.get_text().lower()


def test_project_anchors_exist(output: Path) -> None:
    for html in output.rglob("*.html"):
        source = BeautifulSoup(html.read_bytes(), "html.parser")
        ids = [e["id"] for e in source.select("[id]")]
        assert len(ids) == len(set(ids))
        for tag in source.select("[href]"):
            link = urlsplit(str(tag["href"]))
            if not link.fragment or link.scheme or link.netloc:
                continue
            target = html.parent / link.path
            if target.is_dir():
                target /= "index.html"
            assert BeautifulSoup(target.read_bytes(), "html.parser").find(id=link.fragment)


def test_neurovit_diagram_and_research_boundary(output: Path) -> None:
    study = BeautifulSoup(
        (output / "engineering/neurovit/index.html").read_bytes(), "html.parser"
    )
    stages = [node["value"] for node in study.select('input[name="stage"]')]
    assert stages == ["patches", "layers", "regions", "features"]
    assert stages == [node["data-stage"] for node in study.select("[data-stage]")]
    assert len(study.select(".feature-grid span")) == 18
    assert [node.text for node in study.select(".scene")] == ["RSC", "PPA", "OPA"]
    assert [node.text for node in study.select(".bar-group b")] == ["4.59", "4.00"]
    assert study.select_one('#neuroad a[href="https://boldsignal.ai/science"]')
    assert not list(output.rglob("*.pdf"))
    assert not list(output.rglob("*.db"))


def test_retrieval_permits_bibliography_and_rank_fields_only() -> None:
    data = json.loads((EXAMPLES / "retrieval.json").read_text())
    assert set(data) == {"date", "papers_searched", "encoder", "k", "candidate_depth", "questions"}
    assert len(data["questions"]) == 3
    for entry in data["questions"]:
        assert set(entry) == {"label", "query", "papers"}
        for paper in entry["papers"]:
            assert set(paper) == {
                "cite_key", "title", "doi", "journal", "year", "fts_rank", "vector_rank",
                "matched_focus", "cosine", "hybrid_rank",
            }
            assert paper["doi"].startswith("10.")
            assert -1 <= paper["cosine"] <= 1


def test_saved_rankings_and_missing_candidate() -> None:
    queries = rankings(EXAMPLES / "retrieval.json")
    assert queries[0]["vector"][0]["cite_key"] == "Becker2023"
    assert queries[0]["hybrid"][1]["score"] == pytest.approx(1 / 14 + 1 / 11)
    assert queries[0]["fts"][0]["cite_key"] == "McGranaghan2022"
    assert fusion_score([None, 2], 10) == pytest.approx(1 / 12)
    assert fusion_score([None, None], 10) == 0


def test_review_pairs_and_unique_neighbors_are_distinct() -> None:
    for window, total in zip(WINDOWS, (1, 2, 3), strict=True):
        for opened in range(1, 4):
            case = overlap(EXAMPLES / "reviews.csv", window, opened)
            assert case["count"] == min(total, opened)
            assert case["pairs"] == case["count"] + 1
            assert case["profiles"][0]["matches"] == 2
            assert all(p["matches"] == 0 for p in case["profiles"][opened:])
    assert overlap(EXAMPLES / "reviews.csv", 18)["count"] == 1
    assert overlap(EXAMPLES / "reviews.csv", 19)["count"] == 2


def test_download_is_self_contained(output: Path, tmp_path: Path) -> None:
    with ZipFile(output / "static/examples/examples.zip") as archive:
        assert sorted(archive.namelist()) == ["replay.py", "retrieval.json", "reviews.csv"]
        assert archive.read("replay.py") == Path("site_builder/replay.py").read_bytes()
        for filename in ("retrieval.json", "reviews.csv"):
            assert archive.read(filename) == (EXAMPLES / filename).read_bytes()
        archive.extractall(tmp_path)
    run = subprocess.run(
        [sys.executable, "-I", "-S", str(tmp_path / "replay.py")],
        check=True, capture_output=True, text=True, cwd=tmp_path,
    )
    assert run.stderr.count("profiles →") == 9
    assert "McGranaghan2022, Becker2023, Yang2022a" in run.stderr
