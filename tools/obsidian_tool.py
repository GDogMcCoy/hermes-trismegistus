#!/usr/bin/env python3
"""
Obsidian Vault Integration Tool - Knowledge Management for Hermes Agent

Provides deep integration with Obsidian vaults for persistent knowledge capture,
two-way active learning, and research workflows. Designed for private, local-first
knowledge management powered by a local LLM (e.g., Qwen via LM Studio).

Features:
  - Read, create, and edit notes in an Obsidian vault
  - Search notes by content or filename with ripgrep
  - Manage wikilinks ([[Note Name]]) and backlinks
  - Tag-based organization and frontmatter management
  - Daily notes and research journal support
  - Atomic note creation following Zettelkasten principles
  - Session-to-vault capture: distill conversations into lasting knowledge

Design:
  - Single `obsidian` tool with action parameter for all vault operations
  - Vault path configurable via OBSIDIAN_VAULT_PATH env var or cli-config.yaml
  - All operations are local filesystem - no network, no cloud, fully private
  - Frontmatter (YAML) used for metadata (tags, aliases, created, modified)
  - Wikilink graph awareness for contextual knowledge retrieval
"""

import json
import logging
import os
import re
import subprocess
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple

logger = logging.getLogger(__name__)

# Vault location - configurable via env or config
OBSIDIAN_VAULT_PATH = os.getenv(
    "OBSIDIAN_VAULT_PATH",
    str(Path.home() / "Documents" / "ObsidianVault")
)


def _get_vault_path() -> Path:
    """Get the configured vault path, creating it if needed."""
    vault = Path(OBSIDIAN_VAULT_PATH)
    vault.mkdir(parents=True, exist_ok=True)
    return vault


def _parse_frontmatter(content: str) -> Tuple[Dict[str, Any], str]:
    """Parse YAML frontmatter from markdown content."""
    frontmatter = {}
    body = content

    if content.startswith("---"):
        end_match = re.search(r'\n---\s*\n', content[3:])
        if end_match:
            yaml_content = content[3:end_match.start() + 3]
            body = content[end_match.end() + 3:]
            try:
                import yaml
                parsed = yaml.safe_load(yaml_content)
                if isinstance(parsed, dict):
                    frontmatter = parsed
            except Exception:
                for line in yaml_content.strip().split('\n'):
                    if ':' in line:
                        key, value = line.split(':', 1)
                        frontmatter[key.strip()] = value.strip()

    return frontmatter, body


def _build_frontmatter(metadata: Dict[str, Any]) -> str:
    """Build YAML frontmatter string from a dict."""
    if not metadata:
        return ""
    try:
        import yaml
        yaml_str = yaml.dump(metadata, default_flow_style=False, allow_unicode=True).strip()
        return f"---\n{yaml_str}\n---\n\n"
    except Exception:
        lines = []
        for k, v in metadata.items():
            if isinstance(v, list):
                lines.append(f"{k}: [{', '.join(str(i) for i in v)}]")
            else:
                lines.append(f"{k}: {v}")
        return "---\n" + "\n".join(lines) + "\n---\n\n"


def _extract_wikilinks(content: str) -> List[str]:
    """Extract all [[wikilinks]] from content."""
    return re.findall(r'\[\[([^\]|]+)(?:\|[^\]]+)?\]\]', content)


def _extract_tags(content: str) -> List[str]:
    """Extract all #tags from content (excluding frontmatter)."""
    _, body = _parse_frontmatter(content)
    return list(set(re.findall(r'(?:^|\s)#([\w/\-]+)', body)))


def _resolve_note_path(vault: Path, name: str) -> Optional[Path]:
    """Resolve a note name to a file path in the vault.

    Tries exact path, then searches for matching .md files.
    """
    # Try exact path first
    exact = vault / name
    if exact.exists():
        return exact
    exact_md = vault / f"{name}.md"
    if exact_md.exists():
        return exact_md

    # Search by filename
    name_lower = name.lower().replace(".md", "")
    for md_file in vault.rglob("*.md"):
        if md_file.stem.lower() == name_lower:
            return md_file

    return None


# =============================================================================
# Vault Operations
# =============================================================================

def _read_note(name: str) -> Dict[str, Any]:
    """Read a note from the vault."""
    vault = _get_vault_path()
    note_path = _resolve_note_path(vault, name)

    if not note_path:
        # Suggest similar notes
        suggestions = _search_notes_by_name(name, limit=5)
        return {
            "success": False,
            "error": f"Note '{name}' not found in vault.",
            "suggestions": suggestions,
        }

    content = note_path.read_text(encoding="utf-8")
    frontmatter, body = _parse_frontmatter(content)
    wikilinks = _extract_wikilinks(content)
    tags = frontmatter.get("tags", []) or []
    if isinstance(tags, str):
        tags = [t.strip() for t in tags.split(",")]
    inline_tags = _extract_tags(content)
    all_tags = list(set(tags + inline_tags))

    rel_path = str(note_path.relative_to(vault))

    return {
        "success": True,
        "name": note_path.stem,
        "path": rel_path,
        "content": content,
        "frontmatter": frontmatter,
        "body": body.strip(),
        "tags": all_tags,
        "wikilinks": wikilinks,
        "modified": datetime.fromtimestamp(note_path.stat().st_mtime).isoformat(),
    }


def _create_note(
    name: str,
    content: str,
    folder: str = "",
    tags: List[str] = None,
    template: str = None,
) -> Dict[str, Any]:
    """Create a new note in the vault."""
    vault = _get_vault_path()

    # Build path
    if folder:
        note_dir = vault / folder
        note_dir.mkdir(parents=True, exist_ok=True)
    else:
        note_dir = vault

    note_path = note_dir / f"{name}.md"

    if note_path.exists():
        return {
            "success": False,
            "error": f"Note '{name}' already exists at {note_path.relative_to(vault)}. Use 'edit' to modify it.",
        }

    # Build frontmatter
    now = datetime.now().isoformat(timespec="seconds")
    metadata = {
        "created": now,
        "modified": now,
    }
    if tags:
        metadata["tags"] = tags

    # Build content
    if template == "daily":
        body = f"# {name}\n\n## Log\n\n- \n\n## Notes\n\n\n\n## Tasks\n\n- [ ] \n"
    elif template == "research":
        body = (
            f"# {name}\n\n"
            "## Summary\n\n\n\n"
            "## Key Findings\n\n- \n\n"
            "## Sources\n\n- \n\n"
            "## Questions\n\n- \n\n"
            "## Related\n\n- \n"
        )
    elif template == "zettel":
        body = (
            f"# {name}\n\n"
            f"{content}\n\n"
            "---\n\n"
            "## References\n\n\n\n"
            "## Links\n\n"
        )
    else:
        body = content if content else f"# {name}\n\n"

    # If content was provided and we used a template, merge them
    if content and template and template != "zettel":
        body = body.replace("\n\n## ", f"\n\n{content}\n\n## ", 1)

    full_content = _build_frontmatter(metadata) + body
    note_path.write_text(full_content, encoding="utf-8")

    rel_path = str(note_path.relative_to(vault))
    return {
        "success": True,
        "message": f"Note created: {rel_path}",
        "path": rel_path,
        "name": name,
    }


def _edit_note(
    name: str,
    content: str = None,
    append: str = None,
    prepend_body: str = None,
    add_tags: List[str] = None,
    remove_tags: List[str] = None,
    add_links: List[str] = None,
) -> Dict[str, Any]:
    """Edit an existing note."""
    vault = _get_vault_path()
    note_path = _resolve_note_path(vault, name)

    if not note_path:
        return {"success": False, "error": f"Note '{name}' not found."}

    original = note_path.read_text(encoding="utf-8")
    frontmatter, body = _parse_frontmatter(original)

    # Update modified time
    frontmatter["modified"] = datetime.now().isoformat(timespec="seconds")

    # Tag operations
    existing_tags = frontmatter.get("tags", []) or []
    if isinstance(existing_tags, str):
        existing_tags = [t.strip() for t in existing_tags.split(",")]

    if add_tags:
        existing_tags = list(set(existing_tags + add_tags))
    if remove_tags:
        existing_tags = [t for t in existing_tags if t not in remove_tags]
    if existing_tags:
        frontmatter["tags"] = existing_tags

    # Content operations
    if content is not None:
        body = content
    if append:
        body = body.rstrip() + "\n\n" + append
    if prepend_body:
        body = prepend_body + "\n\n" + body
    if add_links:
        link_section = "\n".join(f"- [[{link}]]" for link in add_links)
        body = body.rstrip() + "\n\n## Related\n\n" + link_section + "\n"

    full_content = _build_frontmatter(frontmatter) + body
    note_path.write_text(full_content, encoding="utf-8")

    rel_path = str(note_path.relative_to(vault))
    return {
        "success": True,
        "message": f"Note updated: {rel_path}",
        "path": rel_path,
    }


def _search_notes(
    query: str,
    search_type: str = "content",
    folder: str = "",
    tag_filter: str = None,
    limit: int = 20,
) -> Dict[str, Any]:
    """Search notes in the vault."""
    vault = _get_vault_path()
    search_path = vault / folder if folder else vault

    if not search_path.exists():
        return {"success": True, "results": [], "count": 0}

    results = []

    if search_type == "content":
        # Use ripgrep if available, fall back to Python
        try:
            cmd = [
                "rg", "--type", "md", "-l", "-i",
                "--max-count", "1",
                query, str(search_path)
            ]
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
            matching_files = [Path(f) for f in proc.stdout.strip().split("\n") if f]

            for mf in matching_files[:limit]:
                try:
                    content = mf.read_text(encoding="utf-8")
                    fm, _ = _parse_frontmatter(content)
                    # Get matching line for context
                    ctx_cmd = [
                        "rg", "-i", "-m", "1", "-C", "1",
                        query, str(mf)
                    ]
                    ctx_proc = subprocess.run(ctx_cmd, capture_output=True, text=True, timeout=5)
                    snippet = ctx_proc.stdout.strip()[:300] if ctx_proc.stdout else ""

                    results.append({
                        "name": mf.stem,
                        "path": str(mf.relative_to(vault)),
                        "snippet": snippet,
                        "tags": fm.get("tags", []),
                    })
                except Exception:
                    continue
        except FileNotFoundError:
            # ripgrep not available, use Python fallback
            for md_file in search_path.rglob("*.md"):
                try:
                    text = md_file.read_text(encoding="utf-8")
                    if query.lower() in text.lower():
                        fm, _ = _parse_frontmatter(text)
                        # Find snippet around match
                        idx = text.lower().find(query.lower())
                        start = max(0, idx - 80)
                        end = min(len(text), idx + len(query) + 80)
                        snippet = text[start:end].strip()

                        results.append({
                            "name": md_file.stem,
                            "path": str(md_file.relative_to(vault)),
                            "snippet": snippet,
                            "tags": fm.get("tags", []),
                        })
                        if len(results) >= limit:
                            break
                except Exception:
                    continue

    elif search_type == "name":
        results = _search_notes_by_name(query, limit=limit, folder=folder)

    elif search_type == "tag":
        for md_file in search_path.rglob("*.md"):
            try:
                text = md_file.read_text(encoding="utf-8")
                fm, _ = _parse_frontmatter(text)
                note_tags = fm.get("tags", []) or []
                if isinstance(note_tags, str):
                    note_tags = [t.strip() for t in note_tags.split(",")]
                inline = _extract_tags(text)
                all_tags = set(note_tags + inline)

                if query.lower() in (t.lower() for t in all_tags):
                    results.append({
                        "name": md_file.stem,
                        "path": str(md_file.relative_to(vault)),
                        "tags": list(all_tags),
                    })
                    if len(results) >= limit:
                        break
            except Exception:
                continue

    # Apply tag filter if provided
    if tag_filter and results:
        filter_tags = [t.strip().lower() for t in tag_filter.split(",")]
        results = [
            r for r in results
            if any(ft in (t.lower() for t in r.get("tags", [])) for ft in filter_tags)
        ]

    return {
        "success": True,
        "results": results[:limit],
        "count": len(results),
        "query": query,
        "search_type": search_type,
    }


def _search_notes_by_name(query: str, limit: int = 10, folder: str = "") -> List[Dict[str, str]]:
    """Search notes by filename."""
    vault = _get_vault_path()
    search_path = vault / folder if folder else vault
    results = []

    query_lower = query.lower()
    for md_file in search_path.rglob("*.md"):
        if query_lower in md_file.stem.lower():
            results.append({
                "name": md_file.stem,
                "path": str(md_file.relative_to(vault)),
            })
            if len(results) >= limit:
                break

    return results


def _list_notes(folder: str = "", recursive: bool = True, limit: int = 50) -> Dict[str, Any]:
    """List notes in the vault or a specific folder."""
    vault = _get_vault_path()
    list_path = vault / folder if folder else vault

    if not list_path.exists():
        return {"success": False, "error": f"Folder '{folder}' not found in vault."}

    notes = []
    glob_method = list_path.rglob if recursive else list_path.glob
    for md_file in glob_method("*.md"):
        try:
            stat = md_file.stat()
            notes.append({
                "name": md_file.stem,
                "path": str(md_file.relative_to(vault)),
                "modified": datetime.fromtimestamp(stat.st_mtime).isoformat(timespec="seconds"),
                "size": stat.st_size,
            })
        except Exception:
            continue

    # Sort by modification time, newest first
    notes.sort(key=lambda n: n["modified"], reverse=True)

    return {
        "success": True,
        "notes": notes[:limit],
        "count": len(notes),
        "folder": folder or "(vault root)",
        "vault_path": str(vault),
    }


def _backlinks(name: str) -> Dict[str, Any]:
    """Find all notes that link to a given note via wikilinks."""
    vault = _get_vault_path()
    target_name = name.replace(".md", "")
    results = []

    pattern = re.compile(r'\[\[' + re.escape(target_name) + r'(?:\|[^\]]+)?\]\]', re.IGNORECASE)

    for md_file in vault.rglob("*.md"):
        if md_file.stem.lower() == target_name.lower():
            continue
        try:
            text = md_file.read_text(encoding="utf-8")
            if pattern.search(text):
                results.append({
                    "name": md_file.stem,
                    "path": str(md_file.relative_to(vault)),
                })
        except Exception:
            continue

    return {
        "success": True,
        "target": target_name,
        "backlinks": results,
        "count": len(results),
    }


def _daily_note(content: str = None, append: bool = True) -> Dict[str, Any]:
    """Get or create today's daily note."""
    vault = _get_vault_path()
    today = datetime.now()
    daily_folder = vault / "Daily Notes"
    daily_folder.mkdir(parents=True, exist_ok=True)

    note_name = today.strftime("%Y-%m-%d")
    note_path = daily_folder / f"{note_name}.md"

    if note_path.exists():
        if content:
            existing = note_path.read_text(encoding="utf-8")
            timestamp = today.strftime("%H:%M")
            entry = f"\n- **{timestamp}** — {content}"
            if append:
                new_content = existing.rstrip() + "\n" + entry + "\n"
            else:
                new_content = content
            note_path.write_text(new_content, encoding="utf-8")
            return {
                "success": True,
                "message": f"Appended to daily note: {note_name}",
                "path": str(note_path.relative_to(vault)),
            }
        else:
            text = note_path.read_text(encoding="utf-8")
            return {
                "success": True,
                "name": note_name,
                "path": str(note_path.relative_to(vault)),
                "content": text,
            }
    else:
        # Create new daily note
        metadata = {
            "created": today.isoformat(timespec="seconds"),
            "tags": ["daily"],
            "aliases": [today.strftime("%B %d, %Y")],
        }
        body = f"# {today.strftime('%A, %B %d, %Y')}\n\n## Log\n\n"
        if content:
            timestamp = today.strftime("%H:%M")
            body += f"- **{timestamp}** — {content}\n"
        else:
            body += "- \n"
        body += "\n## Notes\n\n\n\n## Tasks\n\n- [ ] \n"

        full = _build_frontmatter(metadata) + body
        note_path.write_text(full, encoding="utf-8")

        return {
            "success": True,
            "message": f"Created daily note: {note_name}",
            "path": str(note_path.relative_to(vault)),
            "name": note_name,
        }


def _capture_session(
    title: str,
    summary: str,
    key_points: List[str] = None,
    tags: List[str] = None,
    folder: str = "Hermes Sessions",
    related_notes: List[str] = None,
) -> Dict[str, Any]:
    """Capture a session conversation as a permanent vault note.

    Designed for end-of-session knowledge distillation: the agent summarizes
    what was learned/accomplished and stores it as a searchable note.
    """
    vault = _get_vault_path()
    session_folder = vault / folder
    session_folder.mkdir(parents=True, exist_ok=True)

    now = datetime.now()
    date_prefix = now.strftime("%Y-%m-%d")
    safe_title = re.sub(r'[<>:"/\\|?*]', '', title)[:80]
    note_name = f"{date_prefix} {safe_title}"
    note_path = session_folder / f"{note_name}.md"

    # Avoid overwrites
    counter = 1
    while note_path.exists():
        note_path = session_folder / f"{note_name} ({counter}).md"
        counter += 1

    all_tags = list(set(["hermes-session"] + (tags or [])))
    metadata = {
        "created": now.isoformat(timespec="seconds"),
        "tags": all_tags,
        "source": "hermes-agent",
    }

    body = f"# {title}\n\n"
    body += f"## Summary\n\n{summary}\n\n"

    if key_points:
        body += "## Key Points\n\n"
        for point in key_points:
            body += f"- {point}\n"
        body += "\n"

    if related_notes:
        body += "## Related Notes\n\n"
        for note in related_notes:
            body += f"- [[{note}]]\n"
        body += "\n"

    # Add daily note backlink
    daily_name = now.strftime("%Y-%m-%d")
    body += f"\n---\n*Captured from Hermes Agent session on [[{daily_name}]]*\n"

    full_content = _build_frontmatter(metadata) + body
    note_path.write_text(full_content, encoding="utf-8")

    # Also append a reference to today's daily note
    _daily_note(content=f"Session captured: [[{note_name}]]")

    rel_path = str(note_path.relative_to(vault))
    return {
        "success": True,
        "message": f"Session captured: {rel_path}",
        "path": rel_path,
        "name": note_name,
    }


# =============================================================================
# Main Tool Entry Point
# =============================================================================

def obsidian_tool(
    action: str,
    name: str = None,
    content: str = None,
    folder: str = "",
    tags: List[str] = None,
    query: str = None,
    search_type: str = "content",
    tag_filter: str = None,
    template: str = None,
    append: str = None,
    prepend_body: str = None,
    add_tags: List[str] = None,
    remove_tags: List[str] = None,
    add_links: List[str] = None,
    summary: str = None,
    key_points: List[str] = None,
    related_notes: List[str] = None,
    recursive: bool = True,
    limit: int = 20,
) -> str:
    """Single entry point for all Obsidian vault operations."""
    try:
        if action == "read":
            if not name:
                return json.dumps({"success": False, "error": "name required for read"})
            result = _read_note(name)

        elif action == "create":
            if not name:
                return json.dumps({"success": False, "error": "name required for create"})
            result = _create_note(name, content or "", folder=folder, tags=tags, template=template)

        elif action == "edit":
            if not name:
                return json.dumps({"success": False, "error": "name required for edit"})
            result = _edit_note(
                name, content=content, append=append, prepend_body=prepend_body,
                add_tags=add_tags, remove_tags=remove_tags, add_links=add_links,
            )

        elif action == "search":
            if not query:
                return json.dumps({"success": False, "error": "query required for search"})
            result = _search_notes(query, search_type=search_type, folder=folder,
                                   tag_filter=tag_filter, limit=limit)

        elif action == "list":
            result = _list_notes(folder=folder, recursive=recursive, limit=limit)

        elif action == "backlinks":
            if not name:
                return json.dumps({"success": False, "error": "name required for backlinks"})
            result = _backlinks(name)

        elif action == "daily":
            result = _daily_note(content=content, append=True)

        elif action == "capture_session":
            if not name or not summary:
                return json.dumps({"success": False, "error": "name (title) and summary required for capture_session"})
            result = _capture_session(
                title=name, summary=summary, key_points=key_points,
                tags=tags, folder=folder or "Hermes Sessions",
                related_notes=related_notes,
            )

        else:
            return json.dumps({
                "success": False,
                "error": f"Unknown action '{action}'. Available: read, create, edit, search, list, backlinks, daily, capture_session",
            })

        return json.dumps(result, ensure_ascii=False)

    except Exception as e:
        logger.error("Obsidian tool error: %s", e, exc_info=True)
        return json.dumps({"success": False, "error": str(e)}, ensure_ascii=False)


def check_obsidian_requirements() -> bool:
    """Obsidian vault tool is available when vault path is configured."""
    vault_path = os.getenv("OBSIDIAN_VAULT_PATH", "")
    if vault_path:
        return True
    # Also available if default path exists
    default = Path.home() / "Documents" / "ObsidianVault"
    return default.exists()


# =============================================================================
# OpenAI Function-Calling Schema
# =============================================================================

OBSIDIAN_SCHEMA = {
    "name": "obsidian",
    "description": (
        "Read, create, edit, and search notes in your Obsidian vault. "
        "Your personal knowledge base for persistent learning and research.\n\n"
        "ACTIONS:\n"
        "- read: Read a note by name (returns content, frontmatter, tags, wikilinks)\n"
        "- create: Create a new note (with optional template: daily, research, zettel)\n"
        "- edit: Modify a note (append, replace content, manage tags and links)\n"
        "- search: Find notes by content, filename, or tag\n"
        "- list: List notes in vault or folder (sorted by modification time)\n"
        "- backlinks: Find all notes linking to a given note\n"
        "- daily: Get or append to today's daily note (timestamped log entries)\n"
        "- capture_session: Save a session summary as a permanent vault note with wikilinks\n\n"
        "USE THIS PROACTIVELY for knowledge management:\n"
        "- When you learn something worth remembering, create a note or append to an existing one\n"
        "- When starting research, search the vault for prior knowledge first\n"
        "- After completing a complex task, use capture_session to distill what was learned\n"
        "- Use daily notes as a running log of activity and discoveries\n"
        "- Link related notes with [[wikilinks]] to build a knowledge graph\n"
        "- Tag notes for easy retrieval (#topic, #project/name)\n\n"
        "The vault is your long-term brain. Memory tool is for quick agent notes; "
        "the vault is for structured, interconnected knowledge that grows over time."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "enum": ["read", "create", "edit", "search", "list", "backlinks", "daily", "capture_session"],
                "description": "The vault operation to perform.",
            },
            "name": {
                "type": "string",
                "description": "Note name (without .md extension). For capture_session, this is the title.",
            },
            "content": {
                "type": "string",
                "description": "Note content for create/edit, or log entry for daily notes.",
            },
            "folder": {
                "type": "string",
                "description": "Subfolder in vault (e.g., 'Research', 'Projects/MyProject'). Created automatically.",
            },
            "tags": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Tags for new notes or capture_session.",
            },
            "query": {
                "type": "string",
                "description": "Search query for the search action.",
            },
            "search_type": {
                "type": "string",
                "enum": ["content", "name", "tag"],
                "description": "Search mode: content (full-text), name (filename), tag (#tag search).",
            },
            "tag_filter": {
                "type": "string",
                "description": "Comma-separated tags to filter results (e.g., 'research,ai').",
            },
            "template": {
                "type": "string",
                "enum": ["daily", "research", "zettel"],
                "description": "Note template: daily (log format), research (structured), zettel (atomic note).",
            },
            "append": {
                "type": "string",
                "description": "Text to append to an existing note (edit action).",
            },
            "add_tags": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Tags to add to a note (edit action).",
            },
            "remove_tags": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Tags to remove from a note (edit action).",
            },
            "add_links": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Note names to add as [[wikilinks]] (edit action).",
            },
            "summary": {
                "type": "string",
                "description": "Session summary for capture_session action.",
            },
            "key_points": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Key takeaways for capture_session.",
            },
            "related_notes": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Names of related notes to [[wikilink]] in capture_session.",
            },
            "limit": {
                "type": "integer",
                "description": "Max results for search/list (default: 20).",
                "default": 20,
            },
        },
        "required": ["action"],
    },
}


# =============================================================================
# Registry
# =============================================================================

from tools.registry import registry

registry.register(
    name="obsidian",
    toolset="obsidian",
    schema=OBSIDIAN_SCHEMA,
    handler=lambda args, **kw: obsidian_tool(
        action=args.get("action", ""),
        name=args.get("name"),
        content=args.get("content"),
        folder=args.get("folder", ""),
        tags=args.get("tags"),
        query=args.get("query"),
        search_type=args.get("search_type", "content"),
        tag_filter=args.get("tag_filter"),
        template=args.get("template"),
        append=args.get("append"),
        prepend_body=args.get("prepend_body"),
        add_tags=args.get("add_tags"),
        remove_tags=args.get("remove_tags"),
        add_links=args.get("add_links"),
        summary=args.get("summary"),
        key_points=args.get("key_points"),
        related_notes=args.get("related_notes"),
        limit=args.get("limit", 20),
    ),
    check_fn=check_obsidian_requirements,
)
