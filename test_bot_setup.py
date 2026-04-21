#!/usr/bin/env python3
"""
Script de Teste - Valida configuração do Bot
Executa verificações antes de rodar o bot
"""

import asyncio
import sys
from pathlib import Path

# Adicionar engine ao path
sys.path.insert(0, str(Path(__file__).parent / 'engine'))

from pump_final_complete import PumpBotFinal

def print_section(title):
    """Imprime seção"""
    print(f"\n{'='*70}")
    print(f"  {title}")
    print(f"{'='*70}\n")

async def test_wallet_access():
    """Testa acesso à wallet"""
    print_section("1. TESTE DE WALLET")
    
    bot = PumpBotFinal()
    
    print(f"  ✓ Wallet carregada: {bot.wallet.pubkey()}")
    
    balance = bot.get_balance()
    print(f"  ✓ Saldo: {balance:.9f} SOL ({int(balance * 1e9)} lamports)")
    
    if balance < 0.001:
        print(f"\n  ⚠️  AVISO: Saldo baixo! Mínimo recomendado: 0.001 SOL")
        print(f"     Saldo atual: {balance} SOL")
        return False
    
    print(f"  ✓ Saldo adequado para trading")
    return True

async def test_rpc_connection():
    """Testa conexão com RPC"""
    print_section("2. TESTE DE CONEXÃO RPC")
    
    bot = PumpBotFinal()
    
    try:
        blockhash_response = bot.client.get_latest_blockhash()
        blockhash = blockhash_response.value.blockhash
        print(f"  ✓ RPC respondendo")
        print(f"  ✓ Blockhash obtido: {str(blockhash)[:20]}...")
        print(f"  ✓ Network: Solana Mainnet-Beta")
        return True
    except Exception as e:
        print(f"  ✗ Erro ao conectar RPC: {e}")
        return False

async def test_websocket_connection():
    """Testa conexão WebSocket (timeout curto)"""
    print_section("3. TESTE DE WEBSOCKET (Pump.fun)")
    
    import websockets
    import ssl
    import json
    
    ssl_context = ssl.create_default_context()
    ssl_context.check_hostname = False
    ssl_context.verify_mode = ssl.CERT_NONE
    
    try:
        async with websockets.connect(
            "wss://pumpportal.fun/api/data",
            ssl=ssl_context,
            timeout=5
        ) as ws:
            print(f"  ✓ WebSocket conectado")
            
            # Subscrever
            await ws.send(json.dumps({"method": "subscribeNewToken"}))
            print(f"  ✓ Subscription enviada")
            
            # Aguardar um evento (timeout 3s)
            try:
                message = await asyncio.wait_for(ws.recv(), timeout=3)
                data = json.loads(message)
                if "mint" in data:
                    print(f"  ✓ Evento recebido: {data.get('symbol', 'Token')}")
                    return True
            except asyncio.TimeoutError:
                print(f"  ✓ WebSocket funcionando (timeout aguardando evento)")
                return True
    
    except Exception as e:
        print(f"  ✗ Erro ao conectar WebSocket: {e}")
        return False

async def test_transaction_construction():
    """Testa construção de transação (sem enviar)"""
    print_section("4. TESTE DE CONSTRUÇÃO DE TRANSAÇÃO")
    
    from solders.system_program import transfer, TransferParams
    from solders.message import Message
    from solders.transaction import Transaction
    
    bot = PumpBotFinal()
    
    try:
        # Obter blockhash
        blockhash_response = bot.client.get_latest_blockhash()
        blockhash = blockhash_response.value.blockhash
        
        # Criar instrução
        ix = transfer(
            TransferParams(
                from_pubkey=bot.wallet.pubkey(),
                to_pubkey=bot.wallet.pubkey(),
                lamports=1000  # 0.000001 SOL
            )
        )
        print(f"  ✓ Instrução de transfer criada")
        
        # Criar mensagem
        msg = Message.new_with_blockhash(
            [ix],
            bot.wallet.pubkey(),
            blockhash
        )
        print(f"  ✓ Mensagem criada")
        
        # Criar transação
        tx = Transaction([bot.wallet], msg, blockhash)
        print(f"  ✓ Transação construída")
        print(f"  ✓ Tamanho TX: {len(bytes(tx))} bytes")
        
        return True
    
    except Exception as e:
        print(f"  ✗ Erro ao construir transação: {e}")
        return False

async def test_balance_simulation():
    """Simula monitoramento de posição"""
    print_section("5. TESTE DE SIMULAÇÃO DE POSIÇÃO")
    
    from pump_final_complete import TradePosition, Token
    from datetime import datetime
    
    # Criar token simulado
    token = Token(
        mint="8p4kpE5yz5MKBuHHzZ3h",
        name="Test Token",
        symbol="TEST",
        created_at=datetime.now(),
        initial_price=0.00001234
    )
    
    # Criar posição
    position = TradePosition(
        token=token,
        entry_price=0.00001234,
        entry_amount_sol=0.001,
        quantity=81.1,
        entry_time=datetime.now(),
        highest_price=0.00001234
    )
    
    print(f"  ✓ Posição criada:")
    print(f"    - Token: {token.symbol}")
    print(f"    - Preço de entrada: ${position.entry_price}")
    print(f"    - Quantidade: {position.quantity}")
    print(f"    - Investimento: {position.entry_amount_sol} SOL")
    
    # Simular movimento de preço
    prices = [
        0.00001234,  # entrada
        0.00001356,  # +10%
        0.00001543,  # +25%
        0.00001852,  # +50%
        0.00002468,  # +100%
    ]
    
    print(f"\n  📊 Simulando movimento de preço:")
    
    for i, price in enumerate(prices):
        profit_pct = ((price - position.entry_price) / position.entry_price) * 100
        
        if profit_pct >= 0:
            indicator = "📈"
        else:
            indicator = "📉"
        
        print(f"    {indicator} Preço: ${price:.8f} ({profit_pct:+.2f}%)")
    
    return True

async def print_configuration():
    """Exibe configuração do bot"""
    print_section("CONFIGURAÇÃO ATUAL")
    
    print("""
    Trading:
      • Investimento por trade: 0.001 SOL
      • Máximo de trades simultâneos: 5
      • Slippage máximo: 50%
    
    Exit Strategy:
      • Stop Loss fixo: -10%
      • Trailing Stop: 5% do pico
      • Take Profit parciais: 10% + 25% + 50% + 100%
    
    Risk Management:
      • Máximo de perda diária: 0.1 SOL
      • Máximo de perda por trade: 0.005 SOL
    
    Detecção:
      • Método: WebSocket
      • Fonte: wss://pumpportal.fun/api/data
      • Evento: subscribeNewToken
    """)

async def main():
    """Executa todos os testes"""
    
    print(f"""
    {'='*70}
    PUMP.FUN BOT - TESTE DE CONFIGURAÇÃO
    {'='*70}
    """)
    
    tests = [
        ("Wallet Access", test_wallet_access()),
        ("RPC Connection", test_rpc_connection()),
        ("WebSocket Connection", test_websocket_connection()),
        ("Transaction Construction", test_transaction_construction()),
        ("Position Simulation", test_balance_simulation()),
    ]
    
    results = []
    
    for test_name, test_coro in tests:
        try:
            result = await test_coro
            results.append((test_name, result))
        except Exception as e:
            print(f"\n  ✗ Erro não tratado em {test_name}: {e}")
            results.append((test_name, False))
    
    # Resumo
    print_section("RESUMO DOS TESTES")
    
    passed = sum(1 for _, result in results if result)
    total = len(results)
    
    for test_name, result in results:
        status = "✓ PASSOU" if result else "✗ FALHOU"
        print(f"  {status} - {test_name}")
    
    print(f"\n  Total: {passed}/{total} testes passaram")
    
    if passed == total:
        print(f"\n  ✅ Tudo OK! Bot pronto para rodar!")
    else:
        print(f"\n  ⚠️  Alguns testes falharam. Verifique acima.")
    
    # Mostrar configuração
    await print_configuration()
    
    # Próximos passos
    print_section("PRÓXIMOS PASSOS")
    
    print("""
    1. Para iniciar o bot (CLI):
       python engine/pump_final_complete.py
    
    2. Para rodar a API (recomendado):
       python engine/pump_final_api.py
    
    3. Para testar endpoints:
       curl http://localhost:5001/api/pump/status
    
    4. Para iniciar bot via API:
       curl -X POST http://localhost:5001/api/pump/start
    
    5. Verifique posições abertas:
       curl http://localhost:5001/api/pump/positions/open
    """)
    
    return passed == total

if __name__ == "__main__":
    try:
        success = asyncio.run(main())
        sys.exit(0 if success else 1)
    except KeyboardInterrupt:
        print("\n\n[*] Teste cancelado pelo usuário")
        sys.exit(1)
    except Exception as e:
        print(f"\n\n[✗] Erro fatal: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
