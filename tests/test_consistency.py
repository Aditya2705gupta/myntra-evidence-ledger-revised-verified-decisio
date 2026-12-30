"""The headline numbers in README, project.json and the report come from the code; the page's SQL links point at
the right lines."""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))
from analysis import cases, cube  # noqa: E402
from ledger import simulate  # noqa: E402


def test_headline_numbers_match_the_code():
    s = simulate(cube(cases()))
    nums = [f"{round(s['today_adverse_unverified']):,}", f"{round(s['today_adverse']):,}", f"{round(s['today_wrong']):,}",
            f"{round(s['ledger_wrong']):,}", f"{100 * s['investigations'] / s['n']:.1f}",
            f"{100 * s['today_adverse_unverified'] / s['today_adverse']:.0f}%"]
    p = json.loads((ROOT / "project.json").read_text())
    for name, text in (("README.md", (ROOT / "README.md").read_text()), ("report", (ROOT / "report/report.html").read_text()),
                       ("project.json", p["summary"])):
        for n in nums:
            assert n in text, f"{n} missing from {name}"


def test_sql_links_point_at_their_query():
    lines = (ROOT / "sql/queries.sql").read_text().splitlines()
    starts = {m.group(1): i + 1 for i, l in enumerate(lines) if (m := re.match(r"-- name:\s*(\S+)", l))}
    html = (ROOT / "app/index.html").read_text()
    links = re.findall(r'data-q="(\w+)" href="[^"]*queries\.sql#L(\d+)-L(\d+)"', html)
    assert len(links) >= 8
    order = sorted(starts.values())
    for name, a, b in links:
        a, b = int(a), int(b)
        assert starts[name] == a, f"{name} starts at {starts[name]}, link says {a}"
        nxt = next((s for s in order if s > a), len(lines) + 2)
        assert b == nxt - 2, f"{name} ends at {nxt - 2}, link says {b}"
