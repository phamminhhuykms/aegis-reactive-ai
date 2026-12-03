# DoraHacks submission — Reactive Omni Buildathon, track: Reactive Meets AI

**Project name:** Aegis — AI-Guarded Vault

**Tagline:** An AI risk model posts its verdict on-chain; a Reactive contract
acts on it in ~1 second and freezes a vault on another chain. The protective
action itself needs no keeper bot and no human in the loop — the reactive
contract is the always-on watcher.

**Repository:** https://github.com/phamminhhuykms/aegis-reactive-ai
**Version tag:** `reactive-meets-ai-v1` (the code state that produced the on-chain evidence below)
**Demo video:** https://www.youtube.com/watch?v=dBLnTVPvALc (1:21, unlisted)

## What it does

Aegis is a cross-chain defence loop with a neural network inside the running
system:

1. An off-chain AI agent analyses 120 one-minute ETH candles (window change,
   max drawdown, volatility, volume spike) and asks an LLM (gpt-oss-120b) for a
   risk verdict.
2. The agent publishes the verdict to **AegisOracle** on Ethereum Sepolia
   (`InferencePosted` event).
3. **AegisReactive** on Reactive Lasna subscribes to that event; on a `RISK`
   verdict with confidence ≥ 70 it requests a cross-chain callback.
4. The callback executes `protect()` on **AegisVault** (Sepolia): protected
   mode switches on, deposits freeze, and the trigger (inference id +
   confidence) is recorded on-chain.

## Deployed contracts

| Contract | Chain | Address |
|---|---|---|
| AegisOracle | Ethereum Sepolia (11155111) | 0xCd94d3E6E8B9b33012F5705C4E29f670Eb888C2F |
| AegisReactive | Reactive Lasna (5318007) | 0xCA804C90B4633D3c88398487037Ce7c43841dF6C |
| AegisVault | Ethereum Sepolia (11155111) | 0xADe389107db391fEA3F892965357A798d7Bc50Ef |

## Full-loop transaction evidence

| Step | Chain | Tx hash |
|---|---|---|
| AI verdict posted | Sepolia | 0x8fbac93532a4e2ea376668ccd4cd076eeee5b1add7733b8be1ec68dab0b45f2b |
| Reactive reaction + callback request | Lasna | 0xb368a12d8ff56fe0c34032a156a8e981eaaede01ba50eebdb1cf85be669c2c60 |
| Vault protected | Sepolia | 0x92d03fa61f876b4d3ef2f69cb6600a9da1bce5a79aadc63c9be8bddfa6fa00d8 |

## How to verify

- Open the three transactions on Sepolia Etherscan and Lasna Reactscan
  (https://lasna.reactscan.net) — the timestamps show the whole loop closing
  in seconds.
- `forge test` in the repo reproduces the logic locally (8 tests, including
  the callback payload layout and both authentication guards).
- Re-run the agent yourself with the instructions in the README.

## Built during the event

All code was written during the buildathon window (December 2026), on
testnets only, with a fresh testnet-only key. The only dependency is the
official `reactive-lib-omni` library (vendored, upstream license preserved).
