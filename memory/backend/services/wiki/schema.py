"""Generate the CLAUDE.md schema file for the wiki root.

This file tells an MCP-compatible LLM client (and any other LLM) how the wiki
is structured and how to maintain it.
"""


def generate_claude_md() -> str:
    return '''# OMNI Memory Wiki

This is your personal knowledge wiki. It is maintained by an LLM agent and
stored as plain markdown files you own.

## Structure

```
OMNI/
  CLAUDE.md        <- this file (wiki schema and conventions)
  index.md         <- auto-generated catalog of all wiki pages
  log.md           <- chronological record of all operations
  raw/             <- immutable inputs (never modify these)
  tasks/           <- daily task files (one per day, e.g. 2026-04-14.md)
  wiki/            <- LLM-generated and maintained pages
    people/        <- person pages
    places/        <- location pages
    concepts/      <- idea and concept pages
    projects/      <- project and work pages
    events/        <- event and occasion pages
    topics/        <- broad topic pages
    daily/         <- daily digests and summaries
    sources/       <- source summaries
    misc/          <- anything that doesn't fit above
```

## Page Format

Every wiki page uses YAML frontmatter followed by markdown body:

```markdown
---
title: Page Title
type: person | place | concept | project | event | topic | daily | source | misc
created: YYYY-MM-DD
updated: YYYY-MM-DD
summary: One-line description (used in index.md - keep under 120 chars)
sources:
  - raw/2026-04-13_voice_abc123.md
tags: [tag1, tag2]
---

Page content in markdown. Use [[Wiki Links]] to reference other pages.

## Related
- [[Other Page]] - description of the relationship
- [[Another Page]] - description of the relationship
```

## Conventions

1. **Filenames** are slugified titles: "John Smith" -> `john-smith.md`
2. **Wiki links** use `[[Title]]` syntax. The title must match a page's
   `title` frontmatter field exactly.
3. **Related section** always uses the format: `- [[Link]] - description`.
   Link first, description after the em dash.
4. **One page per entity.** Don't create duplicate pages. Search `index.md`
   before creating a new page.
5. **Update, don't duplicate.** When new information arrives about an
   existing entity, update the existing page rather than creating a new one.
6. **Sources are immutable.** Never modify files in `raw/`. The wiki pages
   are the layer that synthesizes and organizes raw inputs.
7. **index.md is auto-generated.** Don't edit it manually - it is rebuilt
   from page frontmatter.
8. **log.md is append-only.** Add entries, never remove or edit them.

## Workflows

### Ingesting a new raw input
1. Read the raw file
2. Search index.md for related existing pages
3. For each entity/concept mentioned:
   - If a page exists -> update it with new information
   - If no page exists -> create a new page
4. Add [[links]] between pages where relationships exist
5. index.md and log.md are updated automatically

### Answering a question
1. Read index.md to find relevant pages
2. Read those pages
3. Synthesize an answer with references to wiki pages
4. If the answer reveals a useful synthesis -> save it as a new wiki page

### Capturing a task

Tasks live in `tasks/YYYY-MM-DD.md` — one file per day. Each task is a
checkbox line:

```markdown
- [ ] Call mum tomorrow 📅 2026-04-15
- [ ] Prep slides for [[Residency Interview]] 📅 2026-04-20
- [x] Ship MCP fix [[OMNI Memory]]
```

Format:
- `- [ ]` = pending, `- [x]` = completed
- `📅 YYYY-MM-DD` = optional due date
- `[[Page Title]]` = optional wiki link (one or more)

Tasks live in **one place only** (the daily task file). Project pages
surface their linked tasks via the Tasks dashboard, not by duplication.

### Maintaining the wiki
- Look for contradictions between pages
- Find orphan pages (no inbound [[links]])
- Identify mentioned but missing pages ([[links]] that don't resolve)
- Update stale summaries
- Merge duplicate pages
'''
