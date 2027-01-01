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

**One rule for every late, unclear or missing answer (MANAGER and S7, 31 December).** In time order:
1. Every order of ours has Webull's final answer = clean. Then an exit, a stop, the day end and KILL sell at once, by the program's own book, with no look at the account before. KILL with no trade open but a share in the gateway's books (a late buy): sold at once too.
2. An order without a final answer = unclear. No new trade, one urgent note. The order is asked about every 10 s, also under KILL and after a restart, until Webull says how it ended.
3. Something has to be sold while an order is unclear: the account decides. Two equal looks 10 s apart (30 s when the list of working orders cannot be read), both later than 20 s after our last order, and no order of ours still working. Then exactly what the account shows is sold.
   An order that Webull says still works after 20 s is taken back (cancelled) first; its record then says cancelled or filled. If taking it back gets no clear answer and the order still works, the phone rings.
4. "Not found" counts as "never landed" only twice, 30 s apart, and when the account shows what is there without that order. It is still asked for until 15 minutes after it was sent: if it lands after all, both sales are booked as what they were. The account is then one share on the wrong side: the program sends NO further order of any kind, KILL included, and the phone says at once what to do ("the account is short 1 QQQ, buy back 1 share in the Webull app"). After every second exit the account is looked at every 10 s from 20 s to 90 s. The price of the buy-back goes into `SALE_PRICE`.
5. An exit whose own entry is not final yet waits for the entry, so that it can never sell before the buy.
6. A trade counts with Webull's prices only. While one is missing nothing new is opened; after a minute the phone asks for it (`SALE_PRICE`).
7. The gateway's order file is lost: the real orders of the last four days are read from `broker_orders.csv` and asked about again, one by one.

**The last minutes of the day.** An order that gets unclear at 15:59:00 is sold by 15:59:35 to 15:59:45. From 15:55 the first note says: do not sell by hand unless the phone rings again 15 seconds before the close. At 15:59:45 with a sale still not confirmed the program sends nothing more that day and the phone says to close QQQ in the Webull app: one seller, never both. After the close that needs a limit order with Trading Hours set to Include Ext., 4 PM to 8 PM New York = 2 PM to 6 PM Arizona (Webull help page faq/10960, read 31 December; in summer 1 PM to 5 PM Arizona). Whether a short can be bought back in those hours is not on that page, so the note says: buy back 1 share; if the app refuses it after the close, do it at the next open at 9:30 New York.

Every order step times every kind of answer is a test: `tests/test_live_copy_answers.py` (`EDGELOG_ALL_CELLS=1` runs all of them).

**Late signals.** An ORB entry more than 30 s after the end of its bar, or on a bar that is not Webull's, is not taken (one note). An exit is sent at once, however late; more than 30 s gives a note with the reason and "still held" or "closed". The stop and the target do not wait for a bar: the live stop watch sells on the first trade price that touches them. That also covers 11 November 2026, when the signal program saw an ORB exit a bar late because the bar's close was exactly the stop price (691.11).

## Off switch
Delete `qqq_live/ARM_LIVE`: no new trade, a held share is still sold. `qqq_live/KILL`: sell now. The paper program's own KILL file does not reach the copy.

## Server dead
Every 2 minutes in the session the monitor leaves a phone note at the phone-note service, to be delivered in 10 minutes, and replaces it with a later one (`tools/server_silent.py`). If the server, its internet, the copy or the monitor stops, the note is not replaced and rings. No new account, no other machine. Test after the close: file `qqq_live/SILENT_TEST` with the day's date, wait 5 minutes, stop the copy, note the minutes. Before a planned stop in the session: file `qqq_live/PLANNED_STOP` with the day's date, wait 2 minutes (ignored while a share is held).

## Known limits
- KILL: an order of it that gets no answer is asked about again; only when two looks still show the share it sends once more. An account that cannot be read at all = nothing is sent on a guess, the phone rings: close QQQ in the Webull app.
- A first sale that lands after the second one went out cannot be taken back: the account is one share on the wrong side until the owner closes it in the Webull app (see point 4).
- While a sale is unclear, never buy or sell QQQ by hand in this account: a share bought there can be sold, a share sold there can be sold twice.
- Webull refuses the login: a waiting sale (KILL too) signs in again twice at once, then once a minute; everything else at most twice in 10 minutes. The phone rings at the first refusal.
- Real orders follow the signal program's own-bar decisions, which only the paper account used until now.
- The account must hold no QQQ of the owner's: the copy opens nothing if it finds any at its start, and KILL sells all QQQ in the account.
- The sign-in file is shared with the paper program. A folder of its own needs one more approval in the Webull app, and whether a second sign-in ends the first is not known.
- ORB must stay switched on in the paper program: the signal program decides only strategies that are on there.
- If the paper program stops, the copy opens nothing. A held share keeps its stop through the copy's own price request, about once a second. The copy tries that request once each morning at 09:32 (`slow_price_checks.csv`).
- If the copy or the server itself stops, nothing protects the share: no order rests at Webull. The copy restarts after 60 s (15 s, then 45 s so that the others sign in first); the phone rings after about 10 minutes.
