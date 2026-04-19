import asyncio
import websockets
import json
import ssl
import requests
import base58
from collections import defaultdict
from solana.rpc.api import Client
from solders.keypair import Keypair
from pump_bot_filters import is_token_safe

# Configuração
RPC_URL = "https://api.mainnet-beta.solana.com"
WALLET_PRIVATE_KEY = "3GfRYHRhpUVhhtwiyhuRcMavH9RFe1VtaJN6gCz5w4sJcgv7VXaX19yKoQtgLBxVqk5yL46XkL863xtBWwybUpVL" 
PROFIT_PERCENTAGE = 20  
AMOUNT_TO_INVEST = 0.01 
MIN_SOL_BALANCE = 0.01 
PUMP_FUN_API_URL = "https://pumpportal.fun/api/trade"
API_KEY = "c5cq8jj7f9k72rhrc9tmeya59xq48juqcx7pavvkb9w42tvja9t6uk2hddtqjgah71t5mkjuctuqjghhdh36wkb69mu7jkbrdn2qjxkcdnq6mxb8e0tpawa75xjmau2d8xh62hku84ykueth6ucvma9tmahtb9cu5avhtem9xj4wnbjewqk8v236n770nuadtbn4e319hkkuf8"  # Substituir pela API Key da Pump.fun

# Inicializa cliente Solana
client = Client(RPC_URL)
wallet = Keypair.from_bytes(base58.b58decode(WALLET_PRIVATE_KEY))
ssl_context = ssl.create_default_context()
ssl_context.check_hostname = False
ssl_context.verify_mode = ssl.CERT_NONE

# Armazena a contagem de negociações do token
token_trade_count = defaultdict(int)
async def subscribe_to_trades():
    """Monitorar tokens mais negociados e tentar compra"""
    uri = "wss://pumpportal.fun/api/data"
    async with websockets.connect(uri, ssl=ssl_context) as websocket:
        print("Conectado ao servidor de eventos para Hot Tokens.")
        await websocket.send(json.dumps({"method": "subscribeTokenTrade"}))
        print("Aguardando tokens populares...")

        async for message in websocket:
            try:
                data = json.loads(message)
                if "mint" in data:
                    token_address = data["mint"]
                    token_trade_count[token_address] += 1
                    print(f"Token {token_address} teve uma nova negociação (Total: {token_trade_count[token_address]})")

                    # Se o token tiver mais de X negociações, tentamos comprá-lo
                    if token_trade_count[token_address] >= 5:
                        attempt_purchase(token_address)
            except json.JSONDecodeError:
                print("Erro ao decodificar mensagem do WebSocket")


def get_balance():
    """Verifica o saldo da carteira."""
    balance_response = client.get_balance(wallet.pubkey())
    return balance_response.value / 1e9  # Converte de lamports para SOL


def attempt_purchase(token_address):
    """Tenta comprar o token após passar pelos filtros de segurança."""
    balance_before = get_balance()
    print(f"Saldo disponível: {balance_before} SOL")
    
    if balance_before < MIN_SOL_BALANCE:
        print("Aguardando Take Profit para prosseguir... Saldo insuficiente")
        return
    
    if balance_before >= AMOUNT_TO_INVEST:
        print(f"Verificando segurança do token {token_address}...")
        if is_token_safe(token_address):
            print(f"Token {token_address} aprovado! Tentando compra...")
            buy_token_result = buy_token(token_address, AMOUNT_TO_INVEST)
            if buy_token_result:
                print(f"Compra realizada! Monitorando lucro...")
                active_trades[token_address] = buy_token_result  # Armazena o preço de compra
                asyncio.create_task(monitor_profit(token_address, buy_token_result))
        else:
            print(f"Token {token_address} rejeitado pelos filtros de segurança.")
    else:
        print("Saldo insuficiente para compra.")


def buy_token(token_address, amount_sol=0.01, slippage=10, priority_fee=0.005):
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
        purchase_price = response_json.get('price', amount_sol)  # Usar amount_sol como fallback
        return purchase_price
    except requests.exceptions.RequestException as e:
        print(f"Erro ao comprar {token_address}: {e}")
        return None


def sell_token(token_address):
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
        return response.json()
    except requests.exceptions.RequestException as e:
        print(f"Erro ao vender {token_address}: {e}")
        return None


async def monitor_profit(token_address, purchase_price):
    """Monitora lucro via WebSocket."""
    uri = "wss://pumpportal.fun/api/data"
    async with websockets.connect(uri, ssl=ssl_context) as websocket:
        print(f"Monitorando preço de {token_address} (Preço de compra: {purchase_price:.6f} SOL)...")
        await websocket.send(json.dumps({"method": "subscribeTokenTrade", "params": {"mints": [token_address]}}))
        STOP_LOSS_PERCENTAGE = -10 
        async for message in websocket:
            try:
                data = json.loads(message)
                if "price" in data:
                    current_price = float(data["price"])
                    profit = ((current_price - purchase_price) / purchase_price) * 100
                    print(f"{token_address} preço: {current_price:.6f} SOL ({profit:.2f}% de lucro)")
                    if profit >= PROFIT_PERCENTAGE:
                        print(f"Lucro atingido! Vendendo {token_address}...")
                        sell_token(token_address)
                        del active_trades[token_address]
                        break
                    elif profit <= STOP_LOSS_PERCENTAGE:
                        print(f"Stop-loss atingido! Vendendo {token_address} para limitar perdas...")
                        sell_token(token_address)
                        del active_trades[token_address]
                        break
            except json.JSONDecodeError:
                print("Erro ao processar dados do WebSocket")
            await asyncio.sleep(1)


if __name__ == "__main__":
    asyncio.run(subscribe_to_trades())


active_trades = {}

