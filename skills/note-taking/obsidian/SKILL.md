---
name: obsidian-knowledge-system
description: Complete Obsidian vault integration for persistent knowledge capture, two-way active learning, research management, and session distillation. Powered by local LLM via LM Studio.
version: 2.0.0
metadata:
  hermes:
    tags: [knowledge-management, obsidian, research, learning, zettelkasten, local-llm]
    related_skills: []
---

# Obsidian Knowledge Management System

A complete private knowledge management workflow integrating Hermes Agent with an Obsidian vault, powered by a local LLM (Qwen via LM Studio). Everything runs locally — no cloud, no API keys, fully private.

## Architecture

```
┌─────────────────────────────────────────────────────┐
│  Local Machine                                       │
│                                                      │
│  ┌──────────────┐     ┌──────────────────────────┐  │
│  │  LM Studio   │────▶│  Hermes Agent            │  │
│  │  Qwen 3 30B  │◀────│  (tool-calling loop)     │  │
│  │  Q4 GGUF     │     │                          │  │
│  │  Port 1234   │     │  ┌────────────────────┐  │  │
│  └──────────────┘     │  │ Obsidian Tool      │  │  │
│                       │  │ • read/create/edit  │  │  │
│  ┌──────────────┐     │  │ • search/backlinks  │  │  │
│  │  Obsidian    │◀───▶│  │ • daily notes       │  │  │
│  │  Vault       │     │  │ • session capture   │  │  │
│  │  (Markdown)  │     │  └────────────────────┘  │  │
│  └──────────────┘     │  ┌────────────────────┐  │  │
│                       │  │ Memory Tool        │  │  │
│                       │  │ (quick agent notes) │  │  │
│                       │  └────────────────────┘  │  │
│                       │  ┌────────────────────┐  │  │
│                       │  │ Session Search     │  │  │
│                       │  │ (conversation      │  │  │
│                       │  │  recall via FTS5)  │  │  │
│                       │  └────────────────────┘  │  │
│                       └──────────────────────────┘  │
└─────────────────────────────────────────────────────┘
```

## Setup

### 1. LM Studio Server

1. Install LM Studio from https://lmstudio.ai
2. Search and download: `Qwen3-30B-A3B-Q4_K_M.gguf`
3. Load the model, go to **Local Server** tab
4. Enable **Tool Calling** in server settings
5. Set context length to 8192-16384
6. Start server (default: `http://localhost:1234`)

### 2. Hermes Configuration

Copy the LM Studio config:
```bash
cp lm_studio_config.yaml.example ~/.hermes/config.yaml
```

Set your vault path in `~/.hermes/.env`:
```bash
OBSIDIAN_VAULT_PATH=/path/to/your/vault
```

Or set it in config.yaml:
```yaml
obsidian:
  vault_path: "~/Documents/ObsidianVault"
```

### 3. Verify

```bash
hermes chat
> Use the obsidian tool to list notes in my vault
```

## Vault Organization

Recommended folder structure (auto-created as needed):

```
ObsidianVault/
├── Daily Notes/          # Auto-created daily logs
│   ├── 2024-01-15.md
│   └── 2024-01-16.md
├── Hermes Sessions/      # Captured session summaries
│   └── 2024-01-15 Docker networking fix.md
├── Hermes/               # Auto-synced agent state
│   ├── Agent Memory.md
│   └── User Profile.md
├── Research/             # Research notes (manual + agent)
├── Learning/             # Active learning notes
├── Projects/             # Project-specific notes
└── Templates/            # Note templates
```

## Workflows

### Daily Knowledge Capture

The agent automatically logs activity to your daily note:

```
User: "I figured out that vLLM needs --enable-chunked-prefill for long contexts"
Agent: (uses obsidian daily action to log this discovery with timestamp)
Agent: (creates/updates a "vLLM Tips" note with the finding)
Agent: (adds [[vLLM Tips]] wikilink to daily note)
```

### Research Sessions

Start a research session and the agent captures findings:

```
User: "Research the latest on mixture-of-experts architectures"
Agent: (searches vault first for existing notes on MoE)
Agent: (uses web_search to find new information)
Agent: (creates "MoE Architecture Research" note with template=research)
Agent: (links to existing related notes via wikilinks)
Agent: (logs to daily note)
```

### Session Distillation

At end of a productive session:

```
User: "Capture what we learned today"
Agent: (uses capture_session to create a structured summary note)
Agent: (extracts key points, tags, and links to related vault notes)
Agent: (appends session reference to daily note)
```

### Two-Way Active Learning

The vault feeds back into conversations:

```
User: "What do I know about fine-tuning Qwen models?"
Agent: (searches vault for "Qwen" and "fine-tuning")
Agent: (loads relevant notes as context)
Agent: (synthesizes knowledge from multiple vault notes)
Agent: (identifies gaps and suggests further research)
```

## Obsidian Tool Actions

### read — Read a note

```json
{"action": "read", "name": "vLLM Tips"}
```

Returns: content, frontmatter, tags, wikilinks, modification date.

### create — Create a note

```json
{
  "action": "create",
  "name": "MoE Architectures",
  "content": "# MoE Architectures\n\nMixture of experts...",
  "folder": "Research",
  "tags": ["ai", "architecture", "moe"],
  "template": "research"
}
```

Templates: `daily`, `research`, `zettel` (atomic note).

### edit — Modify a note

```json
{
  "action": "edit",
  "name": "vLLM Tips",
  "append": "\n## Chunked Prefill\nUse --enable-chunked-prefill for long contexts.",
  "add_tags": ["performance"],
  "add_links": ["LLM Serving"]
}
```

### search — Find notes

```json
{"action": "search", "query": "fine-tuning", "search_type": "content"}
{"action": "search", "query": "research", "search_type": "tag"}
{"action": "search", "query": "vLLM", "search_type": "name"}
```

### list — List notes

```json
{"action": "list", "folder": "Research", "limit": 20}
```

### backlinks — Find linking notes

```json
{"action": "backlinks", "name": "Qwen Models"}
```

### daily — Daily note

```json
{"action": "daily", "content": "Discovered that Q4_K_M gives best quality/speed ratio"}
```

### capture_session — Save session to vault

```json
{
  "action": "capture_session",
  "name": "Docker Networking Deep Dive",
  "summary": "Explored Docker bridge networking, solved container DNS issue...",
  "key_points": ["Bridge networks isolate by default", "Use --dns flag for custom DNS"],
  "tags": ["docker", "networking"],
  "related_notes": ["Docker Setup", "Server Configuration"]
}
```

## Sync System

Two-way sync between Hermes internals and vault:

### Hermes → Obsidian
- **Memory sync**: Agent's MEMORY.md and USER.md exported to `Hermes/` folder
- **Session export**: Recent sessions exported to `Hermes Sessions/`
- Run manually: `hermes chat` → "sync my knowledge to obsidian"
- Or schedule via cron: every 4 hours

### Obsidian → Hermes
- **Context loading**: Vault notes loaded as conversation context
- **Research priming**: Start sessions with vault knowledge injected
- Agent proactively searches vault when relevant topics arise

## Tips

1. **Use tags consistently**: Pick a tag taxonomy and stick with it (e.g., `#ai/llm`, `#ai/training`, `#project/hermes`)
2. **Link liberally**: Wikilinks build your knowledge graph. The more connections, the better retrieval.
3. **Capture immediately**: Don't wait — log discoveries to daily notes as they happen.
4. **Review weekly**: Use `obsidian list` sorted by modification time to review recent notes.
5. **Atomic notes**: Prefer many small, focused notes over few large ones (Zettelkasten principle).
6. **Let the agent help**: Tell Hermes to "organize my recent notes" or "find gaps in my knowledge about X".

## Privacy

Everything in this system runs locally:
- LM Studio: Local inference, no data leaves your machine
- Obsidian vault: Plain markdown files on your filesystem
- Hermes memory: SQLite database in `~/.hermes/`
- No cloud APIs required for core functionality
