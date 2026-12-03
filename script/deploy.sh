#!/usr/bin/env bash
# Aegis — full deployment sequence (testnets only).
#
# Order is forced by the callback-authentication cycle:
#   1. AegisOracle    (Ethereum Sepolia)
#   2. AegisReactive  (Reactive Lasna, funded with lREACT, subscribes in constructor)
#   3. AegisVault     (Ethereum Sepolia, funded with ETH — the callback recipient pays)
#   4. AegisReactive.setVault(vault)
#   5. A demo deposit into the vault
#
# Funding: if the Lasna balance is low, the script first swaps Sepolia ETH for
# lREACT through the official Reactive faucet contract on Sepolia
# (request(address), 1 ETH -> 100 lREACT).
#
# The deployer key is read from ~/workspace/reactive-omni/.dev-wallet
# (a testnet-only wallet created for this project). It is never printed.
set -euo pipefail

export PATH="$HOME/.foundry/bin:$PATH"
cd "$(dirname "$0")/.."

SEPOLIA_RPC="${SEPOLIA_RPC:-https://ethereum-sepolia-rpc.publicnode.com}"
LASNA_RPC="${LASNA_RPC:-https://lasna-rpc.rnk.dev/}"
SEPOLIA_PROXY="0xAa14d9Cd0f788Ca23d11805986C1d8bd035D23b4"
FAUCET="0x9b9BB25f1A81078C544C829c5EB7822d747Cf434"
WALLET_FILE="$HOME/workspace/reactive-omni/.dev-wallet"

# The wallet file is a single tab-separated line: <address>\t<private key>
# (no labels). Parse positionally; fall back to labelled lines if reformatted.
if grep -qi 'private key' "$WALLET_FILE"; then
  PK="$(grep -i 'private key' "$WALLET_FILE" | awk '{print $NF}')"
  ADDR="$(grep -i 'address' "$WALLET_FILE" | awk '{print $NF}')"
else
  ADDR="$(cut -f1 "$WALLET_FILE")"
  PK="$(cut -f2 "$WALLET_FILE")"
fi
echo "Deployer: $ADDR"

wei() { cast balance "$ADDR" --rpc-url "$1"; }
eth() { cast from-wei "$1"; }

SEP_BAL="$(wei "$SEPOLIA_RPC")"
LAS_BAL="$(wei "$LASNA_RPC")"
echo "Sepolia balance: $(eth "$SEP_BAL") ETH"
echo "Lasna balance:   $(eth "$LAS_BAL") lREACT"

# --- Step 0: top up lREACT via the Reactive faucet if needed -----------------
# Budget note (03/12, continuation run): the wallet holds exactly 0.05 Sepolia
# ETH, so the swap is sized at 0.02 ETH -> 2 lREACT (enough for the RSC funding
# below + Lasna deploy gas), leaving the rest for Sepolia deploys/fees.
if [ "$LAS_BAL" -lt 1500000000000000000 ]; then
  echo "Requesting lREACT from the Reactive faucet contract (0.02 ETH -> 2 lREACT)..."
  cast send "$FAUCET" "request(address)" "$ADDR" --value 0.02ether \
    --rpc-url "$SEPOLIA_RPC" --private-key "$PK" >/dev/null
  for i in $(seq 1 30); do
    sleep 10
    LAS_BAL="$(wei "$LASNA_RPC")"
    echo "  Lasna balance: $(eth "$LAS_BAL") lREACT"
    if [ "$LAS_BAL" -ge 1500000000000000000 ]; then break; fi
  done
fi

deploy() { # $1 rpc, $2 contract, $3 value, rest: constructor args
  local rpc="$1" contract="$2" value="$3"; shift 3
  forge create "$contract" --rpc-url "$rpc" --private-key "$PK" --broadcast \
    --value "$value" ${1:+--constructor-args} "$@"
}

addr_of() { grep -i 'Deployed to:' | awk '{print $NF}'; }
hash_of() { grep -i 'Transaction hash:' | awk '{print $NF}'; }

# --- Step 1: Oracle on Sepolia ------------------------------------------------
OUT="$(deploy "$SEPOLIA_RPC" src/AegisOracle.sol:AegisOracle 0)"
ORACLE="$(echo "$OUT" | addr_of)"; ORACLE_TX="$(echo "$OUT" | hash_of)"
echo "AegisOracle (Sepolia):  $ORACLE  tx $ORACLE_TX"

# --- Step 2: Reactive on Lasna (funded with 1.2 lREACT) -----------------------
OUT="$(deploy "$LASNA_RPC" src/AegisReactive.sol:AegisReactive 1.2ether "$ORACLE")"
REACTIVE="$(echo "$OUT" | addr_of)"; REACTIVE_TX="$(echo "$OUT" | hash_of)"
echo "AegisReactive (Lasna):  $REACTIVE  tx $REACTIVE_TX"

# --- Step 3: Vault on Sepolia (funded with 0.01 ETH for callback payments) ----
OUT="$(deploy "$SEPOLIA_RPC" src/AegisVault.sol:AegisVault 0.01ether "$SEPOLIA_PROXY" "$REACTIVE")"
VAULT="$(echo "$OUT" | addr_of)"; VAULT_TX="$(echo "$OUT" | hash_of)"
echo "AegisVault (Sepolia):   $VAULT  tx $VAULT_TX"

# --- Step 4: wire the vault into the reactive contract ------------------------
cast send "$REACTIVE" "setVault(address)" "$VAULT" \
  --rpc-url "$LASNA_RPC" --private-key "$PK" >/dev/null
echo "setVault done"

# --- Step 5: demo deposit (0.005 ETH of user funds at risk in the vault) ------
cast send "$VAULT" "deposit()" --value 0.005ether \
  --rpc-url "$SEPOLIA_RPC" --private-key "$PK" >/dev/null
echo "Demo deposit done"

# --- Record -------------------------------------------------------------------
python3 - "$ORACLE" "$ORACLE_TX" "$REACTIVE" "$REACTIVE_TX" "$VAULT" "$VAULT_TX" "$ADDR" <<'PY'
import json, sys
data = {
    "deployer": sys.argv[7],
    "oracle":   {"chain": "Ethereum Sepolia (11155111)", "address": sys.argv[1], "deployTx": sys.argv[2]},
    "reactive": {"chain": "Reactive Lasna (5318007)",   "address": sys.argv[3], "deployTx": sys.argv[4]},
    "vault":    {"chain": "Ethereum Sepolia (11155111)", "address": sys.argv[5], "deployTx": sys.argv[6]},
    "sepoliaCallbackProxy": "0xAa14d9Cd0f788Ca23d11805986C1d8bd035D23b4",
}
open("deployments.json", "w").write(json.dumps(data, indent=2))
print("deployments.json written")
PY
echo "ALL DEPLOYED"
