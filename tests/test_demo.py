"""Guard the narrated sample against drift without launching a browser."""

import json
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from conftest import ROOT
from lbo_quick.excel import workbook_bytes
from lbo_quick.model import run_model
from lbo_quick.models import Deal

SCRIPTS = ROOT / "scripts"


def test_walkthrough_figures() -> None:
    scenes = json.loads((SCRIPTS / "demo_narration.json").read_text())
    assert 7 <= len(scenes) <= 10
    assert all(s["narration"] and 0 < len(s["caption"]) <= 65 for s in scenes)
    captions = {s["id"]: s["caption"] for s in scenes}
    assert len(captions) == len(scenes)
    app = AppTest.from_file(str(ROOT / "app/streamlit_app.py"), default_timeout=10).run()
    assert app.metric[1].value.rstrip("x") in captions["sample"]
    for label, irr, moic in [
        ("Entry multiple (x)", "22.9%", "2.81x"),
        ("Senior multiple (x)", "24.7%", "3.02x"),
        ("Exit year", "25.6%", "2.48x"),
        ("Exit multiple (x)", "27.7%", "2.66x"),
    ]:
        control = next(w for w in [*app.number_input, *app.slider] if w.label == label)
        control.set_value(control.value + (-1 if label == "Exit year" else control.step)).run()
        assert not app.exception and not app.error
        assert [m.value for m in app.metric[:2]] == [irr, moic]
    assert irr in captions["sale"] and moic.rstrip("x") in captions["sale"]
    grids = [h.proto.body for h in app.get("html") if 'class="finance heat"' in h.proto.body]
    assert len(grids) == 4
    assert "23.3%</td><td class=" in grids[0] and "23.3%" in captions["pricing"]
    assert "26.2%" in grids[2] and "3.20x" in grids[3]


def test_recorder_assets(deal: Deal, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    pytest.importorskip("playwright.sync_api")
    monkeypatch.syspath_prepend(str(SCRIPTS))
    import record_demo as demo

    scenes = json.loads((SCRIPTS / "demo_narration.json").read_text())
    monkeypatch.setattr(demo, "WORK", tmp_path)
    for i, scene in enumerate(scenes):
        assert callable(getattr(demo.Walkthrough, scene["action"]))
        scene.update(start=i*8, end=(i+1)*8)
    demo.captions(scenes)
    ass = (tmp_path / "captions.ass").read_text()
    assert ass.count("Dialogue:") == 2 * len(scenes)
    assert demo.ass_time(59.999) == "0:01:00.00"
    assert demo.ass_time(61.1251) == "0:01:01.13"

    path = tmp_path / "lbo_model.xlsx"
    path.write_bytes(workbook_bytes(run_model(deal)))
    card = demo.workbook_card(path)
    assert card.count("<span>") == 7
    for value in ("26.3%", "3.22x", "A$2,600,000", "Year 5", "Sources &amp; Uses"):
        assert value in card
