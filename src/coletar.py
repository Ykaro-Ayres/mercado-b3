"""
Coleta de dados de mercado.

- Preços diários ajustados (5 anos) do Ibovespa, dólar e das principais ações da B3 (Yahoo Finance, via yfinance)
- CDI diário (Banco Central do Brasil, série SGS 12) para usar como taxa livre de risco
- Dólar comercial de venda (Banco Central, série SGS 1). O histórico diário do Yahoo para câmbio (BRL=X)
  vem rotulado com um dia de defasagem em relação ao pregão da B3, o que zera a correlação com a bolsa;
  a série do BC fica alinhada ao calendário brasileiro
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
    "BRL=X": {"nome": "Dólar comercial", "setor": "Câmbio"},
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


def sgs(serie: int, inicio: pd.Timestamp) -> pd.Series:
    """Série temporal do Sistema Gerenciador de Séries do Banco Central."""
    url = f"https://api.bcb.gov.br/dados/serie/bcdata.sgs.{serie}/dados"
    params = {"formato": "json", "dataInicial": inicio.strftime("%d/%m/%Y"),
              "dataFinal": date.today().strftime("%d/%m/%Y")}
    r = requests.get(url, params=params, timeout=60)
    r.raise_for_status()
    s = pd.DataFrame(r.json())
    s["data"] = pd.to_datetime(s["data"], dayfirst=True)
    return s.set_index("data")["valor"].astype(float)


def baixar_precos() -> pd.DataFrame:
    inicio = date.today() - timedelta(days=365 * ANOS + 10)
    acoes = [t for t in ATIVOS if t != "BRL=X"]
    df = yf.download(acoes, start=inicio.isoformat(), auto_adjust=True,
                     progress=False, threads=True)["Close"]
    df = df.rename(columns=codigo)
    df.index = pd.to_datetime(df.index).tz_localize(None).normalize()
    df = df[df["IBOV"].notna()].sort_index()

    try:
        usd = sgs(1, df.index.min())
        df["USD"] = usd.reindex(df.index)
    except Exception as e:  # noqa: BLE001
        # plano B: Yahoo, corrigindo a defasagem de 1 dia do rótulo
        aviso(f"Dólar do BC indisponível ({e!r}); usando Yahoo com ajuste de 1 dia")
        fx = yahoo_usd(df.index.min())
        df["USD"] = fx.shift(-1).reindex(df.index)
    # dia corrente: o BC só publica no fim do dia -> usa a cotação mais recente do Yahoo
    if pd.isna(df["USD"].iloc[-1]):
        try:
            ult = yahoo_usd(df.index[-1] - pd.Timedelta(days=7)).dropna()
            if len(ult):
                df.loc[df.index[-1], "USD"] = float(ult.iloc[-1])
        except Exception as e:  # noqa: BLE001
            aviso(f"Cotação recente do dólar indisponível: {e!r}")
    return df.ffill()


def yahoo_usd(inicio) -> pd.Series:
    fx = yf.download("BRL=X", start=pd.Timestamp(inicio).strftime("%Y-%m-%d"), progress=False, auto_adjust=True)["Close"]
    if isinstance(fx, pd.DataFrame):
        fx = fx.iloc[:, 0]
    fx.index = pd.to_datetime(fx.index).tz_localize(None).normalize()
    return fx


def aviso(msg: str, nivel: str = "warning"):
    """Mensagem visível nas anotações do GitHub Actions."""
    print(f"::{nivel}::{msg}", flush=True)


def baixar_cdi(inicio: pd.Timestamp) -> pd.Series:
    return sgs(12, inicio).div(100).rename("CDI")  # % ao dia -> fração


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
    import traceback
    try:
        main()
    except Exception:
        aviso(traceback.format_exc().replace("\n", "%0A"), "error")
        raise
