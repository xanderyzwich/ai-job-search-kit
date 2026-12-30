# CLAUDE.md — private instance

Scope and git rules for any session working in this job search. The manual is
`skills/session_init.md`; read it first, every session.

- **This folder is its own git repository**, separate from the public kit one
  level up, which ignores it. It holds personal data: if it ever gets a remote,
  that remote must be private.
- **Commit freely.** `python3 private/scripts/daily_log.py close --mid-day`, run
  from the kit's root, saves a recovery point. Run it often.
- **Never push.** The owner pushes.
- **Stay on `main`.**
- **Recover a damaged file from git**, never from memory:
  `git checkout -- <path>`.
- **Nothing personal goes in the public half**: no salary figure, employer,
  person or contact detail under `framework/` or in the root documents.
- **The owner reviews and submits every application**, chooses which roles to
  apply to, and approves every message before it is sent.
- **Scratch goes in `private/temp/`**, never in a `temp/` at the kit's root.

The kit's own `CLAUDE.md`, one level up, applies here too. These rules win over
a `CLAUDE.md` from any folder above the kit, which belongs to other work.
