"""
Low-latency transaction executor with RPC fallback and Jito-ready private submission path.
"""

import base64
import os
import time
from dataclasses import dataclass
from typing import List, Optional

import requests
from env_loader import load_local_env

load_local_env(os.path.dirname(__file__))


@dataclass
class ExecutionResult:
    success: bool
    signature: str = ""
    endpoint: str = ""
    via: str = ""
    latency_ms: int = 0
    attempts: int = 0
    error: str = ""


class PriorityFeeManager:
    """Reads network fee pressure directly from RPC."""

    def __init__(self, rpc_urls: List[str], timeout: int = 5):
        self.rpc_urls = rpc_urls
        self.timeout = timeout

    def get_recommended_micro_lamports(self, fallback: int = 50_000) -> int:
        fees = []
        payload = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "getRecentPrioritizationFees",
            "params": [[]],
        }

        for rpc_url in self.rpc_urls:
            try:
                response = requests.post(rpc_url, json=payload, timeout=self.timeout)
                response.raise_for_status()
                data = response.json()
                for row in data.get("result", []):
                    fee = row.get("prioritizationFee")
                    if isinstance(fee, int) and fee > 0:
                        fees.append(fee)
            except Exception:
                continue

        if not fees:
            return fallback

        fees.sort()
        percentile_index = int(len(fees) * 0.75)
        percentile_index = min(percentile_index, len(fees) - 1)
        return max(fallback, fees[percentile_index])


class JitoBundleClient:
    """Private tx submission path. Works as a real client when configured, mock otherwise."""

    def __init__(self):
        self.block_engine_url = os.getenv("JITO_BLOCK_ENGINE_URL", "").strip()
        self.auth_header = os.getenv("JITO_AUTH_HEADER", "").strip()
        self.timeout = int(os.getenv("JITO_TIMEOUT_SEC", "5"))

    @property
    def enabled(self) -> bool:
        return bool(self.block_engine_url)

    def submit_bundle(self, encoded_transactions: List[str]) -> ExecutionResult:
        if not self.enabled:
            return ExecutionResult(success=False, via="jito", error="jito_not_configured")

        start = time.perf_counter()
        headers = {"Content-Type": "application/json"}
        if self.auth_header:
            headers["x-jito-auth"] = self.auth_header

        payload = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "sendBundle",
            "params": [encoded_transactions],
        }

        try:
            response = requests.post(
                self.block_engine_url,
                json=payload,
                headers=headers,
                timeout=self.timeout,
            )
            response.raise_for_status()
            result = response.json()
            if "error" in result:
                return ExecutionResult(
                    success=False,
                    via="jito",
                    latency_ms=int((time.perf_counter() - start) * 1000),
                    error=str(result["error"]),
                )

            bundle_id = result.get("result", "")
            return ExecutionResult(
                success=True,
                signature=str(bundle_id),
                endpoint=self.block_engine_url,
                via="jito",
                latency_ms=int((time.perf_counter() - start) * 1000),
                attempts=1,
            )
        except Exception as e:
            return ExecutionResult(
                success=False,
                via="jito",
                endpoint=self.block_engine_url,
                latency_ms=int((time.perf_counter() - start) * 1000),
                error=str(e),
            )


class DirectRpcTransactionExecutor:
    """Sends signed transactions directly to Solana RPCs with fallback and private-route preference."""

    def __init__(self, rpc_urls: Optional[List[str]] = None):
        env_pool = os.getenv("SOLANA_RPC_POOL", "").strip()
        if rpc_urls is None:
            if env_pool:
                rpc_urls = [url.strip() for url in env_pool.split(",") if url.strip()]
            else:
                rpc_urls = [os.getenv("SOLANA_RPC_URL", "https://api.mainnet-beta.solana.com")]

        self.rpc_urls = rpc_urls
        self.timeout = int(os.getenv("RPC_SEND_TIMEOUT_SEC", "8"))
        self.confirm_timeout_sec = int(os.getenv("RPC_CONFIRM_TIMEOUT_SEC", "20"))
        self.confirm_poll_interval = float(os.getenv("RPC_CONFIRM_POLL_SEC", "0.6"))
        self.priority_fee_manager = PriorityFeeManager(self.rpc_urls)
        self.jito_client = JitoBundleClient()

    def _send_via_rpc(self, rpc_url: str, encoded_tx: str, skip_preflight: bool, max_retries: int) -> ExecutionResult:
        start = time.perf_counter()
        payload = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "sendTransaction",
            "params": [
                encoded_tx,
                {
                    "encoding": "base64",
                    "skipPreflight": skip_preflight,
                    "maxRetries": max_retries,
                    "preflightCommitment": "processed",
                },
            ],
        }
        try:
            response = requests.post(rpc_url, json=payload, timeout=self.timeout)
            response.raise_for_status()
            data = response.json()
            if "error" in data:
                return ExecutionResult(
                    success=False,
                    endpoint=rpc_url,
                    via="rpc",
                    latency_ms=int((time.perf_counter() - start) * 1000),
                    error=str(data["error"]),
                )
            signature = str(data.get("result", ""))
            return ExecutionResult(
                success=True,
                signature=signature,
                endpoint=rpc_url,
                via="rpc",
                latency_ms=int((time.perf_counter() - start) * 1000),
                attempts=1,
            )
        except Exception as e:
            return ExecutionResult(
                success=False,
                endpoint=rpc_url,
                via="rpc",
                latency_ms=int((time.perf_counter() - start) * 1000),
                error=str(e),
            )

    def _confirm_signature(self, rpc_url: str, signature: str) -> bool:
        deadline = time.time() + self.confirm_timeout_sec
        payload = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "getSignatureStatuses",
            "params": [[signature], {"searchTransactionHistory": True}],
        }

        while time.time() < deadline:
            try:
                response = requests.post(rpc_url, json=payload, timeout=self.timeout)
                response.raise_for_status()
                data = response.json()
                values = data.get("result", {}).get("value", [])
                status = values[0] if values else None
                if status and status.get("confirmationStatus") in {"processed", "confirmed", "finalized"}:
                    return True
            except Exception:
                pass
            time.sleep(self.confirm_poll_interval)
        return False

    def send_signed_transaction(
        self,
        tx_bytes: bytes,
        prefer_private: bool = True,
        skip_preflight_on_retry: bool = True,
        max_retries: int = 3,
    ) -> ExecutionResult:
        encoded_tx = base64.b64encode(tx_bytes).decode("ascii")

        if prefer_private:
            jito_result = self.jito_client.submit_bundle([encoded_tx])
            if jito_result.success:
                return jito_result

        last_error = ""
        for attempt in range(1, max_retries + 1):
            for rpc_url in self.rpc_urls:
                result = self._send_via_rpc(
                    rpc_url=rpc_url,
                    encoded_tx=encoded_tx,
                    skip_preflight=(skip_preflight_on_retry and attempt > 1),
                    max_retries=3,
                )
                result.attempts = attempt
                if not result.success:
                    last_error = result.error
                    continue

                if result.signature and self._confirm_signature(rpc_url, result.signature):
                    return result
                last_error = f"signature_not_confirmed via {rpc_url}"

        return ExecutionResult(success=False, via="rpc", error=last_error or "all_rpcs_failed")
