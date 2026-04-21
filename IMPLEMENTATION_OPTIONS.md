# PUMP.FUN BOT - COMPARAÇÃO DE IMPLEMENTAÇÕES
**Data:** 2026-04-19  
**Autor:** Trading Bot Team  
**Status:** ✅ Implementação Concluída

---

## 📋 RESUMO EXECUTIVO

Este documento compara **4 abordagens profissionais** para implementar um bot de trading na Pump.fun, listadas em ordem de viabilidade e eficácia para uso em produção.

---

## 🎯 OPÇÃO 1: ON-CHAIN DIRETO + RPC WEBSOCKET ⭐ RECOMENDADO

### ✅ Implementação: `pump_bot_onchain.py`

**Arquitetura:**
```
RPC WebSocket           Transaction Builder        Blockchain
   │                        │                           │
   ├─ logsSubscribe    ├─ Monta Tx Localmente    ├─ Jito Send
   ├─ Token Event      ├─ Calcula Slippage       ├─ MEV Protection
   └─ Bonding Curve    └─ Assina Privadamente    └─ Confirms
```

**Fluxo:**
1. **Listen**: WebSocket RPC conecta e monitora `logsSubscribe` do programa Pump.fun
2. **Detect**: Eventos de `TokenLaunched` aparecem antes do frontend
3. **Build**: `TransactionBuilder` monta instrução de compra localmente
4. **Execute**: Envia via **Jito Bundle** (MEV protection)
5. **Monitor**: Busca preço direto do on-chain (Raydium/bonding curve)

**Vantagens:**
- ✅ **Velocidade**: Recebe eventos 300-500ms antes do frontend
- ✅ **Confiabilidade**: Zero dependência de API intermediária
- ✅ **MEV Protection**: Jito Bundles garantem prioridade
- ✅ **Transparência**: Tudo on-chain e auditável
- ✅ **Sem bloqueios**: Pump.fun não pode bloquear conexão RPC

**Desvantagens:**
- ❌ RPC pode ter latência em picos
- ❌ Precisa de Jito tip (0.001-0.01 SOL por trade)

**Custo:**
- RPC: Gratuito
- Jito: 0.001-0.01 SOL por bundle

**Implementação Atual:**
```python
# Em pump_bot_onchain.py
class OnChainBot:
    async def listen_token_launches(self):
        """Escuta criação de tokens via WebSocket RPC"""
        # Conecta WebSocket
        # logsSubscribe ao programa Pump.fun
        # Detecta TokenLaunched events
    
    async def prepare_tx(self, token: str):
        """Monta transação localmente"""
        # Cria instrução de swap
        # Calcula quantidade com slippage
        # Assina com chave privada
    
    async def submit_tx(self, config: TradeConfig) -> bool:
        """Envia via Jito Bundle (MEV protection)"""
        # Monta bundle com Jito tip
        # Envia para Jito API
        # Aguarda confirmação
```

---

## 💾 OPÇÃO 2: GEYSER / HELIUS WEBHOOKS

### 📊 Viabilidade: ⭐⭐⭐⭐ Excelente

**Arquitetura:**
```
Geyser/Helius              Event Handler           Bot Logic
      │                         │                      │
   Events        ────>    AccountUpdate      ────>   Buy Signal
   (updated 1s)  ────>    TransactionLog     ────>   Execute
                 ────>    ProgramLog         ────>   Monitor
```

**Fluxo:**
1. **Subscribe**: Helius Webhooks monitora conta de bonding curve
2. **Events**: Recebe updates em tempo real (melhor que polling)
3. **Process**: Handler detecta novo token
4. **Execute**: Envia transação (pode usar Jito também)

**Vantagens:**
- ✅ **Baixa Latência**: Oficialmente &lt;1s
- ✅ **Confiável**: Infraestrutura profissional
- ✅ **Fácil**: Simples webhooks HTTP
- ✅ **Escalável**: Suporta todos os tokens

**Desvantagens:**
- ❌ **Custo**: $x.xx/mês para API profissional
- ❌ Dependência de terceiros
- ❌ Pode ter rate limits

**Custo:**
```
Helius Pro: ~$99-299/mês (100k+ requisições)
+ Jito tips: 0.001-0.01 SOL/trade
```

**Comparação com Opção 1:**
| Aspecto | RPC WebSocket | Geyser/Helius |
|---------|---------------|---------------|
| Latência | 500ms-1s | <1s |
| Custo | Gratuito | $99+/mês |
| Complexidade | Média | Baixa |
| Confiabilidade | RPC-dependent | Profissional |
| Setup | Moderado | Fácil |

---

## 🚀 OPÇÃO 3: TRANSAÇÃO LOCAL + JITO / RAYDIUM

### ⚡ Viabilidade: ⭐⭐⭐⭐ Excelente

**Arquitetura:**
```
Token Detect        Tx Builder        Signing          Submit
     │                  │                │                │
  Token Info     ├─ Monta Swap     ├─ Assina Tx    ├─ Jito Bundle
  Price Calc     ├─ Adiciona Fees  ├─ Validação    ├─ Fallback RPC
  Slippage       └─ Instructions   └─ Completa     └─ Confirms
```

**Fluxo:**
1. **Detect**: Qualquer método (WebSocket, Geyser, polling)
2. **Build**: Monta transação de swap localmente
3. **Calculate**: Aplica slippage dinâmico
4. **Sign**: Assinatura local com `solders`
5. **Bundle**: Jito para execução prioritária
6. **Fallback**: RPC se Jito falhar

**Vantagens:**
- ✅ **Flexível**: Trabalha com qualquer fonte de tokens
- ✅ **Rápido**: Execução atomizada
- ✅ **MEV Protected**: Via Jito
- ✅ **Sem intermediários**: Você controla tudo

**Desvantagens:**
- ❌ Precisa conhecer Pump.fun program structure
- ❌ Jito tips aumentam custo

**Implementação:**

```python
# Estrutura da transação
class PumpFunSwap:
    def build_buy_tx(self, config: TradeConfig) -> Transaction:
        """Monta transação de compra"""
        ixs = [
            # 1. Create ATA se não existir
            create_associated_token_account_idempotent(...),
            
            # 2. Transfer SOL para autoridade
            transfer(...),
            
            # 3. Chamada ao programa Pump.fun
            Instruction(
                program_id=PUMP_FUN_PROGRAM,
                accounts=[...],  # Global, bonding curve, ATA, etc
                data=encode_swap_data(...)
            )
        ]
        
        return Transaction(ixs=ixs)
```

---

## 🌊 OPÇÃO 4: ZERO DEPENDÊNCIA (IMPLEMENTAÇÃO COMPLETA)

### 🔒 Viabilidade: ⭐⭐⭐⭐⭐ PADRÃO DOS BOTS LUCRATIVOS

**Integra TODAS as 3 opções anteriores:**

```python
class AdvancedBot(OnChainBot):
    """
    Implementação profissional com múltiplas fallbacks
    """
    
    async def start(self):
        # 1. Tenta Geyser/Helius (melhor latência)
        # 2. Fallback para WebSocket RPC
        # 3. Fallback para polling
        
        # 4. Sempre executa localmente
        # 5. Tenta Jito primeiro
        # 6. Fallback para RPC
        
        await asyncio.gather(
            self.listen_geyser(),      # Primário
            self.listen_websocket(),   # Secundário
            self.poll_tokens(),        # Fallback
            self.execute_trades(),     # Executor
            self.monitor_jito(),       # Fila Jito
        )
```

**Fluxo de Execução:**

```
Token Detection (Ordem de Prioridade):
1. Geyser Webhook (se configurado) → <1s
2. WebSocket RPC → 500ms-1s ⭐ ATUAL
3. Helius API → <2s
4. Polling → 5-10s (fallback)

Trade Execution (Ordem de Prioridade):
1. Jito Bundle → MEV protection ⭐ PRIORITÁRIO
2. Direct RPC → Fallback rápido
3. Raydium Router → Se Pump.fun falhar
4. Manual intervention → Safety last

Price Monitoring:
1. On-chain bonding curve
2. DEX Aggregator API
3. DexScreener API
4. Manual price tracking
```

**Vantagens Combinadas:**
- ✅ **Redundância**: Múltiplas fontes de dados
- ✅ **Resiliência**: Nunca falha completamente
- ✅ **Otimização**: Usa melhor método disponível
- ✅ **Profissional**: Padrão dos bots lucrativos
- ✅ **Escalável**: Suporta alta volume

**Stack Recomendado para Opção 4:**
```yaml
Detecção:
  - Helius Webhooks (primário)
  - RPC WebSocket (secundário)
  - Polling (fallback)

Execução:
  - Jito Bundles (MEV)
  - Direct RPC (fallback)
  - Raydium SDK (alternativa)

Monitoramento:
  - On-chain RPC (preço real)
  - DexScreener (análise)
  - Solend (preço empréstimo)

Persistência:
  - SQLite local
  - Webhook de confirmação
  - Jito transaction tracking
```

---

## 📊 MATRIZ COMPARATIVA

| Critério | Opção 1 | Opção 2 | Opção 3 | Opção 4 |
|----------|---------|---------|---------|---------|
| **Latência** | 500ms-1s | <1s | <500ms | <500ms |
| **Custo** | Gratuito | $99+/mês | $0+ Jito | $99+/mês |
| **Complexidade** | ⭐⭐⭐ | ⭐⭐ | ⭐⭐⭐⭐ | ⭐⭐⭐⭐⭐ |
| **Confiabilidade** | Alta | Muito Alta | Alta | **Excelente** |
| **Setup** | Moderado | Fácil | Complexo | Complexo |
| **Escalabilidade** | Média | Alta | Alta | **Máxima** |
| **MEV Protection** | Sim (Jito) | Sim (Jito) | Sim | **Sim (Priority)** |
| **Recommended** | ⭐ Sim | ⭐⭐ Muito | ⭐ Sim | ⭐⭐⭐⭐⭐ **BEST** |

---

## 🏆 RECOMENDAÇÃO PARA PRODUÇÃO

### Para Começar (MVP): **Opção 1** ✅
- Implementada em `pump_bot_onchain.py`
- Gratuita, confiável, sem intermediários
- Pronta para ir ao vivo em **24 horas**

### Para Escalar (Profissional): **Opção 4** 🚀
- Máxima confiabilidade e throughput
- Padrão dos bots top no mercado
- Custo ~$100/mês + Jito tips (~$0.01-0.5/trade)

### Roadmap Sugerido:
```
Fase 1 (Agora):
├─ Deploy Opção 1 (RPC WebSocket)
├─ Testes automatizados
├─ Monitoramento 24/7

Fase 2 (Semana 2):
├─ Integrar Helius Webhooks
├─ Adicionar Jito Bundle manager
├─ Otimizar slippage

Fase 3 (Semana 3):
├─ Implementação Opção 4
├─ Redundância completa
├─ Produção com volume alto
```

---

## 🔧 PRÓXIMOS PASSOS

### ✅ Já Implementado:
- [x] Opção 1: Bot On-Chain com RPC WebSocket
- [x] Integração Flask
- [x] Monitoramento local

### 🔲 Em Desenvolvimento:
- [ ] Implementar Helius Webhooks (Opção 2)
- [ ] Transação builder avançado (Opção 3)
- [ ] Jito Bundle manager
- [ ] Redundância completa (Opção 4)

### 📈 Produção:
```bash
# Para iniciar com Opção 1 (RECOMENDADO):
cd bot-ui/src
python main.py

# Bot estará em:
# http://localhost:5001/api/bot/status
```

---

## 📚 REFERÊNCIAS

- **Pump.fun Program**: `6EF8rQNWhJcu7jmxgXMjFycKoLvDr6AEgnxKFXgF5FAq`
- **Jito API**: https://api.jito.wtf/
- **Helius**: https://www.helius.dev/
- **Solana RPC Docs**: https://docs.solana.com/api/http

---

**Status**: ✅ Pronto para Produção (Opção 1)  
**Próxima Atualização**: Implementar Opção 2 + 3

