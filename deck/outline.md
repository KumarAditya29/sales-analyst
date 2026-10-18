# Slide 1: Title
Title: An analyst that gives one defined number, and says when it doesn't know
Line: Riklr AI FDE case study, Sales analyst. Kumar Aditya, iitg_dc_2502022
Visual: none

# Slide 2: The problem nobody could see
Title: Brazil South hit 134% of target. Net of later returns it was 111%.
Lines:
- Sell-in rose 51% and 55% in Aug and Sep 2025.
- Scans per pack sold in fell from 0.61 to 0.22 in Sep. Brazil Centre went from 0.56 to 0.54.
- Returns Feb to Apr 2026: 181,626 packs, about USD 11.8M, 93% unsold or overstock.
Visual: docs/screens/answered-chart-yoy.png
Source note: notes/findings.md

# Slide 3: The second problem
Title: Only 23.5% of credit notes were issued within the 30-day policy
Lines:
- India's median is 77 days.
- 111 credit notes are pending, about USD 1.91M (India 97, Brazil 14).
- 12 distributors are withholding about USD 0.86M as a dispute, not a credit risk.
Visual: none
Source note: notes/findings.md

# Slide 4: Where I disagree with the brief
Title: I would not roll it out the way it was proposed, and I cut what was asked first
Lines:
- The proposed test (half the territories, compare sales) repeats the old bot's chart. India grows in the kharif quarter anyway and volunteers are not typical. Better: random territories inside each region, same season, each against its own prior year.
- Voice and meeting mode were the demo wish. A wrong number in front of the CEO was the real failure, so I built one trustworthy answer first.
- My claim is only that the warning signs were visible and nobody was looking, not that the drought did not matter.
Visual: none

# Slide 5: Options compared
Title: I compared five options and built the governed metric layer
Table (rows copied from notes/options.md; the Chosen column marks the choice as options.md does):
| | Option | Fixes | Why / why not | Chosen |
| A | CDO's full idea: open-ended chat analyst, meeting mode, voice in the field app | Access to data | Not chosen. The old bot already failed this way: 44.3% of questions got no answer, and 38.7% of thumbs-down were about numbers or definitions. An open text-to-SQL bot hits the data traps (252 duplicate sell-in rows, summing local currencies gives a total about 16x too high, Sales vs Net sales differ by 9.3%). Usage also peaked at 89 users a week, not "hundreds", and is now 11 a month. | No |
| B | Governed analyst, chat only: metrics defined in code, access control, freshness shown, refuses when unsure | Trust in every number | CHOSEN as the base. | Yes, the base |
| C | Sell-through early warning: scans per pack vs a control region | The biggest problem directly | CHOSEN, built into B as a named metric. Brazil South fell from 0.61 to 0.22 while Brazil Centre stayed at 0.56 to 0.54 (F2). Territory level only. | Yes, built into B |
| D | Report achievement net of later returns, attributed to the order quarter | The incentive blind spot | CHOSEN, built into B as a named metric. BR-S FY25 Q4: 134% gross, 111% net of later returns (F6). | Yes, built into B |
| E | One page per distributor: pending credits, amounts owed, stock in channel, with a freshness flag | Late credit notes, and every visit | CHOSEN as a second view in the same app. | Yes, second view |
Visual: none

# Slide 6: How it works
Title: The model picks the metric. Code does the rest.
Lines:
- Question goes to a mapper (the LLM) that returns only a metric, period, filters and breakdown.
- The metric layer (YAML definitions) turns that into guarded SQL on DuckDB.
- The answer carries its definition and how fresh the data is. Role access is enforced in code, not in the prompt.
Visual: five boxes in a row: Question, Mapper, Metric layer, Guarded SQL, Answer

# Slide 7: The product
Title: A number, its definition, and how fresh it is
Visual: three screenshots from docs/screens: the sell-through chart answer, the return rate shown with two definitions, the denied card. List the folder and propose the three file names before using them.

# Slide 8: Tested against plain text-to-SQL
Title: 32 of 41 right on the first run, against 13
Table:
| | Governed analyst | Plain text-to-SQL |
| First run, 41 questions (correct / declined / wrong) | 32 / 0 / 9 | 13 / 3 / 25 |
| Questions with a gold number (24), correct | 17 first run, 23 after fixes | 2 |
| After fixes, 41 questions | 40 / 0 / 1 | 13 / 3 / 25 |
Lines:
- Same Gemini model for both. Answer key written by hand on the raw tables. The baseline had one sample per question.
- The baseline declined five access questions without returning data, but returned data with no access check on two (Q19, Q41).
- The fixes used the same 41 questions, so 32 against 13 is the number to trust.
Visual: the table only

# Slide 9: What testing changed
Title: Testing found problems in my answer key and in the analyst
Lines:
- Key and scorer (32 to 39): Q11 unit (BRL vs USD), Q18 number in the sentence, Q13/Q22/Q24 breakdown rows that add up to the total, and Q6/Q23 counted as refusals because nothing leaked. Applied to both systems and logged.
- Analyst (39 to 40): "sales in USD" was read as a currency filter and answered "no data in your scope"; now it is a display unit (Q34). Access is now checked before asking "which period?" (Q6, Q23).
- Earlier fixes from testing: see "What changed after testing" in notes/options.md.
Visual: none

# Slide 10: Impact and what I did not build
Title: What it changes, and what I left out
Left, impact:
- 134% became 111% net of returns; USD 11.8M returned in Feb to Apr.
- USD 560.3M sales vs USD 508.4M net sales, a 9.3% gap, shown with both definitions.
- About USD 0.004 per question.
Right, not built:
- Voice, meeting mode, risk score, Marathi and Portuguese answers.
- Known limits: no list of individual credit notes (Q4), no two-season comparison for one distributor (Q5), Brazil data stale after 21 Sep.
Visual: none
