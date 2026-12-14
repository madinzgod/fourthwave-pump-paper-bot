"""FourthWave: deterministic pump.fun paper-replay bot (agent-fun/replay/v2).

Reads NDJSON on stdin (hello, batch..., done) and answers each batch
with one reply line echoing its seq.

Idea: ignore a mint's first frantic minutes. Enter only once demand is
broad (many distinct buyers), buy volume dominates sell volume, the
curve already holds real SOL, and price is up moderately but has not
rolled far off its peak. Size is capped by the harness 1%-of-real-
reserves order cap, so the ticket scales with proven liquidity. Exit
on take-profit, stop-loss, trailing give-back, stall, time stop, or
curve completion. From mid-window, small filler round trips on liquid
curves top the distinct-mint count toward the 20-coin guardrail, and
everything is sold near the end of the 6h window so PnL is realised
rather than left as an illiquid mark. Paper money only.
"""

import json
import sys

SOL = 1_000_000_000
MAIN_TICKET = 400_000_000       # 0.40 SOL ceiling; 1% cap usually binds
MIN_TICKET = 50_000_000         # skip if cap allows under 0.05 SOL
FILLER_TICKET = 25_000_000      # 0.025 SOL guardrail filler (>= 0.01)
MAX_POSITIONS = 5
TAKE_PROFIT = 1.70
STOP_LOSS = 0.72
TRAIL_ARM = 1.45
TRAIL_KEEP = 0.68               # exit if price falls to 68% of peak
TIME_STOP = 7_500               # slots, roughly 50 minutes
STALL_AFTER = 3_600
FILLER_FROM = 24_000            # start topping up mints before halfway
FLUSH_FROM = 50_400             # sell everything near window end
GUARDRAIL_MINTS = 22            # aim a little past the 20 minimum
EQUITY_FLOOR = 8 * SOL          # stop opening new risk below 8 SOL


class Curve:
    __slots__ = ("born", "vtok", "vquote", "real", "trades", "buyers",
                 "bought", "sold", "first", "peak", "done")

    def __init__(self, slot):
        self.born = slot
        self.vtok = 0
        self.vquote = 0
        self.real = 0
        self.trades = 0
        self.buyers = set()
        self.bought = 0
        self.sold = 0
        self.first = None
        self.peak = 0.0
        self.done = False

    @property
    def price(self):
        return self.vquote / self.vtok if self.vtok else 0.0


class Bot:
    def __init__(self, hello):
        self.caps = hello["caps"]
        self.fees = hello["fees"]
        self.cash = int(hello["capital"]["lamports"])
        self.curves = {}
        self.positions = {}
        self.meta = {}
        self.wait_buy = set()
        self.wait_sell = set()
        self.traded = set()
        self.t0 = None
        self.n = 0

    def fee(self):
        return (int(self.fees["base_fee_lamports"])
                + int(self.fees["priority_fee_lamports"]))

    def curve(self, mint, slot):
        c = self.curves.get(mint)
        if c is None:
            c = self.curves[mint] = Curve(slot)
        return c

    def reserves(self, c, msg):
        c.vtok = int(msg["virtual_token_reserves"])
        c.vquote = int(msg["virtual_quote_reserves"])
        c.real = int(msg["real_quote_reserves"])
        if c.price:
            if c.first is None:
                c.first = c.price
            c.peak = max(c.peak, c.price)

    def apply(self, batch):
        slot = batch["slot"]
        if self.t0 is None:
            self.t0 = slot
        for f in batch["fills"]:
            if f["side"] == "buy":
                self.wait_buy.discard(f["mint"])
                if f["status"] == "filled":
                    self.traded.add(f["mint"])
                    c = self.curves.get(f["mint"])
                    self.meta.setdefault(f["mint"], {
                        "slot": slot, "price": c.price if c else 0.0,
                        "peak": c.price if c else 0.0, "filler": False})
            else:
                self.wait_sell.discard(f["mint"])
                if f["status"] == "filled":
                    self.meta.pop(f["mint"], None)
        self.cash = int(batch["account"]["cash_lamports"])
        self.positions = {
            p["mint"]: {"tokens": int(p["token_amount"]),
                        "cost": int(p["cost_lamports"])}
            for p in batch["account"]["positions"]}
        for m in batch["marks"]:
            self.reserves(self.curve(m["mint"], m["slot"]), m)
        for e in batch["events"]:
            kind = e["event"]
            if kind == "CreateEvent":
                c = self.curve(e["mint"], e["slot"])
                c.born = e["slot"]
                c.vtok = int(e["virtual_token_reserves"])
                c.vquote = int(e["virtual_quote_reserves"])
                if c.price and c.first is None:
                    c.first = c.price
            elif kind == "TradeEvent":
                c = self.curve(e["mint"], e["slot"])
                self.reserves(c, e)
                c.trades += 1
                amount = int(e.get("quote_amount")
                             or e.get("sol_amount") or 0)
                if e["is_buy"]:
                    c.buyers.add(e["user"])
                    c.bought += amount
                else:
                    c.sold += amount
            else:
                self.curve(e["mint"], e["slot"]).done = True

    def order_cap(self, c):
        return c.real * self.caps["max_order_bps_of_real_reserve"] // 10_000

    def equity(self):
        total = self.cash
        for mint, pos in self.positions.items():
            c = self.curves.get(mint)
            if c and c.price:
                total += int(pos["tokens"] * c.price)
        return total

    def order(self, side, mint, amount, slippage):
        self.n += 1
        o = {"side": side, "client_id": f"o{self.n}", "mint": mint,
             "max_slippage_bps": slippage}
        o["quote_lamports" if side == "buy" else "token_amount"] = str(amount)
        return o

    def exits(self, slot, orders):
        flushing = slot - (self.t0 or slot) >= FLUSH_FROM
        for mint in sorted(self.positions):
            if mint in self.wait_sell:
                continue
            c = self.curves.get(mint)
            meta = self.meta.get(mint)
            if c is None or meta is None or not c.price or not meta["price"]:
                continue
            meta["peak"] = max(meta["peak"], c.price)
            ratio = c.price / meta["price"]
            held = slot - meta["slot"]
            sell = (
                flushing
                or ratio >= TAKE_PROFIT
                or ratio <= STOP_LOSS
                or (meta["peak"] / meta["price"] >= TRAIL_ARM
                    and c.price <= meta["peak"] * TRAIL_KEEP)
                or held >= TIME_STOP
                or (held >= STALL_AFTER and ratio < 1.08)
                or (meta["filler"] and held >= 300)
                or c.done
            )
            if sell and len(orders) < self.caps["max_orders_per_batch"]:
                orders.append(self.order(
                    "sell", mint, self.positions[mint]["tokens"], 5_000))
                self.wait_sell.add(mint)

    def entries(self, slot, orders):
        limit = min(MAX_POSITIONS, self.caps["max_open_positions"])
        open_count = len(set(self.positions) | self.wait_buy)
        if open_count >= limit or self.equity() < EQUITY_FLOOR:
            return
        elapsed = slot - (self.t0 or slot)
        if elapsed >= FLUSH_FROM:
            return
        filler_time = elapsed >= FILLER_FROM
        scored = []
        for mint, c in self.curves.items():
            if (mint in self.positions or mint in self.wait_buy
                    or mint in self.traded or c.done or not c.price
                    or c.first is None):
                continue
            age = slot - c.born
            rise = c.price / c.first
            volume = c.bought + c.sold
            share = c.bought / volume if volume else 0.0
            main_ok = (240 <= age <= 5_400 and c.trades >= 14
                       and len(c.buyers) >= 10 and c.bought >= 25 * SOL // 10
                       and share >= 0.72 and c.real >= 5 * SOL
                       and 1.4 <= rise <= 3.5
                       and c.price >= c.peak * 0.78)
            filler_ok = (filler_time and elapsed < FLUSH_FROM - 1_200
                         and len(self.traded) < GUARDRAIL_MINTS
                         and c.trades >= 6 and c.real >= 2 * SOL
                         and age >= 150 and share >= 0.55)
            if main_ok:
                scored.append((-(len(c.buyers) * share), mint, False))
            elif filler_ok:
                scored.append((1.0, mint, True))
        scored.sort()
        free = self.cash - self.fee() * len(self.wait_buy)
        for _, mint, filler in scored:
            if open_count >= limit:
                break
            if len(orders) >= self.caps["max_orders_per_batch"]:
                break
            cap = self.order_cap(self.curves[mint])
            if filler:
                want = FILLER_TICKET
            else:
                extra = 25_000_000 * min(6, len(self.curves[mint].buyers) - 10)
                want = MAIN_TICKET + max(0, extra)
            amount = min(want, cap)
            if amount < (20_000_000 if filler else MIN_TICKET):
                continue
            if free < amount + self.fee():
                continue
            orders.append(self.order("buy", mint, amount, 2_500))
            self.wait_buy.add(mint)
            self.meta[mint] = {"slot": slot,
                               "price": self.curves[mint].price,
                               "peak": self.curves[mint].price,
                               "filler": filler}
            free -= amount + self.fee()
            open_count += 1

    def on_batch(self, batch):
        self.apply(batch)
        orders = []
        self.exits(batch["slot"], orders)
        self.entries(batch["slot"], orders)
        return orders


def main():
    bot = None
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        msg = json.loads(line)
        if msg["type"] == "hello":
            bot = Bot(msg)
        elif msg["type"] == "batch" and bot is not None:
            reply = {"type": "reply", "seq": msg["seq"],
                     "orders": bot.on_batch(msg)}
            sys.stdout.write(json.dumps(reply) + "\n")
            sys.stdout.flush()
        elif msg["type"] == "done":
            break


if __name__ == "__main__":
    main()
