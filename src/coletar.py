"""
Coleta de dados de mercado.

- Preços diários ajustados (5 anos) do Ibovespa, dólar e das principais ações da B3 (Yahoo Finance, via yfinance)
- CDI diário (Banco Central do Brasil, série SGS 12) para usar como taxa livre de risco
- Cotação mais recente de cada ativo (para a faixa de cotações do dashboard)

Uso:
    python src/coletar.py
"""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import requests
import yfinance as yf

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
DOCS = ROOT / "docs"

ATIVOS = {
    "^BVSP": {"nome": "Ibovespa", "setor": "Índice"},
    "BRL=X": {"nome": "Dólar (USD/BRL)", "setor": "Câmbio"},
    "PETR4.SA": {"nome": "Petrobras", "setor": "Petróleo"},
    "VALE3.SA": {"nome": "Vale", "setor": "Mineração"},
    "ITUB4.SA": {"nome": "Itaú Unibanco", "setor": "Bancos"},
    "BBDC4.SA": {"nome": "Bradesco", "setor": "Bancos"},
    "BBAS3.SA": {"nome": "Banco do Brasil", "setor": "Bancos"},
    "B3SA3.SA": {"nome": "B3", "setor": "Serviços financeiros"},
    "WEGE3.SA": {"nome": "WEG", "setor": "Bens de capital"},
    "ABEV3.SA": {"nome": "Ambev", "setor": "Bebidas"},
    "PRIO3.SA": {"nome": "PRIO", "setor": "Petróleo"},
    "MGLU3.SA": {"nome": "Magazine Luiza", "setor": "Varejo"},
}
ANOS = 5


def codigo(ticker: str) -> str:
    """PETR4.SA -> PETR4 · ^BVSP -> IBOV · BRL=X -> USD"""
    return {"^BVSP": "IBOV", "BRL=X": "USD"}.get(ticker, ticker.replace(".SA", ""))


def baixar_precos() -> pd.DataFrame:
    inicio = date.today() - timedelta(days=365 * ANOS + 10)
    df = yf.download(list(ATIVOS), start=inicio.isoformat(), auto_adjust=True,
                     progress=False, threads=True)["Close"]
    df = df.rename(columns=codigo)
    df.index = pd.to_datetime(df.index).tz_localize(None).normalize()
    # Dólar negocia em dias sem pregão na B3 -> alinha pelo calendário da bolsa
    df = df[df["IBOV"].notna()].ffill()
    return df.sort_index()


def baixar_cdi(inicio: pd.Timestamp) -> pd.Series:
    url = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.12/dados"
    params = {"formato": "json", "dataInicial": inicio.strftime("%d/%m/%Y"),
              "dataFinal": date.today().strftime("%d/%m/%Y")}
    r = requests.get(url, params=params, timeout=60)
    r.raise_for_status()
    s = pd.DataFrame(r.json())
    s["data"] = pd.to_datetime(s["data"], dayfirst=True)
    return s.set_index("data")["valor"].astype(float).div(100).rename("CDI")  # % ao dia -> fração


def cotacoes_recentes() -> dict:
    """Último preço e variação do dia (dados do Yahoo, com atraso de ~15 min)."""
    df = yf.download(list(ATIVOS), period="7d", interval="1d", auto_adjust=False,
                     progress=False, threads=True)["Close"].rename(columns=codigo)
    out = []
    for tk, info in ATIVOS.items():
        c = codigo(tk)
        s = df[c].dropna()
        if len(s) < 2:
            continue
        ult, ant = float(s.iloc[-1]), float(s.iloc[-2])
        out.append({"codigo": c, "nome": info["nome"], "preco": round(ult, 2),
                    "variacao": round((ult / ant - 1) * 100, 2), "data": s.index[-1].strftime("%Y-%m-%d")})
    return {"atualizado_em": datetime.now(timezone.utc).isoformat(timespec="minutes"), "ativos": out}


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    DOCS.mkdir(exist_ok=True)

    precos = baixar_precos()
    precos.to_csv(RAW / "precos.csv", float_format="%.4f")
    print(f"Preços: {precos.shape[0]} pregões, {precos.index.min().date()} a {precos.index.max().date()}")

    try:
        cdi = baixar_cdi(precos.index.min())
        cdi.to_csv(RAW / "cdi.csv", float_format="%.8f")
        print(f"CDI: {len(cdi)} dias")
    except Exception as e:  # noqa: BLE001 - BCB fora do ar não deve derrubar o robô
        print(f"[aviso] CDI não atualizado: {e}")

    cot = cotacoes_recentes()
    (DOCS / "cotacoes.json").write_text(json.dumps(cot, ensure_ascii=False), encoding="utf-8")
    print(f"Cotações: {len(cot['ativos'])} ativos")

    meta = {codigo(t): v for t, v in ATIVOS.items()}
    (RAW / "ativos.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
