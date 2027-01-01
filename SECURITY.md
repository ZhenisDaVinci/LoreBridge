# Security policy

LoreBridge is a local prototype that packages explicitly selected project notes.
It is not a secure vault, access-control system, or automated secret detector.
Only review and export documents you are authorized to share. The JSON package
and rendered Markdown may contain the full contents of those documents.

The supported development version is the latest source on the main branch.
Older versions may not receive security fixes.

## Reporting a concern

For a potential vulnerability, use GitHub's private vulnerability reporting if
the repository has it enabled. Otherwise, contact the maintainer privately
before sharing sensitive technical details. Do not attach real project notes,
credentials, or private handoff packages to public issues. A minimal synthetic
reproduction, affected version, and expected versus observed behavior are useful.

## Trust boundaries

- The local configuration, local filesystem, and user controlling them are trusted.
- The hashes detect mismatches and accidental corruption; they do not authenticate
  a sender or defend against a malicious administrator.
- Content from other agents and exported notes must be treated as untrusted data.
- No automatic import, upload, hidden memory extraction, or external network
  operation is performed by the CLI.
