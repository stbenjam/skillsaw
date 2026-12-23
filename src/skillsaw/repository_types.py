"""The repository type vocabulary.

What a repository *is* — how it packages its content and which tools it is
configured for — named in one place. ``skillsaw.context`` composes the
verdict over these; discovery works in the string values so it can stay
free of any import from the context layer.
"""

from __future__ import annotations

from enum import Enum


class RepositoryType(Enum):
    """Type of repository.

    One set covers both halves of "what is this repository": how its content
    is packaged (a marketplace, a plugin, an APM project) and which tools it
    is configured for (Cursor, Codex, Muse Code). If a repository holds a
    tool's configuration, the summary says so and that tool's rules run —
    the two concepts were once split across repository types and format
    labels, which left a repository whose only agent content was
    ``.muse/hooks.json`` reporting ``unknown``.
    """

    SINGLE_PLUGIN = "single-plugin"  # Single plugin at repo root
    MARKETPLACE = "marketplace"  # Marketplace with multiple plugins
    AGENTSKILLS = "agentskills"  # agentskills.io skill repo
    DOT_CLAUDE = "dot-claude"  # .claude/ directory with commands, skills, hooks, etc.
    CODERABBIT = "coderabbit"  # Repository with .coderabbit.yaml
    RULER = "ruler"  # Authored .ruler Markdown and ruler.toml
    RULESYNC = "rulesync"  # Authored .rulesync/rules and rulesync.jsonc
    APM = "apm"  # Repository with .apm/ directory (Agent Package Manager)
    PROMPTFOO = "promptfoo"  # Repository with promptfoo eval configs
    CODEX_PLUGIN = "codex-plugin"  # OpenAI Codex plugin (.codex-plugin/plugin.json)
    CODEX_MARKETPLACE = "codex-marketplace"  # .agents/plugins/marketplace.json
    # Repository with `.codex/` project-layer configuration —
    # `.codex/hooks.json` or `.codex/config.toml`; distinct from a Codex
    # plugin or marketplace.
    CODEX_PROJECT = "codex-project"
    AGENT_PLUGIN = "agent-plugin"  # Portable Agent Plugins plugin.json
    MCP_REGISTRY = "mcp-registry"  # MCP Registry server.json publisher metadata
    CURSOR_PLUGIN = "cursor-plugin"
    CURSOR_MARKETPLACE = "cursor-marketplace"
    CURSOR = "cursor"  # Repository with `.cursor/` content or a `.cursorrules`
    COPILOT = "copilot"  # Repository with Copilot / VS Code content under `.github/`
    CLINE = "cline"  # Repository with `.clinerules`
    DEVIN = "devin"  # Repository with `.devin/`, `.windsurf/` or Devin instructions
    OPENCODE = "opencode"  # Repository with an `opencode.json` or `.opencode/`
    GOOSE = "goose"  # Project recipes under `.goose/recipes/`
    MUSE = "muse"  # Repository with `.muse/` configuration — Muse Code
    # Repository with a `.grok/` project layer — skills, rules, commands,
    # agents, hooks, MCP. Grok plugins and marketplaces are separate
    # packaging concerns and are not this type.
    GROK_PROJECT = "grok-project"
    GROK_PLUGIN = "grok-plugin"  # Grok Build plugin (.grok-plugin/plugin.json)
    GROK_MARKETPLACE = "grok-marketplace"  # .grok-plugin/marketplace.json
    # Repository with a `.zcode/` project layer — skills, commands, agents,
    # and `config.json` hooks and MCP servers. ZCode plugins and marketplaces
    # are separate packaging concerns and are not this type.
    ZCODE_PROJECT = "zcode-project"
    ZCODE_PLUGIN = "zcode-plugin"  # Z.ai ZCode plugin (.zcode-plugin/plugin.json)
    ZCODE_MARKETPLACE = "zcode-marketplace"  # Root marketplace.json listing ZCode plugins
    KIRO = "kiro"  # Kiro steering, native agents, skills, or workspace MCP
    GEMINI = "gemini"  # Repository with a GEMINI.md or a Gemini CLI extension
    QWEN = "qwen"  # Repository with a QWEN.md
    AGENTS_MD = "agents-md"  # Repository with an AGENTS.md
    CLAUDE_MD = "claude-md"  # Repository with a CLAUDE.md
    SKILLS_LOCK = "skills-lock"  # Repository with a Vercel skills CLI skills-lock.json
    # Antigravity primitives (plugin with plugin.json, or project configuration)
    ANTIGRAVITY_PLUGIN = "antigravity-plugin"
    ANTIGRAVITY = "antigravity"
    OPENCLAW_PLUGIN = "openclaw-plugin"  # Native openclaw.plugin.json packages
    PI_PACKAGE = "pi-package"  # package.json#pi or a locally referenced Pi package
    PI = "pi"  # .pi project resources
    UNKNOWN = "unknown"  # Not a recognized repo type


# Repository types whose lint tree can hold Agent Skills. One shared set so a
# newly supported host cannot be wired into some skill rules and forgotten in
# the rest. The Codex types belong here because Codex plugins ship
# ``skills/<name>/SKILL.md`` in the same format, and a catalog repository's
# plugin skills are discovered whether or not CODEX_PLUGIN was also inferred.
# CODEX_PROJECT does not: ``.codex/`` is the project configuration layer, and
# the skills Codex loads live in a plugin. The Grok plugin types are here for
# the same reason as the Codex ones; GROK_PROJECT is not, because ``.grok/``
# earns its skills through ``CONVENTIONAL_SKILL_DIRS`` instead. The ZCode
# types follow the Grok split exactly.
SKILL_REPO_TYPES = {
    RepositoryType.OPENCLAW_PLUGIN,
    RepositoryType.PI_PACKAGE,
    RepositoryType.PI,
    RepositoryType.AGENTSKILLS,
    RepositoryType.SINGLE_PLUGIN,
    RepositoryType.MARKETPLACE,
    RepositoryType.DOT_CLAUDE,
    RepositoryType.CODEX_PLUGIN,
    RepositoryType.CODEX_MARKETPLACE,
    RepositoryType.AGENT_PLUGIN,
    RepositoryType.CURSOR_PLUGIN,
    RepositoryType.CURSOR_MARKETPLACE,
    RepositoryType.GROK_PLUGIN,
    RepositoryType.GROK_MARKETPLACE,
    RepositoryType.ZCODE_PLUGIN,
    RepositoryType.ZCODE_MARKETPLACE,
    RepositoryType.ANTIGRAVITY_PLUGIN,
}


#: Types detected from committed tool configuration rather than from how the
#: repository packages its content. Detection reads the shared walk, so
#: ``apply_excludes()`` recomputes exactly these when a caller adds patterns
#: after construction.
TOOL_REPO_TYPES = frozenset(
    {
        RepositoryType.PI,
        RepositoryType.CURSOR,
        RepositoryType.COPILOT,
        RepositoryType.CLINE,
        RepositoryType.DEVIN,
        RepositoryType.OPENCODE,
        RepositoryType.GOOSE,
        RepositoryType.MUSE,
        RepositoryType.GROK_PROJECT,
        RepositoryType.ZCODE_PROJECT,
        RepositoryType.CODEX_PROJECT,
        RepositoryType.ANTIGRAVITY,
        RepositoryType.KIRO,
        RepositoryType.GEMINI,
        RepositoryType.QWEN,
        RepositoryType.AGENTS_MD,
        RepositoryType.CLAUDE_MD,
        RepositoryType.CODERABBIT,
        RepositoryType.SKILLS_LOCK,
        RepositoryType.RULER,
        RepositoryType.RULESYNC,
    }
)


# Hosts whose portable components use the Agent Plugins validators. Shared
# with the MCP block's deferral so a forced host type never validates twice.
PORTABLE_COMPONENT_REPO_TYPES = frozenset(
    {
        RepositoryType.AGENT_PLUGIN,
        RepositoryType.CODEX_PLUGIN,
        RepositoryType.CODEX_MARKETPLACE,
    }
)

# Repository types that may hold one of ``INSTRUCTION_FILES``. CLINE,
# OPENCODE, MUSE, GROK_PROJECT, ZCODE_PROJECT and CODEX_PROJECT are
# deliberately absent: the shared instruction-file rules only ever look at
# AGENTS.md/CLAUDE.md/GEMINI.md/QWEN.md, so a repository whose only marker is
# ``.clinerules``, ``opencode.json``, ``.muse/hooks.json``, ``.grok/``,
# ``.zcode/`` or ``.codex/`` would auto-enable two rules structurally
# incapable of finding anything. OpenCode, Muse Code, Grok Build, ZCode and
# Codex do read AGENTS.md — and when one is present AGENTS_MD enables them
# for it. Grok's
# own always-on prose lives in ``.grok/rules/``, which the content rules
# read as content rather than as an instruction file.
# ``instruction-file-valid`` additionally enables CODEX_PROJECT for Codex
# overrides and selected fallback prose; those do not use the @import grammar.
INSTRUCTION_REPO_TYPES = frozenset(
    {
        RepositoryType.CURSOR,
        RepositoryType.COPILOT,
        RepositoryType.DEVIN,
        RepositoryType.GEMINI,
        RepositoryType.QWEN,
        RepositoryType.AGENTS_MD,
        RepositoryType.KIRO,
        RepositoryType.CLAUDE_MD,
        RepositoryType.CODERABBIT,
    }
)
