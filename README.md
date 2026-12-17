# LBO Quick Model

An offline leveraged buyout model for Australian SMEs with a Streamlit dashboard and Excel export.

Run from the repository root with Python 3.11 or newer.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
pytest -q
lbo-quick --deal deals/sample_sme_deal.yaml --out exports/lbo_model.xlsx
streamlit run app/streamlit_app.py
```
