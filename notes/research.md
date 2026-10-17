# Research notes

## Backtest of the sell-through early warning (17 Oct 2026)

**Why.** `notes/options.md` says option C is wrong if "the scan ratio flags territories that were fine (false alarms)", and that it was only tested on Brazil South against Brazil Centre. This checks every territory and sub-region.

**What was run.** The governed metric `sell_through_ratio`, as a global user, for each calendar month Jul 2025 to Aug 2026 (14 months; Sep 2026 is left out because Brazil data stops on 21 Sep), and for the four fiscal quarters FY25 Q4 to FY26 Q3. Each window is compared with the same dates one year earlier, and with the peer territories (the other sub-region of the region, or the rest of the region for NA and EU).
Rule under test: **early warning = the ratio fell at least X% against a year earlier AND fell at least Y points more than the peers' ratio**. The proposal in the code is X = Y = 20. The pack gives no thresholds.
Script: run from the session scratchpad against `backend/app/semantic/compiler.py`; the numbers below are exactly what it printed.

**Golden check (passes).** BR-South, Sep 2025: 0.61 -> 0.22 (-64%); peers (BR-Center) 0.56 -> 0.54 (-4%); early warning raised. Scans 62,402 on 288,970 packs (findings F2).

**Result.** Flags per threshold pair (X = Y):

| Grain | Comparable rows | 20 | 30 | 40 | 50 | 60 |
|---|---|---|---|---|---|---|
| Month x territory | 476 | 129 (27.1%) | 99 (20.8%) | 66 (13.9%) | 41 (8.6%) | 26 (5.5%) |
| Month x sub-region | 56 | 12 (21.4%) | 6 (10.7%) | 1 (1.8%) | 1 | 1 |
| Quarter x territory | 136 | 24 (17.6%) | 12 (8.8%) | 6 (4.4%) | 0 | 0 |
| Quarter x sub-region | 16 | 2 (12.5%) | 1 (6.2%) | 1 | 0 | 0 |

- **At 20/20 the flag is noisy.** At territory-month grain every one of the 34 territories is flagged two to six times in 14 months. Brazil South territories account for 22 of the 129 flags; the rest are spread over EU, IN, NA and Brazil Centre.
- **Even at 60/60 there are 26 territory-month flags**, including NA territories (largest gaps to peers: NA-C03 Nov 2025, -81% own and -198 points against peers; NA-C02 Sep 2025, -62%). I did not investigate whether those were real stock problems. The pack has no returns spike for them, which is some evidence they were not (NA returned about USD 1.75M in FY2026, findings H7).
- **At sub-region grain the flag is quiet at 40/40 and above: one flag in 56 sub-region-months, BR-South in Sep 2025.** That is the case the metric was built on, so choosing 40/40 *because* it isolates that case would be circular. At 20/20 BR-South is flagged in 6 of 14 months and IN-West-South in 3; BR-Center in 2.
- **A quarter smooths it but loses the case at 50/50**: BR-South FY25 Q4 is -46% against peers -41 points, so it survives only at 40/40 or lower.
- Single weeks and months are volatile: F2 found a weekly BR-S/BR-C ratio standard deviation of 0.34 around a mean of 1.02.

**Reading.** The evidence supports "the ratio is a signal worth looking at" for a whole sub-region over a month or a quarter. It does not support a per-territory, per-month alarm at the thresholds I proposed: that would fire in about one territory-month in four and a manager would learn to ignore it. This is the "false alarms" outcome that options.md says would prove option C wrong, in part: the metric works as a *view*, not (yet) as an *alert*.

**Not done / limits.** No ground truth for "stock was a problem" outside Brazil South, so I cannot compute precision. One prior year only. Enrolled dealers only (91 of 143 in BR-S). Peer groups are my rule (assumption F1), not the company's.

**Decisions this needs from Kumar:** the grain at which an early warning is shown (sub-region only, or territory too), and the thresholds. Until then the metric reports the ratio, the year-earlier ratio and the peer ratio, and the flag at 20/20 carries a caveat pointing here.
