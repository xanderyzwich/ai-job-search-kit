# Contributing

Running a job search with this kit does not make you a contributor, and nothing
on this page applies to you unless you want to change the kit for everyone.

## Three roles

| role | who | what they owe the public half |
|---|---|---|
| **user** | anyone running their own search | nothing. No changelog, no reviews, no checks on the framework |
| **contributor** | anyone proposing a change through a pull request | a change that passes the checks, and a description of the problem it fixes |
| **admin** | whoever can merge here | the changelog entry, the three reviews, the merge, and the repository's settings |

Set yours in `private/profile.yml` under `kit.role`; without it you are a user.
It only decides whether your assistant and daily tool show you the upkeep tools. It grants nothing: who can
merge is set on GitHub. An admin's duties are in
`framework/dev/skills/framework-maintenance.md`, "Roles".

Everything for changing the kit is in `framework/dev/`; its `CLAUDE.md` is the way
in, for you and for your assistant. Nothing a search needs is in there.

## What helps most

- **Something that failed in your own search**, and what it cost you. Most of
  this kit exists because something went wrong once. A problem report with no fix
  is useful.
- **Setup trouble.** The author's machine cannot show it.
- **A job board or application system that changed**, or one that is missing.
- **Another assistant.** `framework/adapters/` maps each capability to a tool,
  and only Claude's is written.

For anything larger than a fix, open an issue before writing it. Work already
known to be open is in `framework/dev/BACKLOG.md`.

## Never include personal data

Your `private/` folder is ignored by git and must stay out of every commit,
issue, screenshot and log. A pull request is public from the moment it is
opened, and closing it does not remove it.

Nothing in the public half may contain a real salary figure, an employer from
someone's search, a person's name or contact details, or a result from your own
search. Rules about how a site behaves are welcome. What you found there is not.

## Making a change

1. Fork the repository, clone your fork, and make a branch. Work there, not on
   `main`.
2. Make the change in `framework/` or the root documents. If you improve a script
   that was copied into your `private/`, change the one in `framework/scripts/`.
3. Look up what else the change touches in
   `framework/dev/skills/framework-ripple-map.md`.
4. Install the two packages in `requirements.txt`
   (`python3 framework/scripts/bootstrap.py --check` prints the command), then run
   the checks:

   ```bash
   python3 framework/dev/scripts/run_checks.py
   ```

   It runs every Python test, the skill check and the personal-data scan. A
   change under `site/` also needs `npm test` there. **The scan only knows your
   names and employers if your own `private/` is in the same folder.** A fresh
   fork has none, and neither does GitHub, so there it looks for figures and
   addresses only, and reading the diff yourself is the check.
5. Read `git status` and the full diff. Then push to your fork and open a pull
   request.

The form asks what went wrong, what changed and how you tested it. Write the
problem in full: the changelog entry is made from it. **You don't write the
changelog entry.** You may run the three review agents
(`framework/dev/skills/framework-audits.md`), but nobody expects it; they cost
tokens, and an admin runs them before merging.

If your assistant does the work, tell it you are contributing and have it read
this page and `framework/dev/CLAUDE.md`. A fork made only for a change needs no `private/` and no setup. You are still the one who reads the diff and pushes.

## What happens next

The same checks run on GitHub. An admin reads the change, runs the reviews, may
ask for edits, writes the changelog entry and merges. This is one person's
project beside a day job, so a reply can take a while, and a good idea may still
be declined if it only fits one search.

By contributing you agree that your work is released under the
[MIT license](LICENSE) this project uses, and that it is yours to give.
