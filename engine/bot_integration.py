import asyncio
import websockets
import json
import ssl
import requests
import base58
import threading
import time
from collections import defaultdict
from datetime import datetime
from solana.rpc.api import Client
from solders.keypair import Keypair
from pump_bot_filters import is_token_safe

# Configuração
RPC_URL = "https://api.mainnet-beta.solana.com"
WALLET_PRIVATE_KEY = "3GfRYHRhpUVhhtwiyhuRcMavH9RFe1VtaJN6gCz5w4sJcgv7VXaX19yKoQtgLBxVqk5yL46XkL863xtBWwybUpVL"  # Substituir pela chave privada real
PROFIT_PERCENTAGE = 20  # Percentual de lucro desejado
AMOUNT_TO_INVEST = 0.01  # Quantidade de SOL para investir
MIN_SOL_BALANCE = 0.01  # Pelo menos $2 em SOL
PUMP_FUN_API_URL = "https://pumpportal.fun/api/trade"
API_KEY = "c5cq8jj7f9k72rhrc9tmeya59xq48juqcx7pavvkb9w42tvja9t6uk2hddtqjgah71t5mkjuctuqjghhdh36wkb69mu7jkbrdn2qjxkcdnq6mxb8e0tpawa75xjmau2d8xh62hku84ykueth6ucvma9tmahtb9cu5avhtem9xj4wnbjewqk8v236n770nuadtbn4e319hkkuf8"  # Substituir pela API Key da Pump.fun

# Inicializa cliente Solana
client = Client(RPC_URL)
wallet = Keypair.from_bytes(base58.b58decode(WALLET_PRIVATE_KEY))
ssl_context = ssl.create_default_context()
ssl_context.check_hostname = False
ssl_context.verify_mode = ssl.CERT_NONE

# Estado global do bot
bot_state = {
    "running": False,
    "balance": 0.0,
    "active_trades": {},
    "trade_history": [],
    "profit_loss": 0.0,
    "token_trade_count": defaultdict(int)
}

class TradingBot:
    def __init__(self):
        self.websocket_task = None
        
    def get_balance(self):
        """Verifica o saldo da carteira."""
        try:
            balance_response = client.get_balance(wallet.pubkey())
            balance = balance_response.value / 1e9  # Converte de lamports para SOL
            bot_state["balance"] = balance
            return balance
        except Exception as e:
            print(f"Erro ao obter saldo: {e}")
            return 0.0

    def buy_token(self, token_address, amount_sol=0.01, slippage=10, priority_fee=0.005):
        """Executa a compra do token."""
        payload = {
            "action": "buy",
            "mint": token_address,
            "amount": amount_sol,
            "denominatedInSol": "true",
            "slippage": slippage,
            "priorityFee": priority_fee,
            "pool": "pump"
        }
        headers = {"Content-Type": "application/json"}
        try:
            response = requests.post(f"{PUMP_FUN_API_URL}?api-key={API_KEY}", json=payload, headers=headers)
            response.raise_for_status()
            response_json = response.json()
            
            # Registra a compra no histórico
            trade_record = {
                "timestamp": datetime.now().isoformat(),
                "token": token_address,
                "type": "COMPRA",
                "price": amount_sol,
                "result": 0.0  # Será atualizado quando vender
            }
            bot_state["trade_history"].append(trade_record)
            
            # Assumindo que a resposta contém o preço de compra
            purchase_price = response_json.get('price', amount_sol)
            return purchase_price
        except requests.exceptions.RequestException as e:
            print(f"Erro ao comprar {token_address}: {e}")
            return None

    def sell_token(self, token_address):
        """Executa a venda do token."""
        payload = {
            "action": "sell",
            "mint": token_address,
            "amount": "100%",
            "denominatedInSol": "false",
            "slippage": 10,
            "priorityFee": 0.005,
            "pool": "pump"
        }
        headers = {"Content-Type": "application/json"}
        try:
            response = requests.post(f"{PUMP_FUN_API_URL}?api-key={API_KEY}", json=payload, headers=headers)
            response.raise_for_status()
            response_json = response.json()
            
            # Registra a venda no histórico
            if token_address in bot_state["active_trades"]:
                purchase_price = bot_state["active_trades"][token_address]
                current_price = response_json.get('price', purchase_price)
                profit_percent = ((current_price - purchase_price) / purchase_price) * 100
                
                trade_record = {
                    "timestamp": datetime.now().isoformat(),
                    "token": token_address,
                    "type": "VENDA",
                    "price": current_price,
                    "result": profit_percent
                }
                bot_state["trade_history"].append(trade_record)
                
                # Atualiza lucro/perda total
                bot_state["profit_loss"] += profit_percent
            
            return response_json
        except requests.exceptions.RequestException as e:
            print(f"Erro ao vender {token_address}: {e}")
            return None

    def attempt_purchase(self, token_address):
        """Tenta comprar o token após passar pelos filtros de segurança."""
        balance_before = self.get_balance()
        print(f"Saldo disponível: {balance_before} SOL")
        
        if balance_before < MIN_SOL_BALANCE:
            print("Aguardando Take Profit para prosseguir... Saldo insuficiente")
            return
        
        if balance_before >= AMOUNT_TO_INVEST:
            print(f"Verificando segurança do token {token_address}...")
            if is_token_safe(token_address):
                print(f"Token {token_address} aprovado! Tentando compra...")
                buy_token_result = self.buy_token(token_address, AMOUNT_TO_INVEST)
                if buy_token_result:
                    print(f"Compra realizada! Monitorando lucro...")
                    bot_state["active_trades"][token_address] = buy_token_result
                    asyncio.create_task(self.monitor_profit(token_address, buy_token_result))
            else:
                print(f"Token {token_address} rejeitado pelos filtros de segurança.")
        else:
            print("Saldo insuficiente para compra.")

    async def monitor_profit(self, token_address, purchase_price):
        """Monitora lucro via WebSocket."""
        uri = "wss://pumpportal.fun/api/data"
        try:
            async with websockets.connect(uri, ssl=ssl_context) as websocket:
                print(f"Monitorando preço de {token_address} (Preço de compra: {purchase_price:.6f} SOL)...")
                await websocket.send(json.dumps({"method": "subscribeTokenTrade", "params": {"mints": [token_address]}}))
                STOP_LOSS_PERCENTAGE = -10  # 10% de perda máxima
                
                async for message in websocket:
                    if not bot_state["running"]:
                        break
                        
                    try:
                        data = json.loads(message)
                        if "price" in data:
                            current_price = float(data["price"])
                            profit = ((current_price - purchase_price) / purchase_price) * 100
                            print(f"{token_address} preço: {current_price:.6f} SOL ({profit:.2f}% de lucro)")
                            
                            # Atualiza o preço atual no estado
                            if token_address in bot_state["active_trades"]:
                                bot_state["active_trades"][token_address] = {
                                    "purchase_price": purchase_price,
                                    "current_price": current_price
                                }
                            
                            if profit >= PROFIT_PERCENTAGE:
                                print(f"Lucro atingido! Vendendo {token_address}...")
                                self.sell_token(token_address)
                                if token_address in bot_state["active_trades"]:
                                    del bot_state["active_trades"][token_address]
                                break
                            elif profit <= STOP_LOSS_PERCENTAGE:
                                print(f"Stop-loss atingido! Vendendo {token_address} para limitar perdas...")
                                self.sell_token(token_address)
                                if token_address in bot_state["active_trades"]:
                                    del bot_state["active_trades"][token_address]
                                break
                    except json.JSONDecodeError:
                        print("Erro ao processar dados do WebSocket")
                    await asyncio.sleep(1)
        except Exception as e:
            print(f"Erro no monitoramento de {token_address}: {e}")

    async def subscribe_to_trades(self):
        """Monitorar tokens mais negociados e tentar comprá-los."""
        uri = "wss://pumpportal.fun/api/data"
        try:
            async with websockets.connect(uri, ssl=ssl_context) as websocket:
                print("Conectado ao servidor de eventos para Hot Tokens.")
                await websocket.send(json.dumps({"method": "subscribeTokenTrade"}))
                print("Aguardando tokens populares...")

                async for message in websocket:
                    if not bot_state["running"]:
                        break
                        
                    try:
                        data = json.loads(message)
                        if "mint" in data:
                            token_address = data["mint"]
                            bot_state["token_trade_count"][token_address] += 1
                            print(f"Token {token_address} teve uma nova negociação (Total: {bot_state['token_trade_count'][token_address]})")

                            # Se o token tiver mais de X negociações, tentamos comprá-lo
                            if bot_state["token_trade_count"][token_address] >= 5:
                                self.attempt_purchase(token_address)
                    except json.JSONDecodeError:
                        print("Erro ao decodificar mensagem do WebSocket")
        except Exception as e:
            print(f"Erro na conexão WebSocket: {e}")

    def start(self):
        """Inicia o bot."""
        if not bot_state["running"]:
            bot_state["running"] = True
            print("Bot iniciado!")
            
            # Inicia o loop de eventos em uma thread separada
            def run_bot():
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                loop.run_until_complete(self.subscribe_to_trades())
            
            self.bot_thread = threading.Thread(target=run_bot, daemon=True)
            self.bot_thread.start()

    def stop(self):
        """Para o bot."""
        bot_state["running"] = False
        print("Bot parado!")

# Instância global do bot
trading_bot = TradingBot()

def get_bot_state():
    """Retorna o estado atual do bot."""
    return bot_state.copy()

def start_bot():
    """Inicia o bot."""
    trading_bot.start()

def stop_bot():
    """Para o bot."""
    trading_bot.stop()

