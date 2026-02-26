#!/usr/bin/env python3
"""
Obsidian Sync Module - Two-Way Knowledge Bridge

Bridges Hermes Agent's internal knowledge systems (memory, sessions, skills)
with an Obsidian vault for persistent, structured knowledge management.

Sync directions:
  Hermes → Obsidian:
    - Export agent memory (MEMORY.md / USER.md) to vault notes
    - Export session transcripts/summaries to vault notes
    - Auto-capture completed tasks and discoveries

  Obsidian → Hermes:
    - Import vault notes as context for conversations
    - Load research notes as prefill context for sessions
    - Surface relevant vault knowledge via search

Design:
  - All sync is local filesystem operations — fully private
  - Non-destructive: never deletes vault content, only creates/appends
  - Idempotent: re-running sync won't duplicate entries
  - Designed for cron job scheduling via Hermes cronjob tool
"""

import json
import logging
import os
import re
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, List, Optional

logger = logging.getLogger(__name__)

# Import vault path from obsidian_tool for consistency
try:
    from tools.obsidian_tool import OBSIDIAN_VAULT_PATH, _get_vault_path, _build_frontmatter, _parse_frontmatter
except ImportError:
    OBSIDIAN_VAULT_PATH = os.getenv("OBSIDIAN_VAULT_PATH", str(Path.home() / "Documents" / "ObsidianVault"))
    def _get_vault_path():
        vault = Path(OBSIDIAN_VAULT_PATH)
        vault.mkdir(parents=True, exist_ok=True)
        return vault

# Hermes internal paths
HERMES_HOME = Path(os.getenv("HERMES_HOME", Path.home() / ".hermes"))
MEMORY_DIR = HERMES_HOME / "memories"


# =============================================================================
# Hermes → Obsidian: Memory Export
# =============================================================================

def sync_memory_to_vault() -> Dict[str, Any]:
    """Export Hermes MEMORY.md and USER.md to vault as structured notes.

    Creates/updates:
      - Hermes/Agent Memory.md — agent's personal notes
      - Hermes/User Profile.md — what the agent knows about the user

    Uses a sync marker to detect changes and avoid redundant writes.
    """
    vault = _get_vault_path()
    hermes_folder = vault / "Hermes"
    hermes_folder.mkdir(parents=True, exist_ok=True)

    synced = []

    for source_name, vault_name, description in [
        ("MEMORY.md", "Agent Memory", "Agent's personal notes, observations, and learned facts"),
        ("USER.md", "User Profile", "What the agent knows about the user"),
    ]:
        source_path = MEMORY_DIR / source_name
        if not source_path.exists():
            continue

        source_content = source_path.read_text(encoding="utf-8").strip()
        if not source_content:
            continue

        vault_note = hermes_folder / f"{vault_name}.md"

        # Check if content has changed via hash
        source_hash = str(hash(source_content))

        if vault_note.exists():
            existing = vault_note.read_text(encoding="utf-8")
            fm, _ = _parse_frontmatter(existing) if callable(_parse_frontmatter) else ({}, existing)
            if fm.get("source_hash") == source_hash:
                continue  # No changes

        # Build the vault note
        now = datetime.now().isoformat(timespec="seconds")
        metadata = {
            "created": now,
            "modified": now,
            "tags": ["hermes", "auto-sync"],
            "source": f"hermes/{source_name}",
            "source_hash": source_hash,
        }

        # Convert § delimiters to markdown list
        entries = [e.strip() for e in source_content.split("§") if e.strip()]
        body = f"# {vault_name}\n\n> {description}\n\n"
        body += f"*Last synced: {now}*\n\n"
        for entry in entries:
            body += f"- {entry}\n"
        body += f"\n---\n*Auto-synced from Hermes Agent `{source_name}`*\n"

        full_content = _build_frontmatter(metadata) + body if callable(_build_frontmatter) else f"---\n---\n\n{body}"
        vault_note.write_text(full_content, encoding="utf-8")
        synced.append(vault_name)

    return {
        "success": True,
        "synced": synced,
        "message": f"Synced {len(synced)} memory files to vault" if synced else "No changes to sync",
    }


# =============================================================================
# Hermes → Obsidian: Session Export
# =============================================================================

def export_sessions_to_vault(
    days: int = 7,
    source_filter: str = None,
    max_sessions: int = 20,
) -> Dict[str, Any]:
    """Export recent Hermes sessions as Obsidian notes.

    Creates one note per session in Hermes Sessions/ folder.
    Skips sessions that have already been exported (by session_id tag).
    """
    vault = _get_vault_path()
    sessions_folder = vault / "Hermes Sessions"
    sessions_folder.mkdir(parents=True, exist_ok=True)

    try:
        from hermes_state import SessionDB
        db = SessionDB()
    except Exception as e:
        return {"success": False, "error": f"Could not open session database: {e}"}

    # Find already-exported session IDs
    exported_ids = set()
    for note in sessions_folder.glob("*.md"):
        try:
            content = note.read_text(encoding="utf-8")
            fm, _ = _parse_frontmatter(content) if callable(_parse_frontmatter) else ({}, content)
            sid = fm.get("session_id")
            if sid:
                exported_ids.add(sid)
        except Exception:
            continue

    # Get recent sessions
    import time as _time
    cutoff = _time.time() - (days * 86400)

    sessions = db.search_sessions(source=source_filter, limit=max_sessions * 2)
    sessions = [s for s in sessions if s.get("started_at", 0) >= cutoff]

    exported = []
    for session in sessions[:max_sessions]:
        sid = session["id"]
        if sid in exported_ids:
            continue

        # Load messages
        messages = db.get_messages_as_conversation(sid)
        if not messages or len(messages) < 2:
            continue

        # Build note
        started = datetime.fromtimestamp(session.get("started_at", _time.time()))
        source = session.get("source", "cli")
        model = session.get("model", "unknown")

        # Extract first user message as title
        first_user = next((m["content"] for m in messages if m["role"] == "user" and m.get("content")), "Untitled")
        title = first_user[:60].replace("\n", " ").strip()
        if len(first_user) > 60:
            title += "..."

        safe_title = re.sub(r'[<>:"/\\|?*]', '', title)
        note_name = f"{started.strftime('%Y-%m-%d')} {safe_title}"

        metadata = {
            "created": started.isoformat(timespec="seconds"),
            "tags": ["hermes-session", source],
            "session_id": sid,
            "model": model,
            "source": source,
            "message_count": session.get("message_count", len(messages)),
        }

        body = f"# {title}\n\n"
        body += f"**Date**: {started.strftime('%B %d, %Y at %I:%M %p')}\n"
        body += f"**Model**: {model}\n"
        body += f"**Platform**: {source}\n\n"
        body += "---\n\n## Conversation\n\n"

        for msg in messages:
            role = msg.get("role", "unknown")
            content = msg.get("content") or ""
            tool_name = msg.get("tool_name")

            if role == "user":
                body += f"**User**: {content}\n\n"
            elif role == "assistant":
                if content:
                    # Truncate very long responses
                    if len(content) > 2000:
                        content = content[:2000] + "\n\n*[Response truncated]*"
                    body += f"**Hermes**: {content}\n\n"
            elif role == "tool" and tool_name:
                # Summarize tool calls
                preview = content[:200] + "..." if len(content) > 200 else content
                body += f"> Tool `{tool_name}`: {preview}\n\n"

        body += f"\n---\n*Exported from Hermes session `{sid[:12]}...`*\n"

        full_content = _build_frontmatter(metadata) + body if callable(_build_frontmatter) else body
        note_path = sessions_folder / f"{note_name}.md"

        # Avoid overwrites
        counter = 1
        while note_path.exists():
            note_path = sessions_folder / f"{note_name} ({counter}).md"
            counter += 1

        note_path.write_text(full_content, encoding="utf-8")
        exported.append(note_name)

    db.close()

    return {
        "success": True,
        "exported": exported,
        "count": len(exported),
        "skipped": len(exported_ids),
        "message": f"Exported {len(exported)} sessions to vault ({len(exported_ids)} already synced)",
    }


# =============================================================================
# Obsidian → Hermes: Context Loading
# =============================================================================

def load_vault_context(
    query: str = None,
    folder: str = None,
    tags: List[str] = None,
    max_notes: int = 5,
    max_chars: int = 8000,
) -> Dict[str, Any]:
    """Load relevant vault notes as context for a Hermes session.

    Searches the vault and returns note content that can be injected
    into the conversation as prefill context.
    """
    vault = _get_vault_path()

    if not vault.exists():
        return {"success": False, "error": "Vault not found"}

    search_path = vault / folder if folder else vault
    matching_notes = []

    for md_file in search_path.rglob("*.md"):
        try:
            content = md_file.read_text(encoding="utf-8")
            fm, body = _parse_frontmatter(content) if callable(_parse_frontmatter) else ({}, content)

            score = 0

            # Tag matching
            if tags:
                note_tags = fm.get("tags", []) or []
                if isinstance(note_tags, str):
                    note_tags = [t.strip() for t in note_tags.split(",")]
                for tag in tags:
                    if tag.lower() in (t.lower() for t in note_tags):
                        score += 10

            # Content matching
            if query:
                query_lower = query.lower()
                if query_lower in md_file.stem.lower():
                    score += 5
                content_lower = content.lower()
                occurrences = content_lower.count(query_lower)
                score += min(occurrences, 5)  # Cap at 5 to avoid bias

            if score > 0 or (not query and not tags):
                matching_notes.append({
                    "name": md_file.stem,
                    "path": str(md_file.relative_to(vault)),
                    "content": body.strip()[:max_chars // max_notes],
                    "score": score,
                    "modified": md_file.stat().st_mtime,
                })
        except Exception:
            continue

    # Sort by score (descending), then by modification time
    matching_notes.sort(key=lambda n: (-n["score"], -n["modified"]))
    selected = matching_notes[:max_notes]

    # Build context string
    context_parts = []
    total_chars = 0
    for note in selected:
        remaining = max_chars - total_chars
        if remaining <= 0:
            break
        snippet = note["content"][:remaining]
        context_parts.append(f"### {note['name']}\n{snippet}")
        total_chars += len(snippet)

    context = "\n\n---\n\n".join(context_parts)

    return {
        "success": True,
        "notes_loaded": len(selected),
        "total_chars": total_chars,
        "context": context,
        "note_names": [n["name"] for n in selected],
    }


# =============================================================================
# Full Sync (Both Directions)
# =============================================================================

def full_sync(days: int = 7) -> Dict[str, Any]:
    """Run a complete two-way sync between Hermes and Obsidian vault."""
    results = {}

    # Hermes → Obsidian: Memory
    try:
        results["memory_sync"] = sync_memory_to_vault()
    except Exception as e:
        results["memory_sync"] = {"success": False, "error": str(e)}

    # Hermes → Obsidian: Sessions
    try:
        results["session_export"] = export_sessions_to_vault(days=days)
    except Exception as e:
        results["session_export"] = {"success": False, "error": str(e)}

    return {
        "success": True,
        "results": results,
        "timestamp": datetime.now().isoformat(timespec="seconds"),
    }
