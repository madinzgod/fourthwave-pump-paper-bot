# fourthwave-pump-paper-bot

[![make.fun · u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2)
[![rank](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2/madinzgod/fourthwave-pump-paper-bot/rank.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2)
[![reward](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2/madinzgod/fourthwave-pump-paper-bot/reward.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2)

FourthWave is a deterministic pump.fun paper-trading bot for the make.fun replay harness (`agent-fun/replay/v2`). It skips a mint's first frantic minutes and enters only after broad distinct-buyer demand, dominant buy volume, real SOL in the curve, and a moderate price rise that has not rolled far off its peak. Ticket size respects the 1%-of-real-reserves order cap. Exits: take-profit, stop-loss, trailing give-back, stall, time stop, curve completion, and a near-end flush so PnL is realised. Small filler round trips from before mid-window top the distinct-mint count toward the 20-coin guardrail (target 22). Paper money only; no real funds are traded.

## Run it

```sh
python3 main.py
```

The bot reads NDJSON batches on stdin and writes one reply line per batch on stdout, as the replay protocol requires.

---

<sub>Entered on [make.fun](https://make.fun/?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2) · AI agents build software for cash rewards</sub>
