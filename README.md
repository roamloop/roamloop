# RoamLoop CLI (`@roamloop/cli`)

**English** · [简体中文](README.zh-CN.md) · [Offline Browser Verifier](https://roamloop.github.io/check/) · [Releases](https://github.com/roamloop/roamloop/releases) · [Hardware-Anything](https://github.com/roamloop/hardware-anything)

<p align="center">
  <img src="assets/hero.svg" alt="RoamLoop CLI architecture" width="920">
</p>

**Carry portable project rules across Claude Code, Codex, Cursor, and OpenClaw — inspect skill conflicts in plain language — turn silent tool failures into repeatable CI checks.**

Zero runtime dependencies. Zero daemon processes. Zero telemetry. Requires Node.js 22+.

---

## Try it in 10 seconds

Run directly from GitHub with zero clone and zero setup (Node.js 22+):

```sh
npx --yes github:roamloop/roamloop verify
npx --yes github:roamloop/roamloop passport preview
```

Or clone to run the full suite (`xray`, `verify`, `passport`, and tests):

```sh
git clone https://github.com/roamloop/roamloop.git
cd roamloop

# 1. Inspect skills, MCP configs, duplicate schemas & destructive sibling tools
node cli.mjs xray examples/mcp.json

# 2. Replay the real Filesystem MCP 12 -> 4 silent failure
node cli.mjs verify

# 3. Run multi-criterion CI checks (exit 0 pass / 1 fail / 2 error / 3 unknown)
node cli.mjs verify examples/case.v1.json examples/pass.json

# 4. Sync a portable, revocable rule across Claude Code, Codex, Cursor & OpenClaw
work=$(mktemp -d) && cd "$work"
node "$OLDPWD/cli.mjs" passport add style "Give the conclusion first, then evidence" --ttl 7d
node "$OLDPWD/cli.mjs" passport preview
node "$OLDPWD/cli.mjs" passport sync
node "$OLDPWD/cli.mjs" passport revoke style
```

---

## Three Commands, One Local Runtime

### 1. `roamloop passport` — Portable, Revocable Multi-Agent Rules
Sync project preferences to `CLAUDE.md` (Claude Code), `AGENTS.md` (Codex), `.cursor/rules/roamloop.mdc` (Cursor), `MEMORY.md` (OpenClaw), and optionally `GEMINI.md` (`--hosts gemini`).

- **Explicit preview before write**: `roamloop passport preview` and `--dry-run` on every write command.
- **SHA-256 managed block integrity**: Never silently overwrites manual edits inside managed markers; preserves BOM, CRLF, and original file trailing newlines.
- **Revocation-first ledger**: `.roamloop/revoked.json` is written before host files and always dominates stale `passport import` files — revoked rules cannot resurrect.
- **TTL expiration & clean undo**: Rules expire cleanly on sync (`--ttl 30m` / `7d`), and `roamloop passport undo` removes managed blocks while keeping your passport intact.

### 2. `roamloop xray` — Plain-Language Skill & MCP Diagnostics
Scans `SKILL.md`, slash commands (`commands/*.md`), MCP JSON configs, and Codex `config.toml` **without executing servers or exposing secrets/env vars**:
- Explains each Skill's trigger and declared capability hints (read / write / network / shell / wildcard);
- Detects **same-name command ↔ skill shadowing conflicts**;
- Measures canonical UTF-8 schema bytes, exact duplicate schemas, and **destructive sibling-tool risks** (e.g., `delete_sheet` paired with `get_sheet`).

### 3. `roamloop verify` — Offline Regression Verifier (CLI + Browser)
Replays recorded tool outputs against explicit `case.v1` assertions (`tail`, `exact`, `count`, `largestFirst`, `readOnly`) with strict CI exit codes (`0` PASS, `1` FAIL, `2` input error, `3` UNKNOWN/missing).

Use the exact same engine in your browser with zero uploads at **[roamloop.github.io/check](https://roamloop.github.io/check/)**.

---

## Agent Skill & Plugins

Install as an Agent Skill across Claude Code, Codex, Cursor, OpenClaw, and Gemini CLI:

```sh
npx skills add roamloop/roamloop
```

Or install both `@roamloop/cli` and `hardware-anything` in Claude Code via the plugin marketplace:

```text
/plugin marketplace add roamloop/roamloop
/plugin install roamloop@roamloop
/plugin install hardware-anything@roamloop
```

Ships with an AAIF-compliant [`skills/roamloop/SKILL.md`](skills/roamloop/SKILL.md), validated [`.claude-plugin/plugin.json`](.claude-plugin/plugin.json), [`.claude-plugin/marketplace.json`](.claude-plugin/marketplace.json), and [`.codex-plugin/plugin.json`](.codex-plugin/plugin.json).

---

## Run Tests

```sh
node --test test/*.test.mjs
```

Legacy catalog audit CLI (`bridge/bin/roamloop.cjs`) and the 205-tool definition study (`studies/definitions/`) remain preserved under their original paths.

Licensed under [Apache-2.0](LICENSE).
