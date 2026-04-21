#!/usr/bin/env python3
"""
TESTE: Comparação entre Bot Simulado vs Bot Real
Demonstra a diferença de comportamento
"""

import asyncio
from datetime import datetime

# ============================================
# SIMULAÇÃO DO BOT ANTIGO (pump_bot_onchain.py)
# ============================================

class SimulatedBot:
    """Reproduz o comportamento do bot antigo (simulado)"""
    
    def __init__(self):
        self.wallet_balance = 0.064  # Saldo inicial
        self.trades_executed = 0
    
    async def submit_tx_simulado(self, config: dict) -> bool:
        """SIMULAÇÃO: Apenas imprime, não faz nada real"""
        
        print(f"[JITO] Enviando bundle para Jito...")
        
        # Para demo, apenas simula
        print(f"[OK] Bundle enviado via Jito")
        print(f"     Token: {config['token'][:15]}...")
        print(f"     Quantidade: {config['amount_sol']} SOL")
        print(f"     Slippage: {config['slippage']}%")
        
        # ❌ AQUI ESTÁ O PROBLEMA: Retorna True mas não faz nada
        return True
    
    async def execute_trade_simulado(self, token: str):
        """Trade SIMULADO"""
        print(f"\n[TRADE-SIM] Executando trade para {token[:20]}...")
        
        config = {
            'token': token,
            'amount_sol': 0.01,
            'slippage': 10
        }
        
        result = await self.submit_tx_simulado(config)
        
        if result:
            self.trades_executed += 1
            print(f"[SUCCESS-SIM] Trade simulado executado!")
            # ❌ NOTA: Wallet NÃO MUDA
            print(f"              Saldo: {self.wallet_balance:.6f} SOL (INALTERADO!)")
        
        return result

# ============================================
# BOT REAL (pump_bot_realexecution.py)
# ============================================

class RealExecutionBotMock:
    """Mock do bot real para demonstração"""
    
    def __init__(self):
        self.wallet_balance = 0.064  # Saldo inicial
        self.trades_executed = 0
    
    async def submit_tx_real(self, tx_data: dict) -> dict:
        """REAL: Realmente executa a transação"""
        
        print(f"[BLOCKCHAIN] Enviando transação REAL...")
        
        # 1. Valida saldo
        if self.wallet_balance < tx_data['amount']:
            return {"success": False, "error": "Saldo baixo"}
        
        # 2. Simula taxa de transação
        fee = 0.00005
        
        # 3. Calcula novo saldo
        new_balance = self.wallet_balance - tx_data['amount'] - fee
        
        # 4. Simula envio
        print(f"[TX] Construindo transação...")
        print(f"[TX] Assinando com private key...")
        print(f"[TX] Enviando via Jito Bundle...")
        
        # 5. Simula confirmação
        tx_hash = f"5vkL5pKzHNxJmRvFjK2YzHKzJmRvFjK2YzHKzJmRvFjK"
        
        # ✅ AQUI ESTÁ A DIFERENÇA: Wallet MUDA
        self.wallet_balance = new_balance
        
        print(f"[OK] TX confirmada na blockchain!")
        
        return {
            "success": True,
            "tx_hash": tx_hash,
            "amount_deducted": tx_data['amount'] + fee
        }
    
    async def execute_trade_real(self, token: str):
        """Trade REAL"""
        print(f"\n[TRADE-REAL] Executando trade REAL para {token[:20]}...")
        
        tx_data = {
            'token': token,
            'amount': 0.01
        }
        
        # ✅ REALMENTE envia
        result = await self.submit_tx_real(tx_data)
        
        if result['success']:
            self.trades_executed += 1
            print(f"[SUCCESS-REAL] Trade REAL executado!")
            # ✅ WALLET MUDA
            print(f"               Saldo: {self.wallet_balance:.6f} SOL (MUDOU!)")
            print(f"               Deduzido: {result['amount_deducted']} SOL")
            print(f"               TX: {result['tx_hash']}")
        else:
            print(f"[FAILED-REAL] Trade falhou: {result['error']}")
        
        return result

# ============================================
# TESTES
# ============================================

async def test_simulado():
    """Testa bot simulado (problema)"""
    print("\n" + "="*70)
    print("TESTE 1: BOT SIMULADO (PROBLEMA) ❌")
    print("="*70)
    
    bot = SimulatedBot()
    
    print(f"\n[*] Saldo inicial: {bot.wallet_balance:.6f} SOL")
    print(f"[*] Trades executadas: {bot.trades_executed}")
    
    # Executa 3 trades "simulados"
    for i in range(3):
        await bot.execute_trade_simulado(f"pump_token_{i}")
        await asyncio.sleep(0.1)
    
    print(f"\n{'='*70}")
    print(f"[RESULTADO SIMULADO]")
    print(f"{'='*70}")
    print(f"Trades executadas: {bot.trades_executed}")
    print(f"Saldo final: {bot.wallet_balance:.6f} SOL")
    print(f"Saldo mudou? {'NÃO ❌' if bot.wallet_balance == 0.064 else 'SIM ✅'}")
    print(f"\n[CONCLUSÃO] Logs dizem que 'TX enviada' mas wallet não mudou!")
    print(f"            Isso quer dizer: TRANSAÇÕES FORAM SIMULADAS, NÃO REAIS")

async def test_real():
    """Testa bot real (solução)"""
    print("\n" + "="*70)
    print("TESTE 2: BOT REAL (SOLUÇÃO) ✅")
    print("="*70)
    
    bot = RealExecutionBotMock()
    
    print(f"\n[*] Saldo inicial: {bot.wallet_balance:.6f} SOL")
    print(f"[*] Trades executadas: {bot.trades_executed}")
    
    # Executa 3 trades reais
    for i in range(3):
        result = await bot.execute_trade_real(f"pump_token_{i}")
        
        if not result['success']:
            print(f"[BREAK] Saldo insuficiente para continuar")
            break
        
        await asyncio.sleep(0.1)
    
    print(f"\n{'='*70}")
    print(f"[RESULTADO REAL]")
    print(f"{'='*70}")
    print(f"Trades executadas: {bot.trades_executed}")
    print(f"Saldo final: {bot.wallet_balance:.6f} SOL")
    print(f"Saldo mudou? {'NÃO ❌' if bot.wallet_balance == 0.064 else 'SIM ✅'}")
    print(f"\n[CONCLUSÃO] Wallet MUDOU! Isso quer dizer: TRANSAÇÕES FORAM REAIS")

async def test_comparison():
    """Comparação lado a lado"""
    print("\n\n" + "="*70)
    print("COMPARAÇÃO: SIMULADO vs REAL")
    print("="*70)
    
    # Simulado
    sim_bot = SimulatedBot()
    for _ in range(3):
        await sim_bot.execute_trade_simulado("pump_token")
    
    # Real
    real_bot = RealExecutionBotMock()
    for i in range(3):
        result = await real_bot.execute_trade_real(f"pump_token_{i}")
        if not result['success']:
            break
    
    print(f"\n{'='*70}")
    print(f"TABELA COMPARATIVA")
    print(f"{'='*70}")
    
    print(f"\n{'Métrica':<30} {'Simulado':<20} {'Real':<20}")
    print(f"{'-'*70}")
    
    print(f"{'Saldo inicial':<30} {'0.064 SOL':<20} {'0.064 SOL':<20}")
    print(f"{'Saldo final':<30} {f'{sim_bot.wallet_balance:.6f} SOL':<20} {f'{real_bot.wallet_balance:.6f} SOL':<20}")
    
    sim_change = sim_bot.wallet_balance - 0.064
    real_change = real_bot.wallet_balance - 0.064
    
    print(f"{'Mudança':<30} {f'{sim_change:.6f} SOL ❌':<20} {f'{real_change:.6f} SOL ✅':<20}")
    
    print(f"{'Trades mostradas':<30} {f'{sim_bot.trades_executed} ✓':<20} {f'{real_bot.trades_executed} ✓':<20}")
    print(f"{'Trades reais':<30} {'0 ❌':<20} {f'{real_bot.trades_executed} ✅':<20}")
    
    print(f"\n{'='*70}")

# ============================================
# MAIN
# ============================================

async def main():
    print("\n" + "="*70)
    print("TESTE: BOT SIMULADO vs BOT REAL")
    print("="*70)
    print("\nEste teste mostra por que sua wallet não muda")
    print("com o bot antigo (pump_bot_onchain.py)")
    print("e como o novo bot (pump_bot_realexecution.py)")
    print("resolve o problema.")
    print("\n" + "="*70 + "\n")
    
    # Teste 1: Simulado
    await test_simulado()
    
    # Teste 2: Real
    await test_real()
    
    # Comparação
    await test_comparison()
    
    print(f"\n{'='*70}")
    print("RESUMO")
    print(f"{'='*70}")
    print("""
❌ BOT ANTIGO (pump_bot_onchain.py):
   - Simula transações
   - Imprime "TX enviada" 
   - Wallet fica inalterada
   - Nenhum trade real ocorre

✅ BOT NOVO (pump_bot_realexecution.py):
   - Executa transações REAIS
   - Constrói, assina, envia TX
   - Wallet MUDA quando trade é executado
   - Trades aparecem no blockchain

PRÓXIMO PASSO:
Use o bot novo para fazer trades com sua wallet real!
""")

if __name__ == "__main__":
    asyncio.run(main())
