"""
PUMP.FUN TRADING BOT - VERSÃO OTIMIZADA
Ano: 2025 | Foco: Lucro com proteção de risco

🎯 MELHORIAS IMPLEMENTADAS:
1. Saída inteligente (trailing stop + parcial + break-even)
2. Gestão de risco com semáforo
3. aiohttp com retry automático
4. Priority fee dinâmica
5. Persistência e análise de trades
"""

import asyncio
import json
import ssl
import base58
import sqlite3
import aiohttp
import websockets
from datetime import datetime, timedelta
from collections import defaultdict
from dataclasses import dataclass, asdict
from solana.rpc.api import Client
from solders.keypair import Keypair

# ============================================================================
# CONFIGURAÇÃO
# ============================================================================

RPC_URL = "https://api.mainnet-beta.solana.com"
WALLET_PRIVATE_KEY = "5cWjnYhoXvEAPQudvoDWZsLJztVXeAKzGjNkB1JDj53Crkg71fd4GsrVfgUV5BjfosotHMDZ8XHvGkN3V7QLgT7K"
PUMP_FUN_API_URL = "https://pumpportal.fun/api/trade"
API_KEY = "c5cq8jj7f9k72rhrc9tmeya59xq48juqcx7pavvkb9w42tvja9t6uk2hddtqjgah71t5mkjuctuqjghhdh36wkb69mu7jkbrdn2qjxkcdnq6mxb8e0tpawa75xjmau2d8xh62hku84ykueth6ucvma9tmahtb9cu5avhtem9xj4wnbjewqk8v236n770nuadtbn4e319hkkuf8"

# Parâmetros de Trade
AMOUNT_TO_INVEST = 0.01  # SOL por trade
MIN_SOL_BALANCE = 0.01

# Proteção de Lucro (NOVA)
PROFIT_TARGET = 20  # Meta inicial
TRAILING_STOP_DISTANCE = 5  # Seguir o preço máximo mantendo 5% de margem
BREAK_EVEN_TRIGGER = 5  # Ao atingir 5%, vender 25% e mover stop loss para breakeven
PARTIAL_SELL_LEVELS = [
    (5, 0.25),    # Ao atingir 5%, vender 25%
    (10, 0.25),   # Ao atingir 10%, vender 25%
    (15, 0.25),   # Ao atingir 15%, vender 25%
    (25, 1.0),    # Ao atingir 25%, vender tudo
]
STOP_LOSS_LOSS = 10  # Stop loss fixo por segurança

# Gestão de Risco
MAX_CONCURRENT_TRADES = 5  # Máximo de trades simultâneos
MAX_DAILY_LOSS = 0.5  # SOL - circuit breaker
CIRCUIT_BREAKER_ENABLED = True

# Dados
DB_PATH = "bot_trades.db"

# ============================================================================
# DATACLASSES
# ============================================================================

@dataclass
class TradePosition:
    """Representa uma posição aberta"""
    token: str
    entry_price: float
    quantity: float
    entry_time: datetime
    highest_price: float = None
    sold_quantity: float = 0.0
    sold_for: float = 0.0
    break_even_price: float = None
    stop_loss_price: float = None
    
    def __post_init__(self):
        if self.highest_price is None:
            self.highest_price = self.entry_price


@dataclass
class TradeResult:
    """Resultado final de um trade"""
    token: str
    entry_price: float
    exit_price: float
    entry_time: str
    exit_time: str
    profit_percent: float
    profit_sol: float
    duration_seconds: int


# ============================================================================
# DATABASE
# ============================================================================

class TradeDatabase:
    """Persistência de trades em SQLite"""
    
    def __init__(self, db_path):
        self.db_path = db_path
        self.init_db()
    
    def init_db(self):
        """Cria tabelas se não existirem"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS trades (
                id INTEGER PRIMARY KEY,
                token TEXT,
                entry_price REAL,
                exit_price REAL,
                entry_time TEXT,
                exit_time TEXT,
                profit_percent REAL,
                profit_sol REAL,
                duration_seconds INTEGER,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        conn.commit()
        conn.close()
    
    def save_trade(self, result: TradeResult):
        """Salva um trade finalizado"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT INTO trades 
            (token, entry_price, exit_price, entry_time, exit_time, 
             profit_percent, profit_sol, duration_seconds)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            result.token,
            result.entry_price,
            result.exit_price,
            result.entry_time,
            result.exit_time,
            result.profit_percent,
            result.profit_sol,
            result.duration_seconds
        ))
        
        conn.commit()
        conn.close()
    
    def get_statistics(self):
        """Calcula estatísticas de desempenho"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("SELECT COUNT(*) FROM trades")
        total_trades = cursor.fetchone()[0]
        
        cursor.execute("SELECT COUNT(*) FROM trades WHERE profit_percent > 0")
        winning_trades = cursor.fetchone()[0]
        
        cursor.execute("SELECT SUM(profit_sol) FROM trades")
        total_profit = cursor.fetchone()[0] or 0
        
        cursor.execute("SELECT AVG(profit_percent) FROM trades WHERE profit_percent > 0")
        avg_win = cursor.fetchone()[0] or 0
        
        cursor.execute("SELECT AVG(profit_percent) FROM trades WHERE profit_percent < 0")
        avg_loss = cursor.fetchone()[0] or 0
        
        cursor.execute("SELECT AVG(duration_seconds) FROM trades")
        avg_duration = cursor.fetchone()[0] or 0
        
        conn.close()
        
        winrate = (winning_trades / total_trades * 100) if total_trades > 0 else 0
        ev = avg_win * (winrate / 100) + avg_loss * ((100 - winrate) / 100)
        
        return {
            "total_trades": total_trades,
            "winning_trades": winning_trades,
            "losing_trades": total_trades - winning_trades,
            "winrate_percent": winrate,
            "total_profit_sol": total_profit,
            "avg_win_percent": avg_win,
            "avg_loss_percent": avg_loss,
            "expected_value": ev,
            "avg_duration_seconds": int(avg_duration)
        }


# ============================================================================
# HTTP CLIENT COM RETRY
# ============================================================================

class RobustHTTPClient:
    """Cliente HTTP com retry automático e timeout"""
    
    def __init__(self, max_retries=3, timeout=10):
        self.max_retries = max_retries
        self.timeout = timeout
    
    async def post(self, url, json_data=None, headers=None):
        """POST com retry automático"""
        for attempt in range(self.max_retries):
            try:
                async with aiohttp.ClientSession() as session:
                    async with session.post(
                        url,
                        json=json_data,
                        headers=headers,
                        timeout=aiohttp.ClientTimeout(total=self.timeout)
                    ) as response:
                        return await response.json()
            except (aiohttp.ClientError, asyncio.TimeoutError) as e:
                if attempt == self.max_retries - 1:
                    print(f"❌ HTTP POST falhou após {self.max_retries} tentativas: {e}")
                    return None
                await asyncio.sleep(0.5 * (attempt + 1))  # Backoff exponencial


# ============================================================================
# BOT OTIMIZADO
# ============================================================================

class OptimizedTradingBot:
    """Bot com proteção de lucro robusta e gestão de risco"""
    
    def __init__(self):
        self.client = Client(RPC_URL)
        self.wallet = Keypair.from_bytes(base58.b58decode(WALLET_PRIVATE_KEY))
        self.http_client = RobustHTTPClient()
        self.db = TradeDatabase(DB_PATH)
        
        # Estado
        self.running = False
        self.active_positions = {}  # token -> TradePosition
        self.trade_semaphore = asyncio.Semaphore(MAX_CONCURRENT_TRADES)
        self.daily_loss = 0.0
        self.last_reset_date = datetime.now().date()
        
        # SSL
        self.ssl_context = ssl.create_default_context()
        self.ssl_context.check_hostname = False
        self.ssl_context.verify_mode = ssl.CERT_NONE
    
    def get_balance(self):
        """Obtém saldo da carteira"""
        try:
            balance_response = self.client.get_balance(self.wallet.pubkey())
            return balance_response.value / 1e9
        except Exception as e:
            print(f"❌ Erro ao obter saldo: {e}")
            return 0.0
    
    async def buy_token(self, token: str, amount_sol: float, slippage: int = 10) -> float:
        """Compra token com priority fee dinâmica (OTIMIZADO)"""
        # Priority fee dinâmica: começa baixo, aumenta se necessário
        priority_fees = [0.001, 0.005, 0.01, 0.02]  # SOL
        
        for priority_fee in priority_fees:
            payload = {
                "action": "buy",
                "mint": token,
                "amount": amount_sol,
                "denominatedInSol": "true",
                "slippage": slippage,
                "priorityFee": priority_fee,
                "pool": "pump"
            }
            
            headers = {"Content-Type": "application/json"}
            url = f"{PUMP_FUN_API_URL}?api-key={API_KEY}"
            
            result = await self.http_client.post(url, payload, headers)
            
            if result:
                price = result.get("price", amount_sol)
                print(f"✅ COMPRA: {token} a {price:.8f} SOL (fee: {priority_fee})")
                return price
        
        print(f"❌ Falha ao comprar {token}")
        return None
    
    async def sell_token(self, token: str, percentage: float = 100.0) -> float:
        """Vende token (OTIMIZADO)"""
        payload = {
            "action": "sell",
            "mint": token,
            "amount": f"{percentage}%",
            "denominatedInSol": "false",
            "slippage": 10,
            "priorityFee": 0.01,
            "pool": "pump"
        }
        
        headers = {"Content-Type": "application/json"}
        url = f"{PUMP_FUN_API_URL}?api-key={API_KEY}"
        
        result = await self.http_client.post(url, payload, headers)
        
        if result:
            price = result.get("price", 0)
            print(f"✅ VENDA: {token} a {price:.8f} SOL ({percentage:.0f}%)")
            return price
        
        print(f"❌ Falha ao vender {token}")
        return None
    
    async def monitor_and_exit(self, token: str):
        """
        SAÍDA INTELIGENTE - Principal novidade
        Implements trailing stop, partial exits, e break-even
        """
        position = self.active_positions[token]
        uri = "wss://pumpportal.fun/api/data"
        
        try:
            async with websockets.connect(uri, ssl=self.ssl_context) as ws:
                await ws.send(json.dumps({
                    "method": "subscribeTokenTrade",
                    "params": {"mints": [token]}
                }))
                
                print(f"🔔 Monitorando {token} entrada: {position.entry_price:.8f} SOL")
                
                async for message in ws:
                    if not self.running:
                        break
                    
                    try:
                        data = json.loads(message)
                        if "price" not in data:
                            continue
                        
                        current_price = float(data["price"])
                        profit_percent = ((current_price - position.entry_price) / position.entry_price) * 100
                        
                        # Atualiza maior preço visto
                        if current_price > position.highest_price:
                            position.highest_price = current_price
                        
                        print(f"📊 {token}: {current_price:.8f} SOL | Lucro: {profit_percent:.2f}%")
                        
                        # 1. SAÍDA PARCIAL (nos níveis predefinidos)
                        for level, pct in PARTIAL_SELL_LEVELS:
                            if (profit_percent >= level and 
                                position.sold_quantity < (level / PARTIAL_SELL_LEVELS[-1][0]) * position.quantity):
                                
                                sell_qty = position.quantity * pct
                                sell_price = await self.sell_token(token, pct * 100)
                                
                                if sell_price:
                                    position.sold_quantity += sell_qty
                                    position.sold_for += sell_qty * sell_price
                                    print(f"💰 VENDA PARCIAL: {pct*100:.0f}% ao atingir {level}% lucro")
                        
                        # 2. BREAK-EVEN AUTOMÁTICO
                        if (profit_percent >= BREAK_EVEN_TRIGGER and 
                            position.break_even_price is None):
                            
                            position.break_even_price = position.entry_price
                            position.stop_loss_price = position.entry_price * 1.01  # 1% acima do breakeven
                            print(f"🛡️ BREAK-EVEN ATIVADO: Stop loss agora em {position.stop_loss_price:.8f}")
                        
                        # 3. TRAILING STOP (após atingir alvo inicial)
                        if (profit_percent >= (PROFIT_TARGET - TRAILING_STOP_DISTANCE) and
                            position.break_even_price is not None):
                            
                            trailing_stop = position.highest_price * (1 - TRAILING_STOP_DISTANCE / 100)
                            position.stop_loss_price = max(position.stop_loss_price, trailing_stop)
                            
                            if current_price < position.stop_loss_price:
                                sell_price = await self.sell_token(token, 100)
                                if sell_price:
                                    await self._finalize_trade(token, sell_price)
                                break
                        
                        # 4. STOP LOSS FIXO (por segurança)
                        if profit_percent <= -STOP_LOSS_LOSS:
                            print(f"⛔ STOP LOSS ACIONADO: {profit_percent:.2f}%")
                            sell_price = await self.sell_token(token, 100)
                            if sell_price:
                                await self._finalize_trade(token, sell_price)
                            break
                        
                        # 5. TAKE PROFIT OBRIGATÓRIO
                        if profit_percent >= (PROFIT_TARGET + 10):  # Extra margin
                            print(f"🚀 TAKE PROFIT OBRIGATÓRIO: {profit_percent:.2f}%")
                            sell_price = await self.sell_token(token, 100)
                            if sell_price:
                                await self._finalize_trade(token, sell_price)
                            break
                        
                    except json.JSONDecodeError:
                        pass
                    except Exception as e:
                        print(f"❌ Erro no monitoramento: {e}")
                    
                    await asyncio.sleep(0.5)
        
        except Exception as e:
            print(f"❌ Erro na conexão WebSocket: {e}")
    
    async def _finalize_trade(self, token: str, exit_price: float):
        """Finaliza um trade e salva no banco de dados"""
        if token not in self.active_positions:
            return
        
        position = self.active_positions[token]
        duration = (datetime.now() - position.entry_time).total_seconds()
        profit_percent = ((exit_price - position.entry_price) / position.entry_price) * 100
        profit_sol = (exit_price - position.entry_price) * position.quantity
        
        result = TradeResult(
            token=token,
            entry_price=position.entry_price,
            exit_price=exit_price,
            entry_time=position.entry_time.isoformat(),
            exit_time=datetime.now().isoformat(),
            profit_percent=profit_percent,
            profit_sol=profit_sol,
            duration_seconds=int(duration)
        )
        
        self.db.save_trade(result)
        
        # Atualiza circuit breaker
        if profit_percent < 0:
            self.daily_loss += abs(profit_sol)
        
        del self.active_positions[token]
        print(f"📈 TRADE FINALIZADO: {token} | Lucro: {profit_percent:.2f}% | SOL: {profit_sol:.6f}")
    
    async def attempt_purchase(self, token: str):
        """Tenta comprar token com gestão de risco"""
        balance = self.get_balance()
        
        # Check circuit breaker
        if CIRCUIT_BREAKER_ENABLED and self.daily_loss > MAX_DAILY_LOSS:
            print(f"🚨 CIRCUIT BREAKER: Perda diária de {self.daily_loss:.6f} SOL > limite de {MAX_DAILY_LOSS}")
            return
        
        if balance < MIN_SOL_BALANCE:
            print(f"❌ Saldo insuficiente: {balance:.6f} SOL")
            return
        
        async with self.trade_semaphore:  # Limita trades simultâneos
            if token in self.active_positions:
                print(f"⚠️ Token {token} já está em posição aberta")
                return
            
            buy_price = await self.buy_token(token, AMOUNT_TO_INVEST)
            
            if buy_price:
                position = TradePosition(
                    token=token,
                    entry_price=buy_price,
                    quantity=AMOUNT_TO_INVEST / buy_price,
                    entry_time=datetime.now()
                )
                self.active_positions[token] = position
                
                # Inicia monitoramento assíncrono
                asyncio.create_task(self.monitor_and_exit(token))
    
    async def subscribe_to_tokens(self):
        """Detecta tokens e tenta comprar"""
        uri = "wss://pumpportal.fun/api/data"
        
        try:
            async with websockets.connect(uri, ssl=self.ssl_context) as ws:
                await ws.send(json.dumps({"method": "subscribeNewToken"}))
                print("🔍 Aguardando novos tokens...")
                
                async for message in ws:
                    if not self.running:
                        break
                    
                    try:
                        data = json.loads(message)
                        if "mint" in data:
                            token = data["mint"]
                            print(f"🆕 Novo token: {token}")
                            await self.attempt_purchase(token)
                    except json.JSONDecodeError:
                        pass
        
        except Exception as e:
            print(f"❌ Erro na subscrição: {e}")
    
    async def start(self):
        """Inicia o bot"""
        self.running = True
        print("🚀 BOT INICIADO - Versão Otimizada")
        print(f"📊 Configuração:")
        print(f"   - Entrada: {AMOUNT_TO_INVEST} SOL")
        print(f"   - Saída Parcial: {PARTIAL_SELL_LEVELS}")
        print(f"   - Trailing Stop: {TRAILING_STOP_DISTANCE}%")
        print(f"   - Max Simultâneos: {MAX_CONCURRENT_TRADES}")
        
        await self.subscribe_to_tokens()
    
    async def stop(self):
        """Para o bot"""
        self.running = False
        print("⛔ BOT PARADO")
        
        # Exibe estatísticas
        stats = self.db.get_statistics()
        print("\n📈 ESTATÍSTICAS:")
        for k, v in stats.items():
            print(f"   {k}: {v:.2f}" if isinstance(v, float) else f"   {k}: {v}")
    
    def get_state(self):
        """Retorna estado atual para dashboard"""
        stats = self.db.get_statistics()
        return {
            "running": self.running,
            "balance": self.get_balance(),
            "active_trades": len(self.active_positions),
            "active_positions": {
                token: asdict(pos) for token, pos in self.active_positions.items()
            },
            "daily_loss": self.daily_loss,
            "statistics": stats
        }


# ============================================================================
# MAIN
# ============================================================================

if __name__ == "__main__":
    bot = OptimizedTradingBot()
    bot.get_state()
