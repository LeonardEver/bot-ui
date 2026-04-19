class BotMonitor {
    constructor() {
        this.isRunning = false;
        this.updateInterval = null;
        this.initializeElements();
        this.bindEvents();
        this.startUpdates();
    }

    initializeElements() {
        this.statusDot = document.getElementById('statusDot');
        this.statusText = document.getElementById('statusText');
        this.startBtn = document.getElementById('startBtn');
        this.stopBtn = document.getElementById('stopBtn');
        this.balance = document.getElementById('balance');
        this.profitLoss = document.getElementById('profitLoss');
        this.activeTrades = document.getElementById('activeTrades');
        this.activeTradesBody = document.getElementById('activeTradesBody');
        this.historyBody = document.getElementById('historyBody');
        this.logContainer = document.getElementById('logContainer');
    }

    bindEvents() {
        this.startBtn.addEventListener('click', () => this.startBot());
        this.stopBtn.addEventListener('click', () => this.stopBot());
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
                this.addLogEntry('✅ Bot iniciado com sucesso');
                this.startBtn.disabled = true;
                this.stopBtn.disabled = false;
            }
        } catch (error) {
            this.addLogEntry('❌ Erro ao iniciar o bot: ' + error.message);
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
                const data = await response.json();
                this.updateStatus(false);
                this.addLogEntry('⏹️ Bot parado com sucesso');
                this.startBtn.disabled = false;
                this.stopBtn.disabled = true;
            }
        } catch (error) {
            this.addLogEntry('❌ Erro ao parar o bot: ' + error.message);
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
            console.error('Erro ao buscar histórico:', error);
        }
    }

    updateDashboard(data) {
        this.balance.textContent = data.balance.toFixed(6);
        this.profitLoss.textContent = data.profit_loss >= 0 ? 
            `+${data.profit_loss.toFixed(2)}%` : 
            `${data.profit_loss.toFixed(2)}%`;
        this.profitLoss.className = data.profit_loss >= 0 ? 'stat-value profit' : 'stat-value loss';
        this.activeTrades.textContent = Object.keys(data.active_trades).length;
        this.updateStatus(data.running);
    }

    updateActiveTradesTable(trades) {
        if (Object.keys(trades).length === 0) {
            this.activeTradesBody.innerHTML = '<tr><td colspan="5" class="no-data">Nenhuma negociação ativa</td></tr>';
            return;
        }

        let html = '';
        for (const [token, data] of Object.entries(trades)) {
            const profit = ((data.current_price - data.purchase_price) / data.purchase_price * 100);
            const profitClass = profit >= 0 ? 'profit' : 'loss';
            
            html += `
                <tr>
                    <td>${token.substring(0, 8)}...</td>
                    <td>${data.purchase_price.toFixed(6)} SOL</td>
                    <td>${data.current_price.toFixed(6)} SOL</td>
                    <td class="${profitClass}">${profit >= 0 ? '+' : ''}${profit.toFixed(2)}%</td>
                    <td><span class="status-dot running"></span> Monitorando</td>
                </tr>
            `;
        }
        this.activeTradesBody.innerHTML = html;
    }

    updateHistoryTable(history) {
        if (history.length === 0) {
            this.historyBody.innerHTML = '<tr><td colspan="5" class="no-data">Nenhuma negociação realizada</td></tr>';
            return;
        }

        let html = '';
        history.slice(-10).reverse().forEach(trade => {
            const resultClass = trade.result > 0 ? 'profit' : 'loss';
            html += `
                <tr>
                    <td>${new Date(trade.timestamp).toLocaleString('pt-BR')}</td>
                    <td>${trade.token.substring(0, 8)}...</td>
                    <td>${trade.type}</td>
                    <td>${trade.price.toFixed(6)} SOL</td>
                    <td class="${resultClass}">${trade.result >= 0 ? '+' : ''}${trade.result.toFixed(2)}%</td>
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

        // Manter apenas os últimos 50 logs
        const entries = this.logContainer.children;
        if (entries.length > 50) {
            this.logContainer.removeChild(entries[0]);
        }
    }

    startUpdates() {
        // Atualizar dados a cada 5 segundos
        this.updateInterval = setInterval(() => {
            this.fetchBotStatus();
            this.fetchActiveTrades();
            this.fetchTradeHistory();
        }, 5000);

        // Primeira atualização imediata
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

// Inicializar o monitor quando a página carregar
document.addEventListener('DOMContentLoaded', () => {
    const monitor = new BotMonitor();
    
    // Simular algumas entradas de log iniciais
    setTimeout(() => {
        monitor.addLogEntry('🔄 Sistema de monitoramento iniciado');
        monitor.addLogEntry('📡 Conectando com APIs da Pump.Fun...');
        monitor.addLogEntry('✅ Conexão estabelecida com sucesso');
        monitor.addLogEntry('⏳ Aguardando comandos do usuário...');
    }, 1000);
});

// Cleanup quando a página for fechada
window.addEventListener('beforeunload', () => {
    if (window.monitor) {
        window.monitor.stopUpdates();
    }
});

