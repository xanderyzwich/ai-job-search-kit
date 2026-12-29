# Claude adapter

**Load when:** a skill names a capability and you need the Claude tool that provides it, or you are moving the kit to another harness.

Shared skills, templates and agent records name capabilities; this file names the
tools, so changing harness changes this folder and the delivery hooks, not the
skills. `lint_skills.py` rejects a listed tool name in `framework/skills/`,
`templates/` and `agents/`. An instance's own skills may name its tools.

| capability | Claude in Chrome / Claude Code |
|---|---|
| in-page script execution | `javascript_tool` |
| page-text read | `get_page_text` |
| interactive-element scan, element search | `read_page`, `find` |
| setting a field's value | `form_input` |
| listing and opening tabs | `tabs_context_mcp`, `tabs_create_mcp` |
| going to an address; screenshot and pointer actions | `navigate`, `computer` |
| built-in web search, plain fetch | `WebSearch`, `WebFetch` |
| delivery of skill routing | hooks in `.claude/settings.json` |
