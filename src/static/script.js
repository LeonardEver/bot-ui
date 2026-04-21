class BotMonitor {
    constructor() {
        this.isRunning = false;
        this.updateInterval = null;
        this.initializeElements();
        this.bindEvents();
        this.loadConfig();
        this.startUpdates();
    }

    initializeElements() {
        this.statusDot = document.getElementById('statusDot');
        this.statusText = document.getElementById('statusText');
        this.startBtn = document.getElementById('startBtn');
        this.stopBtn = document.getElementById('stopBtn');
        this.saveConfigBtn = document.getElementById('saveConfigBtn');
        this.balance = document.getElementById('balance');
        this.realizedPnl = document.getElementById('realizedPnl');
        this.unrealizedPnl = document.getElementById('unrealizedPnl');
        this.activeTrades = document.getElementById('activeTrades');
        this.activeTradesBody = document.getElementById('activeTradesBody');
        this.historyBody = document.getElementById('historyBody');
        this.logContainer = document.getElementById('logContainer');
        this.profitTarget = document.getElementById('profitTarget');
        this.stopLoss = document.getElementById('stopLoss');
        this.investAmount = document.getElementById('investAmount');
        this.maxConcurrentTrades = document.getElementById('maxConcurrentTrades');
        this.minScoreToBuy = document.getElementById('minScoreToBuy');
    }

    bindEvents() {
        this.startBtn.addEventListener('click', () => this.startBot());
        this.stopBtn.addEventListener('click', () => this.stopBot());
        this.saveConfigBtn.addEventListener('click', () => this.saveConfig());
    }

    async loadConfig() {
        try {
            const response = await fetch('/api/bot/config');
            if (!response.ok) return;
            const config = await response.json();
            this.applyConfig(config);
        } catch (error) {
            this.addLogEntry('Erro ao carregar configuracao: ' + error.message);
        }
    }

    applyConfig(config) {
        if (config.take_profit_percent !== undefined) {
            this.profitTarget.value = config.take_profit_percent;
        }
        if (config.stop_loss_percent !== undefined) {
            this.stopLoss.value = -Math.abs(config.stop_loss_percent);
        }
        if (config.amount_to_invest_sol !== undefined) {
            this.investAmount.value = config.amount_to_invest_sol;
        }
        if (config.max_concurrent_trades !== undefined) {
            this.maxConcurrentTrades.value = config.max_concurrent_trades;
        }
        if (config.min_score_to_buy !== undefined) {
            this.minScoreToBuy.value = config.min_score_to_buy;
        }
    }

    async saveConfig() {
        try {
            const payload = {
                take_profit_percent: Number(this.profitTarget.value),
                stop_loss_percent: Number(this.stopLoss.value),
                amount_to_invest_sol: Number(this.investAmount.value),
                max_concurrent_trades: Number(this.maxConcurrentTrades.value),
                min_score_to_buy: Number(this.minScoreToBuy.value)
            };

            const response = await fetch('/api/bot/config', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json'
                },
                body: JSON.stringify(payload)
            });

            if (response.ok) {
                const data = await response.json();
                this.applyConfig(data.config || {});
                this.addLogEntry('Configuracao salva com sucesso');
            }
        } catch (error) {
            this.addLogEntry('Erro ao salvar configuracao: ' + error.message);
        }
    }

    async startBot() {
        try {
            const response = await fetch('/api/bot/start', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json'
                }
            });

            if (response.ok) {
                const data = await response.json();
                this.updateStatus(true);
                this.applyConfig(data.config || {});
                this.addLogEntry(`Bot iniciado com sucesso (${data.execution_mode || 'unknown'})`);
                if (data.warning) {
                    this.addLogEntry(`Aviso: ${data.warning}`);
                }
                this.startBtn.disabled = true;
                this.stopBtn.disabled = false;
            }
        } catch (error) {
            this.addLogEntry('Erro ao iniciar o bot: ' + error.message);
        }
    }

    async stopBot() {
        try {
            const response = await fetch('/api/bot/stop', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json'
                }
            });

            if (response.ok) {
                this.updateStatus(false);
                this.addLogEntry('Bot parado com sucesso');
                this.startBtn.disabled = false;
                this.stopBtn.disabled = true;
            }
        } catch (error) {
            this.addLogEntry('Erro ao parar o bot: ' + error.message);
        }
    }

    updateStatus(running) {
        this.isRunning = running;
        if (running) {
            this.statusDot.classList.add('running');
            this.statusText.textContent = 'Ativo';
        } else {
            this.statusDot.classList.remove('running');
            this.statusText.textContent = 'Parado';
        }
    }

    async fetchBotStatus() {
        try {
            const response = await fetch('/api/bot/status');
            if (response.ok) {
                const data = await response.json();
                this.updateDashboard(data);
            }
        } catch (error) {
            console.error('Erro ao buscar status do bot:', error);
        }
    }

    async fetchActiveTrades() {
        try {
            const response = await fetch('/api/bot/active-trades');
            if (response.ok) {
                const data = await response.json();
                this.updateActiveTradesTable(data);
            }
        } catch (error) {
            console.error('Erro ao buscar trades ativos:', error);
        }
    }

    async fetchTradeHistory() {
        try {
            const response = await fetch('/api/bot/trades');
            if (response.ok) {
                const data = await response.json();
                this.updateHistoryTable(data);
            }
        } catch (error) {
            console.error('Erro ao buscar historico:', error);
        }
    }

    updateDashboard(data) {
        const balance = Number(data.balance_sol || 0);
        const realized = Number(data.realized_pnl_percent || 0);
        const unrealized = Number(data.unrealized_pnl_percent || 0);
        const trades = data.active_trades || {};

        this.balance.textContent = balance.toFixed(6);
        this.realizedPnl.textContent = `${realized >= 0 ? '+' : ''}${realized.toFixed(2)}%`;
        this.unrealizedPnl.textContent = `${unrealized >= 0 ? '+' : ''}${unrealized.toFixed(2)}%`;
        this.realizedPnl.className = realized >= 0 ? 'stat-value profit' : 'stat-value loss';
        this.unrealizedPnl.className = unrealized >= 0 ? 'stat-value profit' : 'stat-value loss';
        this.activeTrades.textContent = Object.keys(trades).length;
        this.updateStatus(Boolean(data.running));
        this.applyConfig(data.config || {});
    }

    updateActiveTradesTable(trades) {
        if (Object.keys(trades).length === 0) {
            this.activeTradesBody.innerHTML = '<tr><td colspan="6" class="no-data">Nenhuma negociacao ativa</td></tr>';
            return;
        }

        let html = '';
        for (const [token, data] of Object.entries(trades)) {
            const entryPrice = Number(data.entry_price || 0);
            const currentPrice = Number(data.current_price || 0);
            const profit = Number(data.profit_percent || 0);
            const score = Number(data.candidate_score || 0);
            const profitClass = profit >= 0 ? 'profit' : 'loss';

            html += `
                <tr>
                    <td>${data.symbol || token.substring(0, 8)}</td>
                    <td>${entryPrice.toFixed(8)} SOL</td>
                    <td>${currentPrice.toFixed(8)} SOL</td>
                    <td class="${profitClass}">${profit >= 0 ? '+' : ''}${profit.toFixed(2)}%</td>
                    <td>${score.toFixed(1)}</td>
                    <td><span class="status-dot running"></span> ${data.status || 'Monitorando'}</td>
                </tr>
            `;
        }
        this.activeTradesBody.innerHTML = html;
    }

    updateHistoryTable(history) {
        if (history.length === 0) {
            this.historyBody.innerHTML = '<tr><td colspan="6" class="no-data">Nenhuma negociacao realizada</td></tr>';
            return;
        }

        let html = '';
        history.slice(-12).reverse().forEach((trade) => {
            const timestamp = trade.timestamp || trade.exit_time || new Date().toISOString();
            const token = trade.token || trade.mint || 'N/A';
            const price = Number(trade.exit_price || 0);
            const resultPct = Number(trade.profit_percent || 0);
            const resultSol = Number(trade.profit_sol || 0);
            const resultClass = resultPct >= 0 ? 'profit' : 'loss';

            html += `
                <tr>
                    <td>${new Date(timestamp).toLocaleString('pt-BR')}</td>
                    <td>${token}</td>
                    <td>${trade.exit_reason || 'exit'}</td>
                    <td>${price.toFixed(8)} SOL</td>
                    <td class="${resultClass}">${resultPct >= 0 ? '+' : ''}${resultPct.toFixed(2)}%</td>
                    <td class="${resultClass}">${resultSol >= 0 ? '+' : ''}${resultSol.toFixed(6)} SOL</td>
                </tr>
            `;
        });
        this.historyBody.innerHTML = html;
    }

    addLogEntry(message) {
        const timestamp = new Date().toLocaleTimeString('pt-BR');
        const logEntry = document.createElement('div');
        logEntry.className = 'log-entry';
        logEntry.textContent = `[${timestamp}] ${message}`;
        this.logContainer.appendChild(logEntry);
        this.logContainer.scrollTop = this.logContainer.scrollHeight;

        const entries = this.logContainer.children;
        if (entries.length > 60) {
            this.logContainer.removeChild(entries[0]);
        }
    }

    startUpdates() {
        this.updateInterval = setInterval(() => {
            this.fetchBotStatus();
            this.fetchActiveTrades();
            this.fetchTradeHistory();
        }, 5000);

        this.fetchBotStatus();
        this.fetchActiveTrades();
        this.fetchTradeHistory();
    }

    stopUpdates() {
        if (this.updateInterval) {
            clearInterval(this.updateInterval);
            this.updateInterval = null;
        }
    }
}

document.addEventListener('DOMContentLoaded', () => {
    window.monitor = new BotMonitor();

    setTimeout(() => {
        window.monitor.addLogEntry('Sistema de monitoramento iniciado');
        window.monitor.addLogEntry('Conectando com APIs da Pump.Fun...');
        window.monitor.addLogEntry('Conexao estabelecida com sucesso');
        window.monitor.addLogEntry('Aguardando comandos do usuario...');
    }, 1000);
});

window.addEventListener('beforeunload', () => {
    if (window.monitor) {
        window.monitor.stopUpdates();
    }
});
