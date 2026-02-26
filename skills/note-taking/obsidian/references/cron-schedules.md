# Recommended Cron Schedules for Knowledge Management

Pre-built cron job prompts for automated knowledge maintenance.

## Daily Knowledge Digest (every evening)

```
Schedule: 0 21 * * *
Name: daily-knowledge-digest
Prompt: |
  Review today's daily note in the Obsidian vault using the obsidian tool.
  Summarize what was learned today. If the daily note has items without
  proper [[wikilinks]], find or create notes to link them to. Check if any
  notes updated today need additional tags. Log a "Daily Digest" entry
  at the bottom of today's daily note.
```

## Weekly Vault Review (Sunday mornings)

```
Schedule: 0 10 * * 0
Name: weekly-vault-review
Prompt: |
  Using the obsidian tool, list notes modified in the last 7 days.
  Create a weekly review note in the vault at "Reviews/Week of YYYY-MM-DD.md"
  with:
  1. Summary of notes created this week
  2. Topics that appeared frequently
  3. Notes that have no backlinks (orphan notes) that should be connected
  4. Suggested research topics based on gaps in recent notes
  Link the review note to each daily note from the week.
```

## Memory-to-Vault Sync (every 4 hours)

```
Schedule: 0 */4 * * *
Name: memory-vault-sync
Prompt: |
  Sync Hermes agent memory to the Obsidian vault. Read the current MEMORY.md
  and USER.md files, then update the corresponding vault notes in the Hermes/
  folder. Also export any new sessions from the last 4 hours to the
  Hermes Sessions/ folder in the vault.
```

## Research Feed Check (twice daily)

```
Schedule: 0 9,17 * * *
Name: research-feed-check
Prompt: |
  Search the web for recent developments in topics tagged #research/ in the
  Obsidian vault. For each topic found, check if there's new information
  worth adding. If so, append findings to the relevant vault note and log
  the update in today's daily note with the source URL.
```
