-- GDP per capita in constant (2023) reais, one row per state and year
CREATE VIEW v_pib_per_capita AS
SELECT f.uf_id, u.uf, u.regiao, f.ano,
       f.pib_real_mil_reais * 1000.0 / f.populacao AS pib_per_capita_real,
       f.pib_real_mil_reais, f.populacao
FROM fato_economia f JOIN dim_uf u USING (uf_id);

-- Growth of real GDP per capita between the first and last year, compound annual rate
CREATE VIEW v_crescimento AS
SELECT a.uf, a.regiao,
       a.pib_per_capita_real AS inicio, b.pib_per_capita_real AS fim,
       (POWER(b.pib_per_capita_real / a.pib_per_capita_real, 1.0 / (b.ano - a.ano)) - 1) * 100 AS cagr_pct
FROM v_pib_per_capita a
JOIN v_pib_per_capita b ON a.uf_id = b.uf_id
WHERE a.ano = (SELECT MIN(ano) FROM fato_economia)
  AND b.ano = (SELECT MAX(ano) FROM fato_economia);

-- Share of national GDP and population by region and year
CREATE VIEW v_regiao_ano AS
SELECT regiao, ano,
       SUM(pib_real_mil_reais) AS pib_real_mil_reais,
       SUM(populacao) AS populacao,
       100.0 * SUM(pib_real_mil_reais) / SUM(SUM(pib_real_mil_reais)) OVER (PARTITION BY ano) AS pct_pib,
       100.0 * SUM(populacao) / SUM(SUM(populacao)) OVER (PARTITION BY ano) AS pct_populacao
FROM v_pib_per_capita GROUP BY regiao, ano;

-- Inequality: richest state divided by poorest state, per year
CREATE VIEW v_desigualdade AS
SELECT ano, MAX(pib_per_capita_real) AS maximo, MIN(pib_per_capita_real) AS minimo,
       MAX(pib_per_capita_real) / MIN(pib_per_capita_real) AS razao
FROM v_pib_per_capita GROUP BY ano;
