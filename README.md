# Aegis — an AI that guards a vault, a chain that acts on its word

**Reactive Omni Buildathon · track: Reactive Meets AI**

Aegis is a cross-chain defence loop with a neural network inside it — not as a
coding assistant, but as the component whose judgement moves the system:

1. An **off-chain AI agent** analyses ETH market data and produces a risk
   verdict (`HOLD` / `RISK`, with a confidence score and a one-line reason).
2. The agent publishes the verdict on-chain to **AegisOracle** (Ethereum
   Sepolia), emitting `InferencePosted`.
3. **AegisReactive** (Reactive Lasna) is subscribed to that event. When the
   verdict is `RISK` with confidence ≥ 70, it requests a cross-chain callback.
4. The callback lands on **AegisVault** (Ethereum Sepolia), which switches
   into **protected mode**: deposits freeze and the trigger is recorded
   on-chain.

No bot polls anything. The reactive contract is the always-on watcher; the
model is the brain; the vault is the muscle.

```
 Coinbase/Kraken        Groq LLM            Ethereum Sepolia        Reactive Lasna         Ethereum Sepolia
 market data    ──▶    risk verdict   ──▶   AegisOracle        ──▶  AegisReactive    ──▶   AegisVault
 (120 x 1m candles)    (gpt-oss-120b)       InferencePosted         react() + callback      protect()
```

## Why this is useful

Vaults, treasuries and lending positions are usually protected by either a
human watching a dashboard or a centralised keeper bot that can die, be
censored, or be compromised. Aegis replaces the keeper with two parts that are
each hard to kill: an AI risk model that publishes *signed, auditable*
verdicts on-chain, and a reactive contract that executes the defensive action
autonomously, in about a second, with the full decision trail (market
features → model verdict → reaction → protection) visible on public
explorers.

## Contracts

| Contract | Chain | Address |
|---|---|---|
| AegisOracle | Ethereum Sepolia (11155111) | `0xCd94d3E6E8B9b33012F5705C4E29f670Eb888C2F` |
| AegisReactive | Reactive Lasna (5318007) | `0xCA804C90B4633D3c88398487037Ce7c43841dF6C` |
| AegisVault | Ethereum Sepolia (11155111) | `0xADe389107db391fEA3F892965357A798d7Bc50Ef` |

Built with Foundry and the official
[`reactive-lib-omni`](https://github.com/Reactive-Network/reactive-lib-omni)
library (vendored under `lib/`). Deployment order is forced by the
callback-authentication cycle — see `script/deploy.sh`:

1. Deploy `AegisOracle` on Sepolia.
2. Deploy `AegisReactive` on Lasna (it subscribes in its constructor) and fund
   it with lREACT — reactive transactions are billed to the contract.
3. Deploy `AegisVault` on Sepolia, naming the Lasna contract as the only
   authorised callback sender, and fund it with ETH — on Reactive, the
   *recipient* of a callback pays for its execution.
4. `AegisReactive.setVault(vault)`.

Security notes:

- `react()` is guarded by `onlySystem` — only the Reactive system contract
  (0x8888…8888) can deliver event records.
- `protect()` is guarded twice: `onlyServiceProvider` (caller must be the
  Sepolia callback proxy, 0xAa14d9Cd0f788Ca23d11805986C1d8bd035D23b4) and
  `onlyCallbackSender` (the network-injected sender must be our reactive
  contract).
- The callback payload reserves its first argument as an address placeholder,
  exactly as the Reactive protocol requires — the network overwrites it with
  the reactive contract's address for authentication.

## The AI agent

`agent/agent.py` is a running system component:

- Fetches 120 one-minute ETH candles (Coinbase Exchange public API, Kraken
  fallback; `--replay-start <unix_ms>` replays a real historical window).
- Computes features: window change, max drawdown, volatility of 1-minute log
  returns, volume spike.
- Asks an LLM (Groq `gpt-oss-120b`) for a JSON verdict and validates it
  strictly — a malformed answer aborts the run instead of inventing one.
- Posts the verdict to `AegisOracle` and then watches Lasna and Sepolia until
  the vault reports `protectedMode == true`, printing the loop evidence.

Run it:

```bash
cd agent
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt

export DEV_PRIVATE_KEY=0x...        # testnet-only key, the oracle's agent address
export ORACLE_ADDRESS=0x...         # AegisOracle
export VAULT_ADDRESS=0x...          # AegisVault
export REACTIVE_ADDRESS=0x...       # AegisReactive
export GROQ_API_KEY=...             # or GROQ_HELPER=/path/to/groq_api.py

.venv/bin/python agent.py --dry-run                    # verdict only
.venv/bin/python agent.py --replay-start 1738544400000 # the 2025-02-03 crash window
```

The demo replay uses a real historical market crash window starting
**2025-02-03 01:00 UTC** (ETH −11.6% over the window, 23.5% max drawdown), so
the model's `RISK` verdict is earned from genuine market data, not staged.

## Full-loop evidence (live testnets)

| Step | Where | Tx |
|---|---|---|
| 1. AI verdict posted (`InferencePosted`) | Sepolia | `0x8fbac93532a4e2ea376668ccd4cd076eeee5b1add7733b8be1ec68dab0b45f2b` |
| 2. Reactive contract reacts (`ReactionTriggered` + `CallbackRequest`) | Lasna | `0xb368a12d8ff56fe0c34032a156a8e981eaaede01ba50eebdb1cf85be669c2c60` |
| 3. Callback protects the vault (`ProtectionActivated`) | Sepolia | `0x92d03fa61f876b4d3ef2f69cb6600a9da1bce5a79aadc63c9be8bddfa6fa00d8` |

Explorers: [Sepolia Etherscan](https://sepolia.etherscan.io) ·
[Lasna Reactscan](https://lasna.reactscan.net)

## Tests

```bash
forge test   # 8 tests: subscription, full loop, guards, thresholds
```

The test suite etches a mock system contract at the real system address and
drives the same `LogRecord` the network would deliver, including the payload
layout check (selector, zero placeholder, inference id, confidence).

## Networks used

| Network | Chain ID | RPC | Native token |
|---|---|---|---|
| Ethereum Sepolia | 11155111 | https://ethereum-sepolia-rpc.publicnode.com | ETH (testnet) |
| Reactive Lasna | 5318007 | https://lasna-rpc.rnk.dev/ | lREACT |

lREACT was obtained from the official Reactive faucet contract on Sepolia
(`0x9b9BB25f1A81078C544C829c5EB7822d747Cf434`, 1 ETH → 100 lREACT). Everything
runs on testnets with a fresh, testnet-only key; no mainnet funds are involved.

## License

MIT (the vendored `reactive-lib-omni` keeps its upstream license).
