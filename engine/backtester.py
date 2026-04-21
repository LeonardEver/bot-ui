#!/usr/bin/env python3
"""
Historical backtester for memecoin strategies with partial exits and trailing stop.
"""

import argparse
import csv
import json
from dataclasses import dataclass, field, asdict
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple


@dataclass
class PriceBar:
    timestamp: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float = 0.0
    buys: int = 0
    sells: int = 0
    unique_buyers: int = 0


@dataclass
class BacktestConfig:
    initial_capital_sol: float = 1.0
    amount_per_trade_sol: float = 0.01
    stop_loss_percent: float = 10.0
    trailing_stop_percent: float = 5.0
    break_even_trigger_percent: float = 6.0
    partial_exit_levels: List[Tuple[float, float]] = field(
        default_factory=lambda: [(8.0, 0.25), (15.0, 0.25), (25.0, 0.25)]
    )
    max_hold_bars: int = 60
    entry_volume_min: float = 0.0
    entry_momentum_min: float = 2.0
    entry_buy_sell_ratio_min: float = 1.15
    entry_unique_buyers_min: int = 2
    fee_bps: float = 35.0
    slippage_bps: float = 80.0


@dataclass
class BacktestTrade:
    entry_time: str
    exit_time: str
    entry_price: float
    exit_price: float
    quantity: float
    invested_sol: float
    returned_sol: float
    profit_sol: float
    profit_percent: float
    reason: str
    partial_sells: int
    bars_held: int


@dataclass
class BacktestReport:
    total_trades: int
    winrate_percent: float
    total_profit_sol: float
    avg_profit_sol: float
    avg_profit_percent: float
    max_drawdown_percent: float
    expected_value_percent: float
    final_capital_sol: float
    trades: List[BacktestTrade]

    def to_dict(self) -> Dict:
        return {
            "total_trades": self.total_trades,
            "winrate_percent": self.winrate_percent,
            "total_profit_sol": self.total_profit_sol,
            "avg_profit_sol": self.avg_profit_sol,
            "avg_profit_percent": self.avg_profit_percent,
            "max_drawdown_percent": self.max_drawdown_percent,
            "expected_value_percent": self.expected_value_percent,
            "final_capital_sol": self.final_capital_sol,
            "trades": [asdict(trade) for trade in self.trades],
        }


@dataclass
class SimulatedPosition:
    entry_bar: PriceBar
    entry_price: float
    quantity: float
    invested_sol: float
    highest_price: float
    remaining_quantity: float
    break_even_armed: bool = False
    hit_partial_levels: List[float] = field(default_factory=list)
    partial_returned_sol: float = 0.0
    bars_held: int = 0


class MemecoinBacktester:
    def __init__(self, config: Optional[BacktestConfig] = None):
        self.config = config or BacktestConfig()

    def load_bars_csv(self, path: str) -> List[PriceBar]:
        bars = []
        with open(path, "r", encoding="utf-8") as file:
            reader = csv.DictReader(file)
            for row in reader:
                bars.append(
                    PriceBar(
                        timestamp=datetime.fromisoformat(row["timestamp"]),
                        open=float(row["open"]),
                        high=float(row["high"]),
                        low=float(row["low"]),
                        close=float(row["close"]),
                        volume=float(row.get("volume", 0) or 0),
                        buys=int(float(row.get("buys", 0) or 0)),
                        sells=int(float(row.get("sells", 0) or 0)),
                        unique_buyers=int(float(row.get("unique_buyers", 0) or 0)),
                    )
                )
        return bars

    def load_bars_json(self, path: str) -> List[PriceBar]:
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
        bars = []
        for row in payload:
            bars.append(
                PriceBar(
                    timestamp=datetime.fromisoformat(row["timestamp"]),
                    open=float(row["open"]),
                    high=float(row["high"]),
                    low=float(row["low"]),
                    close=float(row["close"]),
                    volume=float(row.get("volume", 0) or 0),
                    buys=int(float(row.get("buys", 0) or 0)),
                    sells=int(float(row.get("sells", 0) or 0)),
                    unique_buyers=int(float(row.get("unique_buyers", 0) or 0)),
                )
            )
        return bars

    def _entry_signal(self, bars: List[PriceBar], index: int) -> bool:
        if index < 3:
            return False

        bar = bars[index]
        previous = bars[index - 1]
        recent = bars[max(0, index - 5):index]
        avg_volume = sum(item.volume for item in recent) / max(1, len(recent))
        momentum_percent = ((bar.close - previous.close) / previous.close) * 100 if previous.close > 0 else 0.0
        buy_sell_ratio = (bar.buys + 1) / (bar.sells + 1)

        return (
            bar.volume >= max(self.config.entry_volume_min, avg_volume * 1.3)
            and momentum_percent >= self.config.entry_momentum_min
            and buy_sell_ratio >= self.config.entry_buy_sell_ratio_min
            and bar.unique_buyers >= self.config.entry_unique_buyers_min
            and bar.close > previous.high
        )

    def _cost_multiplier(self) -> float:
        total_bps = self.config.fee_bps + self.config.slippage_bps
        return 1 + (total_bps / 10_000.0)

    def _proceeds_multiplier(self) -> float:
        total_bps = self.config.fee_bps + self.config.slippage_bps
        return 1 - (total_bps / 10_000.0)

    def _sell_fraction(self, position: SimulatedPosition, price: float, fraction: float) -> float:
        quantity_to_sell = position.remaining_quantity * fraction
        gross = quantity_to_sell * price
        net = gross * self._proceeds_multiplier()
        position.remaining_quantity -= quantity_to_sell
        position.partial_returned_sol += net
        return net

    def run(self, bars: List[PriceBar]) -> BacktestReport:
        capital = self.config.initial_capital_sol
        equity_peak = capital
        max_drawdown = 0.0
        trades: List[BacktestTrade] = []
        open_position: Optional[SimulatedPosition] = None
        equity_curve = []

        for index, bar in enumerate(bars):
            if open_position is None:
                if self._entry_signal(bars, index) and capital >= self.config.amount_per_trade_sol:
                    entry_price = bar.close * self._cost_multiplier()
                    quantity = self.config.amount_per_trade_sol / max(entry_price, 1e-12)
                    open_position = SimulatedPosition(
                        entry_bar=bar,
                        entry_price=entry_price,
                        quantity=quantity,
                        invested_sol=self.config.amount_per_trade_sol,
                        highest_price=entry_price,
                        remaining_quantity=quantity,
                    )
                    capital -= self.config.amount_per_trade_sol
            else:
                open_position.bars_held += 1
                open_position.highest_price = max(open_position.highest_price, bar.high)

                current_profit_percent = ((bar.close - open_position.entry_price) / open_position.entry_price) * 100

                for target_percent, fraction in self.config.partial_exit_levels:
                    if target_percent in open_position.hit_partial_levels:
                        continue
                    if current_profit_percent >= target_percent and open_position.remaining_quantity > 0:
                        self._sell_fraction(open_position, bar.close, fraction)
                        open_position.hit_partial_levels.append(target_percent)

                if current_profit_percent >= self.config.break_even_trigger_percent:
                    open_position.break_even_armed = True

                stop_loss_price = open_position.entry_price * (1 - self.config.stop_loss_percent / 100.0)
                trailing_stop_price = open_position.highest_price * (1 - self.config.trailing_stop_percent / 100.0)
                break_even_price = open_position.entry_price if open_position.break_even_armed else 0.0
                active_stop = max(stop_loss_price, trailing_stop_price if open_position.highest_price > open_position.entry_price else 0.0, break_even_price)

                exit_reason = None
                exit_price = None
                if bar.low <= active_stop and active_stop > 0:
                    exit_reason = "stop_or_trailing"
                    exit_price = active_stop
                elif open_position.bars_held >= self.config.max_hold_bars:
                    exit_reason = "timeout"
                    exit_price = bar.close

                if exit_reason:
                    final_gross = open_position.remaining_quantity * exit_price
                    final_net = final_gross * self._proceeds_multiplier()
                    returned_sol = open_position.partial_returned_sol + final_net
                    profit_sol = returned_sol - open_position.invested_sol
                    profit_percent = (profit_sol / open_position.invested_sol) * 100 if open_position.invested_sol > 0 else 0.0
                    capital += returned_sol
                    trades.append(
                        BacktestTrade(
                            entry_time=open_position.entry_bar.timestamp.isoformat(),
                            exit_time=bar.timestamp.isoformat(),
                            entry_price=open_position.entry_price,
                            exit_price=exit_price,
                            quantity=open_position.quantity,
                            invested_sol=open_position.invested_sol,
                            returned_sol=returned_sol,
                            profit_sol=profit_sol,
                            profit_percent=profit_percent,
                            reason=exit_reason,
                            partial_sells=len(open_position.hit_partial_levels),
                            bars_held=open_position.bars_held,
                        )
                    )
                    open_position = None

            mark_to_market = capital
            if open_position is not None:
                mark_to_market += open_position.partial_returned_sol
                mark_to_market += (open_position.remaining_quantity * bar.close * self._proceeds_multiplier())
            equity_curve.append(mark_to_market)
            equity_peak = max(equity_peak, mark_to_market)
            if equity_peak > 0:
                drawdown = ((equity_peak - mark_to_market) / equity_peak) * 100
                max_drawdown = max(max_drawdown, drawdown)

        if open_position is not None:
            last_bar = bars[-1]
            final_gross = open_position.remaining_quantity * last_bar.close
            final_net = final_gross * self._proceeds_multiplier()
            returned_sol = open_position.partial_returned_sol + final_net
            profit_sol = returned_sol - open_position.invested_sol
            profit_percent = (profit_sol / open_position.invested_sol) * 100 if open_position.invested_sol > 0 else 0.0
            capital += returned_sol
            trades.append(
                BacktestTrade(
                    entry_time=open_position.entry_bar.timestamp.isoformat(),
                    exit_time=last_bar.timestamp.isoformat(),
                    entry_price=open_position.entry_price,
                    exit_price=last_bar.close,
                    quantity=open_position.quantity,
                    invested_sol=open_position.invested_sol,
                    returned_sol=returned_sol,
                    profit_sol=profit_sol,
                    profit_percent=profit_percent,
                    reason="end_of_data",
                    partial_sells=len(open_position.hit_partial_levels),
                    bars_held=open_position.bars_held,
                )
            )

        total_trades = len(trades)
        winrate = (len([trade for trade in trades if trade.profit_sol > 0]) / total_trades * 100) if total_trades else 0.0
        total_profit_sol = sum(trade.profit_sol for trade in trades)
        avg_profit_sol = total_profit_sol / total_trades if total_trades else 0.0
        avg_profit_percent = sum(trade.profit_percent for trade in trades) / total_trades if total_trades else 0.0

        avg_win = (
            sum(trade.profit_percent for trade in trades if trade.profit_percent > 0) / max(1, len([trade for trade in trades if trade.profit_percent > 0]))
            if trades else 0.0
        )
        avg_loss = (
            sum(trade.profit_percent for trade in trades if trade.profit_percent < 0) / max(1, len([trade for trade in trades if trade.profit_percent < 0]))
            if trades else 0.0
        )
        expected_value_percent = avg_win * (winrate / 100.0) + avg_loss * (1 - winrate / 100.0)

        return BacktestReport(
            total_trades=total_trades,
            winrate_percent=round(winrate, 2),
            total_profit_sol=round(total_profit_sol, 6),
            avg_profit_sol=round(avg_profit_sol, 6),
            avg_profit_percent=round(avg_profit_percent, 2),
            max_drawdown_percent=round(max_drawdown, 2),
            expected_value_percent=round(expected_value_percent, 2),
            final_capital_sol=round(capital, 6),
            trades=trades,
        )


def main():
    parser = argparse.ArgumentParser(description="Run memecoin backtests from historical candle/trade bars.")
    parser.add_argument("--csv", help="Path to CSV file with candles/trade bars")
    parser.add_argument("--json", help="Path to JSON file with candles/trade bars")
    parser.add_argument("--output", help="Optional path to save report JSON")
    args = parser.parse_args()

    backtester = MemecoinBacktester()
    if args.csv:
        bars = backtester.load_bars_csv(args.csv)
    elif args.json:
        bars = backtester.load_bars_json(args.json)
    else:
        raise SystemExit("Use --csv or --json")

    report = backtester.run(bars)
    report_json = json.dumps(report.to_dict(), indent=2, ensure_ascii=False)
    print(report_json)

    if args.output:
        Path(args.output).write_text(report_json, encoding="utf-8")


if __name__ == "__main__":
    main()
