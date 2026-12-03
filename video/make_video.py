#!/usr/bin/env python3
"""Build the Aegis demo video (< 3 min) from REAL run evidence.

Reads video/evidence.json (written after the live testnet run):
{
  "oracle": "0x...", "reactive": "0x...", "vault": "0x...",
  "inferenceTx": "0x...", "reactTx": "0x...", "callbackTx": "0x...",
  "inferenceId": 1, "confidence": 78,
  "features": {"window_change_pct": -11.59, "max_drawdown_pct": 23.5, ...},
  "reason": "Significant price drop ...",
  "repoUrl": "https://github.com/phamminhhuykms/aegis-reactive-ai"
}

Renders 1280x720 slides with PIL, narrates with Piper (local TTS), and
assembles with ffmpeg. Output: video/aegis-demo.mp4
"""
import json
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
WORK = HERE / "build"
WORK.mkdir(exist_ok=True)

W, H = 1280, 720
BG = (10, 14, 22)
FG = (232, 238, 245)
MUTED = (148, 163, 184)
ACCENT = (56, 189, 248)
GREEN = (74, 222, 128)
AMBER = (251, 191, 36)
MONO = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"
MONO_B = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"
SANS_B = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
SANS = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"

PIPER = "/tmp/tts-venv/bin/python"
VOICE = "/tmp/piper-voices/en_US-amy-medium.onnx"


def font(path, size):
    return ImageFont.truetype(path, size)


def slide(title, lines, accent=ACCENT, footer="Aegis · Reactive Meets AI"):
    """lines: list of (text, kind) with kind in {body, mono, good, warn, dim}."""
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 10], fill=accent)
    d.text((64, 48), title, font=font(SANS_B, 44), fill=FG)
    y = 140
    for text, kind in lines:
        if kind == "mono":
            d.text((64, y), text, font=font(MONO, 25), fill=FG)
            y += 42
        elif kind == "good":
            d.text((64, y), text, font=font(MONO_B, 27), fill=GREEN)
            y += 46
        elif kind == "warn":
            d.text((64, y), text, font=font(MONO_B, 27), fill=AMBER)
            y += 46
        elif kind == "dim":
            d.text((64, y), text, font=font(SANS, 24), fill=MUTED)
            y += 40
        else:
            d.text((64, y), text, font=font(SANS, 27), fill=FG)
            y += 44
    d.text((64, H - 52), footer, font=font(SANS, 20), fill=MUTED)
    return img


def short(addr):
    return addr[:10] + "…" + addr[-6:] if addr and len(addr) > 20 else addr


def narrate(idx, text):
    wav = WORK / f"n{idx}.wav"
    proc = subprocess.run(
        [PIPER, "-m", "piper", "--model", VOICE, "--output_file", str(wav)],
        input=text, capture_output=True, text=True, timeout=300,
    )
    if proc.returncode != 0:
        sys.exit(f"piper failed: {proc.stderr[:300]}")
    dur = float(subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", str(wav)]).decode().strip())
    return wav, dur


def main():
    ev = json.loads((HERE / "evidence.json").read_text())
    conf = ev["confidence"]
    iid = ev["inferenceId"]
    f = ev["features"]

    segments = [
        (
            "AEGIS — an AI that guards a vault",
            [
                ("An AI risk model watches the Ethereum market.", "body"),
                ("When it judges real danger, a Reactive contract acts", "body"),
                ("on its own — no human, no keeper bot — and freezes", "body"),
                ("a vault on another chain.", "body"),
                ("", "body"),
                ("Ethereum Sepolia  →  Reactive Lasna  →  Ethereum Sepolia", "mono"),
                ("   AegisOracle    →   AegisReactive   →    AegisVault", "mono"),
            ],
            ACCENT,
            "Aegis is an AI-guarded vault. An AI risk model watches the Ethereum market. "
            "When it judges real danger, a Reactive contract acts on its own, no human, "
            "no keeper bot, and freezes a vault on another chain.",
        ),
        (
            "Scene 1 · The AI decides",
            [
                ("Replay: the real market crash of 2025-02-03, 01:00 UTC", "dim"),
                (f"ETH window change:  {f['window_change_pct']}%", "mono"),
                (f"Max drawdown:       {f['max_drawdown_pct']}%", "mono"),
                (f"Volatility (1m):    {f['volatility_pct']}%", "mono"),
                ("", "body"),
                (f"LLM verdict:  RISK · confidence {conf}", "warn"),
                (f"“{ev['reason']}”", "dim"),
                ("", "body"),
                (f"Posted on-chain → AegisOracle {short(ev['oracle'])}", "mono"),
                (f"tx {short(ev['inferenceTx'])}", "mono"),
            ],
            AMBER,
            "The agent replays the real market crash of the third of February, twenty "
            f"twenty-five. In two hours, Ether fell {abs(f['window_change_pct'])} percent, "
            f"with a {f['max_drawdown_pct']} percent drawdown. The model returns its "
            f"verdict: RISK, confidence {conf}. The agent posts that verdict on chain, "
            "to Aegis Oracle, on Ethereum Sepolia. Transaction confirmed.",
        ),
        (
            "Scene 2 · The chain reacts",
            [
                ("AegisReactive (Lasna) is subscribed to InferencePosted.", "dim"),
                ("react() checks: verdict == RISK and confidence ≥ 70.", "mono"),
                ("It requests a cross-chain callback — autonomously.", "mono"),
                ("", "body"),
                (f"Reactive contract:  {short(ev['reactive'])}", "mono"),
                (f"Reaction tx (Lasna): {short(ev['reactTx'])}", "mono"),
                ("Events: ReactionTriggered + CallbackRequest", "good"),
            ],
            ACCENT,
            "Aegis Reactive, deployed on Reactive Lasna, is subscribed to the oracle. "
            "It receives the event, checks the verdict against its confidence threshold, "
            "and requests a cross-chain callback. Nobody pressed a button. The contract "
            "executed itself, in about a second.",
        ),
        (
            "Scene 3 · The vault is protected",
            [
                ("The callback lands on AegisVault (Sepolia).", "dim"),
                ("The proxy authenticates the sender: our reactive contract.", "mono"),
                ("", "body"),
                ("protectedMode = true", "good"),
                (f"lastInferenceId = {iid} · lastConfidence = {conf}", "mono"),
                (f"Callback tx (Sepolia): {short(ev['callbackTx'])}", "mono"),
                ("Deposits are now frozen. The trigger is on-chain forever.", "body"),
            ],
            GREEN,
            "The callback lands on Aegis Vault. Protected mode is on. Deposits are "
            f"frozen, and the trigger, inference number {iid}, confidence {conf}, is "
            "recorded on chain, forever auditable.",
        ),
        (
            "AI decides. Reactive executes.",
            [
                ("Full loop, all on public explorers:", "dim"),
                (f"1 · Inference (Sepolia)  {short(ev['inferenceTx'])}", "mono"),
                (f"2 · Reaction  (Lasna)    {short(ev['reactTx'])}", "mono"),
                (f"3 · Callback  (Sepolia)  {short(ev['callbackTx'])}", "mono"),
                ("", "body"),
                (ev.get("repoUrl", ""), "mono"),
            ],
            ACCENT,
            "AI decides. Reactive executes. The vault is safe. Aegis, built for the "
            "Reactive Meets AI track of the Reactive Omni Buildathon.",
        ),
    ]

    concat = []
    for i, (title, lines, accent, text) in enumerate(segments):
        img = slide(title, lines, accent)
        png = WORK / f"s{i}.png"
        img.save(png)
        wav, dur = narrate(i, text)
        seg = WORK / f"seg{i}.mp4"
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-loop", "1", "-i", str(png),
             "-i", str(wav), "-c:v", "libx264", "-pix_fmt", "yuv420p",
             "-c:a", "aac", "-shortest", "-t", f"{dur + 0.5:.2f}", str(seg)],
            check=True,
        )
        concat.append(seg)
        print(f"segment {i}: {dur + 0.5:.1f}s")

    listfile = WORK / "list.txt"
    listfile.write_text("".join(f"file '{p}'\n" for p in concat))
    out = HERE / "aegis-demo.mp4"
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0",
         "-i", str(listfile), "-c", "copy", str(out)],
        check=True,
    )
    total = float(subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", str(out)]).decode().strip())
    print(f"VIDEO DONE: {out} ({total:.1f}s)")
    assert total < 180, "video must stay under 3 minutes"


if __name__ == "__main__":
    main()
