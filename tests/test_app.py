from streamlit.testing.v1 import AppTest

from conftest import ROOT


def test_dashboard() -> None:
    app = AppTest.from_file(str(ROOT / "app/streamlit_app.py"), default_timeout=10).run()
    assert not app.exception and not app.error
    assert [m.value for m in app.metric] == ["26.3%", "3.22x", "A$2.60m", "A$7.50m", "A$9.57m"]
    assert len(app.get("download_button")) == 1
    app.slider[0].set_value(4).run()
    assert not app.exception and app.metric[0].value == "27.8%"
    app.number_input[1].set_value(1.0).run()
    assert not app.exception and "Sponsor equity" in app.error[0].value
