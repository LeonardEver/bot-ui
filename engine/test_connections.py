#!/usr/bin/env python3
"""
Bot com tratamento melhorado de WebSocket e múltiplas tentativas
"""

import asyncio
import json
import ssl
import websockets
from datetime import datetime

async def test_websocket_with_headers():
    """Testa WebSocket com headers diferentes"""
    
    ssl_context = ssl.create_default_context()
    ssl_context.check_hostname = False
    ssl_context.verify_mode = ssl.CERT_NONE
    
    # Diferentes URLs e configurações
    configs = [
        {
            "name": "pumpportal.fun (WebSocket padrão)",
            "uri": "wss://pumpportal.fun/api/data",
            "method": "subscribeNewToken"
        },
        {
            "name": "pumpportal.fun (WebSocket com auth)",
            "uri": "wss://pumpportal.fun/api/data?auth=pumpfun",
            "method": "subscribeNewToken"
        },
    ]
    
    for config in configs:
        print(f"\n{'='*70}")
        print(f"[*] Testando: {config['name']}")
        print(f"{'='*70}")
        
        try:
            print(f"[*] Conectando a {config['uri']}")
            
            # Headers customizados
            headers = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                "Accept": "*/*",
                "Accept-Language": "en-US,en;q=0.9",
            }
            
            extra_headers = [f"{k}: {v}" for k, v in headers.items()]
            
            async with websockets.connect(
                config['uri'], 
                ssl=ssl_context,
                extra_headers=extra_headers,
                ping_interval=30,
                ping_timeout=10
            ) as ws:
                print(f"[OK] Conectado com sucesso!")
                
                # Envia subscription
                subscription = {"method": config['method']}
                await ws.send(json.dumps(subscription))
                print(f"[*] Enviado: {json.dumps(subscription)}")
                print(f"[*] Aguardando tokens (15 segundos)...")
                
                token_count = 0
                start_time = datetime.now()
                
                while (datetime.now() - start_time).total_seconds() < 15:
                    try:
                        # Com timeout para não ficar pendurado
                        message = await asyncio.wait_for(ws.recv(), timeout=2)
                        
                        try:
                            data = json.loads(message)
                            if "mint" in data:
                                token_count += 1
                                print(f"    [Token {token_count}] {data.get('mint', '')[:15]}...")
                        except json.JSONDecodeError:
                            pass
                    
                    except asyncio.TimeoutError:
                        # Nenhuma mensagem recebida nesse timeout
                        pass
                
                if token_count > 0:
                    print(f"[SUCCESS] Recebeu {token_count} tokens!")
                    return True
                else:
                    print(f"[WARNING] Nenhum token recebido")
        
        except Exception as e:
            print(f"[ERRO] {e}")
            print(f"    Tipo: {type(e).__name__}")

async def test_direct_rest_api():
    """Testa API REST de Pump.fun"""
    print(f"\n{'='*70}")
    print(f"[*] Testando: REST API Pump.fun")
    print(f"{'='*70}")
    
    try:
        import aiohttp
        
        # Tenta pegar tokens recentes via HTTP
        url = "https://pumpportal.fun/api/latest-trades"
        
        print(f"[*] Chamando: {url}")
        
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        }
        
        async with aiohttp.ClientSession() as session:
            async with session.get(url, headers=headers, ssl=False, timeout=aiohttp.ClientTimeout(total=10)) as response:
                print(f"[*] Status: {response.status}")
                
                if response.status == 200:
                    result = await response.json()
                    print(f"[OK] API respondeu!")
                    print(f"    Tokens recentes recebidos")
                    return True
                else:
                    text = await response.text()
                    print(f"[WARNING] Status {response.status}")
                    print(f"    Resposta: {text[:100]}")
    
    except Exception as e:
        print(f"[ERRO] {e}")

async def main():
    print("\n" + "="*70)
    print("TESTE AVANÇADO DE CONEXÃO PUMP.FUN")
    print("="*70)
    
    # Testa WebSocket com diferentes configurações
    await test_websocket_with_headers()
    
    # Testa REST API
    await test_direct_rest_api()
    
    print("\n" + "="*70)
    print("DIAGNÓSTICO COMPLETO")
    print("="*70)
    print("\nSe TODOS os testes falharem com HTTP 403:")
    print("  1. Pump.fun pode estar bloqueando conexões de fora do navegador")
    print("  2. Tente usar um proxy ou VPN")
    print("  3. Verifique se o endpoint da API mudou")
    print("  4. Entre em contato com suporte do Pump.fun")
    print("\nSe algum teste passar:")
    print("  - Atualizaremos o bot para usar esse método")

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n[*] Teste interrompido")
    except Exception as e:
        print(f"\n[ERRO] {e}")
        import traceback
        traceback.print_exc()
