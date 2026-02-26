# Obsidian Vault Note Templates

Templates for consistent note creation. The obsidian tool supports `template` parameter
with values: `daily`, `research`, `zettel`. These are the expanded versions.

## Zettelkasten Atomic Note

For single ideas, concepts, or insights. Keep focused — one note, one idea.

```markdown
---
created: {{date}}
modified: {{date}}
tags: []
aliases: []
---

# {{title}}

{{content}}

---

## References

- Source:

## Links

- Related: [[]]
```

## Research Note

For structured research on a topic. Good for deep dives and literature review.

```markdown
---
created: {{date}}
modified: {{date}}
tags: [research]
status: in-progress
---

# {{title}}

## Summary



## Key Findings

-

## Methodology / Approach



## Sources

-

## Questions

- [ ]

## Related

- [[]]
```

## Project Note

For tracking project-level information, decisions, and progress.

```markdown
---
created: {{date}}
modified: {{date}}
tags: [project]
status: active
---

# {{title}}

## Goal



## Status

- [ ]

## Decisions Log

| Date | Decision | Rationale |
|------|----------|-----------|
|      |          |           |

## Notes



## Related

- [[]]
```

## Learning Note

For active learning sessions. Captures what was learned and what to explore next.

```markdown
---
created: {{date}}
modified: {{date}}
tags: [learning]
difficulty:
---

# {{title}}

## What I Learned

-

## Key Concepts

- **Concept**: Explanation

## Practice / Exercises

- [ ]

## Still Confused About

-

## Next Steps

- [ ]

## Sources

-
```

## Meeting / Conversation Note

For capturing key points from discussions.

```markdown
---
created: {{date}}
modified: {{date}}
tags: [meeting]
participants: []
---

# {{title}}

## Context



## Key Points

-

## Action Items

- [ ]

## Decisions Made

-

## Follow-up

- [[]]
```
