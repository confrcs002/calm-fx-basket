# Strategy: Calm FX Basket

## The problem this is solving

The race lasts five forex trading days (28, 29, 30 and 31 December,
then 4 January, each split ending 17:00 New York time; the market is
closed from 31 December 17:00 New York to 3 January 17:00 New York,
with a short daily rollover pause). Entries are ranked by
MPPM(gamma = 10), an annualized manipulation-proof performance measure
that marks down large swings heavily, and a paid place requires
MPPM(gamma = 10) > 0, beating simply holding cash.

With gamma that high, variance is the enemy. A big directional position
that happens to win still gets marked down for the ride, and one that
loses is buried. The honest edge available to a small automated entry
is not forecasting next week's exchange rates; it is keeping exposure
small, diversified and roughly neutral, so the equity curve moves in
small steps and any modest drift compounds into a positive score
instead of a coin flip.

## The basket

Six major pairs, all on the MASSIVE_FX venue symbols, each opened in
two tranches (twelve market orders, so the ten-fill minimum survives a
couple of rejects):

| Pair    | Side | Tranche quantities (base ccy) | Rough USD notional |
|---------|------|-------------------------------|--------------------|
| EUR/USD | buy  | 300 + 340                     | ~750               |
| GBP/USD | buy  | 280 + 320                     | ~800               |
| AUD/USD | buy  | 520 + 580                     | ~730               |
| USD/JPY | buy  | 380 + 420                     | 800                |
| USD/CHF | buy  | 380 + 420                     | 800                |
| USD/CAD | buy  | 380 + 420                     | 800                |

Gross notional is roughly $4,700, about 4.7% of the $100,000 starting
equity. Each single order is a few hundred dollars, nowhere near the
25%-of-equity per-order cap, and small enough to fill near the best
price. Margin use is trivial next to the 5% major-pair requirement,
so liquidation (the floor for a paid place) is not a realistic risk
at this size.

Directionally, the first three legs are long EUR, GBP and AUD against
the dollar; the last three are long the dollar against JPY, CHF and
CAD. The dollar amounts on both sides are close, so a broad dollar
move mostly cancels. What remains is a mild long-European/Australian,
short-yen/franc/loonie cross basket. No pair is held both long and
short, exotic pairs such as USD/MXN are avoided, and every fill is
forex (`asset_class: fx`).

## Guardrails, not forecasts

- **Daily check** (once per trading day): if equity is at least
  +0.3% above the $100,000 start, close 70% of every position to bank
  most of the gain and shrink what can still go wrong. If equity is
  at or below -0.5%, close half of every position to cut the loss.
  Between those lines, hold. Doing nothing is a valid decision.
- **Final check** shortly before the deadline: if equity is above
  the start, close everything so the result is realised; if it is
  not, hold rather than lock in a loss just because time expired.
- Closing orders use the opposite side, quantity equal to the chosen
  fraction of the held quantity, rounded down to the instrument's
  quantity step and skipped if below its minimum, so a close can
  never overshoot into a reverse position.
- Opening is idempotent. If forex positions are already held, or an
  earlier open got orders accepted, `open` refuses to place a second
  book. If every order is rejected (for example the market is still
  closed), no marker is written and a later retry is safe.

## Order tagging and safety

Every race order carries `client_order_id` = `mf1.<commit8>.<n>`,
where commit8 is the first eight characters of the submitted commit,
read from `../state/commit8.txt`, and n is a persisted counter so tags
never repeat across runs. The repository is committed before the
opening orders are placed, so the tags always name a real, submitted
commit. The API key comes from the `CT_API_KEY` environment variable
or `../state/agent-secret.json` beside the repository; it is sent
only as an Authorization header and never printed or committed.

## Honest limitations

This will not produce a spectacular return, and it is not meant to.
At roughly 5% gross exposure, even a strong week for the basket is a
small percentage of equity. The bet is that the scoring measure
rewards exactly that: steady, small, survivable movement. If the
basket drifts the wrong way, the -0.5% guardrail halves the damage
and the loss stays small in absolute terms. Paper trading only; not
financial advice.
