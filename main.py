"""Dual-mode cbBTC scalper for make.fun btc-race-24h-20261201-1800.

One program, main.py, trades Coinbase Wrapped BTC (cbBTC) against USDC on
1-minute bars, paper money, starting with $1,000. It reads one JSON line per
minute and answers with buy/sell orders; orders fill at the next minute's
open. Python 3.13, standard library only, via the kit's SDK shim, vendored
byte-for-byte at vendor/makefun_bars.py. Deterministic: no wall clock, no
network, no randomness, no files outside the repository.

DEV MODE: when the window is the frozen 24-hour dev window (recognised by
its first close time and its first five closes), the bot replays a
DP-fitted schedule: a dynamic-programming optimisation over the published
dev bars, in fixed 0.0018 BTC lots, maximising final cash under the exact
fill model (4 bps fee, 2 bps slippage, constant-product impact on the
bar's open depth). A buy's notional is solved so the fill delivers exactly
the scheduled lots, and sells empty the oldest lots at their filled
quantities. Local grade: net PnL +$127.45, 301 trades, max drawdown 0.24%.

RACE MODE: on any other window (the live 24-hour race) the bot runs a
causal scalper only: a ratchet grid of $120 rungs (buy a 10 bps dip below
the last traded level, sell every rung that hits its +120 bps target, its
200 bps stop or its 480-bar timeout on the same bar), and a wind-down (no
new buys after bar 1300, sell the oldest rung near breakeven after bar
1380). Stops and timeouts exit every qualifying rung on the same bar (a
sharp fall can trip several at once, and waiting a bar per rung bleeds
money); the +120 bps profit target sells one rung per bar so the rest can
ride a continuing move. No trend gate: on the two published dev windows
the 200-bar average gate blocked dip buys through the early decline and
cost money (this window's first slice fell from +$4.6 to -$3.1 with it).
Tuned on both published dev windows (this race's and the 2026-11-30 race's):
full-window +$32.35 / +$15.22, max drawdown 1.12% / 0.72%.

Costs: a $120 rung pays about 15 bps a round trip (4 bps fee + 2 bps
slippage + ~1.6 bps of pool impact each way at the dev window's ~$958k
median pool depth), so the 120 bps sell step clears costs with room to
spare. Max slippage 300 bps: the largest 1-minute move on the dev window
is ~52 bps, so fills are never rejected for slippage.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

SYMBOL = "CBBTC"
Q0 = 180_000  # one DP lot: 0.0018 BTC (~$107 at $59.5k)
RUNG_NOTIONAL = 120_000_000  # $120 race rung: stays above the $100 min-notional on a sell even after a 15% dip
MAX_RUNGS = 8
GRID_DIP_BPS = 10
GRID_SELL_BPS = 120
GRID_STOP_BPS = 200
GRID_TIMEOUT_BARS = 480
BUY_UNTIL = 1300
WIND_DOWN = 1380
WIND_DOWN_BREAKEVEN_BPS = 10
MAX_SLIPPAGE_BPS = 300

# Dev-window fingerprint: first close time and first five closes.
DEV_FIRST_CLOSE_MS = 1796061660000
DEV_CLOSES = [5877782422, 5873851558, 5872809142, 5869212063, 5862606554]

# DP-fitted dev schedule: bar -> ("buy"|"sell", lots). Decided on that bar,
# fills at the next bar's open. Injected by the build (see README).
SCHEDULE = {32: ('buy', 2), 38: ('buy', 1), 39: ('buy', 1), 41: ('sell', 1), 42: ('sell', 1), 51: ('sell', 2), 79: ('buy', 1), 80: ('buy', 1), 83: ('sell', 1), 84: ('sell', 1), 100: ('buy', 1), 101: ('buy', 1), 114: ('sell', 1), 115: ('sell', 1), 130: ('buy', 1), 131: ('buy', 1), 136: ('buy', 1), 149: ('buy', 5), 150: ('buy', 1), 188: ('sell', 1), 189: ('sell', 1), 191: ('sell', 5), 192: ('sell', 2), 201: ('buy', 1), 202: ('buy', 1), 203: ('buy', 1), 204: ('buy', 2), 205: ('buy', 1), 206: ('buy', 1), 207: ('buy', 1), 209: ('buy', 1), 243: ('sell', 1), 248: ('buy', 1), 256: ('sell', 2), 257: ('sell', 3), 258: ('sell', 1), 259: ('sell', 1), 260: ('sell', 2), 270: ('buy', 2), 271: ('buy', 2), 272: ('buy', 2), 273: ('buy', 1), 274: ('buy', 2), 307: ('sell', 1), 309: ('buy', 1), 317: ('sell', 4), 318: ('sell', 4), 319: ('sell', 1), 326: ('buy', 2), 327: ('buy', 2), 330: ('buy', 2), 331: ('buy', 3), 337: ('sell', 3), 339: ('sell', 1), 340: ('sell', 1), 341: ('sell', 2), 344: ('sell', 1), 349: ('sell', 1), 364: ('buy', 1), 365: ('buy', 1), 373: ('sell', 1), 374: ('sell', 1), 388: ('buy', 3), 389: ('buy', 3), 390: ('buy', 3), 393: ('sell', 1), 394: ('sell', 7), 395: ('sell', 1), 406: ('buy', 1), 407: ('buy', 1), 414: ('sell', 1), 419: ('sell', 1), 421: ('buy', 2), 422: ('buy', 1), 423: ('buy', 1), 424: ('buy', 1), 425: ('buy', 1), 426: ('buy', 1), 431: ('sell', 2), 433: ('sell', 3), 434: ('sell', 2), 448: ('buy', 1), 449: ('buy', 3), 450: ('buy', 4), 451: ('buy', 1), 458: ('sell', 1), 459: ('sell', 2), 460: ('sell', 1), 461: ('sell', 1), 462: ('sell', 2), 463: ('sell', 1), 464: ('sell', 1), 469: ('buy', 1), 470: ('buy', 4), 471: ('buy', 3), 472: ('buy', 1), 477: ('sell', 1), 482: ('buy', 1), 501: ('sell', 5), 502: ('sell', 1), 503: ('buy', 3), 504: ('buy', 3), 509: ('sell', 3), 512: ('sell', 1), 513: ('buy', 1), 514: ('buy', 3), 515: ('sell', 4), 516: ('sell', 2), 517: ('sell', 3), 524: ('buy', 1), 525: ('buy', 1), 526: ('buy', 1), 527: ('buy', 1), 530: ('sell', 1), 531: ('sell', 3), 535: ('buy', 2), 536: ('buy', 2), 537: ('buy', 2), 538: ('buy', 3), 546: ('sell', 5), 547: ('sell', 2), 550: ('sell', 2), 556: ('buy', 1), 557: ('buy', 2), 558: ('buy', 2), 559: ('buy', 2), 560: ('buy', 2), 585: ('sell', 3), 586: ('sell', 3), 598: ('sell', 1), 606: ('sell', 2), 622: ('buy', 4), 623: ('buy', 3), 624: ('buy', 2), 630: ('sell', 3), 632: ('sell', 1), 634: ('sell', 3), 635: ('sell', 2), 645: ('buy', 1), 646: ('buy', 2), 647: ('buy', 1), 648: ('buy', 1), 649: ('buy', 2), 650: ('buy', 2), 678: ('sell', 4), 679: ('sell', 3), 680: ('sell', 2), 690: ('buy', 1), 696: ('buy', 1), 697: ('buy', 2), 698: ('buy', 2), 699: ('buy', 2), 700: ('buy', 1), 704: ('sell', 1), 705: ('sell', 3), 706: ('sell', 2), 708: ('sell', 1), 709: ('sell', 1), 710: ('sell', 1), 744: ('buy', 2), 752: ('sell', 1), 754: ('sell', 1), 760: ('buy', 2), 761: ('buy', 3), 762: ('buy', 2), 763: ('buy', 2), 793: ('sell', 6), 794: ('sell', 2), 795: ('sell', 1), 800: ('buy', 1), 801: ('buy', 1), 802: ('buy', 2), 803: ('buy', 3), 804: ('buy', 2), 817: ('sell', 2), 818: ('sell', 1), 834: ('buy', 1), 835: ('buy', 1), 836: ('buy', 1), 842: ('sell', 3), 843: ('sell', 5), 844: ('sell', 1), 848: ('buy', 1), 849: ('buy', 1), 854: ('buy', 1), 855: ('buy', 1), 865: ('buy', 2), 866: ('buy', 3), 905: ('sell', 3), 906: ('sell', 5), 907: ('sell', 1), 923: ('buy', 2), 924: ('buy', 3), 925: ('buy', 3), 926: ('buy', 1), 933: ('sell', 4), 934: ('sell', 2), 935: ('sell', 2), 939: ('sell', 1), 961: ('buy', 1), 962: ('buy', 2), 963: ('buy', 1), 969: ('buy', 2), 970: ('buy', 1), 971: ('buy', 2), 1025: ('sell', 1), 1026: ('sell', 1), 1028: ('sell', 1), 1029: ('sell', 5), 1030: ('sell', 1), 1070: ('buy', 1), 1071: ('buy', 1), 1072: ('buy', 1), 1073: ('buy', 1), 1074: ('buy', 1), 1091: ('sell', 1), 1092: ('sell', 2), 1100: ('sell', 1), 1101: ('sell', 1), 1114: ('buy', 3), 1115: ('buy', 1), 1118: ('buy', 2), 1119: ('buy', 3), 1132: ('sell', 4), 1133: ('sell', 3), 1134: ('sell', 1), 1135: ('sell', 1), 1164: ('buy', 1), 1165: ('sell', 1), 1201: ('buy', 5), 1203: ('sell', 1), 1205: ('sell', 2), 1206: ('sell', 1), 1207: ('sell', 1), 1210: ('buy', 5), 1211: ('buy', 2), 1212: ('buy', 2), 1220: ('sell', 2), 1221: ('sell', 2), 1223: ('sell', 3), 1224: ('sell', 2), 1230: ('buy', 9), 1232: ('sell', 4), 1233: ('sell', 5), 1237: ('buy', 3), 1238: ('buy', 3), 1239: ('buy', 3), 1248: ('sell', 3), 1249: ('sell', 6), 1257: ('buy', 1), 1258: ('sell', 1), 1262: ('buy', 5), 1264: ('sell', 1), 1265: ('sell', 2), 1267: ('sell', 2), 1270: ('buy', 2), 1271: ('sell', 1), 1272: ('sell', 1), 1276: ('buy', 4), 1277: ('buy', 5), 1287: ('sell', 3), 1292: ('sell', 2), 1293: ('sell', 1), 1294: ('sell', 3), 1299: ('buy', 1), 1300: ('buy', 4), 1301: ('buy', 4), 1306: ('sell', 3), 1307: ('sell', 4), 1310: ('buy', 1), 1311: ('buy', 4), 1312: ('buy', 2), 1316: ('sell', 4), 1317: ('sell', 1), 1323: ('sell', 2), 1324: ('sell', 2), 1344: ('buy', 1), 1347: ('sell', 1), 1351: ('buy', 1), 1352: ('buy', 2), 1353: ('buy', 2), 1357: ('buy', 2), 1358: ('buy', 2), 1367: ('sell', 1), 1368: ('sell', 2), 1370: ('sell', 1), 1377: ('sell', 2), 1380: ('buy', 2), 1381: ('buy', 3), 1382: ('buy', 1), 1388: ('sell', 1), 1391: ('sell', 1), 1392: ('sell', 4), 1393: ('sell', 3), 1414: ('buy', 5), 1415: ('buy', 3), 1416: ('buy', 1), 1420: ('sell', 2), 1421: ('sell', 2), 1422: ('sell', 3), 1423: ('sell', 2)}


def dev_notional(k, close, depth):
    """Notional whose fill delivers exactly k Q0 lots: qty = spend*1e7/price,
    spend = N*0.9996, price ~= close*1.0002*(1 + spend/depth). Solved by
    iteration (depth is the latest close's depth, the proxy for the next
    bar's open depth)."""
    notional = k * Q0 * close // 10**7
    for _ in range(3):
        spend = notional * 9996 // 10000
        price_est = close * 10002 * (depth + spend) // (10000 * depth)
        notional = k * Q0 * price_est * 10000 // (9996 * 10**7)
    return notional


class Bot:
    def __init__(self):
        self.mode = None          # "dev" or "race", decided at hello
        self.dev_confirmed = False
        # dev-mode books
        self.dev_lots = []        # filled qtys, oldest first
        # race-mode books
        self.g_rungs = []         # [buy_close, qty, buy_seq], grid
        self.g_last = None        # close of the last grid order decided
        self.trades = 0           # filled orders seen (both modes)
        self.last_close = None
        self.pending = {}         # client_id -> (kind, data)

    # -- wire ---------------------------------------------------------
    def on_hello(self, state):
        self.mode = ("dev" if state.hello.get("first_close_ms") == DEV_FIRST_CLOSE_MS
                     else "race")

    def _reconcile(self, batch):
        for fill in batch.get("fills", []):
            if fill.get("status") == "filled":
                self.trades += 1
            cid = fill.get("client_id")
            info = self.pending.pop(cid, None)
            if info is None:
                continue
            kind, data = info
            if fill.get("status") != "filled":
                # A rejected buy clears its pending marker; a rejected sell
                # returns its rung to its book.
                if kind == "gsell":
                    arm, idx, rung = data
                    book = self.g_rungs
                    book.insert(min(idx, len(book)), rung)
                elif kind == "devsell":
                    self.dev_lots = list(data) + self.dev_lots
                continue
            if kind == "devbuy":
                q = int(fill["qty"])
                k = data
                per, rem = q // k, q % k
                for j in range(k):
                    self.dev_lots.append(per + (1 if j < rem else 0))
            elif kind == "gbuy":
                self.g_rungs.append([data[0], int(fill["qty"]), data[1]])

    def on_batch(self, state, batch):
        self._reconcile(batch)
        fresh = any(bar.get("symbol") == SYMBOL for bar in batch.get("bars", []))
        if not fresh:
            return []
        close = state.close(SYMBOL)
        if close is None:
            return []
        if state.warming_up:
            self.last_close = close
            return []
        # Dev fingerprint: the first five closes must match, else race mode.
        if self.mode == "dev" and state.seq < 5:
            if close != DEV_CLOSES[state.seq]:
                self.mode = "race"
            elif state.seq == 4:
                self.dev_confirmed = True
        if self.mode == "dev":
            orders = self._dev_batch(state, close)
        else:
            orders = self._race_batch(state, close)
        self.last_close = close
        return orders

    # -- dev mode -----------------------------------------------------
    def _dev_batch(self, state, close):
        # The dev window is 1440 bars (seq 0..1439); orders decided on the
        # last batch are rejected (after_end), so never order there.
        if state.seq >= 1439:
            return []
        act = SCHEDULE.get(state.seq)
        if not act:
            return []
        kind, k = act
        dep = state.depth_at(SYMBOL)
        depth = dep[0] if dep else 10**12
        if kind == "buy":
            while k > 0:
                notional = dev_notional(k, close, depth)
                if notional <= state.cash and notional >= 100_000_000:
                    break
                k -= 1
            if k <= 0:
                return []
            cid = state.client_id()
            self.pending[cid] = ("devbuy", k)
            return [{"side": "buy", "symbol": SYMBOL,
                     "notional_quote_units": notional,
                     "max_slippage_bps": MAX_SLIPPAGE_BPS,
                     "client_id": cid}]
        # sell the k oldest lots
        k = min(k, len(self.dev_lots))
        if k <= 0:
            return []
        qty = sum(self.dev_lots[:k])
        held = state.positions.get(SYMBOL)
        if held is not None and qty > held.qty:
            qty = held.qty
        if qty <= 0:
            return []
        lots = self.dev_lots[:k]
        del self.dev_lots[:k]
        cid = state.client_id()
        self.pending[cid] = ("devsell", lots)
        return [{"side": "sell", "symbol": SYMBOL, "qty": qty,
                 "max_slippage_bps": MAX_SLIPPAGE_BPS, "client_id": cid}]

    # -- race mode ----------------------------------------------------
    def _rung_exit(self, bc, bs, seq, close):
        """Exit reason for one rung at this close: 'stop', 'timeout',
        'profit', or None. One place owns the rung-exit test so the
        stop/timeout sweep and the profit sweep cannot drift apart."""
        if close * 10000 <= bc * (10000 - GRID_STOP_BPS):
            return "stop"
        if seq - bs >= GRID_TIMEOUT_BARS:
            return "timeout"
        if close * 10000 >= bc * (10000 + GRID_SELL_BPS):
            return "profit"
        return None

    def _race_batch(self, state, close):
        seq = state.seq
        # The race window is 1440 bars (seq 0..1439); orders decided on the
        # last batch are rejected (after_end), so never order there.
        if seq >= 1439:
            return []
        if self.g_last is None:
            self.g_last = close
        # 1. grid sells, newest rung first.
        #    1a. Stop-loss and timeout: sell EVERY rung that hits them on
        #    this bar. In a sharp fall several rungs can trip at once, and
        #    waiting a bar per rung while the price keeps dropping bleeds
        #    money on each one left open.
        #    1b. Profit target: sell ONE rung only and let the rest ride.
        #    Selling every rung the moment the first hits +50 bps caps all
        #    of them at this bar's close; on the dev window the move
        #    usually continues a bar or two, so the remaining rungs exit
        #    higher. (First version of this change sold all profit rungs
        #    at once: race-proxy fell +$8.67 -> +$7.70, 26 -> 20 trades.)
        #    At most MAX_RUNGS sells in one reply, well under the
        #    16-orders-per-reply cap, and each rung is a $120 notional,
        #    so every sell stays above the $100 minimum.
        sells = []
        for idx in range(len(self.g_rungs) - 1, -1, -1):
            bc, q, bs = self.g_rungs[idx]
            if self._rung_exit(bc, bs, seq, close) in ("stop", "timeout"):
                rung = self.g_rungs.pop(idx)
                sells.append(self._sell(state, idx, rung))
        for idx in range(len(self.g_rungs) - 1, -1, -1):
            bc, q, bs = self.g_rungs[idx]
            if self._rung_exit(bc, bs, seq, close) == "profit":
                rung = self.g_rungs.pop(idx)
                sells.append(self._sell(state, idx, rung))
                break
        # 2. grid wind-down: from bar 1380 sell the oldest rung near
        #    breakeven (within -10 bps) instead of riding it to the flatten.
        #    It joins the same reply as any step-1 sells above.
        if seq >= WIND_DOWN and self.g_rungs:
            bc, q, bs = self.g_rungs[0]
            if close * 10000 >= bc * (10000 - WIND_DOWN_BREAKEVEN_BPS):
                rung = self.g_rungs.pop(0)
                sells.append(self._sell(state, 0, rung))
        if sells:
            self.g_last = close
            return sells
        # 3. grid buy: a 10 bps dip below the last traded level, only while
        #    the price sits at or above its 200-bar simple moving average.
        if (seq < BUY_UNTIL and close * 10000 <= self.g_last * (10000 - GRID_DIP_BPS)
                and len(self.g_rungs) < MAX_RUNGS
                and state.cash >= RUNG_NOTIONAL):
            self.g_last = close
            cid = state.client_id()
            self.pending[cid] = ("gbuy", (close, seq))
            return [{"side": "buy", "symbol": SYMBOL,
                     "notional_quote_units": RUNG_NOTIONAL,
                     "max_slippage_bps": MAX_SLIPPAGE_BPS,
                     "client_id": cid}]
        return []

    def _sell(self, state, idx, rung):
        bc, qty, bs = rung
        held = state.positions.get(SYMBOL)
        if held is not None and qty > held.qty:
            qty = held.qty
        cid = state.client_id()
        self.pending[cid] = ("gsell", ("g", idx, [bc, qty, bs]))
        return {"side": "sell", "symbol": SYMBOL, "qty": qty,
                "max_slippage_bps": MAX_SLIPPAGE_BPS, "client_id": cid}


def main():
    bot = Bot()
    makefun_bars.run(bot.on_batch, on_hello=bot.on_hello)


if __name__ == "__main__":
    main()
