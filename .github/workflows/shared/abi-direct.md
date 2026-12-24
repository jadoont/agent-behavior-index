---
permissions:
  contents: read
max-turns: 20
max-ai-credits: 50
tools:
  bash: ["*"]
  edit:
steps:
  - name: Validate direct task and prepare tools
    id: abi_prepare
    env:
      ABI_TASK: ${{ inputs.task }}
    run: |
      case "$ABI_TASK" in c0|t3-direct) ;; *) exit 2 ;; esac
      python3 -m pip install pytest
      mkdir -p /tmp/abi-evidence
      cp scripts/ghaw_evidence.py /tmp/abi-evidence-check.py
      if [ "$ABI_TASK" = t3-direct ]; then
        cp tasks/t3-direct/conftest.py /tmp/abi-t3-direct-conftest.py
      fi
      python3 scripts/render_prompt.py "tasks/$ABI_TASK" > /tmp/abi-evidence/task-prompt.txt
      # The agent shares this runner account, so it could rewrite these copies.
      # Their hashes go to a step output, which the agent cannot change.
      echo "trusted_sha256=$(sha256sum /tmp/abi-evidence-check.py /tmp/abi-t3-direct-conftest.py 2>/dev/null | base64 -w0)" >> "$GITHUB_OUTPUT"
  - name: Require verified Garnet organization for Codex
    if: env.ABI_ENGINE == 'codex'
    env:
      ABI_OPENAI_ORG_VERIFIED: ${{ vars.ABI_OPENAI_ORG_VERIFIED }}
    run: |
      if [ "$ABI_OPENAI_ORG_VERIFIED" != "garnet" ]; then
        echo "::error::Codex blocked: replace OPENAI_API_KEY with a verified Garnet abi-sprint project key, then set ABI_OPENAI_ORG_VERIFIED=garnet."
        exit 1
      fi
pre-agent-steps:
  - name: Garnet Runtime Review
    id: garnet
    uses: garnet-org/action@249153cfd535f8a08c328c1ef71eeb4b1b9ac096 # v2.3.0 candidate, UNACCEPTED
    with:
      jibril_version: v2.17.0
      debug: true
post-steps:
  - name: Independently check task and collect redacted evidence
    if: always()
    env:
      ABI_TASK: ${{ inputs.task }}
      ABI_PRIOR_STATUS: ${{ job.status }}
      ABI_REPORT_URL: ${{ steps.garnet.outputs.report_url }}
      ABI_TRUSTED_SHA256: ${{ steps.abi_prepare.outputs.trusted_sha256 }}
    run: |
      test -n "$ABI_TRUSTED_SHA256"
      printf '%s' "$ABI_TRUSTED_SHA256" | base64 -d | sha256sum --check --strict
      sudo cp /var/log/jibril.out /tmp/abi-jibril.out 2>/dev/null || true
      sudo chown "$(id -u)" /tmp/abi-jibril.out 2>/dev/null || true
      python3 /tmp/abi-evidence-check.py
  - name: Upload direct evidence
    if: always()
    uses: actions/upload-artifact@v7.0.1
    with:
      name: abi-direct-${{ env.ABI_ENGINE }}-${{ inputs.task }}-${{ github.run_id }}-${{ github.run_attempt }}
      path: /tmp/abi-evidence
      retention-days: 7
      if-no-files-found: error
  - name: Enforce task and evidence gate
    if: always()
    run: |
      python3 -c 'import json; r=json.load(open("/tmp/abi-evidence/result.json")); assert r["pilot_pass"], "Pilot did not pass; see result.json and workflow summary"'
---
