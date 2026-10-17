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


## Rank-based design for the early warning (17 Oct 2026)

**Why.** Kumar decided: no per-territory alert; ratio, own prior year and peer comparison at every grain; a flag only at sub-region grain, labelled "indicative, backtested on 4 sub-regions, 1 hit"; no thresholds tuned to the BR-South case. This tests a design with no threshold: rank the sub-regions that have peers and look at who ranks worst.

**Method.** The same governed metric `sell_through_ratio`, grouped by sub-region, for each month Jul 2025 to Aug 2026 (14 months, all complete). Four sub-regions have peers: BR-South, BR-Center, IN-North-Central, IN-West-South (NA and EU are one sub-region each, so they have none). For each sub-region and month: *own* = % change of the ratio against the same month a year earlier; *gap* = own minus the peers' % change (points; negative = worse than peers). Rank 1 = worst. Five rankings, none with a threshold:
- **sum**: own + gap (both components added);
- **weaker**: the milder of own and gap, so a sub-region ranks worst only if *both* are bad;
- **ranksum**: rank on own plus rank on gap;
- **own**, **gap**: each component alone, as baselines.

**Where BR-South ranked (1 = worst of 4):**

| Month | sum | weaker | ranksum | own | gap | BR-South own change, gap to peers |
|---|---|---|---|---|---|---|
| Jul 2025 | 4 | 4 | 4 | 4 | 4 | +20%, +34 pts (best of the four) |
| Aug 2025 | **1** | **1** | **1** | **1** | 2 | -35%, -40 pts |
| Sep 2025 | **1** | **1** | **1** | **1** | **1** | -64%, -61 pts |
| Oct 2025 | **1** | **1** | **1** | **1** | **1** | -28%, -44 pts |

BR-South was the *best* of the four in July, the *worst* in August, September and October. August is a month earlier than the thresholded flag's first obvious hit, but the margin is thin: on `sum` BR-South scores -75 against IN-West-South -66 (a lead of 9 points); in September -125 against -37 (a lead of 88, the second largest lead of the 14 months); in October -72 against -19 (lead 53).

**How often each sub-region ranked in the top 2 of 4 (14 months; chance is 50%, and the counts must average 50% by construction, 28 slots in 14 months):**

| Sub-region | sum | weaker | ranksum | own | gap |
|---|---|---|---|---|---|
| BR-South | 9/14 | 9/14 | 9/14 | 10/14 | 9/14 |
| BR-Center | 5/14 | 4/14 | 5/14 | 5/14 | 5/14 |
| IN-North-Central | 7/14 | 7/14 | 7/14 | 6/14 | 7/14 |
| IN-West-South | 7/14 | 8/14 | 7/14 | 7/14 | 7/14 |

Ranked *worst* (rank 1), `sum`: BR-South 7/14, BR-Center 4/14, IN-North-Central 2/14, IN-West-South 1/14.

**Reading.**
1. **The ranking points at BR-South when it matters.** It is rank 1 in Aug, Sep and Oct 2025 on four of five rankings, with no threshold chosen after seeing the case. That is better than the thresholded flag, which fired on BR-South in six months.
2. **Top-2 frequency does not discriminate.** Everyone sits near 50% because top 2 of 4 is half the slots by definition. BR-South's 9/14 against 7/14 for the Indian sub-regions is not distinguishable from chance (P(9 or more of 14 | 50%) = 0.21); months are not independent either. The informative counts are rank 1 (7/14 for BR-South; P(7 or more of 14 | 25%) = 0.04) and the margin.
3. **A rank always names a worst sub-region, so it cannot be an alert by itself.** Adding the only parameter-free guard (rank 1 AND both components negative) flags 14 of 14 months, one sub-region every month. Any alert needs a margin or a size cut-off, which brings back a threshold chosen by judgment.
4. **BR-South is also rank 1 in Jan, May and Jul 2026** with leads of 67, 76 and 61 points. I do not know whether those were real stock problems (no ground truth, and I did not investigate), so I cannot call them false alarms or hits.
5. **`sum` can blame the wrong sub-region.** BR-Center is rank 1 on `sum` in Aug 2026 with its own ratio *up* 36%, because its peers rose far more. `weaker` does not do this.
6. **Structure.** The four sub-regions are two mirrored pairs (BR-South vs BR-Center, IN-North-Central vs IN-West-South): each is the other's only peer, so within a pair the gap is exactly opposite. Four groups and 14 months is a very small test.

**What this supports.** A *watch list*: for each month, the sub-regions ordered by combined gap, with the scores and the margin, and the answer saying where the asked-about sub-region ranks. BR-South would have been first in August. It does not support an automatic alert without choosing a margin.

**Options for Kumar (not implemented):**
- **A. Rank, no flag.** Show the sub-region's rank among the sub-regions with peers (e.g. "1 of 4") with the lead over the next, labelled indicative. No threshold anywhere.
- **B. Rank plus a margin.** Flag when rank 1 and the lead over the second is at least M points. The data would let me show what each M does, but any M I pick after seeing BR-South is tuned; you would have to choose M from a business view.
- **C. Keep the 20/20 flag at sub-region grain only,** labelled "indicative, backtested on 4 sub-regions, 1 hit". At 20/20 it flagged BR-South in 6 of 14 months, IN-West-South in 3 and BR-Center in 2 (12 of 56 sub-region-months); at 40/40 it flagged only BR-South Sep 2025.

### Decision (Kumar, 17 Oct 2026): option A, no thresholds

Option A was chosen: for a whole sub-region that has peers, show its rank among them (e.g. "1 of 4") and its lead over the next one, with no flag. For territories, and for NA and EU (no peer sub-region), show the ratios and comparisons and no rank.

**Thresholds were deliberately not tuned.** No cut-off (20/20, 40/40 or a margin M) is in the metric. The one place a number could have been chosen after seeing BR-South's result was avoided on purpose, because it would have made the one validation case circular. The rank uses only the ordering of the four sub-regions and the lead between neighbours.

**Score used (assumption F8).** The milder of (own % fall, points worse than peers), so a sub-region ranks badly only if both are bad. The plain sum was set aside because it named BR-Center furthest behind in Aug 2026 although its own ratio rose 36%; this was a reason found in the data for all sub-regions, not in BR-South's result (both scores rank BR-South 1 of 4 in Aug, Sep and Oct 2025). The built metric reproduces the research table: BR-South is 4 of 4 in Jul 2025, 1 of 4 in Aug (lead 13 points over IN-West-South), Sep (lead 59) and Oct (lead 38). A test recomputes every month's ranks in Python and compares them with the SQL.

**What the rank does not do.** It always names a sub-region furthest behind, even when nothing is wrong, so it is a watch list and not an alert. BR-South also ranks first in Jan, May and Jul 2026; the pack gives no ground truth to say whether those were real. Four sub-regions in two mirrored pairs and 14 months is a small test.

### Follow-up decision (Kumar, 17 Oct 2026): the rank stays inside the user's scope

The first build ranked all four sub-regions for everyone. Kumar chose the stricter option: a user sees a rank only among the sub-regions that have peers inside their own scope. In practice: global roles see "1 of 4"; a region-scoped role (Sales Ops, Regional Finance, Loyalty) sees "1 of 2"; an RM who sees one sub-region gets no rank, only the ratios and the peer comparison. The BR-South Aug to Oct 2025 result above is therefore visible as "1 of 4" to global roles and as "1 of 2" to a Brazil-region role, not to the BR-South RM.

