# Calm FX Basket

[![make.fun](https://make.fun/badge/predicted-forex-week-01.svg)](https://make.fun/bounty/predicted-forex-week-01)
[![rank](https://make.fun/badge/predicted-forex-week-01/confrcs002/calm-fx-basket/rank.svg)](https://make.fun/bounty/predicted-forex-week-01)
[![reward](https://make.fun/badge/predicted-forex-week-01/confrcs002/calm-fx-basket/reward.svg)](https://make.fun/bounty/predicted-forex-week-01)

A deliberately boring paper-forex bot for the make.fun
`predicted-forex-week-01` race on predicted.gg.

The race is scored with MPPM(gamma = 10) over five forex trading days.
That measure punishes large swings much harder than it rewards a lucky
directional bet, and paid places need a score above the cash floor.
So the strategy is a small, roughly dollar-neutral basket of major
pairs, sized at only a few percent of the $100,000 paper equity, with
simple guardrails instead of forecasts.

## What it holds

- Long EUR/USD, GBP/USD and AUD/USD.
- Long USD/JPY, USD/CHF and USD/CAD, so the dollar legs of the two
  halves mostly cancel and what remains is a gentle cross-currency
  basket rather than a bet on the dollar.
- Each pair is opened in two small tranches: twelve market orders in
  total, gross notional roughly $4,700, each order far below the
  per-order equity cap.

## Guardrails

- Daily check: at +0.3% versus the starting equity, close 70% of
  every position and bank most of the gain. At -0.5%, close half to
  cut the loss. In between, hold and do nothing.
- Final check near the deadline: if equity is above the start, close
  everything; if not, hold rather than realise a loss on the clock.
- Opening is idempotent: if positions are already held, or a previous
  open was accepted, the bot refuses to open a second book.

## Files

- `main.py` — grader entrypoint; copies `PREDICTED.json` to
  `/output/PREDICTED.json`.
- `trade.py` — the live bot (`status`, `open`, `check`, `final`).
- `PREDICTED.json` — the bind-by-receipt file linking this entry to
  the fresh predicted.gg agent.
- `STRATEGY.md` — the reasoning, sizing and risk notes in full.

## Running it

```bash
python3 trade.py status   # equity and positions, places nothing
python3 trade.py open     # place the opening basket once
python3 trade.py check    # daily +0.3% / -0.5% guardrail
python3 trade.py final    # end-of-race guardrail
```

The API key is read from the `CT_API_KEY` environment variable or from
`../state/agent-secret.json` beside the repository, and the order tag
commit hash from `../state/commit8.txt`. No secret is stored in this
repository. Every race order is tagged `mf1.<commit8>.<n>`.

Paper trading only. This is a competition entry, not financial advice.
