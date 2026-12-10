import sqlite3

import pytest

from src import etl, export


@pytest.fixture(scope="module")
def db(tmp_path_factory):
    path = tmp_path_factory.mktemp("db") / "pib.db"
    return etl.run(db_path=path)


@pytest.fixture(scope="module")
def con(db):
    c = sqlite3.connect(db)
    yield c
    c.close()


def test_star_schema_shape(con):
    assert con.execute("SELECT COUNT(*) FROM dim_uf").fetchone()[0] == 27
    years = con.execute("SELECT MIN(ano), MAX(ano), COUNT(DISTINCT ano) FROM fato_economia").fetchone()
    assert years == (2002, 2023, 22)
    assert con.execute("SELECT COUNT(*) FROM fato_economia").fetchone()[0] == 27 * 22


def test_no_missing_values_and_unique_keys(con):
    assert con.execute("SELECT COUNT(*) FROM fato_economia WHERE pib_mil_reais IS NULL OR populacao IS NULL").fetchone()[0] == 0
    assert con.execute("SELECT COUNT(*) FROM (SELECT uf_id, ano FROM fato_economia GROUP BY 1, 2 HAVING COUNT(*) > 1)").fetchone()[0] == 0


def test_every_state_has_a_region(con):
    assert con.execute("SELECT COUNT(*) FROM dim_uf WHERE regiao IS NULL").fetchone()[0] == 0
    assert {r[0] for r in con.execute("SELECT DISTINCT regiao FROM dim_uf")} == set(etl.REGIONS.values())


def test_deflator_is_one_in_base_year(con):
    nominal, real = con.execute("SELECT SUM(pib_mil_reais), SUM(pib_real_mil_reais) FROM fato_economia WHERE ano = 2023").fetchone()
    assert real == pytest.approx(nominal, rel=1e-6)
    older = con.execute("SELECT SUM(pib_mil_reais), SUM(pib_real_mil_reais) FROM fato_economia WHERE ano = 2002").fetchone()
    assert older[1] > older[0]  # old reais are worth more in 2023 prices


def test_only_gap_years_are_interpolated(con):
    assert {r[0] for r in con.execute("SELECT DISTINCT ano FROM fato_economia WHERE populacao_interpolada = 1")} == {2007, 2010, 2023}


def test_known_values(con):
    # São Paulo, 2023: ~R$ 76 thousand per inhabitant; Maranhão is the poorest state in 2002
    sp = con.execute("SELECT pib_per_capita_real FROM v_pib_per_capita WHERE uf = 'São Paulo' AND ano = 2023").fetchone()[0]
    assert 70_000 < sp < 85_000
    assert con.execute("SELECT COUNT(*) FROM v_crescimento").fetchone()[0] == 27


def test_inequality_fell(con):
    ratios = dict(con.execute("SELECT ano, razao FROM v_desigualdade"))
    assert ratios[2023] < ratios[2002]


def test_regional_shares_add_to_100(con):
    for (total,) in con.execute("SELECT SUM(pct_pib) FROM v_regiao_ano GROUP BY ano"):
        assert total == pytest.approx(100, abs=1e-6)


def test_payload_and_powerbi_export(db, tmp_path):
    payload = export.build_payload(db)
    assert len(payload["estados"]) == 27 and payload["anos"] == [2002, 2023]
    files = export.export_powerbi(db, tmp_path)
    assert {f.name for f in files} == {"dim_uf.csv", "dim_ano.csv", "fato_economia.csv"}
