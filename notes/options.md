# Options considered, and what I chose

## The problem I am solving
Stock shipped to distributors is measured and paid as sales, while nobody sees
whether it sells through. Details and evidence: notes/problem.md.

## Options
| | Option | Fixes | Why / why not |
|---|---|---|---|
| A | CDO's full idea: open-ended chat analyst, meeting mode, voice in the field app | Access to data | Not chosen. The old bot already failed this way: 44.3% of questions got no answer, and 38.7% of thumbs-down were about numbers or definitions. An open text-to-SQL bot hits the data traps (252 duplicate sell-in rows, summing local currencies gives a total about 16x too high, Sales vs Net sales differ by 9.3%). Usage also peaked at 89 users a week, not "hundreds", and is now 11 a month. |
| B | Governed analyst, chat only: metrics defined in code, access control, freshness shown, refuses when unsure | Trust in every number | CHOSEN as the base. |
| C | Sell-through early warning: scans per pack vs a control region | The biggest problem directly | CHOSEN, built into B as a named metric. Brazil South fell from 0.61 to 0.22 while Brazil Centre stayed at 0.56 to 0.54 (F2). Territory level only. |
| D | Report achievement net of later returns, attributed to the order quarter | The incentive blind spot | CHOSEN, built into B as a named metric. BR-S FY25 Q4: 134% gross, 111% net of later returns (F6). |
| E | One page per distributor: pending credits, amounts owed, stock in channel, with a freshness flag | Late credit notes, and every visit | CHOSEN as a second view in the same app. |

## What I am building
A governed analyst in chat, with four rules:
1. Every answer carries its definition, period, source freshness and the SQL.
2. When a metric is not defined it says "I don't know" and logs a request to
   the data team.
3. Access is enforced in code per the permission matrix, not in the prompt.
4. Its governed metrics include the two that expose the problem: scans per
   pack vs control, and achievement net of later returns.

Plus one per-distributor view for pending credits.

## What I am deliberately not building
- Voice and meeting mode. A wrong answer by voice in the field is worse than
  no answer, and the old bot died of untrusted answers, not too few channels.
  I would add them only after the answers are trusted.
- A distributor-level risk score. I tested it and it failed (F5).
- Incentive payouts. The payout formula is not in the pack.

## Impact, in numbers (and what I cannot claim)
- Brazil South: about USD 11.8M came back as returns in Feb to Apr 2026
  (93% unsold or overstock). The scan ratio was already low in Aug 2025.
  I cannot say how much of that was avoidable. That depends on what a manager
  would have done with the warning.
- FY25 Q4 shows 134% on gross and 111% net of later returns; FY26 Q1 105% and
  90%. A net view would have shown the gap a quarter earlier.
- Credits: 111 pending, all past 30 days, about USD 1.9M (India 97, Brazil 14).
  12 distributors withhold payment, USD 0.86M disputed. The E view puts these
  in front of the account owner before the visit.
- Trust: the old bot left 44.3% of questions unanswered. I measured mine
  against a naive text-to-SQL baseline (the same Gemini model with the raw table
  schemas and the data dictionary, no cleaning rules, no metric layer, no access
  control in code) on 41 questions, 25 of them with a hand-written gold number
  (full table and change log in evals/results.md):
  - **First run: governed 32 of 41 correct, naive 13 of 41** (governed first
    sample against the baseline's one sample). On the 24 questions tagged
    "numbers" (an answer with a gold value): 17 correct against 2. The baseline gave a wrong number or leaked data on 25
    questions; the governed analyst on 9.
  - **Final: governed 40 of 41, naive 13 of 41**, after I corrected my own answer
    key and scorer (applied to both systems) and made two analyst fixes.
  - **Caveat: the fixes were made on the same 41 questions, so 40 is not a
    held-out score. The first-run score, 32 against 13, is the one to trust.**
  - Where the baseline matched the analyst: it declined the "I don't know" and
    access questions by itself and got the simple single-table receivables
    questions right. It has one sample per question, the key and the analyst share
    one author, and the questions are mine, not real users'.

## What would prove me wrong
- If the scan ratio flags territories that were fine (false alarms). I have
  only tested it on Brazil South vs Centre, not on all regions.
- If the eval shows the governed analyst answers no more questions correctly
  than the naive baseline. Then the metric layer is not worth its cost.
- Scans cover enrolled dealers only (91 of 143 BR-S dealers).

## Build plan
Metric layer (YAML) with cleaning rules, Gemini maps the question to a metric,
SQL is compiled in code and validated read-only, access enforced per role,
freshness from table_load_log, data-team request log, eval set with
hand-written SQL, one-screen UI with a role switcher.

## What changed after testing

I expected the tests to confirm the plan. Four things didn't, and I changed the build each time.

1. **The early-warning alert was too noisy at territory level.** Ranking territories month by month flagged too many that were not real problems, so I narrowed it to a sub-region rank view. The evidence for even that is thin: 4 sub-regions, two mirrored pairs, 14 months. I treat it as a signal to look at, not a prediction, and I did not tune the thresholds to make it look better.

2. **My own story was too clean.** I planned to show BR-South falling against flat peers. The data says something more careful. BR-South is below the same month a year earlier in 7 of 9 months, from -9.6% (Feb) to -64.4% (Sep 2025), but Jul 2025 (+19.5%) and Mar 2026 (+28.3%) are above it. The peers are not flat either: they swing from -35% to +66%. So the chart opens on change versus last year, offers the ratio levels as a second view, and no text calls the peers "flat". The headline claim is "7 of 9 months below last year; Sep 2025 was 0.22 scans per pack against 0.61".

3. **The language model dropped a period I had stated.** For "What was our return rate in FY2026?", Gemini returned the metric without the period in about 2 of 14 calls. The system then asked "Which period do you mean?", which is the safe failure but makes a flaky demo. I added a small parser that fills the period from the question text only when the model returned none. It never overrides a period the model gave, and a split year like FY2026-27 still gets a question. Afterwards 16 of 16 live calls answered.

4. **Two bugs in what the user sees.** The freshness chip said "Data to 21 Sep 2026" on a question about FY25 Q4. That is when Brazil's load stopped, not the period asked, so it was misleading. It now reflects the period asked. Some caveats and one definition cited my own notes ("assumption G1"), which a client should not see. I removed those and added a test that fails if any shown text points to a repo note.
