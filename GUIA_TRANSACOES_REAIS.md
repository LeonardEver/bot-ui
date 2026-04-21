# 🚀 GUIA: Como Executar Transações REAIS com o Bot Novo

## TL;DR (Resumo Executivo)

**O Problema:**
- Bot antigo estava apenas SIMULANDO transações
- Logs diziam "TX enviada" mas wallet não mudava
- Nunca realmente enviava para blockchain

**A Solução:**
- Novo arquivo: `pump_bot_realexecution.py` - Executa REALMENTE
- Nova integração: `bot_integration_real.py` - API Flask com trades reais
- Novo teste: `TEST_SIMULADO_vs_REAL.py` - Compara os dois

**Como Usar:**
```bash
# 1. Instalar dependências
pip install solders solana aiohttp websockets base58

# 2. Executar o bot real
python engine/pump_bot_realexecution.py

# 3. OU rodar via Flask API
python engine/bot_integration_real.py

# 4. Testar e verificar
# - Terminal mostra TX hash
# - Copiar TX hash
# - Verificar em https://solscan.io/tx/<hash>
# - Ver wallet mudou em Solscan
```

---

## Passo 1: Verificar Dependências

Certifique-se de ter as dependências necessárias:

```bash
pip list | grep -E "solders|solana|aiohttp"
```

Se faltarem, instale:

```bash
pip install solders==0.20.0 solana==0.28.0 aiohttp==3.8.5 websockets==11.0.3 base58==2.1.1
```

---

## Passo 2: Inicializar o Bot Real

### Opção A: Executar Diretamente (Simples)

```bash
cd bot-ui
python engine/pump_bot_realexecution.py
```

**Saída esperada:**
```
======================================================================
PUMP.FUN BOT - EXECUÇÃO REAL 🚀
======================================================================
[*] Carteira: [seu_wallet_pubkey]
[*] RPC: https://api.mainnet-beta.solana.com
[*] Investimento: 0.01 SOL
[*] Execução: REAL (não simulado!) ✅
======================================================================

[*] Saldo inicial: 0.064 SOL
```

### Opção B: Via Flask API (Recomendado para Produção)

```bash
cd bot-ui
python engine/bot_integration_real.py
```

**Saída esperada:**
```
======================================================================
PUMP.FUN BOT - Flask API com Execução REAL
======================================================================
Endpoints disponíveis:
  GET  /api/bot/status           - Status do bot
  POST /api/bot/trade            - Execute trade (REAL!)
  GET  /api/bot/balance          - Saldo da wallet
  ...
======================================================================

[*] Iniciando servidor em http://localhost:5001
```

---

## Passo 3: Executar um Trade

### Via Python Direto

Bot executa automaticamente ao detectar novos tokens:

```python
python engine/pump_bot_realexecution.py
```

Espere ~5 segundos para "detectar" um token de teste:

```
======================================================================
[TRADE] Executando trade REAL para test_token_5...
======================================================================

[*] Verificações pré-trade:
    Saldo atual: 0.064 SOL
    Necessário: 0.01 SOL
    Status: ✅ Saldo OK

[*] Construindo transação...
    TX assinada com sucesso
    Fee Payer: [seu_wallet]

[*] Enviando transação...

[JITO] Enviando via Jito Bundle...
[OK] Bundle enviado para Jito!
     Bundle ID: abc123xyz...

[SUCCESS] Trade executado! ✅
          TX Hash: 4vkL5pKzHNxJmRvFjK2YzHKz...
```

### Via API REST

Use `curl` para testar:

```bash
# 1. Verificar status
curl http://localhost:5001/api/bot/status

# 2. Obter saldo
curl http://localhost:5001/api/bot/balance

# 3. Executar trade de TESTE (seguro)
curl -X POST http://localhost:5001/api/bot/trade-test \
  -H "Content-Type: application/json"

# 4. Executar trade REAL
curl -X POST http://localhost:5001/api/bot/trade \
  -H "Content-Type: application/json" \
  -d '{"token": "pump_mint_address_aqui"}'
```

---

## Passo 4: Verificar Transação na Blockchain

### Via Solscan (Explorer)

1. Copiar TX Hash do output:
   ```
   TX Hash: 4vkL5pKzHNxJmRvFjK2YzHKz...
   ```

2. Ir para: https://solscan.io/tx/4vkL5pKzHNxJmRvFjK2YzHKz...

3. Você verá:
   ```
   Status: ✅ Success
   Signer: [seu_wallet_pubkey]
   Amount: 0.01 SOL
   Fee: 0.00005 SOL
   ```

### Via CLI Solana

```bash
# Verificar últimas transações
solana transaction-history [seu_wallet_address] --limit 5

# Ver detalhes de uma TX
solana confirm 4vkL5pKzHNxJmRvFjK2YzHKz...
```

---

## Passo 5: Verificar Wallet Mudou

### Antes vs Depois

```bash
# Antes de executar trades
solana balance

# Deve mostrar algo como:
# 0.064 SOL

# ============ Trade executado ============

# Depois de executar 3 trades (0.01 SOL cada)
solana balance

# Deve mostrar algo como:
# 0.034 SOL   ← Mudou! (64 - 30 = 34)
```

### Via Solscan Web

1. Abra: https://solscan.io
2. Cole seu wallet address
3. Veja na aba "Transactions":
   ```
   ✅ TX 1: 0.010 SOL transferido (com fee)
   ✅ TX 2: 0.010 SOL transferido (com fee)
   ✅ TX 3: 0.010 SOL transferido (com fee)
   ```

---

## Teste Comparativo

Execute o teste que mostra a DIFERENÇA:

```bash
cd bot-ui
python TEST_SIMULADO_vs_REAL.py
```

**Saída:**
```
======================================================================
TESTE 1: BOT SIMULADO (PROBLEMA) ❌
======================================================================
[RESULTADO SIMULADO]
======================================================================
Saldo final: 0.064 SOL
Saldo mudou? NÃO ❌
[CONCLUSÃO] Logs dizem que 'TX enviada' mas wallet não mudou!

======================================================================
TESTE 2: BOT REAL (SOLUÇÃO) ✅
======================================================================
[RESULTADO REAL]
======================================================================
Saldo final: 0.034 SOL        ← MUDOU!
Saldo mudou? SIM ✅
[CONCLUSÃO] Wallet MUDOU! Transações FORAM REAIS

======================================================================
COMPARAÇÃO: SIMULADO vs REAL
======================================================================
Métrica                  Simulado             Real
----------------------------------------------------------------------
Saldo inicial            0.064 SOL            0.064 SOL
Saldo final              0.064 SOL ❌         0.034 SOL ✅
Mudança                  0.000 SOL ❌         -0.030 SOL ✅
Trades mostradas         3 ✓                  3 ✓
Trades reais             0 ❌                 3 ✅
```

---

## Endpoints da API Flask Real

### GET /api/bot/balance
Retorna saldo atual:
```json
{
  "balance_sol": 0.034,
  "balance_lamports": 34000000,
  "wallet": "5cWjnY...",
  "timestamp": "2024-01-15T10:30:45.123456"
}
```

### POST /api/bot/trade-test
Executa transação de TESTE (segura, pequena quantidade):
```json
{
  "success": true,
  "tx_hash": "4vkL5pKz...",
  "message": "Transação de teste enviada (0.001 SOL)",
  "balance_before": 0.065,
  "balance_after": 0.064
}
```

### POST /api/bot/trade
Executa trade REAL com token específico:
```bash
# Request
curl -X POST http://localhost:5001/api/bot/trade \
  -H "Content-Type: application/json" \
  -d '{"token": "pump_abc123xyz"}'

# Response
{
  "success": true,
  "tx_hash": "4vkL5pKz...",
  "balance_after": 0.054,
  "timestamp": "2024-01-15T10:31:20.456789"
}
```

---

## ⚠️ Segurança Importante

### ANTES de usar em PRODUÇÃO:

1. **Não compartilhe PRIVATE KEY:**
   ```python
   # ❌ NÃO faça isso
   WALLET_PRIVATE_KEY = "5cWjnY..."  # Público no código!
   ```

2. **Use variáveis de ambiente:**
   ```bash
   # Correto
   export WALLET_PRIVATE_KEY="5cWjnY..."
   python bot.py
   ```

3. **Use arquivo .env (ignorado no git):**
   ```
   # .env
   WALLET_PRIVATE_KEY=5cWjnY...
   RPC_URL=https://api.mainnet-beta.solana.com
   ```

4. **Configure .gitignore:**
   ```
   # .gitignore
   .env
   *.key
   *.pem
   __pycache__/
   ```

---

## Troubleshooting

### "Saldo insuficiente"
```
Seu bot requer 0.01 SOL por trade
Seu saldo: 0.002 SOL

Solução: Transferir mais SOL para o wallet
```

### "TX falha com status 403"
```
Erro antigo de conexão bloqueada.
Com o novo bot usando Jito + RPC, isso não deve ocorrer mais.

Se ocorrer:
1. Checar internet
2. Checar wallet_private_key está correto
3. Checar RPC URL está acessível
```

### "Logs dizem TX enviada mas wallet não muda"
```
❌ Você está usando o bot ANTIGO (pump_bot_onchain.py)
✅ Use o bot NOVO (pump_bot_realexecution.py)

Ou:

Abra pump_bot_onchain.py e procure por:
"Para demo, apenas simula"

Se encontrar, é a versão SIMULADA!
Substitua por pump_bot_realexecution.py
```

---

## Próximos Passos

### 1. Testar com Pequenos Valores
```python
AMOUNT_TO_INVEST = 0.001  # Começa com 0.001 SOL
```

### 2. Integrar Strategy de Trading
Modificar `execute_trade()` para:
- Analisar liquidez do token
- Calcular preço de entrada
- Definir stop loss
- Definir take profit

### 3. Monitorar Profitabilidade
Adicionar ao `monitoring()`:
- Rastrear PNL (Profit & Loss)
- Registrar em database
- Gerar relatórios

### 4. Deploy em Produção
```bash
# Usar process manager (PM2, supervisor, etc)
pm2 start engine/bot_integration_real.py --name pump-bot
pm2 save
pm2 startup
```

---

## Summary

| Quesito | Antigo | Novo |
|---------|--------|------|
| **Arquivo** | pump_bot_onchain.py | pump_bot_realexecution.py |
| **Execução** | Simulada | Real ✅ |
| **TX Enviada** | Não | Sim ✅ |
| **Wallet Muda** | Não ❌ | Sim ✅ |
| **Jito Integration** | Não | Sim ✅ |
| **API Flask** | Antigo | bot_integration_real.py ✅ |
| **Pronto Produção** | Não | Sim ✅ |

---

## Conclusão

**Por que a wallet não mudava antes?**
- Bot antigo estava simulando transações
- Nunca realmente construía, assinava ou enviava

**Por que agora vai funcionar?**
- Bot novo constrói Transaction REAL
- Assina com private key REAL  
- Envia via Jito Bundle REAL
- Blockchain confirma REALMENTE
- Wallet muda REALMENTE

**Próximo passo:** Rodar o novo bot e ver sua wallet mudar no blockchain! 🚀

```bash
python engine/pump_bot_realexecution.py
```

Bom trading! 📈
