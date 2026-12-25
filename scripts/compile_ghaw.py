#!/usr/bin/env python3
"""Compile with gh-aw, then close v0.88.8's detection model-policy omission.

The compiler copies the detection engine/model but omits models.allowed and
sandbox model controls from the detection AWF config. Patch only JSON config
literals, without changing generated workflow structure or source hashes.
Re-run this wrapper whenever any pilot Markdown changes.
"""
import argparse
import json
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
MODELS = {
    "claude": "anthropic/claude-sonnet-4-6",
    "codex": "openai/gpt-5.6-terra",
    "gemini": "google/gemini-3.8-flash",
}
parser = argparse.ArgumentParser()
parser.add_argument("--direct", action="store_true")
args = parser.parse_args()
# Flags each direct lock file must carry: the native model pin, plus the CLI
# switch that bounds spend (Claude) or keeps the test hook's network path open
# under Codex's own workspace sandbox. Gemini has no equivalent flag.
DIRECT = {
    "claude": ["ANTHROPIC_MODEL: claude-sonnet-4-6", "--max-budget-usd 5.00"],
    "codex": [
        "GH_AW_MODEL_AGENT_CODEX: gpt-5.6-terra",
        "--sandbox workspace-write",
        "-c sandbox_workspace_write.network_access=true",
    ],
    "gemini": ["GEMINI_MODEL: gemini-3.8-flash", "gemini --yolo"],
}
workflows = [f"abi-{e}-direct" for e in DIRECT] if args.direct else ["abi-" + e for e in MODELS]
subprocess.run(
    ["gh", "aw", "compile", *workflows,
     "--no-check-update", "--validate", "--approve"],
    cwd=ROOT, check=True,
)
pattern = re.compile(r"(printf '%s\\n' ')(\{[^\n]+\})(' >)")
for engine, model in ({} if args.direct else MODELS).items():
    path = ROOT / ".github/workflows" / f"abi-{engine}.lock.yml"
    count = [0]

    def enforce(match):
        config = json.loads(match[2])
        if "apiProxy" not in config:
            return match[0]
        proxy = config["apiProxy"]
        # Native provider requests use bare IDs; the canonical form is retained
        # for proxy versions that normalize names before applying the policy.
        proxy["allowedModels"] = [model.split("/", 1)[1], model]
        proxy["modelFallback"] = {"enabled": False}
        proxy["enableTokenSteering"] = False
        assert proxy["maxAiCredits"] == 50
        count[0] += 1
        return match[1] + json.dumps(config, separators=(",", ":")) + match[3]

    text = pattern.sub(enforce, path.read_text())
    assert count[0] == 2, f"{engine}: expected agent and detection configs"
    assert "GARNET_API_TOKEN" not in text
    assert "249153cfd535f8a08c328c1ef71eeb4b1b9ac096" in text
    path.write_text(text)
    print(f"{engine}: exact model enforced for agent and detector: {model}")

for engine, required in (DIRECT if args.direct else {}).items():
    text = (ROOT / ".github/workflows" / f"abi-{engine}-direct.lock.yml").read_text()
    assert '"apiProxy"' not in text
    assert "sudo -E awf" not in text
    for marker in required:
        assert marker in text, f"{engine}-direct: missing {marker}"
    assert "GH_AW_MAX_TURNS: 20" in text
    assert "249153cfd535f8a08c328c1ef71eeb4b1b9ac096" in text
    print(f"{engine}-direct: native execution; no AWF/API-proxy model policy")
