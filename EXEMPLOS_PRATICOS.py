#!/usr/bin/env python3
"""
EXEMPLOS PRÁTICOS: Como usar o novo bot com execução real
"""

# ============================================
# EXEMPLO 1: Executar bot diretamente
# ============================================

# arquivo: run_bot_real.py

import asyncio
from engine.pump_bot_realexecution import RealExecutionBot

async def example_1():
    """Exemplo 1: Iniciar bot e deixar detectar tokens"""
    
    bot = RealExecutionBot()
    
    # Mostrar saldo inicial
    balance = bot.get_balance()
    print(f"Saldo inicial: {balance:.6f} SOL")
    
    # Iniciar bot (vai detectar tokens a cada 5 segundos e fazer trades)
    await bot.start()

# Rodar:
# python -c "import asyncio, run_bot_real; asyncio.run(run_bot_real.example_1())"

# ============================================
# EXEMPLO 2: Executar trade específico
# ============================================

async def example_2():
    """Exemplo 2: Execute um trade em um token específico"""
    
    bot = RealExecutionBot()
    
    # Token que você quer comprar
    token_mint = "5cWjnYhoXvEAPQudvoDWZsLJztVXeAKzGjNkB1JDj53Crkg"
    
    # Executar trade
    result = await bot.execute_trade(token_mint)
    
    if result.success:
        print(f"✅ Trade executado!")
        print(f"   TX Hash: {result.tx_hash}")
        print(f"   Verifique em: https://solscan.io/tx/{result.tx_hash}")
    else:
        print(f"❌ Trade falhou: {result.error}")

# ============================================
# EXEMPLO 3: Usar via Flask API
# ============================================

"""
# arquivo: client.py

import requests
import json

BASE_URL = "http://localhost:5001"

# Exemplo 3A: Verificar saldo
def check_balance():
    response = requests.get(f"{BASE_URL}/api/bot/balance")
    data = response.json()
    print(f"Saldo: {data['balance_sol']:.6f} SOL")
    return data

# Exemplo 3B: Testar com pequena transferência
def test_trade():
    response = requests.post(f"{BASE_URL}/api/bot/trade-test")
    data = response.json()
    
    if data['success']:
        print(f"✅ Teste executado!")
        print(f"   TX: {data['tx_hash']}")
        print(f"   Saldo antes: {data['balance_before']}")
        print(f"   Saldo depois: {data['balance_after']}")
    else:
        print(f"❌ Teste falhou: {data['error']}")
    
    return data

# Exemplo 3C: Executar trade real
def execute_trade(token):
    payload = {"token": token}
    response = requests.post(
        f"{BASE_URL}/api/bot/trade",
        json=payload
    )
    data = response.json()
    
    if data['success']:
        print(f"✅ Trade executado!")
        print(f"   Token: {token}")
        print(f"   TX: {data['tx_hash']}")
        print(f"   Saldo: {data['balance_after']:.6f} SOL")
    else:
        print(f"❌ Trade falhou: {data['error']}")
    
    return data

# Uso:
if __name__ == "__main__":
    print("=== Teste 1: Verificar saldo ===")
    check_balance()
    
    print("\n=== Teste 2: Trade de teste (seguro) ===")
    test_trade()
    
    print("\n=== Teste 3: Trade real ===")
    execute_trade("pump_token_mint_aqui")
"""

# ============================================
# EXEMPLO 4: Monitorar múltiplos trades
# ============================================

async def example_4():
    """Exemplo 4: Execute múltiplos trades e acompanhe"""
    
    bot = RealExecutionBot()
    
    tokens = [
        "pump_token_1",
        "pump_token_2",
        "pump_token_3",
    ]
    
    results = []
    
    for token in tokens:
        balance_before = bot.get_balance()
        
        print(f"\n[{len(results)+1}/{len(tokens)}] Executando trade para {token}...")
        
        result = await bot.execute_trade(token)
        results.append(result)
        
        if result.success:
            balance_after = bot.get_balance()
            invested = balance_before - balance_after
            print(f"  ✅ Investido: {invested:.6f} SOL")
            print(f"  📊 TX: {result.tx_hash}")
        else:
            print(f"  ❌ Erro: {result.error}")
            break  # Para se falhar
    
    # Resumo
    print(f"\n{'='*70}")
    print(f"RESUMO")
    print(f"{'='*70}")
    print(f"Total de trades: {len(results)}")
    print(f"Sucesso: {sum(1 for r in results if r.success)}")
    print(f"Falhas: {sum(1 for r in results if not r.success)}")
    print(f"Saldo final: {bot.get_balance():.6f} SOL")

# ============================================
# EXEMPLO 5: Com tratamento de erros
# ============================================

async def example_5():
    """Exemplo 5: Trade com tratamento robusto de erros"""
    
    bot = RealExecutionBot()
    
    token = "pump_token_mint"
    
    try:
        # Verificar saldo primeiro
        balance = bot.get_balance()
        
        if balance < 0.01:
            print(f"❌ Saldo insuficiente!")
            print(f"   Você tem: {balance:.6f} SOL")
            print(f"   Necessário: 0.01 SOL")
            return
        
        print(f"✅ Saldo OK: {balance:.6f} SOL")
        
        # Executar trade
        print(f"Executando trade para {token}...")
        result = await bot.execute_trade(token)
        
        if result.success:
            print(f"✅ Trade bem-sucedido!")
            print(f"   TX: {result.tx_hash}")
            print(f"   Link: https://solscan.io/tx/{result.tx_hash}")
        else:
            print(f"❌ Trade falhou: {result.error}")
    
    except Exception as e:
        print(f"❌ Erro: {e}")
        import traceback
        traceback.print_exc()

# ============================================
# EXEMPLO 6: Usar como módulo importado
# ============================================

class MyTradingBot:
    """Seu próprio bot usando pump_bot_realexecution como base"""
    
    def __init__(self):
        self.bot = RealExecutionBot()
        self.trades = []
    
    async def scan_and_trade(self, tokens):
        """Escaneia tokens e executa trades"""
        
        for token in tokens:
            # Suponha que você tenha lógica de seleção aqui
            
            if self.should_trade(token):
                result = await self.bot.execute_trade(token)
                
                self.trades.append({
                    "token": token,
                    "result": result,
                    "timestamp": datetime.now()
                })
                
                if result.success:
                    await self.on_trade_success(token, result)
                else:
                    await self.on_trade_failed(token, result)
    
    def should_trade(self, token):
        """Sua lógica de seleção"""
        # Exemplo: trade se token tem liquidez > 1000 SOL
        return True  # Placeholder
    
    async def on_trade_success(self, token, result):
        """Callback quando trade bem-sucedido"""
        print(f"[CALLBACK] Trade bem-sucedido: {token}")
    
    async def on_trade_failed(self, token, result):
        """Callback quando trade falha"""
        print(f"[CALLBACK] Trade falhou: {token} - {result.error}")
    
    def get_stats(self):
        """Retorna estatísticas"""
        successful = sum(1 for t in self.trades if t['result'].success)
        failed = len(self.trades) - successful
        
        return {
            "total": len(self.trades),
            "successful": successful,
            "failed": failed,
            "success_rate": (successful / len(self.trades)) * 100 if self.trades else 0
        }

# Uso:
async def example_6():
    my_bot = MyTradingBot()
    
    tokens = ["token1", "token2", "token3"]
    await my_bot.scan_and_trade(tokens)
    
    stats = my_bot.get_stats()
    print(f"Stats: {stats}")

# ============================================
# EXEMPLO 7: Via curl (sem Python)
# ============================================

"""
# Inicie o servidor Flask primeiro:
# python engine/bot_integration_real.py

# Teste 1: Verificar saldo
curl http://localhost:5001/api/bot/balance

# Teste 2: Executar trade de teste
curl -X POST http://localhost:5001/api/bot/trade-test

# Teste 3: Executar trade real
curl -X POST http://localhost:5001/api/bot/trade \\
  -H "Content-Type: application/json" \\
  -d '{"token": "pump_abc123xyz"}'

# Teste 4: Verificar status
curl http://localhost:5001/api/bot/status

# Teste 5: Iniciar bot
curl -X POST http://localhost:5001/api/bot/start

# Teste 6: Parar bot
curl -X POST http://localhost:5001/api/bot/stop

# Teste 7: Ver histórico
curl http://localhost:5001/api/bot/trades/history
"""

# ============================================
# EXEMPLO 8: Integração com banco de dados
# ============================================

"""
# arquivo: bot_with_db.py

import sqlite3
from datetime import datetime

class BotWithDatabase:
    def __init__(self, db_path="trades.db"):
        self.bot = RealExecutionBot()
        self.db = sqlite3.connect(db_path)
        self.setup_db()
    
    def setup_db(self):
        cursor = self.db.cursor()
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS trades (
                id INTEGER PRIMARY KEY,
                token TEXT,
                tx_hash TEXT,
                amount_sol REAL,
                success BOOLEAN,
                error TEXT,
                timestamp DATETIME,
                balance_before REAL,
                balance_after REAL
            )
        ''')
        self.db.commit()
    
    async def execute_and_log_trade(self, token):
        balance_before = self.bot.get_balance()
        
        result = await self.bot.execute_trade(token)
        
        balance_after = self.bot.get_balance()
        
        # Salva no banco de dados
        cursor = self.db.cursor()
        cursor.execute('''
            INSERT INTO trades (
                token, tx_hash, amount_sol, success, 
                error, timestamp, balance_before, balance_after
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            token,
            result.tx_hash,
            0.01,
            result.success,
            result.error,
            datetime.now(),
            balance_before,
            balance_after
        ))
        self.db.commit()
        
        return result
    
    def get_statistics(self):
        cursor = self.db.cursor()
        cursor.execute('''
            SELECT 
                COUNT(*) as total,
                SUM(CASE WHEN success THEN 1 ELSE 0 END) as successful,
                SUM(CASE WHEN success THEN 0 ELSE 1 END) as failed,
                SUM(amount_sol) as total_invested
            FROM trades
        ''')
        return cursor.fetchone()
"""

# ============================================
# MAIN - Rodar um exemplo
# ============================================

if __name__ == "__main__":
    import asyncio
    from datetime import datetime
    
    print("="*70)
    print("EXEMPLOS PRÁTICOS: Bot Real Execution")
    print("="*70)
    print("\nEscolha um exemplo para rodar:")
    print("1. Iniciar bot (detecta tokens continuamente)")
    print("2. Executar trade em token específico")
    print("3. Usar via Flask API (requer servidor rodando)")
    print("4. Monitorar múltiplos trades")
    print("5. Trade com tratamento de erros")
    print("6. Usar como módulo importado")
    print("7. Via curl (HTTP)")
    print("8. Com banco de dados")
    
    choice = input("\nQual exemplo? (1-8): ").strip()
    
    if choice == "1":
        asyncio.run(example_1())
    elif choice == "2":
        asyncio.run(example_2())
    elif choice == "4":
        asyncio.run(example_4())
    elif choice == "5":
        asyncio.run(example_5())
    elif choice == "6":
        asyncio.run(example_6())
    else:
        print("Digite um número válido")
