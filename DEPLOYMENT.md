# Local Deployment

For the private workspace follow [FIRST_RUN.md](FIRST_RUN.md). The installer below is optional. Roll back the code with a separate checkout of v0.5.0. Keep the private workspace and its snapshots outside Git. Do not replace the private vault when reverting the code. The original v0.5.0 does not have the new private-workspace commands. Keep its Markdown readable and preserve the embedded tools if you return to the old scanner.

For v0.6.0, use an empty directory outside the source checkout. The embedded .tools copy survives moving the original download. To try an updated copy, back up the whole workspace, verify the new checkout, then run its scripts/assistant.py against a separate copy of the workspace using resume first. A different tool version will not replace the original tools on init. Do not run the older review-profile approval flow against the private .sources directory. That directory is reserved for unreviewed inputs. Keep confirmed background in the vault.

This repository is a portable Agent Skill. Its deployment unit is the skill
directory itself. Python 3.10 or newer is required to install and validate the
package and to run the local knowledge loop. No third-party Python packages, a
database, an API key, or an Obsidian vault are required.

## Get A Release

To install a published release, clone its main branch and install to the host's skill
directory:

```bash
git clone --branch main https://github.com/777cjk/obsidian-ai-project-management.git
cd obsidian-ai-project-management
python3 --version
scripts/verify.sh
scripts/install.sh \
  --target "$HOME/.codex/skills/obsidian-ai-project-management"
```

For Claude Code, use
`"$HOME/.claude/skills/obsidian-ai-project-management"` as the target. After
installation, start a new agent session and ask it explicitly to use
`obsidian-ai-project-management`. The installer does not modify host settings
or restart an active agent.

## Verify a checkout

```bash
scripts/verify.sh
```

The verifier checks the required Skill frontmatter, rejects host-specific
absolute paths and credential-like values, and resolves relative Markdown
links. If the optional official validator is available, pass it explicitly:

```bash
SKILL_VALIDATOR=/path/to/quick_validate.py scripts/verify.sh
```

## Install into a host

The installer requires an explicit final target. It validates the source first
and never copies credentials, vault data, or host configuration:

```bash
scripts/install.sh \
  --target "$HOME/.codex/skills/obsidian-ai-project-management"
```

If a target already exists, installation stops. To upgrade it, request an
explicit replacement; the existing target is moved to a timestamped sibling
backup before the new files are moved into place:

```bash
scripts/install.sh \
  --target "$HOME/.codex/skills/obsidian-ai-project-management" \
  --replace
```

Use the equivalent host-supported skills directory for Claude Code. The
package itself does not edit host settings or restart an agent.

## First-run profile scan

After installation, start a fresh agent session and use the bounded scanner in
the package checkout (or the installed Skill copy):

```bash
python3 scripts/profile_scan.py plan --workspace /path/to/private-staging/profile
python3 scripts/profile_scan.py status --workspace /path/to/private-staging/profile
python3 scripts/profile_scan.py collect \
  --workspace /path/to/private-staging/profile --confirm-scope
python3 scripts/profile_scan.py review-profile \
  --workspace /path/to/private-staging/profile --decision approve --confirm
python3 scripts/profile_scan.py context \
  --workspace /path/to/private-staging/profile --context-budget 12000
python3 scripts/profile_scan.py install-codex-context \
  --workspace /path/to/private-staging/profile --confirm
```

The plan is a private preview of common document roots. The collect step is the
only step that reads selected document contents, and it requires the explicit
scope confirmation. Credentials, `.env`, SSH/Keychain/browser/WeChat data,
caches, binaries, and oversized files are excluded. Source files and the
canonical Obsidian Vault remain unchanged. Inspect and approve the profile
candidates before letting a later Codex turn use the context pack.
The final command appends a managed pointer to `~/.codex/AGENTS.md`, preserving
and backing up existing instructions. It is optional and requires its own
explicit confirmation. Remove it later with
`python3 scripts/profile_scan.py remove-codex-context --confirm`.

## Rollback

The replacement installer keeps the previous skill under:

```text
<skills-parent>/.obsidian-ai-project-management.backups/<timestamp>/
```

To roll back, remove or move the current target aside and move the selected
backup back to the target path. Keep this operation explicit so an active host
cannot be changed accidentally. Re-run `scripts/verify.sh` against the source
checkout and inspect the restored directory before restarting the host.

## Relationship to the ingest adapter

The sibling `obsidian-knowledge-ingest` repository has its own Python-local
deployment and verification flow. Install the two packages independently;
connector OAuth, parser packages, and private vault adapters stay outside this
portable Skill.
