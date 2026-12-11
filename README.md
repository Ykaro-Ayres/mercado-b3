# 📈 Mercado B3 · Risco × Retorno

**Quanto rendeu e quanto arriscou?** Dashboard que compara o Ibovespa, o dólar, o CDI e 10 das ações mais negociadas da B3, com uma faixa de cotações no topo e **dados atualizados automaticamente por um robô no GitHub Actions**.

### 🔗 [Abrir o dashboard](https://ykaro-ayres.github.io/mercado-b3/)

![Prévia do dashboard](docs/img/preview.png)

---

## ✨ O que o dashboard mostra

- **Faixa de cotações** no topo, rolando sem parar: dólar, euro, libra, peso argentino, bitcoin e ethereum **ao vivo** (atualização a cada minuto), além de Ibovespa e ações.
- **Filtro de período** (1, 3 ou 5 anos) e **ação em destaque**: todos os gráficos respondem juntos.
- **Quanto R$ 1.000 teriam virado** em cada ativo, comparado com o CDI.
- **Risco × retorno**: volatilidade contra retorno anualizado, com a linha do CDI como régua.
- **Drawdown**: a maior queda a partir do topo, o “susto” de quem investiu.
- **Ranking ordenável** com retorno, volatilidade, Sharpe, queda máxima, beta e correlação com o dólar.
- **Correlação** entre os ativos e **Ibovespa mês a mês**.
- **Resumo automático** em linguagem simples, que se reescreve conforme o período escolhido, e um glossário das métricas.

## 🤖 Como os dados se atualizam

```
GitHub Actions (a cada 30 min no pregão, dias úteis)
   ├── src/coletar.py   → ações (Yahoo Finance) + CDI e dólar (Banco Central) + cotações recentes
   ├── src/analise.py   → métricas de risco e retorno → docs/data.json
   └── deploy no GitHub Pages
No fechamento (19h30), o histórico é salvo no repositório.
No navegador → moedas ao vivo pela AwesomeAPI (a cada 1 min)
```

Nenhum servidor e nenhuma chave de API: todo o pipeline roda de graça no GitHub.

## 📐 Métricas

| Métrica | Como é calculada |
|---|---|
| Retorno anualizado | `(1 + retorno total) ^ (252 / dias úteis) − 1` |
| Volatilidade | desvio-padrão dos retornos diários × √252 |
| Índice de Sharpe | (retorno anualizado − CDI anualizado) ÷ volatilidade |
| Drawdown máximo | menor valor de `preço ÷ máximo anterior − 1` |
| Beta | covariância com o Ibovespa ÷ variância do Ibovespa |
| Correlação | correlação de Pearson dos retornos diários |

Os preços são **ajustados por proventos** (dividendos e desdobramentos), então o retorno inclui os dividendos reinvestidos.

## 🛠️ Stack

Python (pandas, NumPy, yfinance, requests) · Plotly.js · HTML/CSS/JavaScript · GitHub Actions · GitHub Pages

## ▶️ Rodar localmente

```bash
pip install -r requirements.txt
python src/coletar.py
python src/analise.py
cd docs && python -m http.server 8000   # abra http://localhost:8000
```

## 📁 Estrutura

```
├── .github/workflows/atualizar.yml   # robô de atualização e deploy
├── src/
│   ├── coletar.py                    # coleta de preços, CDI e cotações
│   └── analise.py                    # métricas de risco e retorno
├── data/raw/                         # histórico salvo pelo robô
└── docs/                             # site (dashboard + dados)
```

## ⚠️ Aviso

Projeto educacional de análise de dados. **Não é recomendação de investimento.** Rentabilidade passada não garante rentabilidade futura. Cotações de ações com atraso de ~15 minutos.

**Fontes:** Yahoo Finance · Banco Central do Brasil (SGS 12 — CDI; SGS 1 — dólar comercial) · AwesomeAPI

> Detalhe de qualidade de dados: o histórico diário de câmbio do Yahoo (`BRL=X`) vem com um dia de defasagem em relação ao pregão da B3, o que fazia a correlação dólar × Ibovespa sair perto de zero. Com a série oficial do Banco Central, alinhada ao calendário brasileiro, ela fica em torno de −0,6.

---

Feito por **Ykaro Souza** · [Portfólio](https://ykaro-ayres.github.io/Portifolio/)
