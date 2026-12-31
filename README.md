# LoreBridge

A local, provider-neutral CLI for tabletop campaigns shared by multiple human or AI game masters. It packages explicitly selected campaign notes, detects stale handoffs, and records high-stakes d20 rolls without allowing accidental rerolls.

## Quick start

Requires Python 3.10+; no runtime dependencies, network services, or API keys.

From this repository in PowerShell, Bash, or a terminal:

```text
python -m lorebridge --root example handoff > handoff.json
python -m lorebridge --root example check handoff.json
python -m lorebridge --root example roll gate-01 --question "Pass the gate?" --dc 12 --bonus 2 --success "Admitted" --failure "Stopped"
python -m lorebridge --root example verify-rolls
python -m unittest discover -s tests -v
```

In legacy Windows PowerShell use `python -m lorebridge --root example handoff | Set-Content -Encoding utf8 handoff.json` to avoid UTF-16 output; PowerShell 7 and POSIX shells work with ordinary redirection.

## Using multiple GMs

1. Make a campaign directory and a `lorebridge.json` with a campaign name and an `allow` list of Markdown paths. Keep the current scene, character status and public rules there.
2. Generate a handoff JSON, review its contents, and give it to the next GM. Only explicitly listed documents are included. There is no automatic chat upload.
3. Before accepting a state change, run `check` against that handoff. On a mismatch, stop and regenerate. A GM must still take responsibility for the actual state edit; this tool does not merge or lock Markdown edits.
4. For consequential dice checks, choose a stable unique event ID, a question, threshold, bonus and both possible outcomes. The journal records the plan before obtaining the random result, then persists the outcome. Replaying the identical command returns that saved result; changing its plan fails.

## Safety and limits

- Review even allowlisted documents before sharing. Content is not automatically redacted; hidden GM notes and spoilers should remain outside the allowlist.
- The campaign config is trusted local configuration. Never use unreviewed manifests from other parties. Relative Markdown files only; path escapes and symbolic links are rejected. A handoff is capped at 512 KiB.
- SHA-256 fingerprints detect mismatches, not malicious rewriting. The journal chain detects ordinary corruption but does not prove fairness to a hostile administrator; preserve the last tail hash independently if needed. An interrupted plan requires manual review; do not clear or reroll blindly.
- Roll writes are serialized by a local lock directory; a crashed process may leave a lock for investigation. The tool assumes a trusted local filesystem and a single campaign owner. Network filesystems, simultaneous Markdown edits, and external manipulation are not supported.
- This is an early prototype, not a hosted service. Released under the MIT License; see LICENSE.

## Roadmap

Improve multi-GM conflict reconciliation, document visibility profiles, optional human approval of save mutations, and import/export adapters for different note-taking workflows.
