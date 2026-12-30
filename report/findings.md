# Tarang Broadband: are we closing tickets or fixing faults?

## Answer
Often the ticket closes and the fault comes back: about 1 in 6 resolved or closed fault tickets (15.8%) was followed by another complaint from the same customer within 7 days. Repeat rates are highest in **Cherthala, Kayamkulam, Aluva, Fort Kochi and Ollur**. **Slow speed, Wi-Fi issues and no internet** produce the most repeats, while ONT faults and link down are the most likely to come back. If those five areas matched the average, we estimate **about 69 fewer technician visits a month**, though it could be as low as 21.

## What we found
Over November 2025 to October 2026, 4,196 of 29,607 fault tickets were repeats (14.2%). Fix-first-time was 84.2%.

### Areas
The five areas above produced 2,431 repeats, 57.9% of the total, from 38.0% of the tickets.

![Repeat rate by area](charts/2_area.png)

| Area | Tickets | Repeats | Repeat rate | Visits saved a month |
|---|---|---|---|---|
| Cherthala | 2,457 | 609 | 24.8% | 21.5 |
| Kayamkulam | 2,274 | 491 | 21.6% | 13.9 |
| Aluva | 2,138 | 453 | 21.2% | 12.4 |
| Fort Kochi | 2,152 | 440 | 20.4% | 11.1 |
| Ollur | 2,230 | 438 | 19.6% | 10.1 |

### Issue types
| Issue | Repeats | Repeat rate |
|---|---|---|
| Slow speed | 882 | 12.1% |
| Wi-Fi issue | 869 | 22.1% |
| No internet | 673 | 7.4% |
| Frequent disconnection | 628 | 13.5% |
| ONT fault | 593 | 25.8% |
| Link down | 551 | 24.0% |

![Repeats by issue](charts/3_issue.png)

### Through the year
Ticket numbers rose sharply from June to August, but the share that were repeats stayed between 13.2% and 15.2% all year. The monsoon adds work; it does not explain the repeats.

![Monthly repeat share](charts/1_monthly.png)

### Technician visits
![Visits saved](charts/4_visits.png)

These are estimates, not counted visits. The 69 assumes the extra repeat tickets would not be raised at all, and that 85% of them would have needed a visit (operations estimate). If they were still raised, but as first-time faults (55% need a visit), the saving is about 21.

### Open tickets
2,984 fault tickets are not resolved or closed, 2,197 of them more than 90 days old. We do not know whether these are still live.

## How sure we are
- **The five areas: confident.** The same five come out if tickets with impossible closing times are kept, or if the short area spellings are combined with the long ones.
- **The number of visits: less sure.** It depends on the two operations estimates and the assumption above.
- A repeat shows that the customer came back, not that it was the same physical fault.
- The NOC outage log was not received, so outage tickets are included.
- A closing time does not prove a fix, because tickets can close automatically. Repeats are measured from opening times.

## What to do
1. **Start with Cherthala, then the other four areas.** Review each repeat with the area lead every week and aim for the 14.2% average.
2. **Do not treat ONT fault, link down or Wi-Fi tickets as fixed on silence.** Confirm with a line test or the customer before closing.
3. **Report repeat rate and fix-first-time by area every month,** and have each area clear or confirm its open tickets older than 90 days.

## Basis of the figures
34,760 rows were read: 30,093 loaded; 3,578 installation or billing, 618 duplicate ticket numbers, 322 closed before opening and 149 test rows set aside. Repeat figures also leave out tickets with no customer ID and count the same fault sent on two channels within an hour once.

Assumed, pending confirmation: October 2026 times are UTC (5 hours 30 minutes added); old issue spellings match the new names; short area spellings are shown separately. The five areas are ranked among those with 500 or more tickets.

| Figures | Stored query in `queries/` |
|---|---|
| Rows read and set aside | `00_load.sql`, `02_reconcile.sql` |
| Totals, fix-first-time | `01_base.sql`, `03_overall.sql` |
| Monthly, areas, issues | `04_monthly.sql`, `05_area.sql`, `06_issue.sql` |
| Visits | `07_visits.sql` |
| Open tickets | `08_open.sql` |

Percentages such as 57.9% and 38.0% are sums of the five rows from `05_area.sql` over the totals.
