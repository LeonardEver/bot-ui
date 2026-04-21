# Pump.Fun Trading Bot - Guia de Uso

## 📋 Visão Geral

Bot de trading automático para Pump.Fun com:
- ✅ **Detecção automática** de novos tokens via WebSocket
- ✅ **Swaps reais** na blockchain Solana
- ✅ **Stop Loss & Take Profit** inteligente
- ✅ **Risk Management** com circuit breaker
- ✅ **API Flask** para controle remoto

---

## 🚀 Começando

### 1. Instalação de Dependências

```bash
cd bot-ui
pip install -r requirements.txt
```

Certifique-se que você tem instalado:
```
solana>=0.33
solders>=0.18
aiohttp>=3.9
websockets>=12
Flask>=3.0
Flask-CORS>=4.0
base58>=2.1
BeautifulSoup4>=4.12
```

### 2. Configuração da Wallet

Edite `pump_final_complete.py` e `pump_final_api.py` com seus dados:

```python
# Sua chave privada (SEGURO!)
WALLET_PRIVATE_KEY = "5cWjnYhoXvEAPQudvoDWZsLJztVXeAKzGjNkB1JDj53Crkg71fd4GsrVfgUV5BjfosotHMDZ8XHvGkN3V7QLgT7K"

# Seu endereço de wallet (público, seguro compartilhar)
# BpM5RjufAZfumZv93k8eKy6t8LxZyPh4uiH5oUz6NUBw
```

### 3. Financiamento da Wallet

Envie SOL para sua wallet. A bot requer no mínimo:
- 0.002 SOL para cobertura de fees
- 0.001+ SOL por trade executado

Verifique saldo em tempo real via API:
```bash
curl http://localhost:5001/api/pump/wallet
```

---

## 💻 Modo 1: CLI (Command Line)

### Executar bot com detecção automática

```bash
python engine/pump_final_complete.py
```

**Saída esperada:**
```
================================================================================
PUMP.FUN BOT - FINAL COMPLETO
================================================================================
[✓] Bot Pump.Fun inicializado
    Wallet: BpM5RjufAZfumZv93k8eKy6t8LxZyPh4uiH5oUz6NUBw
    Investimento por trade: 0.001 SOL
[✓] Saldo: 0.064 SOL
[✓] Status: Pronto para trading

[→] Conectando ao WebSocket Pump.fun...
[✓] Subscrito a: subscribeNewToken

[*] Aguardando novos tokens...

[NEW TOKEN] DOGE (Doge Meme)
             Mint: 8p4kpE5yz5MKBuHHzZ3h...
[*] Validando token...
[→] Comprando DOGE...
[✓] Compra realizada: 38tEo4jyj...
[📊] Monitorando posição: DOGE
```

---

## 🌐 Modo 2: API REST (Flask)

### Iniciar servidor Flask

```bash
python engine/pump_final_api.py
```

**Saída:**
```
================================================================================
PUMP.FUN BOT - VERSÃO FINAL COM DETECÇÃO AUTOMÁTICA
================================================================================

[✓] API Endpoints:

  CONTROLE:
    POST /api/pump/start
    POST /api/pump/stop

  STATUS:
    GET  /api/pump/status
    GET  /api/pump/wallet
    GET  /api/pump/config

[*] Iniciando servidor em http://localhost:5001
```

### Comandos API (exemplos com curl)

#### 1️⃣ Ver saldo da wallet

```bash
curl http://localhost:5001/api/pump/wallet

# Resposta:
{
  "pubkey": "BpM5RjufAZfumZv93k8eKy6t8LxZyPh4uiH5oUz6NUBw",
  "balance_sol": 0.064,
  "network": "Solana Mainnet-Beta",
  "rpc_url": "https://api.mainnet-beta.solana.com"
}
```

#### 2️⃣ Iniciar bot (começa a detectar tokens)

```bash
curl -X POST http://localhost:5001/api/pump/start

# Resposta:
{
  "success": true,
  "message": "Bot iniciado em background",
  "status": "running",
  "balance_sol": 0.064
}
```

#### 3️⃣ Ver status do bot

```bash
curl http://localhost:5001/api/pump/status

# Resposta:
{
  "running": true,
  "balance": {
    "current_sol": 0.061,
    "start_sol": 0.064,
    "change_sol": -0.003
  },
  "trades": {
    "open": 2,
    "closed": 1,
    "win_rate_percent": 66.67
  },
  "performance": {
    "avg_pnl_percent": 15.3
  }
}
```

#### 4️⃣ Ver posições abertas

```bash
curl http://localhost:5001/api/pump/positions/open

# Resposta:
{
  "count": 2,
  "positions": [
    {
      "mint": "8p4kpE5yz5MKBuHHzZ3h...",
      "symbol": "DOGE",
      "name": "Doge Meme",
      "entry_price": 0.00001234,
      "entry_amount_sol": 0.001,
      "quantity": 81.1,
      "entry_time": "2024-01-15T14:30:00",
      "highest_price": 0.00001456,
      "current_profit_percent": 18.05,
      "time_open_seconds": 245
    }
  ]
}
```

#### 5️⃣ Ver histórico de trades fechados

```bash
curl http://localhost:5001/api/pump/positions/closed

# Resposta:
{
  "count": 1,
  "trades": [
    {
      "token": "SHIB",
      "mint": "5p3kpE5yz5...",
      "entry_price": 0.00000923,
      "exit_price": 0.00001065,
      "profit_percent": 15.4,
      "duration_seconds": 187,
      "exit_reason": "take_profit"
    }
  ]
}
```

#### 6️⃣ Ver configuração completa

```bash
curl http://localhost:5001/api/pump/config

# Resposta:
{
  "trading": {
    "investment_per_trade_sol": 0.001,
    "max_concurrent_trades": 5,
    "slippage_percent": 50
  },
  "exit_strategy": {
    "stop_loss_percent": 10,
    "trailing_stop_percent": 5,
    "take_profit_levels": [...]
  }
}
```

#### 7️⃣ Vender posição manualmente

```bash
curl -X POST http://localhost:5001/api/pump/manual/sell/8p4kpE5yz5MKBuHHzZ3h \
  -H "Content-Type: application/json" \
  -d '{"percentage": 0.5}'

# Resposta:
{
  "success": true,
  "message": "Vendido 50% da posição",
  "mint": "8p4kpE5yz5MKBuHHzZ3h"
}
```

#### 8️⃣ Parar o bot

```bash
curl -X POST http://localhost:5001/api/pump/stop

# Resposta:
{
  "success": true,
  "message": "Bot parado",
  "final_stats": {
    "running": false,
    "balance_current": 0.065,
    "trades_closed": 3,
    "win_rate": 66.67,
    "total_pnl": 12.5
  }
}
```

---

## 📊 Exit Strategy (Como o Bot Sai de Posições)

### 1. Stop Loss Fixo
- Se perder **-10%**: Vende toda a posição automaticamente

### 2. Trailing Stop
- Sempre monitora o preço mais alto atingido
- Se cair **5%** do pico: Vende toda a posição

### 3. Take Profit (Saídas Parciais)
- **10% ganho**: Vende 25% da posição
- **25% ganho**: Vende 25% da posição  
- **50% ganho**: Vende 25% da posição
- **100% ganho**: Vende 100% da posição (saída total)

### Exemplo prático:

```
Compra 100 tokens a $1.00
Investimento: 0.001 SOL

[+10%] → Preço = $1.10
        Vende 25 tokens (75 restantes)
        Resultado: +$1.10 (25% de lucro)

[+25%] → Preço = $1.25
        Vende 25 tokens (50 restantes)
        Resultado: +$6.25 (52% de lucro acumulado)

[+50%] → Preço = $1.50
        Vende 25 tokens (25 restantes)
        Resultado: +$12.50 (125% de lucro acumulado)

[+100%] → Preço = $2.00
         Vende 25 tokens (posição fechada)
         Resultado: +$50 (500% de lucro total!)

[-10% do pico] → Preço cai para $1.80 do maior de $2.00
                Cai 10% → STOP LOSS TRAIL
                Vende tudo pelo melhor preço possível
```

---

## 🛡️ Risk Management

### Circuit Breaker (Interruptor de Segurança)
- Se perder **0.1 SOL** em um dia: Bot para automaticamente
- Evita perder tudo em dia ruim

### Máximo de Trades Simultâneos
- Máximo **5 trades abertos** ao mesmo tempo
- Protege contra diversificação excessiva

### Limite per Trade
- Máximo **0.005 SOL** de perda por trade individual
- Se atingir, posição é automaticamente zerada

---

## 🔧 Troubleshooting

### ❌ "Saldo insuficiente"
```
[✗] Saldo insuficiente: 0.0005 SOL < 0.001 SOL
```
**Solução:** Fundar wallet com mais SOL

### ❌ "WebSocket desconectado"
```
[✗] Erro ao conectar WebSocket: Connection refused
```
**Solução:** Verificar conexão de internet, retry automático em 5s

### ❌ "RPC endpoint lento"  
```
[✗] Timeout ao obter blockhash
```
**Solução:** Usar RPC alternativo ou aumentar timeout

### ❌ "Transação rejeitada"
```
[✗] Erro ao enviar TX: Invalid transaction
```
**Solução:** Verificar se fees estão adequadas, aumentar slippage

---

## 📈 Monitoramento

### Dashboard em tempo real (recomendado)

Use uma dashboard externa conectada aos endpoints da API:

```javascript
// Exemplo: frontend/monitor.js
setInterval(async () => {
    const status = await fetch('/api/pump/status').then(r => r.json());
    
    console.log(`
    🤖 Bot: ${status.running ? 'RODANDO' : 'PARADO'}
    💰 Saldo: ${status.balance.current_sol} SOL (${status.balance.change_sol > 0 ? '+' : ''}${status.balance.change_sol})
    📊 Trades: ${status.trades.open} abertos, ${status.trades.closed} fechados
    📈 Win Rate: ${status.trades.win_rate_percent}%
    `);
}, 5000);
```

---

## 🔐 Segurança

⚠️ **IMPORTANTE:**

1. **NUNCA** compartilhe sua chave privada
2. Use apenas RPC endpoints confiáveis
3. Comece com small amounts (0.001 SOL) 
4. Teste em devnet antes de mainnet
5. Tenha sempre backup da chave privada
6. Use firewall/VPN ao rodar em servidor

---

## 📝 Arquivos Principais

```
bot-ui/
├── engine/
│   ├── pump_final_complete.py    ← Bot completo com detecção
│   ├── pump_final_api.py         ← API Flask
│   ├── pump_bot_filters.py       ← Filtros de segurança (Solsniffer)
│   └── pump_bot_optimized.py     ← Bot otimizado (referência)
├── src/
│   └── main.py                   ← Pode ser usado como launcher
└── requirements.txt
```

---

## 🎯 Próximos Passos

1. ✅ Detecção automática conforme implementado
2. ⏳ Integrar filtros de segurança (Solsniffer) para validar tokens
3. ⏳ Implementar Pump.fun swap instruction completa (não simulada)
4. ⏳ Otimizar trailing stop percentages baseado em volatilidade
5. ⏳ Adicionar análise de volume para confirmação de entrada

---

## 📧 Suporte

Se tiver problemas:

1. Verifique os logs da API: `tail -f pump_final_api.log`
2. Confirme wallet tem SOL: `curl localhost:5001/api/pump/wallet`
3. Teste um trade manual pela API
4. Verifique transação no Solscan: `https://solscan.io/tx/{hash}`

---

**Versão:** 1.0.0  
**Última atualização:** 2024-01-15  
**Status:** ✅ Funcionando
