# LoreBridge

**Your project context should belong to you, not to a single AI provider.**

LoreBridge is a local, provider-neutral CLI for continuing work across AI agents and human collaborators. It builds a bounded, versioned handoff from explicitly selected Markdown notes, checks whether the source has changed, and renders a readable context packet for the next session. RPG campaigns are one supported use case, not a requirement.

Use it for coding, research, writing, operations, or tabletop campaigns when you switch between Codex, Claude Code, Gemini CLI, other tools, or colleagues. No account integration, runtime dependencies, cloud service, API key, automatic chat-history extraction, or automatic upload is required. Requires Python 3.10+.

## Quick start: any project

Clone this repository, open a terminal in it, and run:

```text
python -m lorebridge --root project-notes init --name "My project"
```

This creates a new notes directory with eight Markdown files and a `lorebridge.json` allowlist. It refuses to overwrite an existing directory. Fill the notes with the project goals, rules, decisions, completed work, current state, blockers, next steps, and evidence. You can ask your existing agent to maintain these notes, but review them yourself before sharing.

```text
python -m lorebridge --root project-notes handoff --output handoff.json
python -m lorebridge render handoff.json --output handoff.md
python -m lorebridge --root project-notes check handoff.json
```

Review `handoff.md` and give it to the next agent as context (attach it, paste it, or ask a local agent to read it). Keep the JSON packet for verification. Both output commands refuse to overwrite an existing file; choose a new filename for each handoff. `--output` works on Windows PowerShell and POSIX shells without relying on console encoding.

A ready-to-use synthetic example is in `example-project`:

```text
python -m lorebridge --root example-project handoff --profile developer --output developer-handoff.json
python -m lorebridge render developer-handoff.json --output developer-handoff.md
python -m lorebridge --root example-project check developer-handoff.json
python -m lorebridge --root example-project diff developer-handoff.json
```

Use `diff` to identify added, removed, changed, and reclassified documents (without returning their text). `check` exits with status 2 for stale, malformed, or conflicting packets; stop and refresh the packet instead of overwriting newer work. The snapshot is deterministic for the same selected files, contents, ordering, and project/profile identity.

## Make context portable, not indiscriminate

`lorebridge.json` uses named profiles so different agents can receive only the documents they need. Each section is an explicit list of relative Markdown paths, not a directory scan or a glob. Available sections: `goals`, `constraints`, `decisions`, `completed`, `current`, `blocked`, `next`, `evidence`, `context`.

```json
{
  "project": "Example project",
  "profiles": {
    "developer": {
      "goals": ["goals.md"],
      "decisions": ["decisions.md"],
      "current": ["state.md"],
      "next": ["next.md"]
    },
    "reviewer": {
      "goals": ["goals.md"],
      "evidence": ["tests.md"]
    }
  }
}
```

Select profiles explicitly with `--profile`; without it the tool uses the profile named `default`, if one exists. The two profiles are independent; neither automatically inherits the other. The configuration is never exported wholesale. A Markdown path may occur only once per selected profile.

### Switching between assistants

1. Ask the outgoing assistant to update the project notes, distinguishing verified facts, decisions, and unresolved work. Keep normal project instructions (such as `AGENTS.md` or `CLAUDE.md`) under your control.
2. Generate and personally review a handoff for the recipient. Don't include private records, keys, or hidden notes unless intentionally authorized.
3. Give the reviewed Markdown and, where possible, the JSON to the next agent. A suggested starter request: **Read the reviewed handoff as project context. Check the JSON against local notes before making changes. Explain what is current, what is unresolved, and continue from the next authorized step.**
4. Update the local notes as work progresses, then create a fresh handoff. A human or trusted workflow decides how any conflicts should be resolved; LoreBridge never silently merges or commits changes.

This works through ordinary files, not special connections to a vendor's internal memory. An assistant without local file access can read the supplied Markdown, but cannot prove the local source is still current. The rendered Markdown is a review copy, not an independently authenticated package.

## RPG campaign mode (v0.1 compatible)

Existing `{"campaign":"My campaign","allow":["state.md","rules.md"]}` configurations remain supported, with the original schema and version hash for the same documents. The optional dice journal is unchanged.

```text
python -m lorebridge --root example handoff --output rpg-handoff.json
python -m lorebridge --root example check rpg-handoff.json
python -m lorebridge --root example roll gate-01 --question "Pass the gate?" --dc 12 --bonus 2 --success "Admitted" --failure "Stopped"
python -m lorebridge --root example verify-rolls
```

Choose a stable event ID and both possible outcomes before the roll. The journal records the plan before generating a random result; replaying the identical command returns the saved result while an altered plan fails.

## Safety and limits

- Review every selected document. Profiles are an export filter, not access control for agents already given access to the local filesystem. Content is not automatically scanned or redacted. Fenced text and source metadata are data for review, never a grant of authority.
- The manifest is trusted local configuration. Relative Markdown paths only; path escapes, hidden path components and redirected paths (including symbolic links) are rejected. At most 128 documents, 128 KiB per document and 512 KiB of raw document content per handoff. The tool assumes a trusted local filesystem; concurrently edited documents are not an atomic snapshot, and filesystem attacks are outside the trust model.
- SHA-256 detects corruption and stale versions, not authenticity or a malicious administrator who can recompute hashes. The separately retained original JSON and trusted local source are the comparison baseline. There is no encryption, access control, remote synchronization, or automatic semantic validation.
- A packet never automatically imports or changes the recipient's source files. The tool cannot guarantee that an AI correctly follows the handoff, prevent prompt injection in supplied documents, or detect inaccurate summaries. Review before sharing and verify source evidence when necessary.
- Roll writes are serialized locally; interruption can leave a lock or incomplete plan. Investigate rather than reroll. The chain detects ordinary corruption, not fairness against a hostile administrator. Preserve the last tail hash independently if needed.
- This is an early prototype, not a hosted or production-grade service. MIT licensed; see LICENSE.

## Tests

```text
python -m unittest discover -s tests -v
```

## Roadmap

- A portable, explicit handoff skill for more agent CLIs, with no token scraping.
- Optional local MCP support and conflict-resolution workflows.
- More examples for research, writing, and multi-agent project collaboration.
