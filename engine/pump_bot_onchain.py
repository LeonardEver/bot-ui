#!/usr/bin/env python3
"""
Pump.fun on-chain bot with real buy/sell execution, candidate scoring, and risk controls.
"""

import asyncio
import json
import os
import sqlite3
import ssl
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime
from typing import Deque, Dict, List, Optional, Tuple

import aiohttp
import requests
import websockets
from solana.rpc.api import Client
from solders.keypair import Keypair
from solders.pubkey import Pubkey
from solders.transaction import VersionedTransaction
from env_loader import load_local_env
from direct_rpc_executor import DirectRpcTransactionExecutor

load_local_env(os.path.dirname(__file__))

# ============================================
# CONFIGURATION
# ============================================

RPC_URL = os.getenv("SOLANA_RPC_URL", "https://api.mainnet-beta.solana.com")
PUMP_WS_URL = "wss://pumpportal.fun/api/data"
PUMP_TRADE_LOCAL_URL = "https://pumpportal.fun/api/trade-local"
DB_PATH = os.getenv("BOT_DB_PATH", os.path.join(os.path.dirname(__file__), "..", "src", "bot_trades.db"))

WALLET_PRIVATE_KEY = os.getenv("WALLET_PRIVATE_KEY")
PUMP_FUN_PROGRAM = Pubkey.from_string(os.getenv("PUMP_PROGRAM", "6EF8rQNWhJcu7jmxgXMjFycKoLvDr6AEgnxKFXgF5FAq"))
RAYDIUM_PROGRAM = Pubkey.from_string(os.getenv("RAYDIUM_PROGRAM", "675kPX9MHTjS2zt1qfr1NYHuzeLXfQM9H24wFSUt1Mp"))

AMOUNT_TO_INVEST = float(os.getenv("AMOUNT_TO_INVEST_SOL", "0.001"))
SLIPPAGE_PERCENT = int(os.getenv("SLIPPAGE_PERCENT", "15"))
PRIORITY_FEE_SOL = float(os.getenv("PRIORITY_FEE_SOL", "0.00005"))
TRADE_POOL = os.getenv("TRADE_POOL", "auto")
PAPER_TRADING = os.getenv("PAPER_TRADING", "false").lower() in ("1", "true", "yes", "on")

TAKE_PROFIT_PERCENT = float(os.getenv("TAKE_PROFIT_PERCENT", "20"))
TRAILING_STOP_PERCENT = float(os.getenv("TRAILING_STOP_PERCENT", "5"))
STOP_LOSS_PERCENT = float(os.getenv("STOP_LOSS_PERCENT", "10"))

MAX_CONCURRENT_TRADES = int(os.getenv("MAX_CONCURRENT_TRADES", "5"))
MAX_DAILY_LOSS = float(os.getenv("MAX_DAILY_LOSS_SOL", "0.1"))
SEND_TX_MAX_RETRIES = int(os.getenv("SEND_TX_MAX_RETRIES", "3"))

MIN_SCORE_TO_BUY = float(os.getenv("MIN_SCORE_TO_BUY", "67"))
MIN_OBSERVATION_SECONDS = float(os.getenv("MIN_OBSERVATION_SECONDS", "6"))
MAX_CANDIDATE_AGE_SECONDS = float(os.getenv("MAX_CANDIDATE_AGE_SECONDS", "45"))
STALE_POSITION_TIMEOUT_SECONDS = float(os.getenv("STALE_POSITION_TIMEOUT_SECONDS", "35"))
RECENT_WINDOW_SECONDS = float(os.getenv("RECENT_WINDOW_SECONDS", "8"))

MIN_LIQUIDITY_SOL = float(os.getenv("MIN_LIQUIDITY_SOL", "0.8"))
MIN_RECENT_TRADES = int(os.getenv("MIN_RECENT_TRADES", "4"))
MIN_UNIQUE_BUYERS = int(os.getenv("MIN_UNIQUE_BUYERS", "3"))
MIN_RECENT_VOLUME_SOL = float(os.getenv("MIN_RECENT_VOLUME_SOL", "0.12"))
MIN_BUY_SELL_IMBALANCE = float(os.getenv("MIN_BUY_SELL_IMBALANCE", "1.05"))
MIN_MOMENTUM_PERCENT = float(os.getenv("MIN_MOMENTUM_PERCENT", "1.5"))


# ============================================
# DATA STRUCTURES
# ============================================


@dataclass
class Token:
    mint: str
    name: str
    symbol: str
    created_at: datetime
    initial_price: float = 0.0
    initial_liquidity_sol: float = 0.0
    launch_detected_at: str = ""

    def __post_init__(self):
        if not self.launch_detected_at:
            self.launch_detected_at = self.created_at.isoformat()


@dataclass
class CandidateTradeEvent:
    timestamp: datetime
    side: str
    price: float
    sol_amount: float
    trader: str


@dataclass
class CandidateState:
    token: Token
    created_at: datetime
    status: str = "watching"
    decision_reason: str = ""
    first_price: float = 0.0
    last_price: float = 0.0
    last_activity_at: str = ""
    recent_events: Deque[CandidateTradeEvent] = field(default_factory=deque)
    score: float = 0.0
    score_breakdown: Dict[str, float] = field(default_factory=dict)
    liquidity_sol: float = 0.0
    unique_recent_buyers: int = 0
    unique_recent_sellers: int = 0
    recent_trade_count: int = 0
    recent_buy_count: int = 0
    recent_sell_count: int = 0
    recent_volume_sol: float = 0.0
    buy_sell_ratio: float = 0.0
    momentum_percent: float = 0.0
    top_holder_pct: float = 100.0
    top10_holder_pct: float = 100.0
    holder_distribution_score: float = 0.0
    largest_accounts_loaded: bool = False
    mint_authority_renounced: bool = False
    freeze_authority_disabled: bool = False
    token_supply: float = 0.0
    security_score: float = 0.0
    audit_flags: List[str] = field(default_factory=list)
    audit_loaded: bool = False

    def __post_init__(self):
        if not self.last_activity_at:
            self.last_activity_at = self.created_at.isoformat()
        if self.liquidity_sol <= 0:
            self.liquidity_sol = self.token.initial_liquidity_sol


@dataclass
class TradePosition:
    token: Token
    entry_price: float
    entry_amount_sol: float
    quantity_tokens: float
    entry_time: datetime
    buy_signature: str
    candidate_score: float = 0.0
    current_price: float = 0.0
    highest_price: float = 0.0
    profit_percent: float = 0.0
    unrealized_profit_sol: float = 0.0
    status: str = "open"
    sell_signature: str = ""
    last_update_at: str = ""
    exit_reason: str = ""
    launch_to_entry_ms: int = 0
    tx_submit_latency_ms: int = 0
    execution_endpoint: str = ""
    execution_via: str = ""
    audit_flags: List[str] = field(default_factory=list)

    def __post_init__(self):
        if self.current_price <= 0:
            self.current_price = self.entry_price
        if self.highest_price <= 0:
            self.highest_price = self.entry_price
        if not self.last_update_at:
            self.last_update_at = datetime.now().isoformat()


# ============================================
# STORAGE
# ============================================


class TradeStore:
    def __init__(self, db_path: str):
        self.db_path = os.path.abspath(db_path)
        self._init_db()

    def _connect(self):
        return sqlite3.connect(self.db_path)

    def _init_db(self):
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        conn = self._connect()
        cursor = conn.cursor()
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS closed_trades (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                token TEXT,
                mint TEXT,
                entry_time TEXT,
                exit_time TEXT,
                entry_price REAL,
                exit_price REAL,
                entry_amount_sol REAL,
                exit_value_sol REAL,
                quantity_tokens REAL,
                profit_percent REAL,
                profit_sol REAL,
                buy_signature TEXT,
                sell_signature TEXT,
                candidate_score REAL,
                exit_reason TEXT,
                created_at TEXT,
                launch_to_entry_ms INTEGER DEFAULT 0,
                buy_submit_latency_ms INTEGER DEFAULT 0,
                sell_submit_latency_ms INTEGER DEFAULT 0,
                execution_endpoint TEXT DEFAULT '',
                execution_via TEXT DEFAULT '',
                audit_flags TEXT DEFAULT '[]'
            )
            """
        )
        cursor.execute("PRAGMA table_info(closed_trades)")
        existing = {row[1] for row in cursor.fetchall()}
        for column in (
            ("launch_to_entry_ms", "INTEGER DEFAULT 0"),
            ("buy_submit_latency_ms", "INTEGER DEFAULT 0"),
            ("sell_submit_latency_ms", "INTEGER DEFAULT 0"),
            ("execution_endpoint", "TEXT DEFAULT ''"),
            ("execution_via", "TEXT DEFAULT ''"),
            ("audit_flags", "TEXT DEFAULT '[]'"),
        ):
            if column[0] not in existing:
                cursor.execute(f"ALTER TABLE closed_trades ADD COLUMN {column[0]} {column[1]}")
        conn.commit()
        conn.close()

    def save_closed_trade(self, trade: Dict):
        conn = self._connect()
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT INTO closed_trades (
                token, mint, entry_time, exit_time, entry_price, exit_price,
                entry_amount_sol, exit_value_sol, quantity_tokens, profit_percent,
                profit_sol, buy_signature, sell_signature, candidate_score,
                exit_reason, created_at, launch_to_entry_ms, buy_submit_latency_ms,
                sell_submit_latency_ms, execution_endpoint, execution_via, audit_flags
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                trade.get("token"),
                trade.get("mint"),
                trade.get("entry_time"),
                trade.get("exit_time"),
                trade.get("entry_price"),
                trade.get("exit_price"),
                trade.get("entry_amount_sol"),
                trade.get("exit_value_sol"),
                trade.get("quantity_tokens"),
                trade.get("profit_percent"),
                trade.get("profit_sol"),
                trade.get("buy_signature"),
                trade.get("sell_signature"),
                trade.get("candidate_score"),
                trade.get("exit_reason"),
                trade.get("timestamp"),
                trade.get("launch_to_entry_ms", 0),
                trade.get("buy_submit_latency_ms", 0),
                trade.get("sell_submit_latency_ms", 0),
                trade.get("execution_endpoint", ""),
                trade.get("execution_via", ""),
                json.dumps(trade.get("audit_flags", [])),
            ),
        )
        conn.commit()
        conn.close()

    def load_recent_closed_trades(self, limit: int = 100) -> List[Dict]:
        conn = self._connect()
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT token, mint, entry_time, exit_time, entry_price, exit_price,
                   entry_amount_sol, exit_value_sol, quantity_tokens, profit_percent,
                   profit_sol, buy_signature, sell_signature, candidate_score,
                   exit_reason, created_at, launch_to_entry_ms, buy_submit_latency_ms,
                   sell_submit_latency_ms, execution_endpoint, execution_via, audit_flags
            FROM closed_trades
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,),
        )
        rows = cursor.fetchall()
        conn.close()

        trades = []
        for row in rows:
            trades.append(
                {
                    "token": row[0],
                    "mint": row[1],
                    "entry_time": row[2],
                    "exit_time": row[3],
                    "entry_price": row[4],
                    "exit_price": row[5],
                    "entry_amount_sol": row[6],
                    "exit_value_sol": row[7],
                    "quantity_tokens": row[8],
                    "profit_percent": row[9],
                    "profit_sol": row[10],
                    "buy_signature": row[11],
                    "sell_signature": row[12],
                    "candidate_score": row[13],
                    "exit_reason": row[14],
                    "timestamp": row[15],
                    "launch_to_entry_ms": row[16] or 0,
                    "buy_submit_latency_ms": row[17] or 0,
                    "sell_submit_latency_ms": row[18] or 0,
                    "execution_endpoint": row[19] or "",
                    "execution_via": row[20] or "",
                    "audit_flags": json.loads(row[21] or "[]"),
                    "duration": max(0.0, (datetime.fromisoformat(row[3]) - datetime.fromisoformat(row[2])).total_seconds())
                    if row[2] and row[3]
                    else 0.0,
                    "paper_trade": False,
                }
            )
        return trades


# ============================================
# ON-CHAIN BOT
# ============================================


class OnChainBot:
    """Real trading bot using PumpPortal Local Trading API + PumpPortal WebSocket."""

    def __init__(self):
        if not WALLET_PRIVATE_KEY:
            raise RuntimeError(
                "WALLET_PRIVATE_KEY nao foi carregada. Coloque a chave no arquivo .env do projeto, "
                "na raiz do repo, em bot-ui/.env ou em .venv/.env."
            )

        self.client = Client(RPC_URL)
        self.wallet = Keypair.from_base58_string(WALLET_PRIVATE_KEY)
        self.running = False
        self.paper_trading = PAPER_TRADING

        self.trade_store = TradeStore(DB_PATH)
        self.closed_trades: List[Dict] = self.trade_store.load_recent_closed_trades(limit=200)
        self.open_positions: Dict[str, TradePosition] = {}
        self.candidates: Dict[str, CandidateState] = {}
        self.pending_trades: Dict[str, Dict] = {}
        self.seen_tokens: set[str] = set()
        self.subscribed_tokens: set[str] = set()
        self.daily_loss = 0.0

        self.max_concurrent_trades = MAX_CONCURRENT_TRADES
        self.amount_to_invest_sol = AMOUNT_TO_INVEST
        self.take_profit_percent = TAKE_PROFIT_PERCENT
        self.trailing_stop_percent = TRAILING_STOP_PERCENT
        self.stop_loss_percent = STOP_LOSS_PERCENT
        self.max_daily_loss = MAX_DAILY_LOSS
        self.min_score_to_buy = MIN_SCORE_TO_BUY

        self.trade_slots_in_use = 0
        self.trade_semaphore = asyncio.Semaphore(self.max_concurrent_trades)

        self.ssl_context = ssl.create_default_context()
        self.ssl_context.check_hostname = False
        self.ssl_context.verify_mode = ssl.CERT_NONE
        self.ws = None
        self.http_timeout = aiohttp.ClientTimeout(total=20)
        self.background_tasks: Dict[str, asyncio.Task] = {}
        self.tx_executor = DirectRpcTransactionExecutor()

        print("[OK] Bot Pump.Fun inicializado")
        print(f"    Wallet: {self.wallet.pubkey()}")
        print(f"    Investimento por trade: {self.amount_to_invest_sol} SOL")
        print(f"    Modo: {'PAPER TRADING' if self.paper_trading else 'REAL TRADING'}")

    @staticmethod
    def _safe_float(value, default: float = 0.0) -> float:
        if value is None:
            return default
        if isinstance(value, (int, float)):
            return float(value)
        if isinstance(value, str):
            try:
                return float(value.replace(",", ""))
            except ValueError:
                return default
        return default

    @staticmethod
    def _clamp(value: float, low: float = 0.0, high: float = 100.0) -> float:
        return max(low, min(high, value))

    def _now(self) -> datetime:
        return datetime.now()

    def _position_value_sol(self, position: TradePosition) -> float:
        return position.current_price * position.quantity_tokens

    def _is_new_token_event(self, data: Dict) -> bool:
        return isinstance(data, dict) and bool(data.get("mint")) and bool(data.get("name"))

    def _extract_trade_price(self, data: Dict) -> float:
        for key in ("price", "priceSol", "lastPrice", "last_price"):
            value = self._safe_float(data.get(key))
            if value > 0:
                return value

        sol_amount = self._safe_float(data.get("solAmount"))
        token_amount = self._safe_float(data.get("tokenAmount"))
        if sol_amount > 0 and token_amount > 0:
            return sol_amount / max(token_amount, 1e-12)
        return 0.0

    def _extract_trade_side(self, data: Dict) -> str:
        for key in ("txType", "type", "side", "tradeType"):
            value = str(data.get(key, "")).lower()
            if "buy" in value:
                return "buy"
            if "sell" in value:
                return "sell"
        if data.get("isBuy") is True:
            return "buy"
        if data.get("isBuy") is False:
            return "sell"
        return "unknown"

    def _extract_trader(self, data: Dict) -> str:
        for key in ("traderPublicKey", "user", "owner", "wallet", "publicKey"):
            value = str(data.get(key, "")).strip()
            if value:
                return value
        return "unknown"

    def _extract_liquidity(self, data: Dict) -> float:
        for key in ("liquidity", "solLiquidity", "vSolInBondingCurve", "initialLiquidity", "marketCapSol"):
            value = self._safe_float(data.get(key))
            if value > 0:
                return value
        return 0.0

    def _extract_token_from_event(self, data: Dict) -> Optional[Token]:
        if not self._is_new_token_event(data):
            return None

        mint = str(data["mint"])
        if mint in self.seen_tokens:
            return None

        token = Token(
            mint=mint,
            name=str(data.get("name") or "Unknown"),
            symbol=str(data.get("symbol") or "???"),
            created_at=self._now(),
            initial_price=self._extract_trade_price(data),
            initial_liquidity_sol=self._extract_liquidity(data),
        )
        self.seen_tokens.add(mint)
        return token

    async def _ws_send(self, payload: Dict):
        if self.ws is not None:
            await self.ws.send(json.dumps(payload))

    async def _subscribe_base_streams(self):
        await self._ws_send({"method": "subscribeNewToken"})
        await self._ws_send({"method": "subscribeAccountTrade", "keys": [str(self.wallet.pubkey())]})
        print("[OK] Subscrito a: subscribeNewToken")
        print("[OK] Subscrito a: subscribeAccountTrade")
        print("[*] Aguardando novos tokens...")

    async def _subscribe_token_trades(self, mint: str):
        if mint in self.subscribed_tokens:
            return
        await self._ws_send({"method": "subscribeTokenTrade", "keys": [mint]})
        self.subscribed_tokens.add(mint)

    async def _unsubscribe_token_trades(self, mint: str):
        if mint not in self.subscribed_tokens:
            return
        await self._ws_send({"method": "unsubscribeTokenTrade", "keys": [mint]})
        self.subscribed_tokens.discard(mint)

    def get_balance(self) -> float:
        try:
            balance = self.client.get_balance(self.wallet.pubkey())
            return balance.value / 1e9
        except Exception as e:
            print(f"[ERRO] Erro ao obter balance: {e}")
            return 0.0

    def get_token_balance(self, mint: str) -> float:
        payload = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "getTokenAccountsByOwner",
            "params": [
                str(self.wallet.pubkey()),
                {"mint": mint},
                {"encoding": "jsonParsed"},
            ],
        }
        try:
            response = requests.post(RPC_URL, json=payload, timeout=15)
            response.raise_for_status()
            data = response.json()
            accounts = data.get("result", {}).get("value", [])
            total_balance = 0.0
            for account in accounts:
                token_amount = (
                    account.get("account", {})
                    .get("data", {})
                    .get("parsed", {})
                    .get("info", {})
                    .get("tokenAmount", {})
                )
                total_balance += self._safe_float(token_amount.get("uiAmount"))
            return total_balance
        except Exception as e:
            print(f"[ERRO] Erro ao obter saldo do token {mint[:12]}...: {e}")
            return 0.0

    def _fetch_holder_distribution_sync(self, mint: str) -> Tuple[float, float]:
        try:
            supply_payload = {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "getTokenSupply",
                "params": [mint],
            }
            largest_payload = {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "getTokenLargestAccounts",
                "params": [mint],
            }
            supply_resp = requests.post(RPC_URL, json=supply_payload, timeout=15).json()
            largest_resp = requests.post(RPC_URL, json=largest_payload, timeout=15).json()
            supply = self._safe_float(
                supply_resp.get("result", {}).get("value", {}).get("uiAmount"),
                0.0,
            )
            accounts = largest_resp.get("result", {}).get("value", [])
            if supply <= 0 or not accounts:
                return 100.0, 100.0

            balances = [self._safe_float(item.get("uiAmount"), 0.0) for item in accounts]
            top_holder_pct = (balances[0] / supply) * 100 if balances else 100.0
            top10_holder_pct = (sum(balances[:10]) / supply) * 100 if balances else 100.0
            return top_holder_pct, top10_holder_pct
        except Exception:
            return 100.0, 100.0

    def _fetch_token_security_sync(self, mint: str) -> Dict:
        payload = {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "getAccountInfo",
            "params": [mint, {"encoding": "jsonParsed"}],
        }
        try:
            response = requests.post(RPC_URL, json=payload, timeout=15)
            response.raise_for_status()
            data = response.json()
            info = (
                data.get("result", {})
                .get("value", {})
                .get("data", {})
                .get("parsed", {})
                .get("info", {})
            )
            mint_authority = info.get("mintAuthority")
            freeze_authority = info.get("freezeAuthority")
            supply = self._safe_float(info.get("supply"), 0.0)
            decimals = int(info.get("decimals", 0) or 0)
            ui_supply = supply / (10 ** decimals) if decimals >= 0 else 0.0
            audit_flags = []
            if mint_authority:
                audit_flags.append("mint_authority_active")
            if freeze_authority:
                audit_flags.append("freeze_authority_active")

            security_score = 100.0
            if mint_authority:
                security_score -= 45.0
            if freeze_authority:
                security_score -= 35.0

            return {
                "mint_authority_renounced": not bool(mint_authority),
                "freeze_authority_disabled": not bool(freeze_authority),
                "token_supply": ui_supply,
                "security_score": max(0.0, security_score),
                "audit_flags": audit_flags,
            }
        except Exception:
            return {
                "mint_authority_renounced": False,
                "freeze_authority_disabled": False,
                "token_supply": 0.0,
                "security_score": 0.0,
                "audit_flags": ["security_check_failed"],
            }

    async def _enrich_candidate_distribution(self, mint: str):
        candidate = self.candidates.get(mint)
        if not candidate or candidate.largest_accounts_loaded:
            return
        top_holder_pct, top10_holder_pct = await asyncio.to_thread(self._fetch_holder_distribution_sync, mint)
        candidate = self.candidates.get(mint)
        if candidate is None:
            return
        candidate.top_holder_pct = top_holder_pct
        candidate.top10_holder_pct = top10_holder_pct
        candidate.holder_distribution_score = self._score_distribution(candidate)
        candidate.largest_accounts_loaded = True

    async def _enrich_candidate_security(self, mint: str):
        candidate = self.candidates.get(mint)
        if not candidate or candidate.audit_loaded:
            return

        audit = await asyncio.to_thread(self._fetch_token_security_sync, mint)
        candidate = self.candidates.get(mint)
        if candidate is None:
            return

        candidate.mint_authority_renounced = bool(audit.get("mint_authority_renounced"))
        candidate.freeze_authority_disabled = bool(audit.get("freeze_authority_disabled"))
        candidate.token_supply = self._safe_float(audit.get("token_supply"))
        candidate.security_score = self._safe_float(audit.get("security_score"))
        candidate.audit_flags = list(audit.get("audit_flags", []))
        candidate.audit_loaded = True

    def _score_distribution(self, candidate: CandidateState) -> float:
        top_holder_component = self._clamp(100 - (candidate.top_holder_pct * 2.5))
        top10_component = self._clamp(100 - ((candidate.top10_holder_pct - 35) * 1.6))
        return round((top_holder_component * 0.6) + (top10_component * 0.4), 2)

    def _trim_candidate_events(self, candidate: CandidateState):
        now = self._now()
        while candidate.recent_events and (now - candidate.recent_events[0].timestamp).total_seconds() > RECENT_WINDOW_SECONDS:
            candidate.recent_events.popleft()

    def _update_candidate_metrics(self, candidate: CandidateState):
        self._trim_candidate_events(candidate)
        events = list(candidate.recent_events)
        candidate.recent_trade_count = len(events)
        if not events:
            candidate.recent_buy_count = 0
            candidate.recent_sell_count = 0
            candidate.unique_recent_buyers = 0
            candidate.unique_recent_sellers = 0
            candidate.recent_volume_sol = 0.0
            candidate.buy_sell_ratio = 0.0
            candidate.momentum_percent = 0.0
            return

        buy_events = [e for e in events if e.side == "buy"]
        sell_events = [e for e in events if e.side == "sell"]
        candidate.recent_buy_count = len(buy_events)
        candidate.recent_sell_count = len(sell_events)
        candidate.unique_recent_buyers = len({e.trader for e in buy_events if e.trader != "unknown"})
        candidate.unique_recent_sellers = len({e.trader for e in sell_events if e.trader != "unknown"})
        candidate.recent_volume_sol = round(sum(e.sol_amount for e in events), 6)
        candidate.buy_sell_ratio = round((candidate.recent_buy_count + 1) / (candidate.recent_sell_count + 1), 4)

        first_price = next((e.price for e in events if e.price > 0), candidate.first_price)
        last_price = next((e.price for e in reversed(events) if e.price > 0), candidate.last_price)
        if first_price > 0:
            candidate.first_price = first_price
        if last_price > 0:
            candidate.last_price = last_price
        if candidate.first_price > 0 and candidate.last_price > 0:
            candidate.momentum_percent = ((candidate.last_price - candidate.first_price) / candidate.first_price) * 100
        else:
            candidate.momentum_percent = 0.0

    def _score_candidate(self, candidate: CandidateState) -> Tuple[float, Dict[str, float]]:
        liquidity_score = self._clamp((candidate.liquidity_sol / 4.0) * 100)
        volume_score = self._clamp((candidate.recent_volume_sol / 1.5) * 100)
        buyer_growth_score = self._clamp((candidate.unique_recent_buyers / 10.0) * 100)
        trade_frequency_score = self._clamp((candidate.recent_trade_count / 12.0) * 100)
        momentum_score = self._clamp((candidate.momentum_percent / 12.0) * 100) if candidate.momentum_percent > 0 else 0.0
        flow_score = self._clamp((candidate.buy_sell_ratio / 2.0) * 100)
        distribution_score = candidate.holder_distribution_score if candidate.largest_accounts_loaded else 45.0
        security_score = candidate.security_score if candidate.audit_loaded else 35.0

        score = (
            liquidity_score * 0.16
            + volume_score * 0.17
            + buyer_growth_score * 0.15
            + distribution_score * 0.13
            + momentum_score * 0.14
            + flow_score * 0.09
            + trade_frequency_score * 0.05
            + security_score * 0.11
        )

        breakdown = {
            "liquidity": round(liquidity_score, 2),
            "volume": round(volume_score, 2),
            "holders_growth": round(buyer_growth_score, 2),
            "distribution": round(distribution_score, 2),
            "momentum": round(momentum_score, 2),
            "buy_sell_flow": round(flow_score, 2),
            "trade_frequency": round(trade_frequency_score, 2),
            "security": round(security_score, 2),
        }
        return round(score, 2), breakdown

    def _is_dead_candidate(self, candidate: CandidateState) -> Tuple[bool, str]:
        if candidate.recent_trade_count < MIN_RECENT_TRADES:
            return True, "baixo numero de trades recentes"
        if candidate.unique_recent_buyers < MIN_UNIQUE_BUYERS:
            return True, "poucos compradores unicos"
        if candidate.recent_volume_sol < MIN_RECENT_VOLUME_SOL:
            return True, "volume estagnado"
        return False, ""

    def _passes_entry_gates(self, candidate: CandidateState) -> Tuple[bool, str]:
        if candidate.liquidity_sol < MIN_LIQUIDITY_SOL:
            return False, "liquidez inicial insuficiente"
        if candidate.buy_sell_ratio < MIN_BUY_SELL_IMBALANCE:
            return False, "fluxo comprador fraco"
        if candidate.momentum_percent < MIN_MOMENTUM_PERCENT:
            return False, "momentum insuficiente"
        if candidate.top_holder_pct > 35:
            return False, "top holder concentrado demais"
        if candidate.top10_holder_pct > 80:
            return False, "top 10 holders concentrados demais"
        if candidate.audit_loaded and not candidate.mint_authority_renounced:
            return False, "mint authority ativa"
        if candidate.audit_loaded and not candidate.freeze_authority_disabled:
            return False, "freeze authority ativa"
        return True, ""

    async def _try_acquire_trade_slot(self) -> bool:
        if self.trade_slots_in_use >= self.max_concurrent_trades:
            return False
        await self.trade_semaphore.acquire()
        self.trade_slots_in_use += 1
        return True

    def _release_trade_slot(self):
        if self.trade_slots_in_use > 0:
            self.trade_slots_in_use -= 1
            self.trade_semaphore.release()

    def _rebuild_trade_semaphore(self):
        available = max(0, self.max_concurrent_trades - self.trade_slots_in_use)
        self.trade_semaphore = asyncio.Semaphore(available)

    def get_config(self) -> Dict:
        return {
            "amount_to_invest_sol": self.amount_to_invest_sol,
            "take_profit_percent": self.take_profit_percent,
            "stop_loss_percent": self.stop_loss_percent,
            "trailing_stop_percent": self.trailing_stop_percent,
            "max_concurrent_trades": self.max_concurrent_trades,
            "min_score_to_buy": self.min_score_to_buy,
            "paper_trading": self.paper_trading,
        }

    def update_config(self, config: Dict) -> Dict:
        if "max_concurrent_trades" in config:
            self.max_concurrent_trades = max(1, int(config["max_concurrent_trades"]))
            self._rebuild_trade_semaphore()
        if "min_score_to_buy" in config:
            self.min_score_to_buy = max(0.0, float(config["min_score_to_buy"]))
        if "amount_to_invest_sol" in config:
            self.amount_to_invest_sol = max(0.0001, float(config["amount_to_invest_sol"]))
        if "take_profit_percent" in config:
            self.take_profit_percent = max(1.0, float(config["take_profit_percent"]))
        if "stop_loss_percent" in config:
            self.stop_loss_percent = max(1.0, abs(float(config["stop_loss_percent"])))
        if "trailing_stop_percent" in config:
            self.trailing_stop_percent = max(0.5, float(config["trailing_stop_percent"]))
        return self.get_config()

    def get_statistics(self) -> Dict:
        realized_profit_sol = round(sum(t.get("profit_sol", 0.0) for t in self.closed_trades), 6)
        realized_pnl_percent = 0.0
        total_closed_capital = sum(t.get("entry_amount_sol", 0.0) for t in self.closed_trades)
        if total_closed_capital > 0:
            realized_pnl_percent = (realized_profit_sol / total_closed_capital) * 100

        unrealized_profit_sol = round(sum(p.unrealized_profit_sol for p in self.open_positions.values()), 6)
        unrealized_capital = sum(p.entry_amount_sol for p in self.open_positions.values())
        unrealized_pnl_percent = (unrealized_profit_sol / unrealized_capital) * 100 if unrealized_capital > 0 else 0.0

        wins = len([t for t in self.closed_trades if t.get("profit_percent", 0) > 0])
        total_closed = len(self.closed_trades)
        win_rate = (wins / total_closed) * 100 if total_closed else 0.0

        return {
            "running": self.running,
            "balance_sol": self.get_balance(),
            "positions_open": len(self.open_positions),
            "trades_closed": total_closed,
            "win_rate_percent": round(win_rate, 2),
            "realized_profit_sol": realized_profit_sol,
            "realized_pnl_percent": round(realized_pnl_percent, 2),
            "unrealized_profit_sol": unrealized_profit_sol,
            "unrealized_pnl_percent": round(unrealized_pnl_percent, 2),
            "daily_loss_sol": round(self.daily_loss, 6),
            "paper_trading": self.paper_trading,
            "config": self.get_config(),
            "timestamp": self._now().isoformat(),
        }

    async def _build_and_send_trade(self, action: str, mint: str, amount, denominated_in_sol: bool) -> str:
        if self.paper_trading:
            return {
                "signature": f"paper-{action}-{mint[:8]}-{int(self._now().timestamp())}",
                "latency_ms": 0,
                "endpoint": "paper",
                "via": "paper",
            }

        request_body = {
            "publicKey": str(self.wallet.pubkey()),
            "action": action,
            "mint": mint,
            "amount": amount,
            "denominatedInSol": "true" if denominated_in_sol else "false",
            "slippage": SLIPPAGE_PERCENT,
            "priorityFee": PRIORITY_FEE_SOL,
            "pool": TRADE_POOL,
        }

        last_error = None
        for attempt in range(1, SEND_TX_MAX_RETRIES + 1):
            try:
                async with aiohttp.ClientSession(timeout=self.http_timeout) as session:
                    async with session.post(
                        PUMP_TRADE_LOCAL_URL,
                        headers={"Content-Type": "application/json"},
                        json=request_body,
                        ssl=False,
                    ) as response:
                        raw_response = await response.read()
                        if response.status != 200:
                            error_text = raw_response.decode("utf-8", errors="ignore")
                            raise RuntimeError(f"PumpPortal trade-local falhou ({response.status}): {error_text}")

                unsigned_tx = VersionedTransaction.from_bytes(raw_response)
                signed_tx = VersionedTransaction(unsigned_tx.message, [self.wallet])
                result = await asyncio.to_thread(
                    self.tx_executor.send_signed_transaction,
                    bytes(signed_tx),
                    True,
                    True,
                    3,
                )
                if not result.success:
                    raise RuntimeError(result.error or "falha no executor RPC/Jito")
                return {
                    "signature": result.signature,
                    "latency_ms": result.latency_ms,
                    "endpoint": result.endpoint,
                    "via": result.via,
                }
            except Exception as e:
                last_error = e
                error_text = str(e)
                if attempt < SEND_TX_MAX_RETRIES and ("Blockhash not found" in error_text or "BlockhashNotFound" in error_text):
                    print(f"[WARN] Blockhash expirado ao enviar {action} de {mint[:8]}..., retry {attempt}/{SEND_TX_MAX_RETRIES}")
                    await asyncio.sleep(0.4)
                    continue
                raise

        raise last_error if last_error else RuntimeError("Falha desconhecida ao enviar trade")

    async def buy_token(self, token: Token) -> Dict:
        print(f"[*] Comprando {token.symbol}...")
        return await self._build_and_send_trade(
            action="buy",
            mint=token.mint,
            amount=self.amount_to_invest_sol,
            denominated_in_sol=True,
        )

    async def sell_token(self, mint: str, percentage: float = 1.0) -> Dict:
        position = self.open_positions.get(mint)
        symbol = position.token.symbol if position else mint[:8]
        print(f"[*] Vendendo {int(percentage * 100)}% de {symbol}...")
        return await self._build_and_send_trade(
            action="sell",
            mint=mint,
            amount=f"{round(percentage * 100, 4)}%",
            denominated_in_sol=False,
        )

    def _create_candidate(self, token: Token):
        candidate = CandidateState(
            token=token,
            created_at=self._now(),
            first_price=token.initial_price,
            last_price=token.initial_price,
            liquidity_sol=token.initial_liquidity_sol,
        )
        self.candidates[token.mint] = candidate
        self.background_tasks[f"enrich:{token.mint}"] = asyncio.create_task(self._enrich_candidate_distribution(token.mint))
        self.background_tasks[f"audit:{token.mint}"] = asyncio.create_task(self._enrich_candidate_security(token.mint))

    def _set_candidate_status(self, candidate: CandidateState, status: str, reason: str = ""):
        previous_status = candidate.status
        previous_reason = candidate.decision_reason
        candidate.status = status
        candidate.decision_reason = reason

        if previous_status != status or previous_reason != reason:
            symbol = candidate.token.symbol or candidate.token.name or candidate.token.mint[:8]
            score = f"{candidate.score:.2f}"
            print(
                f"[CANDIDATE] {symbol} {candidate.token.mint[:12]}... -> {status.upper()} | "
                f"score={score} | reason={reason or '-'}"
            )

    def _record_candidate_trade(self, mint: str, data: Dict):
        candidate = self.candidates.get(mint)
        if candidate is None:
            return
        event = CandidateTradeEvent(
            timestamp=self._now(),
            side=self._extract_trade_side(data),
            price=self._extract_trade_price(data),
            sol_amount=max(
                self._safe_float(data.get("solAmount")),
                self._safe_float(data.get("amount")) if str(data.get("denominatedInSol", "")).lower() == "true" else 0.0,
            ),
            trader=self._extract_trader(data),
        )
        if event.price > 0 and candidate.first_price <= 0:
            candidate.first_price = event.price
        if event.price > 0:
            candidate.last_price = event.price
        if event.sol_amount > 0 or event.price > 0:
            candidate.recent_events.append(event)
            candidate.last_activity_at = event.timestamp.isoformat()
            self._update_candidate_metrics(candidate)
            candidate.score, candidate.score_breakdown = self._score_candidate(candidate)

    async def _attempt_entry(self, candidate: CandidateState):
        if candidate.status in {"bought", "rejected", "dead", "pending"}:
            return

        can_enter, reason = self._passes_entry_gates(candidate)
        if not can_enter:
            self._set_candidate_status(candidate, "watching", reason)
            return

        dead, dead_reason = self._is_dead_candidate(candidate)
        if dead:
            self._set_candidate_status(candidate, "dead", dead_reason)
            await self._unsubscribe_token_trades(candidate.token.mint)
            return

        if candidate.score < self.min_score_to_buy:
            return

        balance = self.get_balance()
        if balance < self.amount_to_invest_sol:
            self._set_candidate_status(candidate, "rejected", "saldo insuficiente")
            return

        if self.daily_loss >= self.max_daily_loss:
            self._set_candidate_status(candidate, "rejected", "circuit breaker diario")
            return

        if not await self._try_acquire_trade_slot():
            self._set_candidate_status(candidate, "queued", "limite de trades simultaneos")
            return

        self._set_candidate_status(candidate, "pending", f"score {candidate.score:.2f}")
        self.pending_trades[candidate.token.mint] = {
            "side": "buy",
            "score": candidate.score,
            "timestamp": self._now().isoformat(),
        }

        try:
            buy_result = await self.buy_token(candidate.token)
            await asyncio.sleep(2)
            quantity_tokens = self.get_token_balance(candidate.token.mint)
            if quantity_tokens <= 0 and not self.paper_trading:
                raise RuntimeError("compra executada mas o saldo do token nao apareceu na wallet")

            entry_price = candidate.last_price
            if entry_price <= 0 and quantity_tokens > 0:
                entry_price = self.amount_to_invest_sol / max(quantity_tokens, 1e-12)

            position = TradePosition(
                token=candidate.token,
                entry_price=entry_price,
                entry_amount_sol=self.amount_to_invest_sol,
                quantity_tokens=quantity_tokens,
                entry_time=self._now(),
                buy_signature=buy_result["signature"],
                candidate_score=candidate.score,
                launch_to_entry_ms=max(
                    0,
                    int((self._now() - candidate.token.created_at).total_seconds() * 1000),
                ),
                tx_submit_latency_ms=int(buy_result.get("latency_ms", 0)),
                execution_endpoint=str(buy_result.get("endpoint", "")),
                execution_via=str(buy_result.get("via", "")),
                audit_flags=list(candidate.audit_flags),
            )
            self.open_positions[candidate.token.mint] = position
            self._set_candidate_status(candidate, "bought", f"score {candidate.score:.2f}")
            print(f"[OK] Compra realizada: {candidate.token.symbol}")
            print(f"     TX: {buy_result['signature']}")
            print(f"     Score: {candidate.score:.2f}")
            print(f"     Launch->Entry: {position.launch_to_entry_ms} ms")
            print(f"     Tx Submit Latency: {position.tx_submit_latency_ms} ms")
        except Exception as e:
            self._set_candidate_status(candidate, "rejected", str(e))
            print(f"[ERRO] Erro ao comprar {candidate.token.symbol}: {e}")
            self._release_trade_slot()
        finally:
            self.pending_trades.pop(candidate.token.mint, None)

    async def _finalize_position(self, mint: str, sell_result: Dict, exit_reason: str):
        position = self.open_positions.get(mint)
        if not position:
            return

        exit_price = position.current_price or position.entry_price
        exit_value_sol = exit_price * position.quantity_tokens
        profit_sol = exit_value_sol - position.entry_amount_sol
        profit_percent = ((exit_value_sol / position.entry_amount_sol) - 1) * 100 if position.entry_amount_sol > 0 else 0.0

        trade = {
            "token": position.token.symbol,
            "mint": mint,
            "entry_time": position.entry_time.isoformat(),
            "exit_time": self._now().isoformat(),
            "entry_price": position.entry_price,
            "exit_price": exit_price,
            "entry_amount_sol": position.entry_amount_sol,
            "exit_value_sol": exit_value_sol,
            "quantity_tokens": position.quantity_tokens,
            "profit_percent": round(profit_percent, 2),
            "profit_sol": round(profit_sol, 6),
            "buy_signature": position.buy_signature,
            "sell_signature": sell_result.get("signature"),
            "candidate_score": round(position.candidate_score, 2),
            "exit_reason": exit_reason,
            "timestamp": self._now().isoformat(),
            "duration": max(0.0, (self._now() - position.entry_time).total_seconds()),
            "paper_trade": self.paper_trading,
            "launch_to_entry_ms": position.launch_to_entry_ms,
            "buy_submit_latency_ms": position.tx_submit_latency_ms,
            "sell_submit_latency_ms": int(sell_result.get("latency_ms", 0)),
            "execution_endpoint": position.execution_endpoint,
            "execution_via": position.execution_via,
            "audit_flags": list(position.audit_flags),
        }

        self.closed_trades.append(trade)
        self.trade_store.save_closed_trade(trade)
        if profit_sol < 0:
            self.daily_loss += abs(profit_sol)

        await self._unsubscribe_token_trades(mint)
        del self.open_positions[mint]
        self._release_trade_slot()

    async def _execute_exit(self, mint: str, reason: str):
        position = self.open_positions.get(mint)
        if not position:
            return

        try:
            sell_result = await self.sell_token(mint, 1.0)
            await self._finalize_position(mint, sell_result, reason)
            print(f"[OK] Posicao fechada: {position.token.symbol} | {reason}")
        except Exception as e:
            print(f"[ERRO] Falha ao vender {position.token.symbol}: {e}")

    async def _update_position_from_trade(self, mint: str, data: Dict):
        position = self.open_positions.get(mint)
        if position is None:
            return

        previous_update_at = position.last_update_at
        current_price = self._extract_trade_price(data)
        if current_price <= 0:
            return

        position.current_price = current_price
        position.highest_price = max(position.highest_price, current_price)
        current_value_sol = self._position_value_sol(position)
        position.unrealized_profit_sol = current_value_sol - position.entry_amount_sol
        position.profit_percent = ((current_value_sol / position.entry_amount_sol) - 1) * 100 if position.entry_amount_sol > 0 else 0.0
        position.last_update_at = self._now().isoformat()

        trailing_drawdown = ((position.highest_price - current_price) / position.highest_price) * 100 if position.highest_price > 0 else 0.0
        age_without_activity = (self._now() - datetime.fromisoformat(previous_update_at)).total_seconds() if previous_update_at else 0.0

        if position.profit_percent <= -self.stop_loss_percent:
            await self._execute_exit(mint, f"stop loss {position.profit_percent:.2f}%")
        elif position.profit_percent >= self.take_profit_percent:
            await self._execute_exit(mint, f"take profit {position.profit_percent:.2f}%")
        elif position.highest_price > position.entry_price and trailing_drawdown >= self.trailing_stop_percent:
            await self._execute_exit(mint, f"trailing stop {trailing_drawdown:.2f}%")
        elif age_without_activity > STALE_POSITION_TIMEOUT_SECONDS and abs(position.profit_percent) < 2:
            await self._execute_exit(mint, "token sem atividade / posicao morta")

    async def _evaluate_candidates(self):
        now = self._now()
        for mint, candidate in list(self.candidates.items()):
            if mint in self.open_positions:
                continue

            candidate_age = (now - candidate.created_at).total_seconds()
            self._update_candidate_metrics(candidate)
            candidate.score, candidate.score_breakdown = self._score_candidate(candidate)

            dead, dead_reason = self._is_dead_candidate(candidate)
            if candidate_age >= MIN_OBSERVATION_SECONDS and dead and candidate.status == "watching":
                self._set_candidate_status(candidate, "dead", dead_reason)
                await self._unsubscribe_token_trades(mint)
                continue

            if candidate_age >= MIN_OBSERVATION_SECONDS and candidate.status in {"watching", "queued"}:
                await self._attempt_entry(candidate)

            if candidate_age > MAX_CANDIDATE_AGE_SECONDS and candidate.status not in {"bought"}:
                self._set_candidate_status(candidate, "expired", candidate.decision_reason or "janela de oportunidade expirou")
                await self._unsubscribe_token_trades(mint)

    async def _handle_ws_message(self, data: Dict):
        if not isinstance(data, dict):
            return

        token = self._extract_token_from_event(data)
        if token is not None:
            print(f"\n[NEW TOKEN] {token.symbol} ({token.name})")
            print(f"             Mint: {token.mint[:20]}...")
            self._create_candidate(token)
            await self._subscribe_token_trades(token.mint)
            return

        mint = str(data.get("mint") or "")
        if not mint:
            return

        self._record_candidate_trade(mint, data)
        if mint in self.open_positions:
            await self._update_position_from_trade(mint, data)

    def get_candidate_snapshots(self, limit: int = 10) -> List[Dict]:
        ordered = sorted(self.candidates.values(), key=lambda c: c.score, reverse=True)[:limit]
        snapshots = []
        for candidate in ordered:
            snapshots.append(
                {
                    "mint": candidate.token.mint,
                    "symbol": candidate.token.symbol,
                    "score": round(candidate.score, 2),
                    "status": candidate.status,
                    "reason": candidate.decision_reason,
                    "liquidity_sol": round(candidate.liquidity_sol, 4),
                    "recent_trade_count": candidate.recent_trade_count,
                    "recent_volume_sol": round(candidate.recent_volume_sol, 4),
                    "unique_recent_buyers": candidate.unique_recent_buyers,
                    "momentum_percent": round(candidate.momentum_percent, 2),
                    "buy_sell_ratio": round(candidate.buy_sell_ratio, 2),
                    "security_score": round(candidate.security_score, 2),
                    "mint_authority_renounced": candidate.mint_authority_renounced,
                    "freeze_authority_disabled": candidate.freeze_authority_disabled,
                    "audit_flags": candidate.audit_flags,
                    "score_breakdown": candidate.score_breakdown,
                }
            )
        return snapshots

    async def subscribe_new_tokens(self):
        while self.running:
            try:
                async with websockets.connect(
                    PUMP_WS_URL,
                    ssl=self.ssl_context,
                    ping_interval=20,
                    ping_timeout=20,
                ) as ws:
                    self.ws = ws
                    print("\n[->] Conectando ao WebSocket Pump.fun...")
                    await self._subscribe_base_streams()

                    for mint in list(self.subscribed_tokens):
                        await self._subscribe_token_trades(mint)

                    async for message in ws:
                        if not self.running:
                            break
                        try:
                            data = json.loads(message)
                            await self._handle_ws_message(data)
                            await self._evaluate_candidates()
                        except json.JSONDecodeError:
                            continue
                        except Exception as e:
                            print(f"[ERRO] Erro ao processar evento WS: {e}")
            except Exception as e:
                self.ws = None
                print(f"[ERRO] Erro ao conectar WebSocket: {e}")
                if self.running:
                    await asyncio.sleep(5)

    async def start(self):
        self.running = True
        print(f"\n{'=' * 70}")
        print("PUMP.FUN BOT - ON-CHAIN COMPLETO")
        print(f"{'=' * 70}")
        print(f"[OK] Saldo: {self.get_balance():.6f} SOL")
        print("[OK] Status: Pronto para trading")
        print(f"[OK] Execution Mode: {'PAPER' if self.paper_trading else 'REAL'}")
        print(f"[OK] Min Score: {self.min_score_to_buy}")
        print(f"[OK] Max Concurrent Trades: {self.max_concurrent_trades}")
        print(f"{'=' * 70}\n")
        try:
            await self.subscribe_new_tokens()
        finally:
            self.running = False
            self.ws = None

    async def stop(self):
        self.running = False
        if self.ws is not None:
            await self.ws.close()
        print("\n[OK] Bot parado")


class PumpFunStructure:
    PUMP_FUN_PROGRAM = str(PUMP_FUN_PROGRAM)
    INSTRUCTIONS = {
        "create": "0x181ec7a9",
        "buy": "0x66063d9f",
        "sell": "0x33e9944f",
        "initialize": "0x4c4d3c0a",
    }
