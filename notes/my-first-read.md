# First read of the interviews (my own notes, before any data analysis)

Author: Kumar Aditya. Written after reading all 7 transcripts in `pack/context/transcripts/`, before using any AI tool on them.

## What each stakeholder told me

| # | Stakeholder | What they need | What hurts today |
|---|---|---|---|
| 02 | Global Sales Head | Forecast where the quarter will land before it ends. Decide which distributors matter this month, so the 34 territory managers spend their time well. Fewer surprises from Finance. | Sales and Finance quote different numbers, so definitions need to be unified. Old bot was slow and gave wrong numbers; the new one must be correct every time and fast. |
| 03 | Regional Sales Manager (Brazil South) | Tell the territory managers which distributor to visit first, because territories are large. See receivables early, especially long-term ones, as some distributors pay late. | A distributor's problems must stay private, not visible to everyone in the company. This season's target cannot be set only by comparing with last season. |
| 04 | Territory Manager (Vidarbha) | Pending credits per distributor. This season's buying versus last season's. Stock levels, to decide whether to push a product. One page per distributor: what he bought, what he owes, which credits are pending. | The distributor's figures for credit and dues differ from Finance's. |
| 06 | Data and BI Lead | Define the metrics once, with the cleaning rules built in, and enforce permissions in the data layer. | Duplicate, inconsistent definitions and messy data (see data issues below). |
| 05 | Global Finance Controller | A correct number, or no number, rather than a wrong one. Receivables restricted by role. | Wrong figures create reconciliation work for Finance. |
| 01 | Chief Digital Officer | An analyst in the team chat tool, in review meetings, and by voice in the field app. | Wants breadth ("ask anything"). |
| 07 | Distributor Owner | Credit notes issued on time. | Credit notes arrive late. |

## Data issues raised
- Duplicates from ERP re-extracts
- Returns sometimes booked as negative invoice lines
- Old territory codes still appearing
- Treasury misses a day of FX rates

## Common themes
1. Trust in the numbers: Sales and Finance use different metrics, and the old bot lost trust through slow and wrong answers.
2. Prioritisation: managers need to know which distributors to focus on, and when.
3. Credits and receivables: dues and pending credits are tracked inconsistently between distributors, Finance and the field.
4. Access: sensitive receivables data must follow role permissions.

## My first guess at the biggest problem
(To be written by me after the data profile.)
