import requests
import time

# Configurações para os filtros de segurança
MIN_LIQUIDITY = 0.1 
SOL_SNIFFER_API_KEY = "9k0c1tmohsm6exdr68np64z6qg0p0r" # Solsniffer API Key

def get_token_data_solsniffer(token_address):
    """Obtém dados do token na Solsniffer."""
    url = f"https://solsniffer.com/api/v2/token/{token_address}"
    headers = {"X-API-KEY": SOL_SNIFFER_API_KEY}

    try:
        response = requests.get(url, headers=headers, timeout=20)
        response.raise_for_status()
        return response.json()
    except requests.RequestException as e:
        print(f"Erro ao buscar dados do token {token_address} na Solsniffer: {e}")
        return None

def is_token_safe(token_address):
    token_data = get_token_data_solsniffer(token_address)
    if not token_data:
        print("❌ Rejeitado: Não foi possível obter dados do token.")
        return False
    
    # Verificar liquidez
    liquidity_data = token_data.get("tokenData", {}).get("liquidityList", [])
    total_liquidity = sum([float(pool.get("amount", 0)) for pool in liquidity_data])
    if total_liquidity < MIN_LIQUIDITY:
        print("❌ Rejeitado: Liquidez insuficiente.")
        return False
    
    # Verificar indicadores de alto risco
    high_risk_details = json.loads(token_data.get("tokenData", {}).get("indicatorData", {}).get("high", {}).get("details", "{}"))
    if high_risk_details.get("Previous scams by owner's wallet found"):
        print("❌ Rejeitado: Carteira do dono envolvida em scams anteriores.")
        return False
    if high_risk_details.get("Freeze risks found"): 
        print("❌ Rejeitado: Risco de congelamento de tokens.")
        return False
    if high_risk_details.get("Token transferability risks found"):
        print("❌ Rejeitado: Risco de transferência bloqueada.")
        return False
    if high_risk_details.get("Very low liquidity"):
        print("❌ Rejeitado: Liquidez muito baixa.")
        return False
    if high_risk_details.get("Significant ownership by top 10 wallets"):
        print("❌ Rejeitado: Concentração significativa em top 10 carteiras.")
        return False
    if high_risk_details.get("Significant ownership by top 20 wallets"):
        print("❌ Rejeitado: Concentração significativa em top 20 carteiras.")
        return False

    print("✅ Token aprovado para compra!")
    return True
