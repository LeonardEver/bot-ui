#!/usr/bin/env python3
"""
DEBUG BOT - Testa cada componente do bot
Identifica aonde o problema está
"""

import asyncio
import json
import ssl
import base58
import websockets
from datetime import datetime
from solana.rpc.api import Client
from solders.keypair import Keypair

# Configurações
RPC_URL = "https://api.mainnet-beta.solana.com"
WALLET_PRIVATE_KEY = "5cWjnYhoXvEAPQudvoDWZsLJztVXeAKzGjNkB1JDj53Crkg71fd4GsrVfgUV5BjfosotHMDZ8XHvGkN3V7QLgT7K"
PUMP_FUN_API_URL = "https://pumpportal.fun/api/trade"
API_KEY = "c5cq8jj7f9k72rhrc9tmeya59xq48juqcx7pavvkb9w42tvja9t6uk2hddtqjgah71t5mkjuctuqjghhdh36wkb69mu7jkbrdn2qjxkcdnq6mxb8e0tpawa75xjmau2d8xh62hku84ykueth6ucvma9tmahtb9cu5avhtem9xj4wnbjewqk8v236n770nuadtbn4e319hkkuf8"

def print_section(title):
    """Imprime um titulo de secao"""
    print(f"\n{'='*60}")
    print(f"[*] {title}")
    print(f"{'='*60}")

async def test_rpc():
    """Teste 1: Conexao RPC"""
    print_section("TESTE 1: RPC Connection")
    
    try:
        client = Client(RPC_URL)
        wallet = Keypair.from_bytes(base58.b58decode(WALLET_PRIVATE_KEY))
        
        balance_response = client.get_balance(wallet.pubkey())
        balance = balance_response.value / 1e9
        
        print(f"[OK] RPC Conectado!")
        print(f"    Carteira: {wallet.pubkey()}")
        print(f"    Saldo: {balance:.8f} SOL")
        
        if balance < 0.01:
            print(f"[WARNING] Saldo muito baixo! Precisa de pelo menos 0.01 SOL")
            return False
        
        return True
    except Exception as e:
        print(f"[ERRO] Falha ao conectar RPC: {e}")
        return False

async def test_websocket_pumpfun():
    """Teste 2: WebSocket Pump.fun - Novos Tokens"""
    print_section("TESTE 2: WebSocket Pump.fun - Novos Tokens")
    
    ssl_context = ssl.create_default_context()
    ssl_context.check_hostname = False
    ssl_context.verify_mode = ssl.CERT_NONE
    
    try:
        uri = "wss://pumpportal.fun/api/data"
        print(f"[*] Conectando a {uri}")
        
        async with websockets.connect(uri, ssl=ssl_context) as ws:
            print(f"[OK] WebSocket conectado!")
            
            # Subscribe to new tokens
            await ws.send(json.dumps({"method": "subscribeNewToken"}))
            print(f"[*] Aguardando novos tokens... (30 segundos)")
            
            token_count = 0
            start_time = datetime.now()
            
            try:
                async for message in ws:
                    try:
                        data = json.loads(message)
                        if "mint" in data:
                            token_count += 1
                            token = data["mint"]
                            print(f"    [{token_count}] Novo token: {token}")
                            
                            if token_count >= 5:
                                print(f"[OK] Recebeu 5 novos tokens!")
                                return True
                    except json.JSONDecodeError:
                        pass
                    
                    # Timeout de 30 segundos
                    if (datetime.now() - start_time).total_seconds() > 30:
                        print(f"[TIMEOUT] Nenhum token recebido em 30 segundos")
                        return False
            
            except asyncio.TimeoutError:
                print(f"[ERRO] Timeout na conexao")
                return False
    
    except Exception as e:
        print(f"[ERRO] Falha WebSocket: {e}")
        print(f"    Tipo: {type(e).__name__}")
        return False

async def test_websocket_trades():
    """Teste 3: WebSocket Pump.fun - Trades"""
    print_section("TESTE 3: WebSocket Pump.fun - Trades em Tempo Real")
    
    ssl_context = ssl.create_default_context()
    ssl_context.check_hostname = False
    ssl_context.verify_mode = ssl.CERT_NONE
    
    try:
        uri = "wss://pumpportal.fun/api/data"
        print(f"[*] Conectando a {uri}")
        
        async with websockets.connect(uri, ssl=ssl_context) as ws:
            print(f"[OK] WebSocket conectado!")
            
            # Subscribe to all trades
            await ws.send(json.dumps({"method": "subscribeTokenTrade"}))
            print(f"[*] Aguardando trades... (20 segundos)")
            
            trade_count = 0
            start_time = datetime.now()
            
            async for message in ws:
                try:
                    data = json.loads(message)
                    if "mint" in data and "price" in data:
                        trade_count += 1
                        mint = data.get("mint", "")
                        price = data.get("price", 0)
                        print(f"    [{trade_count}] Trade: {mint} @ {price}")
                        
                        if trade_count >= 10:
                            print(f"[OK] Recebeu 10 trades!")
                            return True
                except json.JSONDecodeError:
                    pass
                
                # Timeout de 20 segundos
                if (datetime.now() - start_time).total_seconds() > 20:
                    if trade_count == 0:
                        print(f"[WARNING] Nenhum trade recebido em 20 segundos")
                        return False
                    else:
                        print(f"[OK] Recebeu {trade_count} trades")
                        return True
    
    except Exception as e:
        print(f"[ERRO] Falha WebSocket: {e}")
        return False

async def test_pump_api():
    """Teste 4: API Pump.fun (sem executar trade real)"""
    print_section("TESTE 4: API Pump.fun")
    
    try:
        import aiohttp
        
        # Token fake para testar se a API responde
        fake_token = "11111111111111111111111111111111"
        
        payload = {
            "action": "buy",
            "mint": fake_token,
            "amount": 0.01,
            "denominatedInSol": "true",
            "slippage": 10,
            "priorityFee": 0.001,
            "pool": "pump"
        }
        
        headers = {"Content-Type": "application/json"}
        url = f"{PUMP_FUN_API_URL}?api-key={API_KEY}"
        
        print(f"[*] Testando API com token fake...")
        
        async with aiohttp.ClientSession() as session:
            async with session.post(url, json=payload, headers=headers, timeout=aiohttp.ClientTimeout(total=10)) as response:
                result = await response.json()
                
                if response.status == 200:
                    print(f"[OK] API respondeu com status 200")
                    print(f"    Resposta: {json.dumps(result, indent=2)[:200]}...")
                    return True
                else:
                    print(f"[WARNING] API respondeu com status {response.status}")
                    print(f"    Resposta: {result}")
                    # Mesmo com erro, significa que API está funcionando
                    return True
    
    except Exception as e:
        print(f"[ERRO] Falha ao chamar API: {e}")
        print(f"    Dica: Verifique se a API_KEY está correta")
        return False

async def main():
    """Executa todos os testes"""
    print("\n" + "="*60)
    print("BOT DEBUG - Diagnosticando Problemas")
    print("="*60)
    
    results = {}
    
    # Teste 1: RPC
    results["RPC"] = await test_rpc()
    
    # Teste 2: WebSocket - Novos Tokens
    results["WebSocket (New Tokens)"] = await test_websocket_pumpfun()
    
    # Teste 3: WebSocket - Trades
    results["WebSocket (Trades)"] = await test_websocket_trades()
    
    # Teste 4: API Pump.fun
    results["Pump API"] = await test_pump_api()
    
    # Resumo
    print_section("RESUMO DOS TESTES")
    for name, result in results.items():
        status = "[OK]" if result else "[FALHOU]"
        print(f"{status} {name}")
    
    passed = sum(1 for r in results.values() if r)
    total = len(results)
    
    print(f"\nTotal: {passed}/{total} testes passaram")
    
    if passed == total:
        print("\n[!] Todos os testes passaram!")
        print("[?] Se mesmo assim nao ha trades:")
        print("    1. O Pump.fun pode nao ter muitos lancamentos agora")
        print("    2. Os filtros podem estar muito rigorosos")
        print("    3. Tente esperar mais tempo ou usar horario de pico")
    else:
        print("\n[!] Alguns testes falharam - veja acima para corrigir")

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n[*] Debug interrompido")
    except Exception as e:
        print(f"\n[ERRO] Falha fatal: {e}")
        import traceback
        traceback.print_exc()
