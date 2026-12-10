"""Exports the star schema for the web dashboard (docs/data.json) and for Power BI (CSV files)."""
import json
import sqlite3
from pathlib import Path

import pandas as pd

from src.etl import DB_PATH, ROOT


def build_payload(db_path: Path = DB_PATH) -> dict:
    with sqlite3.connect(db_path) as con:
        pc = pd.read_sql("SELECT uf, regiao, ano, pib_per_capita_real, pib_real_mil_reais, populacao FROM v_pib_per_capita", con)
        growth = pd.read_sql("SELECT uf, regiao, inicio, fim, cagr_pct FROM v_crescimento ORDER BY cagr_pct DESC", con)
        region = pd.read_sql("SELECT regiao, ano, pct_pib, pct_populacao FROM v_regiao_ano", con)
        ineq = pd.read_sql("SELECT ano, razao FROM v_desigualdade ORDER BY ano", con)
    first, last = int(pc["ano"].min()), int(pc["ano"].max())
    reg_pc = (pc.groupby(["regiao", "ano"]).agg(pib=("pib_real_mil_reais", "sum"), pop=("populacao", "sum")).reset_index())
    reg_pc["pib_per_capita_real"] = reg_pc["pib"] * 1000 / reg_pc["pop"]
    br = pc.groupby("ano").agg(pib=("pib_real_mil_reais", "sum"), pop=("populacao", "sum")).reset_index()
    return {
        "anos": [first, last],
        "base_precos": 2023,
        "estados": {uf: {"regiao": g["regiao"].iloc[0], "serie": [[int(a), round(v, 0)] for a, v in zip(g["ano"], g["pib_per_capita_real"])]}
                    for uf, g in pc.groupby("uf")},
        "regioes": {r: [[int(a), round(v, 0)] for a, v in zip(g["ano"], g["pib_per_capita_real"])] for r, g in reg_pc.groupby("regiao")},
        "brasil": {"pib_per_capita": [[int(r.ano), round(r.pib * 1000 / r.pop, 0)] for r in br.itertuples()],
                   "pib_real_tri": round(float(br.loc[br["ano"] == last, "pib"].iloc[0]) / 1e9, 1),
                   "populacao": int(br.loc[br["ano"] == last, "pop"].iloc[0])},
        "crescimento": growth.round(2).to_dict(orient="records"),
        "participacao": region[region["ano"].isin([first, last])].round(2).to_dict(orient="records"),
        "desigualdade": [[int(a), round(r, 2)] for a, r in zip(ineq["ano"], ineq["razao"])],
    }


def export_powerbi(db_path: Path = DB_PATH, out: Path = ROOT / "data" / "powerbi") -> list[Path]:
    out.mkdir(parents=True, exist_ok=True)
    files = []
    with sqlite3.connect(db_path) as con:
        for table in ("dim_uf", "dim_ano", "fato_economia"):
            path = out / f"{table}.csv"
            pd.read_sql(f"SELECT * FROM {table}", con).to_csv(path, index=False, encoding="utf-8-sig")
            files.append(path)
    return files


if __name__ == "__main__":
    (ROOT / "docs").mkdir(exist_ok=True)
    (ROOT / "docs" / "data.json").write_text(json.dumps(build_payload(), ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    export_powerbi()
    print("docs/data.json and data/powerbi/*.csv written")
