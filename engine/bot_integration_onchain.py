"""
Integracao do bot on-chain com Flask.
"""

import asyncio
import os
import sys
import threading
from datetime import datetime

sys.path.insert(0, os.path.dirname(__file__))

try:
    from pump_bot_onchain import OnChainBot, DB_PATH
    from quant_optimizer import TradeQuantOptimizer
    print("[OK] Bot on-chain carregado com sucesso!")
except ImportError as e:
    print(f"[ERRO] Falha ao importar pump_bot_onchain: {e}")
    raise


trading_bot = None
bot_thread = None
bot_running = False
trade_optimizer = TradeQuantOptimizer(DB_PATH)


def init_bot():
    global trading_bot
    if trading_bot is None:
        trading_bot = OnChainBot()
        print("[OK] Bot on-chain inicializado!")
    return trading_bot


def start_bot():
    global trading_bot, bot_thread, bot_running

    if trading_bot is None:
        init_bot()

    if bot_running:
        return {"status": "already_running", "message": "Bot ja esta rodando"}

    def run_bot():
        global bot_running
        loop = asyncio.new_event_loop()
        try:
            asyncio.set_event_loop(loop)
            bot_running = True
            loop.run_until_complete(trading_bot.start())
        except Exception as e:
            print(f"[ERRO] Falha ao iniciar: {e}")
            bot_running = False
        finally:
            loop.close()

    bot_thread = threading.Thread(target=run_bot, daemon=True)
    bot_thread.start()
    print("[OK] Bot on-chain iniciado em thread separada")
    return {"status": "started", "message": "Bot iniciado com sucesso"}


def stop_bot():
    global trading_bot, bot_running

    if trading_bot is None:
        return {"status": "not_initialized", "message": "Bot nao foi inicializado"}

    trading_bot.running = False
    bot_running = False
    return {"status": "stopped", "message": "Bot parado com sucesso"}


def update_bot_config(config: dict):
    bot = init_bot()
    return bot.update_config(config)


def get_bot_config():
    bot = init_bot()
    return bot.get_config()


def get_bot_state():
    optimization = trade_optimizer.analyze().to_dict()
    if trading_bot is None:
        return {
            "running": False,
            "error": "Bot not initialized",
            "mode": "on-chain",
            "execution_mode": "paper",
            "config": {},
            "candidate_watchlist": [],
            "optimizer_report": optimization,
            "execution_latency": {
                "avg_launch_to_entry_ms": optimization.get("avg_launch_to_entry_ms", 0.0),
                "avg_buy_submit_latency_ms": optimization.get("avg_buy_submit_latency_ms", 0.0),
                "avg_sell_submit_latency_ms": optimization.get("avg_sell_submit_latency_ms", 0.0),
            },
        }
    stats = trading_bot.get_statistics()

    active_trades = {}
    for mint, position in trading_bot.open_positions.items():
        active_trades[mint] = {
            "symbol": position.token.symbol,
            "entry_price": position.entry_price,
            "current_price": position.current_price,
            "highest_price": position.highest_price,
            "profit_percent": position.profit_percent,
            "unrealized_profit_sol": position.unrealized_profit_sol,
            "duration_seconds": (datetime.now() - position.entry_time).total_seconds(),
            "quantity": position.quantity_tokens,
            "quantity_tokens": position.quantity_tokens,
            "buy_signature": position.buy_signature,
            "status": position.status,
            "candidate_score": position.candidate_score,
            "launch_to_entry_ms": position.launch_to_entry_ms,
            "tx_submit_latency_ms": position.tx_submit_latency_ms,
            "execution_endpoint": position.execution_endpoint,
            "execution_via": position.execution_via,
            "audit_flags": position.audit_flags,
            "last_update_at": position.last_update_at,
        }

    trade_history = []
    for trade in trading_bot.closed_trades[-50:]:
        trade_history.append({
            "token": trade.get("token"),
            "mint": trade.get("mint"),
            "entry_price": trade.get("entry_price"),
            "exit_price": trade.get("exit_price"),
            "profit_percent": round(trade.get("profit_percent", 0), 2),
            "profit_sol": round(trade.get("profit_sol", 0), 6),
            "entry_amount_sol": trade.get("entry_amount_sol"),
            "exit_value_sol": trade.get("exit_value_sol"),
            "duration_seconds": round(trade.get("duration", 0), 0),
            "timestamp": trade.get("timestamp"),
            "entry_time": trade.get("entry_time"),
            "exit_time": trade.get("exit_time"),
            "buy_signature": trade.get("buy_signature"),
            "sell_signature": trade.get("sell_signature"),
            "candidate_score": trade.get("candidate_score"),
            "exit_reason": trade.get("exit_reason"),
            "launch_to_entry_ms": trade.get("launch_to_entry_ms", 0),
            "buy_submit_latency_ms": trade.get("buy_submit_latency_ms", 0),
            "sell_submit_latency_ms": trade.get("sell_submit_latency_ms", 0),
            "execution_endpoint": trade.get("execution_endpoint", ""),
            "execution_via": trade.get("execution_via", ""),
            "audit_flags": trade.get("audit_flags", []),
            "paper_trade": trade.get("paper_trade", False),
        })

    return {
        "running": bot_running,
        "balance_sol": stats.get("balance_sol", 0.0),
        "paper_trading": trading_bot.paper_trading,
        "active_trades": active_trades,
        "pending_trades": len(trading_bot.pending_trades),
        "seen_tokens": len(trading_bot.seen_tokens),
        "trade_history": trade_history,
        "daily_loss_sol": round(trading_bot.daily_loss, 6),
        "mode": "on-chain",
        "execution_mode": "paper" if trading_bot.paper_trading else "real",
        "source": "WebSocket Pump.fun",
        "mev_protection": "PumpPortal local tx + RPC",
        "warning": "Trades simulados: sem swap real para o token e sem PnL realizado on-chain." if trading_bot.paper_trading else "",
        "realized_profit_sol": stats.get("realized_profit_sol", 0.0),
        "realized_pnl_percent": stats.get("realized_pnl_percent", 0.0),
        "unrealized_profit_sol": stats.get("unrealized_profit_sol", 0.0),
        "unrealized_pnl_percent": stats.get("unrealized_pnl_percent", 0.0),
        "win_rate_percent": stats.get("win_rate_percent", 0.0),
        "config": trading_bot.get_config(),
        "candidate_watchlist": trading_bot.get_candidate_snapshots(limit=12),
        "execution_latency": {
            "avg_launch_to_entry_ms": optimization.get("avg_launch_to_entry_ms", 0.0),
            "avg_buy_submit_latency_ms": optimization.get("avg_buy_submit_latency_ms", 0.0),
            "avg_sell_submit_latency_ms": optimization.get("avg_sell_submit_latency_ms", 0.0),
        },
        "optimizer_report": optimization,
        "timestamp": datetime.now().isoformat(),
    }


def get_bot_statistics():
    optimization = trade_optimizer.analyze().to_dict()
    if trading_bot is None:
        return {
            "status": "not_initialized",
            "trades_total": 0,
            "execution_mode": "paper",
            "optimizer_report": optimization,
        }

    stats = trading_bot.get_statistics()
    stats["execution_mode"] = "paper" if trading_bot.paper_trading else "real"
    stats["candidate_watchlist"] = trading_bot.get_candidate_snapshots(limit=12)
    stats["optimizer_report"] = optimization
    return stats


def get_bot_trades(limit: int = 100):
    if trading_bot is None:
        return []
    return trading_bot.closed_trades[-limit:]


def get_trade_history(limit: int = 100):
    return get_bot_trades(limit)
