cat > notes/impact.md << 'EOF'
# Impact

What this analyst changes, in numbers. Each figure says where it came from. Where I am estimating, I say so.

## 1. Brazil South: the problem nobody could see

| Number | What it is | Source |
|---|---|---|
| +51% and +55% | Brazil South sell-in in Aug and Sep 2025 against the year before | notes/findings.md (H1) |
| 0.61 to 0.22 | Scans per pack sold in, Sep 2025 against Sep 2024. Brazil Centre went 0.56 to 0.54 | analyst answer, chip 2 |
| 134% to 111% | FY25 Q4 target achievement, gross against net of returns that came later | analyst answer, chip 1 |
| USD 11.8M | Returns Feb to Apr 2026: 181,626 packs, 93% unsold or overstock | notes/findings.md |

What this means: the incentive plan pays on gross sales against target (Finance Controller, doc 03), while the stock was not moving. No report showed sell-through next to sell-in, so the first sign was product coming back in February and March, after it had been shipped. The payout data is not in the pack, so I do not claim the incentive caused the loading.

What I do not claim: that a warning would have prevented the USD 11.8M. The sell-through signal was backtested over four sub-regions and 14 months, and the case rests on Brazil South against Brazil Centre. It is evidence to look at earlier, not a prediction. The one honest fix I can show is the one the analyst already makes: it puts net of later returns next to gross, so a 134% quarter reads as 111%.

## 2. Credit notes: the second problem, and an easier one to act on

- Only 23.5% of 2,639 credit notes were issued within the 30-day policy.
- India's median is 77 days.
- 111 credit notes are pending now, worth about USD 1.91M (India 97, Brazil 14).
- 12 distributors are withholding payment, worth about USD 0.86M, as a dispute and not a credit risk.

Source: notes/findings.md (credit notes) and analyst answers, 18 Oct.

What this means: territory managers spend the first ten minutes of every visit on a credit the company owes, and finance chases the same distributors for overdue invoices. The analyst gives both teams the same list and the same figure, per distributor.

What I do not claim: that clearing the pending credits releases USD 0.86M of cash. It is the amount withheld, and some of it may not be due.

## 3. One number, with its definition

- Sales is USD 560.3M and net sales is USD 508.4M for FY2026, a 9.3% gap. Both are right. They differ on returns, credits, date basis and currency.
- Return rate for Brazil South in FY2026 is 5.52% (Sales Ops) or 13.32% (Finance).
- The old bot added every currency together and reported global sales in the billions in front of the CEO.

Source: analyst answers (U005 and Finance) and the metric definitions in pack docs 03 and 04.

What this means: the Q2 review lost twenty minutes of a CEO's time to one India number, because date basis, currency and credits differed. The analyst shows both definitions side by side with the reason, and never adds currencies.

## 4. Speed and trust

- A normal week brings 30 to 40 data requests to the BI team, 60 in a year-end week. One answer took 8 days.
- The old bot left 44.3% of questions unanswered. Its peak was 89 users in a week, not the "hundreds" in the launch report.
- On my 41-question test the governed analyst got 32 right on the first run (0 declined, 9 wrong). A plain text-to-SQL baseline on the same model got 13 right, 3 declined and 25 wrong. After I fixed errors in my own answer key and three analyst defects, the analyst reached 40 right and 1 wrong. Those fixes were made on the same 41 questions, so 32 against 13 is the number to trust (evals/results.md).
- Cost per question: about USD 0.004 for the analyst and USD 0.021 for the baseline (measured on a few calls, 18 Oct).
- On the 24 questions that have a gold number, the baseline got 2 right and the analyst 17 on the first run and 23 after the fixes. The baseline declined five access questions without returning data, but returned data with no access check on two (Q19 and Q41), so the gap is mostly in the numbers (evals/results.md).

Source: interviews (request volumes, old bot use) and evals/results.md (the test).

## 5. How to know it works

The CDO plans to roll it out to half the territories and compare sales. That comparison would repeat the old bot's chart. India grows in the kharif quarter whatever happens, and the volunteers are not typical. A fairer test: pick territories at random inside each region, in the same season, and compare the change in each against its own prior year. I would also track plain usage (questions per user per week), the share of questions answered, and how many "I don't know" requests the data team closes.

## What this does not cover

Voice, meeting mode and Marathi or Portuguese answers are not built. The interface is English. They were the CDO's main demo wish and the field's real need, and I cut them on purpose to get one trustworthy answer first.
EOF
