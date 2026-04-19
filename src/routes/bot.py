from flask import Blueprint, jsonify, request
from flask_cors import cross_origin
import json
import os
import sys

# Adiciona o diretório pai ao path para importar o bot
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(__file__))))

try:
    from bot_integration import get_bot_state, start_bot, stop_bot
    BOT_AVAILABLE = True
except ImportError:
    BOT_AVAILABLE = False
    print("Bot integration não disponível - usando dados simulados")

bot_bp = Blueprint('bot', __name__)

# Dados simulados caso o bot não esteja disponível
mock_data = {
    "running": False,
    "balance": 0.05432,
    "active_trades": {
        "7xKXtg2CW87d97TXJSDpbD5jBkheTqA83TZRuJosgAsU": {
            "purchase_price": 0.000123,
            "current_price": 0.000145
        }
    },
    "trade_history": [
        {
            "timestamp": "2025-01-19T18:30:00",
            "token": "9WzDXwBbmkg8ZTbNMqUxvQRAyrZzDsGYdLVL9zYtAWWM",
            "type": "COMPRA",
            "price": 0.01,
            "result": 0.0
        },
        {
            "timestamp": "2025-01-19T18:35:00",
            "token": "9WzDXwBbmkg8ZTbNMqUxvQRAyrZzDsGYdLVL9zYtAWWM",
            "type": "VENDA",
            "price": 0.012,
            "result": 15.5
        }
    ],
    "profit_loss": 8.2
}

@bot_bp.route('/status', methods=['GET'])
@cross_origin()
def get_bot_status():
    """Retorna o status atual do bot"""
    if BOT_AVAILABLE:
        return jsonify(get_bot_state())
    else:
        return jsonify(mock_data)

@bot_bp.route('/trades', methods=['GET'])
@cross_origin()
def get_trades():
    """Retorna o histórico de negociações"""
    if BOT_AVAILABLE:
        state = get_bot_state()
        return jsonify(state.get("trade_history", []))
    else:
        return jsonify(mock_data["trade_history"])

@bot_bp.route('/active-trades', methods=['GET'])
@cross_origin()
def get_active_trades():
    """Retorna as negociações ativas"""
    if BOT_AVAILABLE:
        state = get_bot_state()
        return jsonify(state.get("active_trades", {}))
    else:
        return jsonify(mock_data["active_trades"])

@bot_bp.route('/start', methods=['POST'])
@cross_origin()
def start_bot_route():
    """Inicia o bot"""
    if BOT_AVAILABLE:
        start_bot()
        return jsonify({"message": "Bot iniciado com sucesso", "status": "running"})
    else:
        mock_data["running"] = True
        return jsonify({"message": "Bot iniciado com sucesso (modo simulado)", "status": "running"})

@bot_bp.route('/stop', methods=['POST'])
@cross_origin()
def stop_bot_route():
    """Para o bot"""
    if BOT_AVAILABLE:
        stop_bot()
        return jsonify({"message": "Bot parado com sucesso", "status": "stopped"})
    else:
        mock_data["running"] = False
        return jsonify({"message": "Bot parado com sucesso (modo simulado)", "status": "stopped"})

@bot_bp.route('/config', methods=['GET', 'POST'])
@cross_origin()
def bot_config():
    """Obtém ou atualiza a configuração do bot"""
    if request.method == 'GET':
        config = {
            "profit_percentage": 20,
            "stop_loss_percentage": -10,
            "amount_to_invest": 0.01,
            "min_sol_balance": 0.01
        }
        return jsonify(config)
    
    elif request.method == 'POST':
        # Atualizar configuração (implementar conforme necessário)
        return jsonify({"message": "Configuração atualizada com sucesso"})

