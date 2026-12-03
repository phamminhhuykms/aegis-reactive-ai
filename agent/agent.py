#!/usr/bin/env python3
"""
Aegis Oracle Agent – fetches ETH market data, gets a risk verdict from Groq LLM,
posts it on‑chain and watches the reactive protection loop.

Dependencies: web3, requests
"""

import argparse
import json
import os
import sys
import time
import math
import statistics
from typing import List, Dict, Any

import requests
from web3 import Web3
from eth_account import Account

# --------------------------------------------------------------------------- #
# Configuration (environment)
# --------------------------------------------------------------------------- #
SEPOLIA_RPC = os.getenv(
    "SEPOLIA_RPC", "https://ethereum-sepolia-rpc.publicnode.com"
)
LASNA_RPC = os.getenv("LASNA_RPC", "https://lasna-rpc.rnk.dev/")
DEV_PRIVATE_KEY = os.getenv("DEV_PRIVATE_KEY")
ORACLE_ADDRESS = os.getenv("ORACLE_ADDRESS")
VAULT_ADDRESS = os.getenv("VAULT_ADDRESS")
REACTIVE_ADDRESS = os.getenv("REACTIVE_ADDRESS")
GROQ_API_KEY = os.getenv("GROQ_API_KEY")

# --------------------------------------------------------------------------- #
# Minimal ABIs
# --------------------------------------------------------------------------- #
ORACLE_ABI = json.loads(
    """
[
  {"inputs":[{"internalType":"uint8","name":"verdict","type":"uint8"},
             {"internalType":"uint8","name":"confidence","type":"uint8"},
             {"internalType":"string","name":"reason","type":"string"}],
   "name":"postInference","outputs":[],"stateMutability":"nonpayable","type":"function"},
  {"inputs":[],"name":"inferenceCount","outputs":[{"internalType":"uint256","name":"","type":"uint256"}],
   "stateMutability":"view","type":"function"},
  {"inputs":[],"name":"latestVerdict","outputs":[{"internalType":"uint8","name":"","type":"uint8"}],
   "stateMutability":"view","type":"function"},
  {"inputs":[],"name":"latestConfidence","outputs":[{"internalType":"uint8","name":"","type":"uint8"}],
   "stateMutability":"view","type":"function"},
  {"inputs":[],"name":"latestReason","outputs":[{"internalType":"string","name":"","type":"string"}],
   "stateMutability":"view","type":"function"}
]
"""
)

VAULT_ABI = json.loads(
    """
[
  {"inputs":[],"name":"protectedMode","outputs":[{"internalType":"bool","name":"","type":"bool"}],
   "stateMutability":"view","type":"function"},
  {"inputs":[],"name":"protectionCount","outputs":[{"internalType":"uint256","name":"","type":"uint256"}],
   "stateMutability":"view","type":"function"}
]
"""
)

REACTIVE_ABI = json.loads(
    """
[
  {"inputs":[],"name":"reactionCount","outputs":[{"internalType":"uint256","name":"","type":"uint256"}],
   "stateMutability":"view","type":"function"}
]
"""
)

# --------------------------------------------------------------------------- #
# Helper utilities
# --------------------------------------------------------------------------- #
def log(msg: str) -> None:
    print(f"[agent] {msg}", flush=True)


def fetch_klines(replay_start: int | None = None) -> List[List[Any]]:
    """Fetch 120 1-minute candles, normalized to [t, o, h, l, close, volume].

    Primary source: Coinbase Exchange public API (no key, supports both live
    and historical windows). Fallback for live mode: Kraken public OHLC.
    (Binance's public API returns HTTP 451 from several regions, so it is not
    used.)
    """
    import datetime as _dt

    if replay_start:
        start_s = replay_start / 1000
    else:
        start_s = time.time() - 120 * 60
    end_s = start_s + 120 * 60
    iso = lambda s: _dt.datetime.fromtimestamp(s, _dt.timezone.utc).isoformat()

    url = "https://api.exchange.coinbase.com/products/ETH-USD/candles"
    params = {"granularity": "60", "start": iso(start_s), "end": iso(end_s)}
    for attempt in range(2):
        try:
            resp = requests.get(url, params=params, timeout=15)
            resp.raise_for_status()
            rows = sorted(resp.json(), key=lambda r: r[0])  # ascending by time
            if len(rows) >= 30:
                # Coinbase row: [time, low, high, open, close, volume]
                return [[r[0], r[3], r[2], r[1], r[4], r[5]] for r in rows]
            log(f"Coinbase returned only {len(rows)} candles, trying fallback...")
            break
        except Exception as e:
            if attempt == 0:
                log(f"Coinbase request failed ({e}), retrying in 5s...")
                time.sleep(5)
            else:
                log(f"Coinbase request failed after retry: {e}")

    if replay_start:
        log("Historical window unavailable from fallback source.")
        sys.exit(1)

    # Live fallback: Kraken OHLC (recent data only)
    try:
        resp = requests.get(
            "https://api.kraken.com/0/public/OHLC",
            params={"pair": "ETHUSD", "interval": "1"},
            timeout=15,
        )
        resp.raise_for_status()
        data = resp.json()["result"]
        key = next(k for k in data if k != "last")
        rows = data[key][-120:]
        # Kraken row: [time, open, high, low, close, vwap, volume, count]
        return [[int(r[0]), float(r[1]), float(r[2]), float(r[3]), float(r[4]), float(r[6])] for r in rows]
    except Exception as e:
        log(f"Kraken fallback failed: {e}")
        sys.exit(1)


def compute_features(klines: List[List[Any]]) -> Dict[str, Any]:
    """Derive market features from raw klines."""
    closes = [float(k[4]) for k in klines]          # close price
    volumes = [float(k[5]) for k in klines]         # volume

    last_price = closes[-1]
    window_change_pct = (closes[-1] - closes[0]) / closes[0] * 100

    # max drawdown
    peak = closes[0]
    max_dd = 0.0
    for price in closes:
        if price > peak:
            peak = price
        dd = (peak - price) / peak * 100 if peak != 0 else 0
        if dd > max_dd:
            max_dd = dd

    # volatility (population stdev of log returns)
    log_returns = [
        math.log(closes[i] / closes[i - 1]) for i in range(1, len(closes))
    ]
    volatility_pct = statistics.pstdev(log_returns) * 100 if len(log_returns) > 1 else 0.0

    # volume spike
    if len(volumes) > 10:
        last10 = volumes[-10:]
        rest = volumes[:-10]
        mean_last10 = sum(last10) / len(last10)
        mean_rest = sum(rest) / len(rest) if rest else 0.0
        volume_spike = mean_last10 / mean_rest if mean_rest != 0 else float("inf")
    else:
        volume_spike = float("inf")

    return {
        "last_price": round(last_price, 2),
        "window_change_pct": round(window_change_pct, 4),
        "max_drawdown_pct": round(max_dd, 4),
        "volatility_pct": round(volatility_pct, 4),
        "volume_spike": round(volume_spike, 4),
    }


GROQ_HELPER = os.getenv("GROQ_HELPER")  # optional path to the team's groq_api.py helper


def _llm_via_helper(system_msg: str, user_msg: str) -> str:
    """Fallback LLM route: call the team's Groq connector helper as a subprocess.

    Used when no GROQ_API_KEY is present in the environment, so the API key
    never leaves the connector's own credential store.
    """
    import subprocess

    prompt = f"{system_msg}\n\n{user_msg}"
    proc = subprocess.run(
        [sys.executable, GROQ_HELPER, "chat", "openai/gpt-oss-120b"],
        input=prompt,
        capture_output=True,
        text=True,
        timeout=120,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"groq helper failed: {proc.stderr[:300]}")
    data = json.loads(proc.stdout)
    return data["body"]["choices"][0]["message"]["content"]


def _parse_verdict(raw: str) -> Dict[str, Any]:
    """Strip fences, parse and validate the LLM's JSON verdict."""
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("\n", 1)[1]
        if cleaned.endswith("```"):
            cleaned = cleaned.rsplit("\n", 1)[0]
    try:
        verdict = json.loads(cleaned)
    except json.JSONDecodeError as e:
        log(f"Failed to parse LLM JSON: {e}\nRaw response: {raw}")
        sys.exit(1)
    if verdict.get("verdict") not in ("HOLD", "RISK"):
        log("Invalid verdict value from LLM.")
        sys.exit(1)
    if not isinstance(verdict.get("confidence"), int) or not (0 <= verdict["confidence"] <= 100):
        log("Invalid confidence value from LLM.")
        sys.exit(1)
    if not isinstance(verdict.get("reason"), str):
        log("Invalid reason value from LLM.")
        sys.exit(1)
    return verdict


def get_verdict(features: Dict[str, Any]) -> Dict[str, Any]:
    """Call Groq LLM and parse the JSON verdict."""
    system_msg = "You are the risk model of an automated vault guardian. You receive market features and must answer with a risk verdict."
    user_msg = f"{json.dumps(features)}\nReply with ONLY a JSON object: {{\"verdict\": \"HOLD\" or \"RISK\", \"confidence\": <integer 0-100>, \"reason\": \"<at most 18 words>\"}}"
    if not GROQ_API_KEY and GROQ_HELPER:
        raw = _llm_via_helper(system_msg, user_msg)
        return _parse_verdict(raw)
    url = "https://api.groq.com/openai/v1/chat/completions"
    headers = {"Authorization": f"Bearer {GROQ_API_KEY}", "Content-Type": "application/json"}
    payload = {
        "model": "openai/gpt-oss-120b",
        "temperature": 0.2,
        "messages": [
            {"role": "system", "content": "You are the risk model of an automated vault guardian. You receive market features and must answer with a risk verdict."},
            {
                "role": "user",
                "content": f"{json.dumps(features)}\nReply with ONLY a JSON object: {{\"verdict\": \"HOLD\" or \"RISK\", \"confidence\": <integer 0-100>, \"reason\": \"<at most 18 words>\"}}"
            },
        ],
    }

    def call() -> str:
        resp = requests.post(url, headers=headers, json=payload, timeout=15)
        resp.raise_for_status()
        return resp.json()["choices"][0]["message"]["content"]

    for attempt in range(2):
        try:
            raw = call()
            break
        except Exception as e:
            if attempt == 0:
                log(f"LLM request failed ({e}), retrying in 5s...")
                time.sleep(5)
            else:
                log(f"LLM request failed after retry: {e}")
                sys.exit(1)

    return _parse_verdict(raw)


def post_inference(
    w3: Web3,
    oracle_addr: str,
    private_key: str,
    verdict_str: str,
    confidence: int,
    reason: str,
) -> str:
    """Encode, sign and send the postInference transaction."""
    contract = w3.eth.contract(address=oracle_addr, abi=ORACLE_ABI)
    verdict_uint = 1 if verdict_str == "RISK" else 0

    acct = Account.from_key(private_key).address
    tx = contract.functions.postInference(
        verdict_uint, confidence, reason
    ).build_transaction(
        {
            "from": acct,
            "chainId": 11155111,
            "nonce": w3.eth.get_transaction_count(acct),
            "gasPrice": w3.eth.gas_price,
        }
    )

    signed = w3.eth.account.sign_transaction(tx, private_key)
    raw_tx = getattr(signed, "raw_transaction", None) or signed.rawTransaction
    tx_hash = w3.eth.send_raw_transaction(raw_tx)
    receipt = w3.eth.wait_for_transaction_receipt(tx_hash, timeout=120)
    log(f"INFERENCE_TX {tx_hash.hex()}")
    return tx_hash.hex()


def watch_loop(
    w3_sepolia: Web3,
    w3_lasna: Web3,
    vault_addr: str,
    reactive_addr: str,
    inference_tx_hash: str,
) -> None:
    """Poll vault and reactive contracts until protection is active."""
    vault = w3_sepolia.eth.contract(address=vault_addr, abi=VAULT_ABI)
    reactive = w3_lasna.eth.contract(address=reactive_addr, abi=REACTIVE_ABI)

    deadline = time.time() + 240
    while time.time() < deadline:
        try:
            protected = vault.functions.protectedMode().call()
            if protected:
                prot_cnt = vault.functions.protectionCount().call()
                log(
                    f"LOOP_COMPLETE inference_tx={inference_tx_hash} protection_count={prot_cnt}"
                )
                sys.exit(0)
        except Exception as e:
            log(f"Error reading vault contract: {e}")

        # optional: also read reactionCount for debugging
        try:
            react_cnt = reactive.functions.reactionCount().call()
            log(f"reactive reactionCount={react_cnt}")
        except Exception:
            pass

        time.sleep(6)

    log("LOOP_TIMEOUT")
    sys.exit(2)


def main() -> None:
    parser = argparse.ArgumentParser(description="Aegis Oracle Agent")
    parser.add_argument(
        "--replay-start",
        type=int,
        help="Unix ms start time for Binance replay window",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Compute verdict but do not post on‑chain",
    )
    args = parser.parse_args()

    # Validate required env vars
    missing = []
    if not ORACLE_ADDRESS:
        missing.append("ORACLE_ADDRESS")
    if not GROQ_API_KEY and not GROQ_HELPER:
        missing.append("GROQ_API_KEY (or GROQ_HELPER)")
    if not args.dry_run and not DEV_PRIVATE_KEY:
        missing.append("DEV_PRIVATE_KEY")
    if missing:
        log(f"Missing required environment variables: {', '.join(missing)}")
        sys.exit(1)

    # ------------------------------------------------------------------- #
    # 1. Fetch market data
    # ------------------------------------------------------------------- #
    log("Fetching market data...")
    klines = fetch_klines(args.replay_start)
    features = compute_features(klines)
    log(f"Features: {features}")

    # ------------------------------------------------------------------- #
    # 2. Get LLM verdict
    # ------------------------------------------------------------------- #
    log("Requesting LLM verdict...")
    verdict = get_verdict(features)
    log(f"Verdict received: {verdict}")

    # ------------------------------------------------------------------- #
    # 3. Post the verdict on-chain (unless dry-run)
    # ------------------------------------------------------------------- #
    if args.dry_run:
        log("Dry run - not posting on-chain.")
        sys.exit(0)

    w3_sepolia = Web3(Web3.HTTPProvider(SEPOLIA_RPC))
    if not w3_sepolia.is_connected():
        log(f"Failed to connect to Sepolia RPC at {SEPOLIA_RPC}")
        sys.exit(1)

    tx_hash = post_inference(
        w3_sepolia,
        ORACLE_ADDRESS,
        DEV_PRIVATE_KEY,
        verdict["verdict"],
        int(verdict["confidence"]),
        verdict["reason"],
    )

    # ------------------------------------------------------------------- #
    # 4. Watch the reactive loop close on Lasna + the vault on Sepolia
    # ------------------------------------------------------------------- #
    if VAULT_ADDRESS and REACTIVE_ADDRESS:
        w3_lasna = Web3(Web3.HTTPProvider(LASNA_RPC))
        watch_loop(w3_sepolia, w3_lasna, VAULT_ADDRESS, REACTIVE_ADDRESS, tx_hash)
    else:
        log("VAULT_ADDRESS/REACTIVE_ADDRESS not set - loop watching skipped.")


if __name__ == "__main__":
    main()
