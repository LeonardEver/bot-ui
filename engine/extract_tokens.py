#!/usr/bin/env python3
"""
Extrai dados de trades do pump.fun usando scraping
"""

import asyncio
import aiohttp
import json
import re
from datetime import datetime
from bs4 import BeautifulSoup

async def fetch_pump_fun_page():
    """Carrega a página pump.fun e extrai tokens"""
    print("\n" + "="*70)
    print("[*] Carregando pump.fun e extraindo dados")
    print("="*70)
    
    browser_ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    
    headers = {
        "User-Agent": browser_ua,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
        "Accept-Encoding": "gzip, deflate, br",
        "DNT": "1",
        "Connection": "keep-alive",
        "Upgrade-Insecure-Requests": "1",
    }
    
    try:
        timeout = aiohttp.ClientTimeout(total=30)
        connector = aiohttp.TCPConnector(ssl=False)
        
        async with aiohttp.ClientSession(connector=connector, timeout=timeout) as session:
            print("[*] Fazendo request para pump.fun...")
            
            async with session.get("https://pump.fun", headers=headers) as response:
                if response.status != 200:
                    print(f"[ERRO] Status {response.status}")
                    return None
                
                html = await response.text()
                print(f"[OK] Página recebida ({len(html)} bytes)")
                
                # Procura por JSON embutido no HTML (Next.js)
                print("[*] Buscando dados JSON no HTML...")
                
                # Padrão 1: Dados em script tag
                script_pattern = r'<script id="__NEXT_DATA__"[^>]*>({.*?})</script>'
                match = re.search(script_pattern, html, re.DOTALL)
                
                if match:
                    print("[OK] Encontrado __NEXT_DATA__ JSON!")
                    
                    try:
                        data = json.loads(match.group(1))
                        
                        # Tenta extrair tokens
                        tokens = extract_tokens_from_json(data)
                        
                        if tokens:
                            print(f"[OK] Encontrados {len(tokens)} tokens!")
                            for i, token in enumerate(tokens[:5], 1):
                                print(f"    {i}. {token}")
                            return tokens
                        else:
                            print("[*] JSON encontrado mas sem tokens ainda")
                    
                    except json.JSONDecodeError as e:
                        print(f"[ERRO] Erro ao parsear JSON: {e}")
                        return None
                
                # Padrão 2: Dados em atributos HTML
                print("[*] Buscando dados em atributos HTML...")
                
                token_pattern = r'data-mint=["\'](.*?)["\']'
                tokens = re.findall(token_pattern, html)
                
                if tokens:
                    tokens = list(set(tokens))  # Remove duplicatas
                    print(f"[OK] Encontrados {len(tokens)} tokens em HTML!")
                    for i, token in enumerate(tokens[:5], 1):
                        print(f"    {i}. {token}")
                    return tokens
                
                # Padrão 3: Dados em texto JSON no HTML
                print("[*] Buscando JSON em texto...")
                
                json_pattern = r'"mint"\s*:\s*"([a-zA-Z0-9]+)"'
                tokens = re.findall(json_pattern, html)
                
                if tokens:
                    tokens = list(set(tokens))
                    print(f"[OK] Encontrados {len(tokens)} tokens em JSON!")
                    for i, token in enumerate(tokens[:5], 1):
                        print(f"    {i}. {token}")
                    return tokens
                
                print("[WARNING] Nenhum token encontrado no HTML")
                print("[*] Salvando HTML para análise manual...")
                with open("pump_fun_response.html", "w", encoding="utf-8") as f:
                    f.write(html[:5000])  # Primeiros 5000 caracteres
                print("    Arquivo salvo: pump_fun_response.html")
                
                return None
    
    except Exception as e:
        print(f"[ERRO] {e}")
        import traceback
        traceback.print_exc()
        return None

def extract_tokens_from_json(data, tokens=None):
    """Extrai endereços de tokens de um JSON recursivamente"""
    if tokens is None:
        tokens = set()
    
    if isinstance(data, dict):
        # Procura por campos comuns de token
        if "mint" in data and isinstance(data["mint"], str) and len(data["mint"]) > 30:
            tokens.add(data["mint"])
        
        for value in data.values():
            extract_tokens_from_json(value, tokens)
    
    elif isinstance(data, list):
        for item in data:
            extract_tokens_from_json(item, tokens)
    
    return tokens

async def test_pump_fun_api_endpoints():
    """Testa endpoints API conhecidos do pump.fun"""
    print("\n" + "="*70)
    print("[*] Testando endpoints API conhecidos")
    print("="*70)
    
    browser_ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    
    headers = {
        "User-Agent": browser_ua,
        "Accept": "application/json",
    }
    
    endpoints = [
        ("https://pump.fun/api/latest", "Latest trades"),
        ("https://pump.fun/api/tokens", "All tokens"),
        ("https://pump.fun/api/tokens/recent", "Recent tokens"),
        ("https://pump.fun/api/pump/tokens", "Pump tokens"),
        ("https://api.pump.fun/latest", "API v1 latest"),
    ]
    
    for url, desc in endpoints:
        try:
            print(f"\n[*] {desc}: {url}")
            
            timeout = aiohttp.ClientTimeout(total=10)
            connector = aiohttp.TCPConnector(ssl=False)
            
            async with aiohttp.ClientSession(connector=connector, timeout=timeout) as session:
                async with session.get(url, headers=headers) as response:
                    print(f"    Status: {response.status}")
                    
                    if response.status == 200:
                        try:
                            data = await response.json()
                            print(f"    [OK] JSON respondido!")
                            print(f"        Tipo: {type(data).__name__}")
                            
                            if isinstance(data, list):
                                print(f"        Items: {len(data)}")
                                if len(data) > 0:
                                    print(f"        Primeiro item: {json.dumps(data[0], indent=6)[:200]}...")
                            elif isinstance(data, dict):
                                print(f"        Keys: {list(data.keys())}")
                                print(f"        Conteúdo: {json.dumps(data, indent=6)[:200]}...")
                            
                            return True
                        
                        except Exception as e:
                            print(f"    [ERRO] Erro ao processar JSON: {e}")
                    
                    else:
                        text = await response.text()
                        print(f"        Resposta: {text[:100]}")
        
        except Exception as e:
            print(f"    [ERRO] {e}")
    
    return False

async def main():
    print("\n" + "="*70)
    print("EXTRAÇÃO DE TOKENS DO PUMP.FUN")
    print("="*70)
    
    # Testa endpoints API
    print("\n[FASE 1] Testando Endpoints API")
    api_works = await test_pump_fun_api_endpoints()
    
    # Se API não funcionar, tenta scraping
    if not api_works:
        print("\n[FASE 2] Tentando Scraping do HTML")
        tokens = await fetch_pump_fun_page()
        
        if tokens:
            print("\n[SUCCESS] Conseguimos extrair tokens!")
            print("\nProximos passos:")
            print("1. Atualizar bot para usar este método")
            print("2. Implementar polling periódico (a cada 5-10 segundos)")
            print("3. Tentar comprar tokens encontrados")
    else:
        print("\n[SUCCESS] API endpoint funcionando!")
        print("\nProximos passos:")
        print("1. Atualizar bot para usar endpoint API")
        print("2. Implementar polling com websocket ou interval")

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n[*] Teste interrompido")
    except Exception as e:
        print(f"\n[ERRO] {e}")
        import traceback
        traceback.print_exc()
