import asyncio
import websockets
import json
import ssl
import requests
import base58
from solana.rpc.api import Client
from solders.keypair import Keypair
from pump_bot_filters import is_token_safe


# Config
RPC_URL = "https://api.mainnet-beta.solana.com"
WALLET_PRIVATE_KEY = "3GfRYHRhpUVhhtwiyhuRcMavH9RFe1VtaJN6gCz5w4sJcgv7VXaX19yKoQtgLBxVqk5yL46XkL863xtBWwybUpVL"
PROFIT_PERCENTAGE = 20  
AMOUNT_TO_INVEST = 0.014 
MIN_SOL_BALANCE = 0.01 
PUMP_FUN_API_URL = "https://pumpportal.fun/api/trade"
API_KEY = "c5cq8jj7f9k72rhrc9tmeya59xq48juqcx7pavvkb9w42tvja9t6uk2hddtqjgah71t5mkjuctuqjghhdh36wkb69mu7jkbrdn2qjxkcdnq6mxb8e0tpawa75xjmau2d8xh62hku84ykueth6ucvma9tmahtb9cu5avhtem9xj4wnbjewqk8v236n770nuadtbn4e319hkkuf8"  # Substituir pela API Key da Pump.fun
IMAGE_BANNER1="https://s3.amazonaws"

client = Client(RPC_URL)
wallet = Keypair.from_bytes(base58.b58decode(WALLET_PRIVATE_KEY))

ssl_context = ssl.create_default_context()
ssl_context.check_hostname = False
ssl_context.verify_mode = ssl.CERT_NONE

def get_balance():
    balance_response = client.get_balance(wallet.pubkey())
    return balance_response.value / 1e9  # Converte de lamports para SOL

async def subscribe_to_new_tokens():
    uri = "wss://pumpportal.fun/api/data"
    async with websockets.connect(uri, ssl=ssl_context) as websocket:
        print("Conectado ao servidor de eventos")
        await websocket.send(json.dumps({"method": "subscribeNewToken"}))
        print("Aguardando novos tokens...")

        async for message in websocket:
            try:
                data = json.loads(message)
                if "mint" in data:
                    token_address = data["mint"]
                    print(f"Novo token encontrado: {token_address}")
                    attempt_purchase(token_address)
            except json.JSONDecodeError:
                print("Erro ao decodificar mensagem do WebSocket")

def attempt_purchase(token_address):
    balance_before = get_balance()
    print(f"Saldo disponível: {balance_before} SOL")
    
    if balance_before < MIN_SOL_BALANCE:
        print("Aguardando Take Profit para prosseguir... Saldo insuficiente")
        return
    
    if balance_before >= AMOUNT_TO_INVEST:
        print(f"Verificando segurança do token {token_address}...")
        if is_token_safe(token_address):
            print(f"Token {token_address} aprovado! Tentando compra...")
            if buy_token(token_address, AMOUNT_TO_INVEST):
                print(f"Compra realizada! Monitorando lucro...")
                asyncio.create_task(monitor_profit(token_address))
        else:
            print(f"Token {token_address} rejeitado pelos filtros de segurança.")
    else:
        print("Saldo insuficiente para compra.")

def buy_token(token_address, amount_sol=0.01, slippage=10, priority_fee=0.005):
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
        return response.json()
    except requests.exceptions.RequestException as e:
        print(f"Erro ao comprar {token_address}: {e}")
        return None

def sell_token(token_address):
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

async def monitor_profit(token_address):
    uri = "wss://pumpportal.fun/api/data"
    async with websockets.connect(uri, ssl=ssl_context) as websocket:
        print(f"Monitorando preço de {token_address}...")
        await websocket.send(json.dumps({"method": "subscribeTokenTrade", "params": {"mints": [token_address]}}))
        initial_price = None
        async for message in websocket:
            try:
                data = json.loads(message)
                if "price" in data:
                    current_price = float(data["price"])
                    if initial_price is None:
                        initial_price = current_price
                    profit = ((current_price - initial_price) / initial_price) * 100
                    print(f"{token_address} preço: {current_price:.6f} SOL ({profit:.2f}% de lucro)")
                    if profit >= PROFIT_PERCENTAGE:
                        print(f"Lucro atingido! Vendendo {token_address}...")
                        sell_token(token_address)
                        break
            except json.JSONDecodeError:
                print("Erro ao processar dados do WebSocket")
            await asyncio.sleep(1)

if __name__ == "__main__":
    asyncio.run(subscribe_to_new_tokens())
