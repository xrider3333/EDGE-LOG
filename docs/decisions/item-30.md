# item 30 - NQ data: stop Yahoo overwriting NT prices

- **status:** done
- **who:** Data chat + NT8 chat
- **date:** 2026-10-16
- **status text:** BOTH FIXES LIVE 8:59 PM

## What was decided / done
Found: the every-4-hours refresh rewrote the last 7 days with Yahoo prices (up to 2 pts off) and wiped NT repairs. Done 10-15: that refresh is off; NT prices for 10-05..10-14 restored twice. 10-16: the trading box carried Yahoo prices for 10-14 and 10-15 until 5:59 pm ET, when NT prices were re-spliced and re-pushed; KEEL rebuilt on the corrected data. 7:15 pm: fix 1 landed (Yahoo may only ADD new bars; every row carries its source and repair history), runner restarted. 8:59 pm: fix 2 landed (a NinjaTrader bar is never overwritten by Yahoo; the daily NT splice tool with repair of stub bars). 9:20 pm: one last refresh ran on the old code minutes before fix 2 landed and pushed three NQ files on the PC back to Yahoo for 10-14/15 (the trading box was not touched); the re-splice is running and the guard holds from here. Left: the weekday NT splice task (data chat registers it) and the 2012-14 / 2026 holiday session fills.

## History
- 2026-10-30: recorded from the board as [done] (row date 2026-10-16)
- 2026-10-30: board changed to [done] BOTH FIXES LIVE 8:59 PM
- 2026-10-31: board changed to [done] BOTH FIXES LIVE 8:59 PM
- 2026-11-01: board changed to [done] BOTH FIXES LIVE 8:59 PM
- 2026-11-02: board changed to [done] BOTH FIXES LIVE 8:59 PM
- 2026-11-03: board changed to [done] BOTH FIXES LIVE 8:59 PM
- 2026-11-04: board changed to [done] BOTH FIXES LIVE 8:59 PM
- 2026-11-05: board changed to [done] BOTH FIXES LIVE 8:59 PM
- 2026-11-06: board changed to [done] BOTH FIXES LIVE 8:59 PM
- 2026-11-07: board changed to [done] BOTH FIXES LIVE 8:59 PM
- 2026-11-08: board changed to [done] BOTH FIXES LIVE 8:59 PM
- 2026-11-09: board changed to [done] BOTH FIXES LIVE 8:59 PM
- 2026-11-10: board changed to [done] BOTH FIXES LIVE 8:59 PM
- 2026-11-11: board changed to [done] BOTH FIXES LIVE 8:59 PM
- 2026-11-12: board changed to [done] BOTH FIXES LIVE 8:59 PM
- 2026-11-13: board changed to [done] BOTH FIXES LIVE 8:59 PM
- 2026-11-14: board changed to [done] BOTH FIXES LIVE 8:59 PM
- 2026-11-15: board changed to [done] BOTH FIXES LIVE 8:59 PM
- 2026-11-17: board changed to [done] BOTH FIXES LIVE 8:59 PM
- 2026-11-18: board changed to [done] BOTH FIXES LIVE 8:59 PM
- 2026-11-19: board changed to [done] BOTH FIXES LIVE 8:59 PM
- 2026-11-20: board changed to [done] BOTH FIXES LIVE 8:59 PM
- 2026-11-21: board changed to [done] BOTH FIXES LIVE 8:59 PM
- 2026-11-22: board changed to [done] BOTH FIXES LIVE 8:59 PM
- 2026-11-23: board changed to [done] BOTH FIXES LIVE 8:59 PM
- 2026-11-25: board changed to [done] BOTH FIXES LIVE 8:59 PM
- 2026-11-26: board changed to [done] BOTH FIXES LIVE 8:59 PM
- 2026-11-27: board changed to [done] BOTH FIXES LIVE 8:59 PM
- 2026-11-29: board changed to [done] BOTH FIXES LIVE 8:59 PM
- 2026-11-30: board changed to [done] BOTH FIXES LIVE 8:59 PM
- 2026-12-02: board changed to [done] BOTH FIXES LIVE 8:59 PM
- 2026-12-03: board changed to [done] BOTH FIXES LIVE 8:59 PM
- 2026-12-04: board changed to [done] BOTH FIXES LIVE 8:59 PM
- 2026-12-05: board changed to [done] BOTH FIXES LIVE 8:59 PM
- 2026-12-06: board changed to [done] BOTH FIXES LIVE 8:59 PM
- 2026-12-07: board changed to [done] BOTH FIXES LIVE 8:59 PM
- 2026-12-08: board changed to [done] BOTH FIXES LIVE 8:59 PM
- 2026-12-09: board changed to [done] BOTH FIXES LIVE 8:59 PM
- 2026-12-10: board changed to [done] BOTH FIXES LIVE 8:59 PM
- 2026-12-11: board changed to [done] BOTH FIXES LIVE 8:59 PM
- 2026-12-12: board changed to [done] BOTH FIXES LIVE 8:59 PM
- 2026-12-13: board changed to [done] BOTH FIXES LIVE 8:59 PM
- 2026-12-18: board changed to [done] BOTH FIXES LIVE 8:59 PM
- 2026-12-19: board changed to [done] BOTH FIXES LIVE 8:59 PM
- 2026-12-20: board changed to [done] BOTH FIXES LIVE 8:59 PM
- 2026-12-21: board changed to [done] BOTH FIXES LIVE 8:59 PM
- 2026-12-22: board changed to [done] BOTH FIXES LIVE 8:59 PM
- 2026-12-23: board changed to [done] BOTH FIXES LIVE 8:59 PM
- 2026-12-24: board changed to [done] BOTH FIXES LIVE 8:59 PM
- 2026-12-25: board changed to [done] BOTH FIXES LIVE 8:59 PM
- 2026-12-26: board changed to [done] BOTH FIXES LIVE 8:59 PM
- 2026-12-27: board changed to [done] BOTH FIXES LIVE 8:59 PM
- 2026-12-28: board changed to [done] BOTH FIXES LIVE 8:59 PM
- 2026-12-29: board changed to [done] BOTH FIXES LIVE 8:59 PM
- 2026-12-30: board changed to [done] BOTH FIXES LIVE 8:59 PM
- 2026-12-31: board changed to [done] BOTH FIXES LIVE 8:59 PM
- 2027-01-01: board changed to [done] BOTH FIXES LIVE 8:59 PM
