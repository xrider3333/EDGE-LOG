# The real-money copy (board 460): ORB #314 AV1, 1 share

A second process of the QQQ order program, beside the paper program. Code: `api/live_copy.py` (its top explains the rules), unit `edgelog-qqq-live.service`. Everything it owns lies in `~/edgelog/qqq_live`.

## Files on the server (made by Claude after the owner's yes)
`qqq_live/live_copy.env`: `deploy/cloud/live_copy.env.example` with the home folder filled in.

`qqq_live/config.json`
```json
{"shares": {"ORB": 1}, "legs_off": ["DIP", "NOISE", "NOISE555", "NOISE545", "ENGUQ"],
 "live": {"base_shares": {"ORB": 1}, "max_shares": {"ORB": 1}, "stop_watch": true, "daily_loss_pct": 0, "weekly_loss_pct": 0},
 "daily_loss_limit_usd": 25, "weekly_loss_limit_usd": 40, "max_loss_since_arm_usd": 60,
 "session": {"flat_by": "15:59"}, "broker_open_resend_window_min": 1, "lease_mode": "local", "serving_hosts": ["edgelog"]}
```
`qqq_live/orders_config.json`
```json
{"mode": "LIVE", "rails": {"max_shares_per_leg": 1, "max_total_position_shares": 1, "live_legs": []}}
```

## Rehearsal
No `ARM_LIVE` file: the order mode is OFF, nothing can be sent. Read after each session:
- `broker_orders.csv`: `send_ts - bar_end_ts` = end of the bar to the sending (limit 1 s);
- `rehearsal_stops.csv`: stop touches, print to decision;
- the same entries, exits and prices as ORB in the paper program's own files.

## First bar of the day
The signal program writes `ohlc/first_bar_source.json`: which source each session's 09:30 bar came from. The copy opens no ORB trade unless today's bar and the 20 before are all Webull's (Yahoo's first bar carries the whole pre-market volume); one phone note. Once, after the signal program runs with this version and outside the session: `python -m api.first_bar --seed 2026-12-02 2026-12-31` marks the days that were checked by hand against Alpaca.

## Only the owner, and only for real money
1. Money in the account. 2. `account.stock_last4` in `orders_config.json`. 3. `ORB` in `rails.live_legs`. 4. the empty file `qqq_live/ARM_LIVE`. 5. a restart of the copy while it is flat.
`live.stop_watch` above does nothing in the rehearsal but write down; with step 4 it acts on real money, so it is part of the same yes.

## The real 1-share test (`api/real_test.py`), before ORB
Same steps, but `rails.live_legs` is `["REALTEST"]`, and a file `qqq_live/REAL_TEST` with the day's date (2027-01-06), both made by the owner. Between 10:00 and 11:00 New York it buys 1 QQQ, sells it about two minutes later and reads the account: 0 left. Only if that was clean, it does the same with 1 share short in a later 5-minute bar. One try each, never repeated. To test a restart: restart the copy within the two minutes. ORB opens nothing that day.

## Loss limits (owner, 31 December 2026)
$25 a day (closed trades and the open one), $40 a week and $60 in total (closed trades only). A hit closes the share and opens nothing more. The day limit ends the next day. Week and total write the file `qqq_live/LOSS_STOP_HALT`: no new trade until the owner deletes it, then that limit counts from zero. Making `ARM_LIVE` again resets nothing. The 1-share test is not counted. A limit is checked every few seconds, so a fast market can go past it by a little.

**A sale without a known price** (KILL without an answer, sold by hand in the app): no new trade, one phone note. Write the price from the Webull app into `qqq_live/SALE_PRICE` (one number, or `NONE` when that trade never happened); the program notes it, counts it and trades again.

**Closed by hand in the Webull app.** While a real share is held the account is read about every 30 s, on a thread of its own. 0 twice, 30 s apart = the share is gone: nothing more is sent, one note, no new trade until `SALE_PRICE` is written. The program's own exit inside that gap (about a minute) can still sell once more; the account is then short 1 and the phone says "buy 1 QQQ back in the Webull app". The emergency stop first, then the app, avoids this.

**Entry sent again.** Only within 30 s of the end of its bar and only when it surely never reached Webull. No clear answer = never again. Then no entry and one note. Sales are not limited by this.

**No prices (board 478, off until the owner says yes: `live.sell_blind_s` 60 = on, 0 or missing = off).** A held share and 60 s without one usable price, neither passed on nor from the copy's own request: it is sold at once, by the same path as a stop. If Webull answers but its last trade does not move, trading is halted: nothing is sent, one note; 60 s without any answer ends that and it sells. A restart starts the 60 s again. Off or in the rehearsal, `blind_sales.csv` says when it would have sold.

**A buy confirmed late (S7, 31 December).** Webull took the buy, its answer was lost, and it confirms it later. The buy's row in `broker_orders.csv` becomes ok, so its trade counts for the loss limits. If the trade is already over by then, the share is sold at once by the usual way of every exit, after one look at the real account (sold by hand meanwhile = nothing is sent; account unreadable for 60 s = it sells anyway). One urgent note; until it is sold no new trade opens.

**A sale without an answer (S7, 31 December).** Webull took the sale and its answer was lost. As soon as Webull says how it ended, the order is marked final and its row counts for the loss limits. An order without a final answer for 2 minutes is asked about again every 30 s until there is one (under KILL after 15 s, every 10 s), because KILL, the late sale and the account check all wait for it.

**Late signals.** An ORB entry more than 30 s after the end of its bar, or on a bar that is not Webull's, is not taken (one note). An exit is sent at once, however late; more than 30 s gives a note with the reason and "still held" or "closed". The stop and the target do not wait for a bar: the live stop watch sells on the first trade price that touches them. That also covers 11 November 2026, when the signal program saw an ORB exit a bar late because the bar's close was exactly the stop price (691.11).

## Off switch
Delete `qqq_live/ARM_LIVE`: no new trade, a held share is still sold. `qqq_live/KILL`: sell now. The paper program's own KILL file does not reach the copy.

## Server dead
Every 2 minutes in the session the monitor leaves a phone note at the phone-note service, to be delivered in 10 minutes, and replaces it with a later one (`tools/server_silent.py`). If the server, its internet, the copy or the monitor stops, the note is not replaced and rings. No new account, no other machine. Test after the close: file `qqq_live/SILENT_TEST` with the day's date, wait 5 minutes, stop the copy, note the minutes. Before a planned stop in the session: file `qqq_live/PLANNED_STOP` with the day's date, wait 2 minutes (ignored while a share is held).

## Known limits
- KILL: once it has sent an order it is the only seller. If that order gets no answer (or was cut off), the copy sends nothing more and the phone rings: close QQQ in the Webull app.
- Webull refuses the login: a waiting sale (KILL too) signs in again twice at once, then once a minute; everything else at most twice in 10 minutes. The phone rings at the first refusal.
- Real orders follow the signal program's own-bar decisions, which only the paper account used until now.
- The account must hold no QQQ of the owner's: the copy opens nothing if it finds any at its start, and KILL sells all QQQ in the account.
- The sign-in file is shared with the paper program. A folder of its own needs one more approval in the Webull app, and whether a second sign-in ends the first is not known.
- ORB must stay switched on in the paper program: the signal program decides only strategies that are on there.
- If the paper program stops, the copy opens nothing. A held share keeps its stop through the copy's own price request, about once a second. The copy tries that request once each morning at 09:32 (`slow_price_checks.csv`).
- If the copy or the server itself stops, nothing protects the share: no order rests at Webull. The copy restarts after 60 s (15 s, then 45 s so that the others sign in first); the phone rings after about 10 minutes.
