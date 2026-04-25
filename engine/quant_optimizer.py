"""
Quant optimizer using the current SQLite trade history.
"""

import os
import sqlite3
from dataclasses import dataclass
from typing import Dict, List


@dataclass
class OptimizationReport:
    sample_size: int
    avg_launch_to_entry_ms: float
    avg_buy_submit_latency_ms: float
    avg_sell_submit_latency_ms: float
    realized_profit_sol: float
    win_rate_percent: float
    recommended_stop_loss_percent: float
    recommended_trailing_stop_percent: float
    recommended_min_score_to_buy: float
    notes: List[str]

    def to_dict(self) -> Dict:
        return {
            "sample_size": self.sample_size,
            "avg_launch_to_entry_ms": round(self.avg_launch_to_entry_ms, 2),
            "avg_buy_submit_latency_ms": round(self.avg_buy_submit_latency_ms, 2),
            "avg_sell_submit_latency_ms": round(self.avg_sell_submit_latency_ms, 2),
            "realized_profit_sol": round(self.realized_profit_sol, 6),
            "win_rate_percent": round(self.win_rate_percent, 2),
            "recommended_stop_loss_percent": round(self.recommended_stop_loss_percent, 2),
            "recommended_trailing_stop_percent": round(self.recommended_trailing_stop_percent, 2),
            "recommended_min_score_to_buy": round(self.recommended_min_score_to_buy, 2),
            "notes": self.notes,
        }


class TradeQuantOptimizer:
    def __init__(self, db_path: str):
        self.db_path = os.path.abspath(db_path)

    def _connect(self):
        return sqlite3.connect(self.db_path)

    def _ensure_columns(self, conn):
        cursor = conn.cursor()
        cursor.execute("PRAGMA table_info(closed_trades)")
        existing = {row[1] for row in cursor.fetchall()}
        for column in (
            ("launch_to_entry_ms", "INTEGER DEFAULT 0"),
            ("buy_submit_latency_ms", "INTEGER DEFAULT 0"),
            ("sell_submit_latency_ms", "INTEGER DEFAULT 0"),
            ("execution_endpoint", "TEXT DEFAULT ''"),
            ("execution_via", "TEXT DEFAULT ''"),
            ("audit_flags", "TEXT DEFAULT '[]'"),
        ):
            if column[0] not in existing:
                cursor.execute(f"ALTER TABLE closed_trades ADD COLUMN {column[0]} {column[1]}")
        conn.commit()

    def analyze(self) -> OptimizationReport:
        conn = self._connect()
        self._ensure_columns(conn)
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT profit_percent, profit_sol, candidate_score, exit_reason,
                   COALESCE(launch_to_entry_ms, 0),
                   COALESCE(buy_submit_latency_ms, 0),
                   COALESCE(sell_submit_latency_ms, 0)
            FROM closed_trades
            ORDER BY id DESC
            LIMIT 500
            """
        )
        rows = cursor.fetchall()
        conn.close()

        if not rows:
            return OptimizationReport(
                sample_size=0,
                avg_launch_to_entry_ms=0.0,
                avg_buy_submit_latency_ms=0.0,
                avg_sell_submit_latency_ms=0.0,
                realized_profit_sol=0.0,
                win_rate_percent=0.0,
                recommended_stop_loss_percent=10.0,
                recommended_trailing_stop_percent=5.0,
                recommended_min_score_to_buy=67.0,
                notes=["Sem trades fechados suficientes para otimizar."],
            )

        sample_size = len(rows)
        wins = [row for row in rows if float(row[0] or 0) > 0]
        losses = [row for row in rows if float(row[0] or 0) <= 0]
        win_rate = (len(wins) / sample_size) * 100 if sample_size else 0.0
        realized_profit_sol = sum(float(row[1] or 0) for row in rows)

        avg_launch_to_entry_ms = sum(float(row[4] or 0) for row in rows) / sample_size
        avg_buy_submit_latency_ms = sum(float(row[5] or 0) for row in rows) / sample_size
        avg_sell_submit_latency_ms = sum(float(row[6] or 0) for row in rows) / sample_size

        losing_scores = [float(row[2] or 0) for row in losses]
        winning_scores = [float(row[2] or 0) for row in wins]

        score_floor = 67.0
        if winning_scores and losing_scores:
            score_floor = max(55.0, min(90.0, ((sum(winning_scores) / len(winning_scores)) + (sum(losing_scores) / len(losing_scores))) / 2))

        stop_loss = 10.0
        trailing = 5.0
        notes = []

        timeout_losses = [row for row in losses if "timeout" in str(row[3] or "").lower() or "morta" in str(row[3] or "").lower()]
        hard_stop_losses = [abs(float(row[0] or 0)) for row in losses if "stop loss" in str(row[3] or "").lower()]

        if timeout_losses:
            trailing = 4.0
            notes.append("Muitas perdas por posicao estagnada: trailing sugerido mais apertado.")
        if hard_stop_losses:
            avg_loss = sum(hard_stop_losses) / len(hard_stop_losses)
            stop_loss = max(6.0, min(18.0, avg_loss * 0.85))

        if avg_launch_to_entry_ms > 9000:
            notes.append("Latencia launch->entry alta: considere RPC dedicado e Jito privado.")
        if avg_buy_submit_latency_ms > 1500:
            notes.append("Submit de compra lento: aumente priority fee e use RPC pool privado.")
        if win_rate < 40:
            score_floor = min(90.0, score_floor + 5.0)
            notes.append("Win rate baixo: elevar score minimo tende a cortar entradas marginais.")
        if not notes:
            notes.append("Amostra saudavel. Continue acumulando trades para otimizar com maior confianca.")

        return OptimizationReport(
            sample_size=sample_size,
            avg_launch_to_entry_ms=avg_launch_to_entry_ms,
            avg_buy_submit_latency_ms=avg_buy_submit_latency_ms,
            avg_sell_submit_latency_ms=avg_sell_submit_latency_ms,
            realized_profit_sol=realized_profit_sol,
            win_rate_percent=win_rate,
            recommended_stop_loss_percent=stop_loss,
            recommended_trailing_stop_percent=trailing,
            recommended_min_score_to_buy=score_floor,
            notes=notes,
        )
