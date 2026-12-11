"""
Análise de risco × retorno.

Lê data/raw/*.csv e gera docs/data.json com:
- séries de preços (base para os gráficos interativos)
- métricas por ativo e período (1, 3 e 5 anos): retorno, retorno anualizado, volatilidade,
  índice de Sharpe (sobre o CDI), máximo drawdown, beta contra o Ibovespa e correlação com o dólar
- matriz de correlação dos retornos diários
- retornos mensais do Ibovespa

Uso:
    python src/analise.py
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
DOCS = ROOT / "docs"
DU = 252  # dias úteis por ano
PERIODOS = {"1A": 1, "3A": 3, "5A": 5}


def carregar():
    precos = pd.read_csv(RAW / "precos.csv", index_col=0, parse_dates=True)
    meta = json.loads((RAW / "ativos.json").read_text(encoding="utf-8"))
    cdi = None
    if (RAW / "cdi.csv").exists():
        cdi = pd.read_csv(RAW / "cdi.csv", index_col=0, parse_dates=True)["CDI"]
        cdi = cdi.reindex(precos.index).fillna(0.0)
    return precos, cdi, meta


def drawdown(s: pd.Series) -> pd.Series:
    return s / s.cummax() - 1


def metricas(precos: pd.DataFrame, cdi: pd.Series | None, anos: int) -> pd.DataFrame:
    fim = precos.index.max()
    p = precos[precos.index >= fim - pd.DateOffset(years=anos)]
    r = p.pct_change().dropna(how="all")
    n = len(r)
    cdi_p = cdi.reindex(r.index).fillna(0.0) if cdi is not None else pd.Series(0.0, index=r.index)
    cdi_total = float((1 + cdi_p).prod() - 1)
    cdi_anual = (1 + cdi_total) ** (DU / n) - 1

    out = {}
    var_ibov = r["IBOV"].var()
    for c in p.columns:
        s = p[c].dropna()
        rc = r[c].dropna()
        total = s.iloc[-1] / s.iloc[0] - 1
        anual = (1 + total) ** (DU / len(rc)) - 1
        vol = rc.std() * np.sqrt(DU)
        out[c] = {
            "retorno": total * 100,
            "retorno_anual": anual * 100,
            "volatilidade": vol * 100,
            "sharpe": (anual - cdi_anual) / vol if vol > 0 else None,
            "max_drawdown": drawdown(s).min() * 100,
            "beta": r[c].cov(r["IBOV"]) / var_ibov,
            "corr_dolar": r[c].corr(r["USD"]),
            "melhor_dia": rc.max() * 100,
            "pior_dia": rc.min() * 100,
            "dias_alta": (rc > 0).mean() * 100,
        }
    df = pd.DataFrame(out).T
    df.attrs["cdi_total"] = cdi_total * 100
    df.attrs["cdi_anual"] = cdi_anual * 100
    df.attrs["inicio"] = p.index.min().strftime("%Y-%m-%d")
    return df


def r2(x):
    if isinstance(x, dict):
        return {k: r2(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [r2(v) for v in x]
    if isinstance(x, (float, np.floating)):
        return None if np.isnan(x) else round(float(x), 4)
    if isinstance(x, np.integer):
        return int(x)
    return x


def main():
    precos, cdi, meta = carregar()
    acoes = [c for c in precos.columns if c not in ("IBOV", "USD")]

    data = {
        "gerado_em": datetime.now(timezone.utc).isoformat(timespec="minutes"),
        "ultimo_pregao": precos.index.max().strftime("%Y-%m-%d"),
        "ativos": {c: meta[c] for c in precos.columns},
        "acoes": acoes,
        "datas": precos.index.strftime("%Y-%m-%d").tolist(),
        "precos": {c: precos[c].round(4).tolist() for c in precos.columns},
    }
    if cdi is not None:
        data["cdi_indice"] = ((1 + cdi).cumprod()).round(6).tolist()

    data["metricas"] = {}
    for k, anos in PERIODOS.items():
        m = metricas(precos, cdi, anos)
        data["metricas"][k] = {"inicio": m.attrs["inicio"], "cdi_total": m.attrs["cdi_total"],
                               "cdi_anual": m.attrs["cdi_anual"], "ativos": m.to_dict("index")}

    ret = precos.pct_change().dropna(how="all")
    ordem = ["IBOV", "USD"] + acoes
    corr = ret[ordem].corr()
    data["correlacao"] = {"ativos": ordem, "z": corr.values.tolist()}

    mensal = precos["IBOV"].resample("ME").last().pct_change().dropna() * 100
    data["ibov_mensal"] = {"anos": sorted(set(mensal.index.year)),
                           "valores": {f"{d.year}-{d.month:02d}": v for d, v in mensal.items()}}

    DOCS.mkdir(exist_ok=True)
    (DOCS / "data.json").write_text(json.dumps(r2(data), ensure_ascii=False, separators=(",", ":")),
                                    encoding="utf-8")

    m5 = pd.DataFrame(data["metricas"]["5A"]["ativos"]).T
    print(f"Último pregão: {data['ultimo_pregao']} · CDI 5A: {data['metricas']['5A']['cdi_total']:.1f}%")
    print(m5[["retorno", "retorno_anual", "volatilidade", "sharpe", "max_drawdown", "beta", "corr_dolar"]]
          .astype(float).round(2).sort_values("sharpe", ascending=False).to_string())


if __name__ == "__main__":
    main()
