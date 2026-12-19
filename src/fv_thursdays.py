"""Fair-value robustness, weekly: the same models on every Thursday from Oct 1 to Dec 3, 2026.

Run:  .venv\\Scripts\\python.exe src\\fv_thursdays.py
Writes reports/fv_thursdays_results.csv, reports/figures/fv_thursdays_results.png

Why Thursday (checked in the data before choosing):
  - Promo waves mostly land on Friday evening and TOTW on Wednesday, so Thursday has almost
    no brand-new cards (22 first-day cards vs 411 on Fridays). New cards' first daily average
    covers only part of a day, which adds noise.
  - A Friday daily average mixes prices from before and after the evening promo drop.

Dates: Oct 1 is the first Thursday after the Sep 25 launch. Dec 10 is left out: many cards'
price series end between Dec 5 and Dec 9, so Dec 10 holds only about 6,000 of ~15,000 cards
and would not be comparable with the other weeks.
"""
import pandas as pd

from fv_dates import run

THURSDAYS = [d.strftime("%Y-%m-%d") for d in pd.date_range("2026-10-01", "2026-12-03", freq="W-THU")]

if __name__ == "__main__":
    print("Thursdays:", ", ".join(THURSDAYS))
    run(THURSDAYS, "fv_thursdays_results",
        "Fair-value model on every Thursday, Oct 1 to Dec 3 (out-of-fold, card-grouped 5-fold CV)", chart="line")
