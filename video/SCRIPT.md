# Demo video script — target ~100 seconds, hard limit 3:00

Format: 1280×720 slides rendered from REAL evidence (agent terminal log, explorer
data for the three transactions), TTS narration, burned-in captions.

## Narration

**[0:00–0:14] Title / concept**
"Aegis is an AI-guarded vault. An AI risk model watches the Ethereum market.
When it judges real danger, a Reactive contract acts on its own — no human, no
keeper bot — and freezes a vault on another chain."

**[0:14–0:45] Scene 1 — the AI decides (Sepolia)**
"The agent replays the real market crash of the third of February, twenty
twenty-five. In two hours, Ether fell eleven point six percent, with a
twenty-three point five percent drawdown. The model returns its verdict:
RISK, confidence seventy-eight. The agent posts that verdict on-chain, to
AegisOracle, on Ethereum Sepolia. Transaction confirmed."

**[0:45–1:10] Scene 2 — the chain reacts (Lasna)**
"AegisReactive, deployed on Reactive Lasna, is subscribed to the oracle. It
receives the event, checks the verdict against its confidence threshold, and
requests a cross-chain callback. Nobody pressed a button — the contract
executed itself, in about a second."

**[1:10–1:35] Scene 3 — the vault is protected (Sepolia)**
"The callback lands on AegisVault. Protected mode is on. Deposits are frozen,
and the trigger — inference number one, confidence seventy-eight — is recorded
on-chain, forever auditable."

**[1:35–1:50] Close**
"AI decides. Reactive executes. The vault is safe. Aegis — built for the
Reactive Meets AI track of the Reactive Omni Buildathon."

## Slides

1. Title card: "AEGIS — an AI that guards a vault" + architecture line.
2. Agent terminal (real log): features + verdict RISK 78 + INFERENCE_TX hash.
3. Inference tx card (Sepolia): hash, block, status, event InferencePosted.
4. Lasna reaction card: react tx hash, ReactionTriggered + CallbackRequest.
5. Vault card (Sepolia): callback tx hash, ProtectionActivated, protectedMode = true.
6. Closing card: full-loop hash chain + repo URL.
