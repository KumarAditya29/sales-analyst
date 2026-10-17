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
- Trust: the old bot left 44.3% of questions unanswered. I will measure mine
  against a naive text-to-SQL baseline on the same question set (results in
  evals/results.md: ___ to be filled in after the build).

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
