import asyncio
import json
import ssl
import websockets

# Configuração
HELIUS_API_KEY = "75a871cd-4a71-4df5-84cb-82ea140ecceb"
HELIUS_WS_URL = f"wss://mainnet.helius-rpc.com/?api-key={HELIUS_API_KEY}"

WHALE_ADDRESSES = [
    "5neYFvQdwJGBPqW3jXYVTQ4MkTucyYzRe4F56bqj4pLF",
    "Ho8fEVqTt2sgCWNnwC3Qogz6aFHxhLxjgh84wU21MZ2Y"
]

async def subscribe_logs():
    ssl_context = ssl._create_unverified_context()

    async with websockets.connect(HELIUS_WS_URL, ssl=ssl_context) as ws:
        for address in WHALE_ADDRESSES:
            request = {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "logsSubscribe",
                "params": [
                    {"mentions": [address]},
                    {"commitment": "finalized"}
                ]
            }

            await ws.send(json.dumps(request))
            print(f"✅ Monitorando transações da carteira: {address}")

        while True:
            try:
                response = await ws.recv()
                data = json.loads(response)

                print("📡 Resposta completa da Helius:")
                print(json.dumps(data, indent=2))

                if "params" in data and "result" in data["params"]:
                    log_data = data["params"]["result"]
                    value = log_data.get("value", {})

                    signature = value.get("signature")
                    logs = value.get("logs", [])

                    if signature:
                        print(f"🐋 Nova transação detectada! Tx: {signature}")

                        if logs:
                            print("🔍 Logs encontrados:")
                            for log in logs:
                                print(log)
                        else:
                            print("⚠️ Nenhum log encontrado para essa transação.")

            except Exception as e:
                print("❌ Erro na conexão WebSocket:", e)
                break

# Executa o monitoramento
asyncio.run(subscribe_logs())
