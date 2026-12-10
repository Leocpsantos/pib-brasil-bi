"""Extract, transform and load IBGE data into a SQLite star schema.

Sources (IBGE SIDRA API, public domain data):
  table 5938 / variable 37   GDP at current prices by state (R$ thousand)
  table 6579 / variable 9324 estimated resident population by state
  table 9514 / variable 93   resident population, Census 2022 (fills 2022)
  table 1737 / variable 2266 IPCA price index (monthly, national)

Population note: table 6579 has no values for 2007, 2010, 2022 and 2023 (census
and count years). 2022 comes from the Census. 2007, 2010 and 2023 are linear
interpolations between neighbouring years, flagged with `populacao_interpolada = 1`.
2021 -> 2022 is a series break (estimates were rebuilt on the 2022 Census).

Raw API responses are saved in data/raw so the pipeline and the tests run
offline and always produce the same result. `python -m src.etl --refresh`
downloads fresh copies.
"""
import argparse
import json
import sqlite3
import urllib.request
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
DB_PATH = ROOT / "data" / "pib.db"
SIDRA = "https://apisidra.ibge.gov.br/values"
SOURCES = {
    "pib_uf.json": f"{SIDRA}/t/5938/n3/all/v/37/p/all",
    "pop_uf.json": f"{SIDRA}/t/6579/n3/all/v/9324/p/all",
    "ipca.json": f"{SIDRA}/t/1737/n1/all/v/2266/p/all",
    "pop_censo2022.json": f"{SIDRA}/t/9514/n3/all/v/93/p/2022/c2/6794/c287/100362/c286/113635",
}
REGIONS = {"1": "Norte", "2": "Nordeste", "3": "Sudeste", "4": "Sul", "5": "Centro-Oeste"}
BASE_YEAR = 2023


def refresh_raw(raw_dir: Path = RAW) -> None:
    raw_dir.mkdir(parents=True, exist_ok=True)
    for name, url in SOURCES.items():
        with urllib.request.urlopen(url, timeout=120) as resp:
            (raw_dir / name).write_bytes(resp.read())


def _load(raw_dir: Path, name: str) -> pd.DataFrame:
    rows = json.loads((raw_dir / name).read_text(encoding="utf-8"))[1:]  # row 0 is the header
    df = pd.DataFrame(rows)
    df["V"] = pd.to_numeric(df["V"], errors="coerce")
    return df


def fill_population_gaps(pop: pd.DataFrame) -> pd.DataFrame:
    """Linear interpolation for years the source lacks (2007, 2010, 2023); marks them as interpolated."""
    wide = pop.assign(D3C=pop["D3C"].astype(int)).pivot(index="D3C", columns="D1C", values="V")
    years = range(int(wide.index.min()), int(wide.index.max()) + 1)
    wide = wide.reindex(years)
    missing = wide.isna().all(axis=1)
    filled = wide.interpolate(method="linear", limit_area="inside").round()
    out = filled.stack().rename("V").reset_index().rename(columns={"level_0": "D3C"})
    out["D3C"] = out["D3C"].astype(str)
    out["interpolada"] = out["D3C"].astype(int).map(missing).astype(int)
    return out


def transform(raw_dir: Path = RAW) -> dict[str, pd.DataFrame]:
    pib = _load(raw_dir, "pib_uf.json")
    pop = _load(raw_dir, "pop_uf.json")
    ipca = _load(raw_dir, "ipca.json")
    census = _load(raw_dir, "pop_censo2022.json")
    pop = pd.concat([pop[["D1C", "D3C", "V"]], census[["D1C", "D3C", "V"]]], ignore_index=True)
    pop = fill_population_gaps(pop)

    dim_uf = (pib[["D1C", "D1N"]].drop_duplicates()
              .rename(columns={"D1C": "uf_id", "D1N": "uf"})
              .assign(regiao=lambda d: d["uf_id"].str[0].map(REGIONS))
              .astype({"uf_id": int}).sort_values("uf_id").reset_index(drop=True))

    # yearly price index = mean of the 12 monthly values; used to deflate GDP to BASE_YEAR prices
    ipca["ano"] = ipca["D3C"].str[:4].astype(int)
    monthly = ipca.groupby("ano").agg(meses=("V", "count"), indice=("V", "mean")).reset_index()
    monthly = monthly[monthly["meses"] == 12]
    base_index = float(monthly.loc[monthly["ano"] == BASE_YEAR, "indice"].iloc[0])
    dim_ano = monthly[["ano", "indice"]].rename(columns={"indice": "ipca_medio"})
    dim_ano["fator_deflator"] = base_index / dim_ano["ipca_medio"]

    fact = (pib[["D1C", "D3C", "V"]].rename(columns={"D1C": "uf_id", "D3C": "ano", "V": "pib_mil_reais"})
            .merge(pop.rename(columns={"D1C": "uf_id", "D3C": "ano", "V": "populacao", "interpolada": "populacao_interpolada"}),
                   on=["uf_id", "ano"], how="inner")
            .astype({"uf_id": int, "ano": int}))
    fact = fact.dropna().merge(dim_ano[["ano", "fator_deflator"]], on="ano", how="inner")
    fact["pib_real_mil_reais"] = (fact["pib_mil_reais"] * fact["fator_deflator"]).round(0)
    fact = fact.drop(columns="fator_deflator").sort_values(["uf_id", "ano"]).reset_index(drop=True)
    return {"dim_uf": dim_uf, "dim_ano": dim_ano.reset_index(drop=True), "fato_economia": fact}


def load(tables: dict[str, pd.DataFrame], db_path: Path = DB_PATH) -> Path:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()
    with sqlite3.connect(db_path) as con:
        for name, df in tables.items():
            df.to_sql(name, con, index=False)
        for sql in sorted((ROOT / "sql").glob("*.sql")):
            con.executescript(sql.read_text(encoding="utf-8"))
    return db_path


def run(refresh: bool = False, db_path: Path = DB_PATH) -> Path:
    if refresh:
        refresh_raw()
    return load(transform(), db_path)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--refresh", action="store_true", help="download fresh data from IBGE")
    print(f"Database written to {run(ap.parse_args().refresh)}")
