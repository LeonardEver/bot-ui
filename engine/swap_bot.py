import asyncio
import websockets
import json
import requests
import base64
import base58
from solana.rpc.api import Client
from solders.transaction import Transaction
from solders.keypair import Keypair
from solana.rpc.async_api import AsyncClient
from solana.rpc.types import TxOpts

class CopyTradingBot:
    def __init__(self, whale_addresses, min_sol_balance=2.0, rpc_url="https://api.mainnet-beta.solana.com", private_key=None):
        self.ws_url = "wss://api.mainnet-beta.solana.com"  # WebSocket da Solana
        self.whale_addresses = whale_addresses  # Lista de carteiras a serem monitoradas
        self.min_sol_balance = min_sol_balance  # Reservar pelo menos $2 em SOL
        self.rpc_client = AsyncClient(rpc_url)
        self.wallet = Keypair.from_bytes(base58.b58decode(private_key)) if private_key else None
        self.raydium_api_url = "https://transaction-v1.raydium.io"
    
    async def connect_ws(self):
        while True:
            try:
                async with websockets.connect(self.ws_url) as ws:
                    await self.subscribe_to_transactions(ws)
                    await self.listen_to_messages(ws)
            except Exception as e:
                print(f"Erro na conexão WebSocket: {e}. Tentando reconectar...")
                await asyncio.sleep(5)

    async def subscribe_to_transactions(self, ws):
        for address in self.whale_addresses:
            payload = {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "logsSubscribe",
                "params": [
                    {"mentions": [address]},
                    {"commitment": "finalized"}
                ]
            }
            await ws.send(json.dumps(payload))

    async def listen_to_messages(self, ws):
        async for message in ws:
            data = json.loads(message)
            await self.process_transaction(data)

    async def process_transaction(self, data):
        if "params" in data and "result" in data["params"]:
            logs = data["params"]["result"].get("value", {}).get("logs", [])
            signature = data["params"]["result"].get("value", {}).get("signature", "")
            
            trade_info = self.detect_trade(logs)
            if trade_info:
                await self.execute_trade(trade_info, signature)

    def detect_trade(self, logs):
        for log in logs:
            if "Program log" in log and "Swap" in log:
                return {"action": "buy", "token": "TOKEN", "amount": 100}  # Mock de exemplo
        return None

    async def execute_trade(self, trade_info, signature):
        action = trade_info["action"]
        token = trade_info["token"]
        amount = trade_info["amount"]

        if action == "buy":
            print(f"Baleia comprou {amount} de {token}. Comprando também...")
            await self.swap_token("So11111111111111111111111111111111111111112", token, amount)
        elif action == "sell":
            print(f"Baleia vendeu {token}. Vendendo também...")
            await self.swap_token(token, "So11111111111111111111111111111111111111112", amount)

    async def swap_token(self, input_mint, output_mint, amount):
        try:
            quote_url = f"{self.raydium_api_url}/compute/swap-base-in?inputMint={input_mint}&outputMint={output_mint}&amount={amount}&slippageBps=50&txVersion=0"
            quote_response = requests.get(quote_url).json()
            if not quote_response.get("data"):
                print("Erro ao obter cotação de swap")
                return
            
            swap_url = f"{self.raydium_api_url}/transaction/swap-base-in"
            swap_payload = {
                "computeUnitPriceMicroLamports": "50000",
                "swapResponse": quote_response,
                "txVersion": 0,
                "wallet": self.wallet.public_key.to_base58(),
                "wrapSol": input_mint == "So11111111111111111111111111111111111111112",
                "unwrapSol": output_mint == "So11111111111111111111111111111111111111112"
            }
            swap_response = requests.post(swap_url, json=swap_payload).json()
            transactions = swap_response.get("data", [])
            
            for tx in transactions:
                tx_buf = base64.b64decode(tx["transaction"])
                transaction = Transaction.deserialize(tx_buf)
                transaction.sign(self.wallet)
                tx_id = await self.rpc_client.send_transaction(transaction, self.wallet, opts=TxOpts(skip_confirmation=False))
                print(f"Swap realizado! Tx ID: {tx_id}")
        except Exception as e:
            print(f"Erro ao executar swap: {e}")

if __name__ == "__main__":
    whale_addresses = ["5neYFvQdwJGBPqW3jXYVTQ4MkTucyYzRe4F56bqj4pLF", "CCNPR6rX3H3dQT7a9Qt8yGyBmEpPAFBRGvsow2fhVXdB"]
    bot = CopyTradingBot(whale_addresses, min_sol_balance=2.0,
                         rpc_url="https://api.mainnet-beta.solana.com",
                         private_key="3GfRYHRhpUVhhtwiyhuRcMavH9RFe1VtaJN6gCz5w4sJcgv7VXaX19yKoQtgLBxVqk5yL46XkL863xtBWwybUpVL")
    print("Iniciando Copy Trading Bot...")
    if bot.wallet is None:
        print("Chave privada inválida. Verifique a configuração.")
    else:
        print(f"Carteira conectada: {bot.wallet.public_key.to_base58()}")
        if bot.get_balance() < bot.min_sol_balance:
            print(f"Saldo insuficiente. É necessário pelo menos {bot.min_sol_balance} SOL.")
        else:
            print("Saldo suficiente. Iniciando monitoramento de transações...")
            bot.loop = asyncio.get_event_loop()
            bot.loop.run_until_complete(bot.connect_ws())
            bot.loop.run_forever()
    private_key = "3GfRYHRhpUVhhtwiyhuRcMavH9RFe1VtaJN6gCz5w4sJcgv7VXaX19yKoQtgLBxVqk5yL46XkL863xtBWwybUpVL"
    asyncio.run(bot.connect_ws())
