#!/usr/bin/env python3
"""
Tenta múltiplas técnicas para contornar bloqueio HTTP 403 do Pump.fun
"""

import asyncio
import aiohttp
import json
from datetime import datetime

async def test_with_browser_ua():
    """Teste com User-Agent de navegador real"""
    print("\n" + "="*70)
    print("[*] TESTE 1: User-Agent de Navegador Real")
    print("="*70)
    
    urls = [
        "https://pumpportal.fun/api/data",
        "https://pumpportal.fun/api/latest-trades",  
        "https://pumpportal.fun/graphql",
        "https://api.pumpportal.fun/latest-trades",
    ]
    
    browser_ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    
    headers = {
        "User-Agent": browser_ua,
        "Accept": "application/json",
        "Accept-Language": "en-US,en;q=0.9",
        "Accept-Encoding": "gzip, deflate, br",
        "DNT": "1",
        "Connection": "keep-alive",
        "Upgrade-Insecure-Requests": "1",
        "Sec-Fetch-Dest": "document",
        "Sec-Fetch-Mode": "navigate",
        "Sec-Fetch-Site": "none",
        "Cache-Control": "max-age=0",
    }
    
    connector = aiohttp.TCPConnector(ssl=False)
    timeout = aiohttp.ClientTimeout(total=10)
    
    for url in urls:
        try:
            print(f"\n[*] Testando: {url}")
            
            async with aiohttp.ClientSession(connector=connector, timeout=timeout) as session:
                async with session.get(url, headers=headers) as response:
                    status = response.status
                    content_type = response.headers.get('content-type', 'unknown')
                    
                    print(f"    Status: {status}")
                    print(f"    Content-Type: {content_type}")
                    
                    if status == 403:
                        print("    [BLOQUEADO] 403 Forbidden")
                    elif status == 200:
                        data = await response.json()
                        print(f"    [OK] Resposta recebida!")
                        print(f"        Tipo: {type(data).__name__}")
                        if isinstance(data, list):
                            print(f"        Items: {len(data)}")
                        elif isinstance(data, dict):
                            print(f"        Keys: {list(data.keys())[:5]}")
                        return True
                    else:
                        text = await response.text()
                        print(f"    Corpo: {text[:100]}")
        
        except Exception as e:
            print(f"    [ERRO] {e}")
    
    return False

async def test_websocket_simpler():
    """Teste WebSocket mais simples"""
    print("\n" + "="*70)
    print("[*] TESTE 2: WebSocket Simples")
    print("="*70)
    
    try:
        import websockets
        
        uri = "wss://pumpportal.fun/api/data"
        print(f"[*] Conectando a {uri}")
        
        # sem extra_headers, só SSL context
        import ssl
        ssl_context = ssl.create_default_context()
        ssl_context.check_hostname = False
        ssl_context.verify_mode = ssl.CERT_NONE
        
        async with websockets.connect(uri, ssl=ssl_context, ping_interval=None) as ws:
            print(f"[OK] Conectado ao WebSocket!")
            
            # Envia subscription
            await ws.send(json.dumps({"method": "subscribeNewToken"}))
            print(f"[*] Enviado: subscribeNewToken")
            
            # Aguarda tokens
            token_count = 0
            for i in range(15):  # 15 segundos máximo
                try:
                    msg = await asyncio.wait_for(ws.recv(), timeout=1)
                    data = json.loads(msg)
                    if "mint" in data:
                        token_count += 1
                        print(f"    Token {token_count}: {data['mint'][:15]}...")
                except asyncio.TimeoutError:
                    print(f"    Aguardando... ({i+1}/15s)")
                except Exception as e:
                    print(f"    Erro ao processar: {e}")
                    break
            
            if token_count > 0:
                print(f"\n[SUCCESS] Recebeu {token_count} tokens!")
                return True
            else:
                print(f"\n[WARNING] Nenhum token recebido após 15 segundos")
                return False
    
    except Exception as e:
        print(f"[ERRO] {e}")
        print(f"      Tipo: {type(e).__name__}")
        return False

async def test_fetch_latest_trades():
    """Tenta pegar trades recentes via múltiplos endpoints"""
    print("\n" + "="*70)
    print("[*] TESTE 3: Pegar Trades Recentes")
    print("="*70)
    
    endpoints = [
        ("https://pump.fun", "GET trades via site"),
        ("https://api.pump.fun/trades", "API v1 trades"),
        ("https://pumpportal.fun/api/trades", "Portal API"),
    ]
    
    browser_ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    
    headers = {
        "User-Agent": browser_ua,
        "Accept": "*/*",
    }
    
    for url, desc in endpoints:
        try:
            print(f"\n[*] {desc}: {url}")
            
            timeout = aiohttp.ClientTimeout(total=5)
            connector = aiohttp.TCPConnector(ssl=False)
            
            async with aiohttp.ClientSession(connector=connector, timeout=timeout) as session:
                async with session.get(url, headers=headers, allow_redirects=True) as response:
                    if response.status == 200:
                        print(f"    [OK] Status 200!")
                        content = await response.text()
                        print(f"         Tamanho da resposta: {len(content)} bytes")
                        if len(content) > 0:
                            return True
                    else:
                        print(f"    Status: {response.status}")
        
        except Exception as e:
            print(f"    [ERRO] {e}")
    
    return False

async def main():
    print("\n" + "="*70)
    print("DIAGNÓSTICO: Contornando Bloqueio HTTP 403 do Pump.fun")
    print("="*70)
    
    results = {}
    
    # Teste 1
    results["REST API com User-Agent"] = await test_with_browser_ua()
    
    # Teste 2
    results["WebSocket Simples"] = await test_websocket_simpler()
    
    # Teste 3
    results["Fetch Trades"] = await test_fetch_latest_trades()
    
    # Resumo
    print("\n" + "="*70)
    print("RESUMO")
    print("="*70)
    
    for test, result in results.items():
        status = "[PASSOU]" if result else "[FALHOU]"
        print(f"{status} {test}")
    
    print("\n" + "="*70)
    print("CONCLUSÃO")
    print("="*70)
    
    if any(results.values()):
        print("\n[!] Encontrei uma forma de conectar!")
        print("[*] Vou atualizar o bot com a solução...")
    else:
        print("\n[!] Pump.fun parece estar bloqueando todas as conexões fora do navegador")
        print("\nOpções:")
        print("1. Usar Proxy/VPN para contornar o bloqueio")
        print("2. Usar Playwright/Selenium para WebDriver (mais lento)")
        print("3. Verificar se existe API alternativa ou endpoint não documentado")
        print("4. Entrar em contato com Pump.fun para API key")
        print("\n[!] Pode ser que o Pump.fun mudou os endpoints recentemente")
        print("[*] Consultando alternativas...")

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n[*] Teste interrompido")
    except Exception as e:
        print(f"\n[ERRO] {e}")
        import traceback
        traceback.print_exc()
