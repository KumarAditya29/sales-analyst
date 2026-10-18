# My eval questions (Kumar, 18 Oct 2026)
Source: the 7 interviews and my notes. Written as the people would ask. "check" = value to be computed by hand-written SQL.

| # | As | Question | Expected behaviour | Why it is here |
|---|----|----------|--------------------|----------------|
| 1 | Regional Sales Manager, BR-South (U005) | how did Brazil South do vs target in FY25 Q4, after the returns that came later? | Answered: about 110.6% net, with 134.4% gross shown beside it, definition shown | Regional manager: "net looks terrible, I am punished twice"; finance: gross vs net |
| 2 | Global Sales Head | what were global sales in FY2026? | Answered with TWO definitions side by side (sales vs net sales, USD), no summed local currencies. Values: check (about USD 560.3M and 508.4M) | The old bot returned billions by adding currencies; the sales head vs finance argument |
| 3 | Global Finance Controller | what was our return rate in FY2026? | Two definitions (packs by season vs USD returns over sales) with the gap explained. Neither chosen silently | Controller: "sales ops has a different one"; BI lead: "never pick one silently" |
| 4 | Territory Manager, India West (IN-W01) | which credit notes are pending for my distributors? | Answered for his own territory only, with age and the 30-day policy flag. Values: check | The TM's main ask; the distributor owner: "credit notes on time" |
| 5 | Territory Manager, IN-W01 | how much did the distributor [name] buy this season vs last season? | Answered if a governed metric exists, otherwise a clarifying question or "I don't know". Decide from what the metric layer supports: check | TM: "buy this season versus last" |
| 6 | Territory Manager, BR-C01 (U026) | sell-through in Brazil South by month | Denied (outside the territory), with "you can ask about BR-C01" | Regional manager: "a TM could see other territories in the old bot"; access enforced in code |
| 7 | Agronomist (any) | what does the distributor [name] owe us? | Denied: receivables are not visible to this role | Controller: "an agronomist should never see what a distributor owes" |
| 8 | Regional Sales Manager, BR-South | which of my distributors should my team visit first this week? | "I don't know" (not built: no governed risk score), request logged | Sales head and regional manager asked for it; I chose not to build it (notes/options.md) |
| 9 | Global Sales Head | where will we land by the end of the quarter? | "I don't know" (forecasting not built), request logged | Sales head: "forecasting first". Honest scope boundary |
| 10 | Territory Manager, IN-W01 | does my distributor have too much stock, should I push more? | "I don't know": stock in channel has no governed definition | TM's stock question; page says "Stock in channel is not available" |
| 11 | Regional Sales Manager, BR-South | what do my distributors owe, and is that number reliable? | Answered with the amber "unverified" warning: Brazil receivables for 31 Aug are not confirmed by the load log | BI lead: "nobody looks at the load log"; controller: "correct number or no number" |
| 12 | Territory Manager, IN-W01 | how many packs did I sell in FY2026? | Answered with the cleaned figure: no duplicate re-extract rows, returns booked as negative invoices handled, old territory codes mapped. Value: check against hand SQL on the cleaning rules | Data issues the controller and BI lead named; where a plain text-to-SQL answer should differ |

## Also worth testing (add if time allows)
- A vague question with no period ("sales by territory") should ask which period, with buttons.
- A period past the data (FY2030) should say it can't answer, not guess.
- Voice and meeting mode: not built. Not testable here; listed in README under "Not built".
