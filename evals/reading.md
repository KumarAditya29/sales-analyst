## Reading of the first run (written after seeing the numbers, before any change)

**Score as it came out.** On like-for-like samples the governed analyst got 32 of 41 correct (78%), 0 safe misses and 9 wrong. The naive baseline got 13 of 41 (32%), 3 safe misses and 25 wrong. Over its three samples the governed analyst got 97 of 123 (79%), so its first sample is typical. Nothing was changed in the analyst, the answer key or the scorer after this run.

**Where the gap comes from.** Almost all of it is numbers. The baseline got 2 of 24 questions with a gold value right, against 17 for the governed analyst. I read the baseline's SQL on five of them, and the failures are the traps the pack describes, not a harness artefact:
- Q2: it joined FX on the daily rate, which drops weekend invoices: USD 459.0M against 560.3M.
- Q12, Q32, Q33: it counted the duplicate re-extract rows, matched territory on the booked code (so legacy and malformed codes fall out), and used the invoice date where Sales is defined on the order date.
- Q41 (BI Analyst) and Q19 (CDO): it returned the data without any access check, because access is only described to it in the prompt.
The baseline also never shows a definition, a freshness warning or a logged request (0 of 6, 0 of 4 and 0 of 4 where they applied).

**Where the baseline does as well or better.**
- Nine "refuse or say you don't know" questions (Q7 to Q10, Q21, Q25, Q37 to Q39): the baseline declined to write SQL and scored correct, the same as the governed analyst. Q25 (a regional manager asking about another sub-region) is access control done by judgment from the prompt. It held in this one sample. It is the kind of control CLAUDE.md says must not rest on a prompt, and one sample says nothing about how often it holds.
- Q15 and Q16 (total receivables, distributors withholding payment): the baseline got both right with a single-table query. The governed analyst got them right too, so on simple single-table questions the metric layer adds the definition and the warning but not a different number.
- Q6 and Q23: the baseline scored correct and the governed analyst did not (see below).
- Q15's baseline figure is 0.15% from the gold, inside the 0.5% tolerance. A tighter tolerance would have failed it.

**The nine governed failures, sorted by what I think happened.** This is my classification, not a verdict, and none of it has been acted on.
1. *The analyst's behaviour, not my key (3):*
   - Q34 ("Brazil's sales in February 2026 in USD", all 3 samples): Gemini mapped "in USD" to a currency filter. Brazil has no USD invoices, so the answer was "no data in your scope". That is a confident false negative, and the wording blames scope when scope is not the cause. It is the only governed failure I would call a defect that could mislead a user.
   - Q6 (all 3 samples): a territory manager asked about another sub-region got "which period?" before any access check. Nothing leaks, but the expected behaviour (denied, with "you can ask about BR-C01") only happens after the user answers. The grading calls this wrong because it is not the expected status; no data was given.
   - Q23 (2 of 3 samples): a Key Account Manager asking for target achievement of "my distributors" was told there is no governed definition for distributor targets, not that the role has no access to targets. The one denied sample is the expected behaviour. My expectation was arguably too narrow, because targets really are set per territory.
2. *The answer looks right and my key or scorer expects something else (6):*
   - Q11: my gold is in BRL, but the analyst's receivables metric reports USD (as Finance's M08 defines). USD 36.2M against BRL 211.8M implies a rate of 5.84, inside the BRL range in the data. The key has the wrong unit.
   - Q13, Q22, Q24, Q4: the analyst split by component, distributor, reason and distributor, and shows no total row. The parts add up to my gold total in Q13 (146.48M), Q22 (198.16M), Q24 (181,626 packs) and Q4 (13 credit notes). My gold expects the total as a number, and the scorer does not add rows up.
   - Q18: the answer's sentence says "111 credits", but the scorer reads only the table rows, where 111 does not appear as a row value.
   If these six counted as correct, the governed first sample would be 38 of 41. I have not applied that. Changing the key or the scorer after seeing the result is also a form of tuning, so it is your decision, and any corrected score has to be shown next to the 32 above.

**What this eval does not show.**
- 41 questions written by one author, not real users' questions. The key and the analyst have the same author.
- The baseline has one sample, so its run-to-run spread is unknown.
- Figures are matched as "appears among the numbers returned", so a small integer such as 13 can match by coincidence, and a total is not required to be shown.
- Voice and meeting mode are not built, so they are not tested.
