"""Contracts for the public replays, cross-links and source-free build."""

import json
import math
import shutil
import subprocess
import sys
from dataclasses import replace
from datetime import date
from hashlib import sha256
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


def test_engineering_pages_reference_the_current_stylesheet(output: Path) -> None:
    css = output / "static/css/engineering.css"
    version = sha256(css.read_bytes()).hexdigest()[:12]
    for path in (output / "engineering").rglob("index.html"):
        html = BeautifulSoup(path.read_bytes(), "html.parser")
        link = html.select_one('link[rel="stylesheet"][href*="css/engineering.css"]')
        url = urlsplit(link["href"])
        assert (path.parent / url.path).resolve() == css.resolve()
        assert url.query == f"v={version}"


def test_each_project_has_a_canonical_path_and_navigation(output: Path) -> None:
    def page(route: str) -> BeautifulSoup:
        return BeautifulSoup((output / route / "index.html").read_bytes(), "html.parser")

    nav = page("").select('nav[aria-label="Primary"] a')
    assert [a.get_text(strip=True) for a in nav] == ["Home", "Research", "CV", "ML Engineering"]
    assert nav[-1]["href"] == "engineering/"
    assert not page("").select(".project-link, .case-link")
    landing = page("engineering")
    headline = "Applied Machine Learning & Multimodal AI"
    assert landing.h1.get_text(" ", strip=True) == headline
    assert landing.title.string == f"{headline} — Gijs Overgoor"
    assert landing.select_one('meta[property="og:title"]')["content"] == landing.title.string
    studies = landing.select(".case-link")
    cases = (
        "neurovit", "neuroad", "public-traces", "knowledge-base",
        "adshot-adsum", "llm-evaluation", "visual-complexity",
    )
    assert [a["href"] for a in studies] == [f"../engineering/{slug}/" for slug in cases]
    assert len(landing.select("#projects > article")) == 3
    assert len(landing.select("#projects .case-link")) == 4
    pair = landing.select_one("#projects > .neuro-pair")
    assert pair.h2.get_text(" ", strip=True) == "NeuroViT & NeuroAd"
    assert len(pair.select(".case-link")) == 2
    assert pair.select_one('.vision a[href="https://scholar.smu.edu/business_marketing_research/61/"]')
    assert "Technical paper in preparation" in pair.select_one(".neuro-study.signal").get_text()
    assert pair.select_one('.venture a[href="https://boldsignal.ai/showcase"]')
    assert "company we co-founded" in pair.select_one(".venture").get_text()
    assert len(landing.select(".systems .project-link")) == 3
    assert not landing.select(".reproduce, .download, [download], [href$='.pdf']")
    intro = landing.select_one(".eng-intro")
    assert "how people see, process and respond" in intro.select_one(".lede").get_text()
    assert "representation learning" in intro.get_text()
    assert "training objectives" in intro.get_text()
    assert "SMU Cox" in intro.get_text()
    assert intro.select_one('a[href="https://boldsignal.ai/"]').get_text() == "BoldSignal"
    assert not landing.select('a[href*="github.com" i]')
    assert [a["href"] for a in intro.select(".story-links a")] == [
        "#projects", "../research/", "#contact",
    ]
    description = landing.select_one('meta[name="description"]')["content"]
    assert all(s in description for s in ("human behavior", "BoldSignal", "Public Traces", "MCP"))
    assert landing.select_one('meta[property="og:description"]')["content"] == description
    assert landing.select_one('#contact a[href^="mailto:"]')
    assert "expert witness" in landing.select_one("#contact").get_text().lower()
    assert "where we help brands evaluate creatives." in intro.get_text()
    featured = landing.select_one("#projects")
    assert "graph search algorithm" in featured.get_text()
    assert "MCP server" in featured.get_text()
    assert featured.select_one('a[href="../engineering/public-traces/#algorithm"]')
    assert featured.select_one('a[href="../engineering/knowledge-base/#build-your-own"]')
    assert "NeurIPS" in landing.select_one(".systems").get_text()
    assert "experiment" in intro.get_text().lower()
    comparison = (
        '[data-work-id="pub-overgoor-2022-simplicity"] '
        'a[href="../engineering/visual-complexity/"]'
    )
    assert page("research").select_one(comparison)
    assert not page("cv").select_one(comparison)
    for index, slug in enumerate(cases):
        route = f"engineering/{slug}"
        study = page(route)
        next_case = cases[(index + 1) % len(cases)]
        assert [a["href"] for a in study.select(".study-links a")] == [
            "../../engineering/", f"../../engineering/{next_case}/",
        ]
        assert study.select_one("a.site-name")["href"] == "../../"
        assert study.select_one('nav a[aria-current="location"]')["href"] == "../../engineering/"
        assert study.select_one('link[rel="canonical"]')["href"] == f"https://gijsovergoor.com/{route}/"
        assert f"/{route}/</loc>" in (output / "sitemap.xml").read_text()
        assert len(study.select("h1")) == 1
        assert not study.select("form, iframe, .reproduce, .download")
        scripts = [tag["src"] for tag in study.select("script[src]")]
        assert scripts == (
            ["../../static/js/photo-lab.mjs"] if slug == "visual-complexity" else []
        )
        assert "job search" not in study.main.get_text().lower()


@pytest.mark.parametrize(("slug", "control", "modes"), [
    ("neuroad", "timing", ["original", "earlier"]),
    ("adshot-adsum", "cut", ["complete", "alternate", "reference"]),
    ("llm-evaluation", "rater", ["first", "second"]),
])
def test_interactive_examples(
    output: Path, slug: str, control: str, modes: list[str]
) -> None:
    study = BeautifulSoup(
        (output / "engineering" / slug / "index.html").read_bytes(), "html.parser"
    )
    demo = study.select_one(".walkthrough")
    assert demo.find(id=demo["aria-labelledby"]) is not None
    radios = demo.select(f'fieldset label input[type=radio][name="{control}"]')
    assert [radio["value"] for radio in radios] == modes
    assert [radio["value"] for radio in radios if radio.has_attr("checked")] == modes[:1]
    assert demo.select_one("fieldset legend").get_text(strip=True)
    assert demo.select_one("figure figcaption").get_text(strip=True)
    assert [a[f"data-{control}"] for a in demo.select(".switch-case article")] == modes
    assert not study.select("script[src], video, audio, embed, object, iframe")


def test_project_sources_and_scope(output: Path) -> None:
    def read(slug: str) -> BeautifulSoup:
        path = output / "engineering" / slug / "index.html"
        return BeautifulSoup(path.read_bytes(), "html.parser")

    neuroad = read("neuroad")
    assert "proposed experiment" in neuroad.select_one("#timing").get_text()
    assert "technical paper is in preparation" in neuroad.select_one(".eng-intro").get_text()
    assert neuroad.select_one('.eng-intro a[href="../../engineering/neurovit/"]')
    for project in (neuroad, read("neurovit")):
        assert "help brands evaluate creatives" in project.get_text()
    assert neuroad.select_one('a[href="https://boldsignal.ai/science"]')
    assert neuroad.select_one('a[href="https://boldsignal.ai/showcase"]')
    video = read("adshot-adsum")
    assert video.select_one('#adshot a[href="https://arxiv.org/abs/2610.33377"]')
    assert video.select_one('#adsum a[href="https://arxiv.org/abs/2510.26569"]')
    assert "Illustrative" in video.figcaption.get_text()
    labels = read("llm-evaluation")
    assert "Fictional" in labels.figcaption.get_text()
    assert labels.select_one('a[href*="abstract_id=5494548"]')
    assert "independent" in labels.select_one("#diagnosis").get_text()
    assert read("neurovit").select_one('#neuroad a[href="../../engineering/neuroad/"]')
    for path in (output / "engineering").rglob("*.html"):
        content = path.read_text(encoding="utf-8").lower()
        assert all(term not in content for term in (
            "open to work", "job search", "résumé", "exploring industry roles",
            "exploring opportunities",
        ))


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
    assert stages == ["patches", "layers", "regions", "lora", "features"]
    assert stages == [node["data-stage"] for node in study.select("[data-stage]")]
    assert study.select_one('input[name="stage"][checked]')["value"] == "lora"
    adapters = [item["value"] for item in study.select('input[name="adapter"]')]
    assert adapters == ["a", "b", "shared"]
    assert adapters == [node["data-adapter"] for node in study.select("[data-adapter]")]
    assert f"{25683 * 33:,}" in study.select_one(".parameter-note").text
    assert "BrainLoRA" in study.select_one(".method-context").get_text()
    order = ["subject-adaptation", "exploration", "navigability", "airbnb", "neuroad"]
    assert [section["id"] for section in study.select("main > section[id]")] == order
    links = study.select(".eng-intro .story-links a")
    assert [a["href"] for a in links] == [f"#{i}" for i in order]
    assert "LoRA" in study.select_one("main > section h2").get_text()
    assert study.select_one('[data-stage="lora"] #lora-heading')
    assert study.select_one("#navigability #booking-label")
    assert "BOLD5000" in study.select_one(".transfer").get_text()
    assert "new viewers" in study.select_one('[data-adapter="shared"]').get_text().lower()
    framing = study.select_one("#navigability .framing")
    assert not framing.select("input, button")
    assert "same guest room" in framing.figcaption.get_text()
    assert len(framing.select('.framing-views svg[role="img"][aria-label]')) == 2
    assert "same hotel at the same price" in study.select_one("#navigability").get_text()
    assert "two listings" in study.select_one("#navigability details").get_text()
    assert not study.select("details[open]")
    predicted, measured = study.select(".area-chart")
    assert predicted.find_parent("details") and measured.find_parent("details")
    assert len(predicted.select("li")) == len(measured.select("li")) == 18
    assert [e.b.text for e in predicted.select(".highlight")] == [".30", ".44", ".40"]
    assert [e.b.text for e in measured.select(".highlight")] == [".32"]
    assert [e.text for e in study.select(".occupancy tbody tr td:first-of-type")] == [
        ".010 (.002)", ".010 (.002)", ".005 (.002)",
    ]
    assert len(study.select(".feature-grid span")) == 18
    assert [node.text for node in study.select(".scene")] == ["RSC", "PPA", "OPA"]
    assert [e.text for e in study.select("#navigability details strong")] == ["4.59", "4.00"]
    assert "0.59" in study.select_one("#navigability").get_text()
    assert "more willing to book" in study.select_one("#navigability > p > strong").get_text()
    assert "1.7 percentage points" in study.select_one("#airbnb article > p > strong").get_text()
    assert study.select_one('#neuroad a[href="https://boldsignal.ai/science"]')
    assert not list(output.rglob("*.pdf"))
    assert not list(output.rglob("*.db"))


def test_airbnb_annual_value_uses_the_reported_occupancy_gap(output: Path) -> None:
    study = BeautifulSoup(
        (output / "engineering/neurovit/index.html").read_bytes(), "html.parser"
    )
    airbnb = study.select_one("#airbnb")
    assert not airbnb.select("input, button, [data-rate], [data-nights]")
    example = airbnb.select_one(".booking-value")
    assert "Example for one listing" in example.h3.text
    assert "across listings" in example.select_one(".value-note").text
    headline = example.select_one(".key-number").get_text()
    assert "more per year in gross booking value" in headline
    nights = 12 * 30
    rate = 200
    extra = nights * 0.017
    assert f"${rate}" in example.text and f"{nights} nights" in airbnb.text
    assert f"{extra:.0f} extra booked nights" in airbnb.text
    assert f"${round(rate * extra, -2):,.0f}" in headline
    calculation = airbnb.select_one("details").get_text()
    assert f"{extra:.2f} additional nights" in calculation
    assert f"${rate * extra:,.0f}" in calculation


def test_photo_lab_operates_on_local_pixels_only(output: Path) -> None:
    folder = output / "engineering/visual-complexity"
    lab = BeautifulSoup((folder / "index.html").read_bytes(), "html.parser")
    assert "connect-src 'none'" in lab.select_one("meta[http-equiv]")["content"]
    assert lab.select_one('#files[type="file"][multiple]')
    assert [e["value"] for e in lab.select('input[name="dimension"]')] == [
        "color", "brightness", "edges",
    ]
    scripts = output / "static/js"
    for filename in ["photo-lab.mjs", "photo-worker.mjs", "photo-measures.mjs"]:
        source = (scripts / filename).read_text()
        assert all(api not in source for api in ["fetch(", "XMLHttpRequest", "sendBeacon("])
    assert (scripts / "ijrm-license.txt").exists()


@pytest.mark.skipif(shutil.which("node") is None, reason="Node is required to run browser math")
def test_browser_measurements_on_known_pixels(output: Path) -> None:
    script = """
        import {measure} from './photo-measures.mjs';
        const results = [];
        for (const split of [0, 16, 32]) {
          const pixels = new Uint8ClampedArray(4 * 32 * 32);
          for (let i=0; i<1024; i++) {
            const value = i % 32 < split ? 255 : 0;
            pixels.set([value, value, value, 255], 4 * i);
          }
          const {scores,maps} = measure(pixels,32,32);
          results.push([scores, maps.edges.filter(x=>x===255).length]);
        }
        process.stdout.write(JSON.stringify(results));
    """
    result = subprocess.run(
        ["node", "--input-type=module", "-e", script], cwd=output / "static/js",
        check=True, capture_output=True, text=True,
    )
    black, half, white = json.loads(result.stdout)
    for scores, count in (black, white):
        assert scores["brightness"] == scores["edges"] == count == 0
        assert scores["color"] < 0.001
    scores, count = half
    assert scores["brightness"] == pytest.approx(math.log(2))
    assert count == 30
    assert scores["edges"] == pytest.approx(100 * count / 1024)


def test_three_mcp_tasks_and_paper_sources(output: Path) -> None:
    study = BeautifulSoup(
        (output / "engineering/knowledge-base/index.html").read_bytes(), "html.parser"
    )
    assert [e["data-task"] for e in study.select("[data-task]")] == ["recall", "journal", "review"]
    assert 'journal="jmr"' in study.select_one('[data-task="journal"]').get_text()
    assert [item["href"] for item in study.select('[data-task="review"] a')] == [
        "https://doi.org/10.1073/pnas.2211932119", "https://doi.org/10.1287/isre.2023.0339",
    ]


def test_public_traces_explains_the_observation_before_the_algorithm(output: Path) -> None:
    study = BeautifulSoup(
        (output / "engineering/public-traces/index.html").read_bytes(), "html.parser"
    )
    sections = [node["id"] for node in study.select("main > section[id]")]
    assert sections == [
        "traces", "algorithm", "results", "platform", "search-example", "applications",
    ]
    dates = study.select_one("#traces .review-dates")
    assert "Fictional" in dates.caption.get_text()
    rows = dates.select("tbody tr")
    assert [r.th.text for r in rows] == ["Jordan", "Jamie", "Kendall"]
    for col, span in enumerate(dates.select("tfoot td")):
        days = [date.fromisoformat(row.select("time")[col]["datetime"]) for row in rows]
        assert span.text == f"{(max(days) - min(days)).days} days"
    assert [td.text for td in dates.select("tfoot td")] == ["5 days", "11 days", "4 days"]
    assert len(study.select("#algorithm .flow li")) == 4
    results = study.select_one("#results")
    assert f"{3612 / 3916:.1%}" in results.h2.text
    assert "3.44 seconds" in results.get_text()
    assert "already loaded" in results.get_text()
    assert "offline" in results.get_text()
    assert study.select_one('#platform a[href="#search-example"]')
    assert study.select_one('#platform a[href="https://publictraces.net/contribute/"]')
    assert "expert witness" in study.select_one(".experience").get_text().lower()


def test_public_traces_replays_match_the_selected_demo(output: Path) -> None:
    study = BeautifulSoup(
        (output / "engineering/public-traces/index.html").read_bytes(), "html.parser"
    )
    assert len(study.select(".run")) == 12
    assert [x.text for x in study.select(".audiences dt")] == [
        "Consumers", "Agencies", "Watchdogs", "Litigators",
    ]
    expected = {14: (71, 87, 116, 157), 28: (91, 107, 141, 164), 56: (114, 146, 163, 173)}
    for days, totals in expected.items():
        for budget, reach in zip((10, 20, 50, 100), totals, strict=True):
            view = study.select_one(f'[data-window="{days}"][data-opened="{budget}"]')
            assert int(view.h3.b.string) == reach
            assert view.a["href"] == f"https://publictraces.net/explore/b{budget}-c5-w{days}/"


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
