# Brazil's Regional Economy: GDP per Capita by State, 2002–2023

[![tests](https://github.com/Leocpsantos/pib-brasil-bi/actions/workflows/tests.yml/badge.svg)](https://github.com/Leocpsantos/pib-brasil-bi/actions/workflows/tests.yml)

**Live dashboard:** https://leocpsantos.github.io/pib-brasil-bi/

An end-to-end BI project on public data from IBGE (Brazil's statistics office): extract from the SIDRA API, clean and model in a star schema, analyze with SQL, and publish a dashboard. It answers one question: *how much does each state produce per inhabitant after inflation, and did the gap between rich and poor states shrink?*

## Findings (real 2023 reais)

- GDP per capita grew from about R$ 30 thousand to R$ 52.7 thousand (+76%).
- The gap between the richest and the poorest state fell from 10.2x (2002) to 5.8x (2023).
- Piauí and Mato Grosso grew fastest, about 5% per year in real terms.
- The Southeast holds 53% of GDP with 42% of the population; the Northeast holds 14% of GDP with 27%.

## Pipeline

1. **Extract** (`src/etl.py`): GDP by state (SIDRA table 5938), population (6579 and Census 2022, 9514) and the IPCA price index (1737). Raw responses are committed in `data/raw/`, so the pipeline and tests run offline and are reproducible. `python -m src.etl --refresh` downloads new copies.
2. **Transform:** GDP is deflated to 2023 prices with the yearly average IPCA; population gaps are filled and flagged.
3. **Load:** SQLite star schema: `fato_economia` (state x year) with `dim_uf` (state, region) and `dim_ano` (price index, deflator).
4. **Analyze in SQL** (`sql/01_views.sql`): GDP per capita, compound annual growth, regional shares with window functions, and an inequality ratio.
5. **Publish** (`src/export.py`): `docs/data.json` feeds the static dashboard (plain SVG, no external libraries); `data/powerbi/*.csv` has the three tables ready to load into Power BI, which reads the same star schema.

## Data quality decisions

- The population table has no values for 2007, 2010, 2022 and 2023. 2022 comes from the Census; 2007, 2010 and 2023 are linear interpolations, flagged in `populacao_interpolada`.
- 2021 to 2022 is a **series break**: IBGE rebuilt its estimates on the 2022 Census. The dashboard states this.
- Tests check row counts, unique keys, no missing values, that the deflator is 1 in the base year, that regional shares sum to 100%, and known values.

## Run it

```bash
git clone https://github.com/Leocpsantos/pib-brasil-bi.git
cd pib-brasil-bi
pip install -r requirements.txt
python -m src.etl        # builds data/pib.db
python -m src.export     # writes docs/data.json and data/powerbi/*.csv
python -m pytest -q
python -m http.server --directory docs   # open http://localhost:8000
```

## Limits

- GDP is deflated with the national IPCA, not a state-level price index, so regional price differences are ignored.
- GDP per capita says nothing about how income is distributed inside each state.

## Stack

Python 3.12 · pandas · SQLite · SQL (views, window functions) · pytest · GitHub Actions · HTML/CSS/JavaScript (SVG) · GitHub Pages
