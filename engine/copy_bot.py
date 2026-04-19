import asyncio
import json
import aiohttp
import ssl
from solana.rpc.async_api import AsyncClient
from solders.transaction import VersionedTransaction
from solana.rpc.api import Client
from solana.rpc.commitment import Confirmed

# Configuração
JUPITER_API_URL = "https://quote-api.jup.ag/v6"
SOLANA_RPC_URL = "https://api.mainnet-beta.solana.com"
HELIUS_API_URL = "https://mainnet.helius-rpc.com/?api-key=75a871cd-4a71-4df5-84cb-82ea140ecceb"

WHALE_ADDRESSES = [
    "5neYFvQdwJGBPqW3jXYVTQ4MkTucyYzRe4F56bqj4pLF",
    "CCNPR6rX3H3dQT7a9Qt8yGyBmEpPAFBRGvsow2fhVXdB"
]  # Endereços das baleias para monitoramento


solana_client = AsyncClient(SOLANA_RPC_URL)

async def get_jupiter_quote(input_mint, output_mint, amount):

    url = f"{JUPITER_API_URL}/quote?inputMint={input_mint}&outputMint={output_mint}&amount={amount}&slippageBps=50"

    async with aiohttp.ClientSession(connector=aiohttp.TCPConnector(ssl=False)) as session:
        async with session.get(url) as response:
            if response.status == 200:
                return await response.json()
            else:
                print("Erro ao buscar cotação da Jupiter:", response.status)
                return None

async def execute_swap(swap_transaction):
    """Executa uma transação de swap no blockchain Solana."""
    try:
        tx_bytes = bytes.fromhex(swap_transaction)
        tx = VersionedTransaction.from_bytes(tx_bytes)

        response = await solana_client.send_transaction(tx)
        print("Swap enviado com sucesso! TxHash:", response.value)
    except Exception as e:
        print("Erro ao executar swap:", e)

async def get_whale_transactions(wallet):
    payload = {
        "jsonrpc": "2.0",
        "id": "helius",
        "method": "getTransactions",
        "params": {
            "account": wallet,
            "limit": 5
        }
    }

    async with aiohttp.ClientSession(connector=aiohttp.TCPConnector(ssl=False)) as session:
        async with session.post(HELIUS_API_URL, json=payload) as response:
            if response.status == 200:
                data = await response.json()
                return data.get("result", [])
            else:
                print(f"Erro ao buscar transações da baleia {wallet}: {response.status}")
                return None

async def monitor_whale_trades():
    print("Monitorando baleias...")

    while True:
        for whale in WHALE_ADDRESSES:
            transactions = await get_whale_transactions(whale)
            if transactions:
                for tx in transactions:
                    if "swap" in json.dumps(tx).lower() or "transfer" in json.dumps(tx).lower():
                        print(f"🐋 Nova transação detectada para baleia {whale}: {tx['signature']}")
        await asyncio.sleep(5)  # Ajuste o intervalo de verificação

if __name__ == "__main__":
    asyncio.run(monitor_whale_trades())