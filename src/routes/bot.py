from flask import Blueprint, jsonify, request
from flask_cors import cross_origin
import os
import sys

root_dir = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
engine_dir = os.path.join(root_dir, "engine")

sys.path.insert(0, engine_dir)
sys.path.insert(0, root_dir)

try:
    from bot_integration_onchain import (
        get_bot_config,
        get_bot_state,
        get_bot_statistics,
        get_trade_history,
        start_bot,
        stop_bot,
        update_bot_config,
    )

    BOT_AVAILABLE = True
    print("[OK] Bot On-Chain carregado! (WebSocket Pump.fun + trade-local real)")
except ImportError as e:
    print(f"[WARN] Falha ao importar bot_integration_onchain: {e}")
    BOT_AVAILABLE = False

bot_bp = Blueprint("bot", __name__)

mock_data = {
    "running": False,
    "balance_sol": 0.0,
    "active_trades": {},
    "trade_history": [],
    "realized_pnl_percent": 0.0,
    "unrealized_pnl_percent": 0.0,
    "config": {},
}


@bot_bp.route("/status", methods=["GET"])
@cross_origin()
def get_bot_status():
    if BOT_AVAILABLE:
        return jsonify(get_bot_state())
    return jsonify(mock_data)


@bot_bp.route("/trades", methods=["GET"])
@cross_origin()
def get_trades():
    if BOT_AVAILABLE:
        return jsonify(get_bot_state().get("trade_history", []))
    return jsonify(mock_data["trade_history"])


@bot_bp.route("/active-trades", methods=["GET"])
@cross_origin()
def get_active_trades():
    if BOT_AVAILABLE:
        return jsonify(get_bot_state().get("active_trades", {}))
    return jsonify(mock_data["active_trades"])


@bot_bp.route("/candidates", methods=["GET"])
@cross_origin()
def get_candidates():
    if BOT_AVAILABLE:
        state = get_bot_state()
        return jsonify(state.get("candidate_watchlist", []))
    return jsonify([])


@bot_bp.route("/start", methods=["POST"])
@cross_origin()
def start_bot_route():
    if BOT_AVAILABLE:
        result = start_bot()
        state = get_bot_state()
        return jsonify({
            "message": "Bot iniciado com sucesso",
            "status": "running",
            "execution_mode": state.get("execution_mode", "unknown"),
            "paper_trading": state.get("paper_trading", False),
            "warning": state.get("warning", ""),
            "config": state.get("config", {}),
            "result": result,
        })
    return jsonify({"message": "Bot indisponivel", "status": "error"}), 503


@bot_bp.route("/stop", methods=["POST"])
@cross_origin()
def stop_bot_route():
    if BOT_AVAILABLE:
        return jsonify(stop_bot())
    return jsonify({"message": "Bot indisponivel", "status": "error"}), 503


@bot_bp.route("/config", methods=["GET", "POST"])
@cross_origin()
def bot_config():
    if not BOT_AVAILABLE:
        if request.method == "GET":
            return jsonify(mock_data["config"])
        return jsonify({"message": "Bot indisponivel", "status": "error"}), 503

    if request.method == "GET":
        return jsonify(get_bot_config())

    payload = request.get_json(silent=True) or {}
    updated = update_bot_config(payload)
    return jsonify({
        "message": "Configuracao atualizada com sucesso",
        "config": updated,
    })


@bot_bp.route("/statistics", methods=["GET"])
@cross_origin()
def get_statistics():
    if BOT_AVAILABLE:
        return jsonify(get_bot_statistics())
    return jsonify({
        "running": False,
        "balance_sol": 0.0,
        "positions_open": 0,
        "trades_closed": 0,
        "realized_profit_sol": 0.0,
        "realized_pnl_percent": 0.0,
        "unrealized_profit_sol": 0.0,
        "unrealized_pnl_percent": 0.0,
        "daily_loss_sol": 0.0,
    })


@bot_bp.route("/optimizer", methods=["GET"])
@cross_origin()
def get_optimizer_report():
    if BOT_AVAILABLE:
        stats = get_bot_statistics()
        return jsonify(stats.get("optimizer_report", {}))
    return jsonify({})


@bot_bp.route("/history", methods=["GET"])
@cross_origin()
def get_history():
    if BOT_AVAILABLE:
        limit = request.args.get("limit", 100, type=int)
        return jsonify(get_trade_history(limit))
    return jsonify(mock_data["trade_history"])
