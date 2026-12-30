# Terms, privacy and liability

Read this before using the kit on a real search. It is a plain account of the
risks the author knows about. It is not legal advice.

---

## Job sites have their own terms

Many job sites restrict automated tools, and some name AI assistants. A site can
limit or close an account for breaking its terms. **The account at risk is
yours**, and for a job seeker a LinkedIn account is hard to replace.

This kit describes ways an assistant can read job sites: some through public
pages and data feeds, some through a browser where you are signed in. Describing
how a page works is not permission from the site to read it that way. Whether to
do it is your decision, site by site.

These links go to the current terms. The kit does not copy or summarise them,
because they change.

| site | current terms |
|---|---|
| LinkedIn | [User Agreement](https://www.linkedin.com/legal/user-agreement) (see the "Don'ts") and [Prohibited software and extensions](https://www.linkedin.com/help/linkedin/answer/a1341387) |
| Indeed | [Terms of Service](https://www.indeed.com/legal?hl=en) (see "Site Rules") |
| Built In | [Terms of Use](https://builtin.com/community-terms-of-use) (see "Your Conduct") |
| Wellfound | [Terms](https://wellfound.com/terms) (see "Covenants") |

A site missing from this table has not been checked. It is not cleared.

**What your assistant is told to do.** Before it first reads a job site with any
tool in a session, it tells you that the site may restrict this and gives you the
link, or says that none is on record and finds it. Then you decide. If you would
rather not risk an account, search that site yourself and paste in the postings
you want scored.

**How the scripts behave.** They pause between requests, stop when a site
refuses, and do not sign in or work around a refusal. The scripts that read
postings identify themselves as a web browser, not as this kit.

## Where your information goes

**Your files stay on your machine, in `private/`.** The kit has no server and
sends nothing to its author.

**What your assistant reads goes to the company that runs it.** That includes
your resume, salary floor, address, application history and notes about
interviews. How long it is kept, and whether it can train a model, depends on
the company, your plan and your settings. Check those settings before you put
anything in. For Claude Code:
[data usage](https://code.claude.com/docs/en/data-usage) and your
[privacy settings](https://claude.ai/settings/data-privacy-controls). Your
assistant may also keep its own copy of each conversation on your machine,
outside `private/`.

**If you back up `private/` to GitHub or anywhere else, that copy must be
private.** Check it yourself after creating it. Git keeps history, so deleting a
file later does not remove it from a copy that was public.

**Other people's information is in there too**: recruiters, interviewers,
referrers, and what they told you. They did not agree to be in your files. Keep
what the search needs, and nothing you would not want them to read.

**Leave out** passwords, government ID numbers and bank details. Nothing in the
kit needs them. Leave out anything a past employer would consider confidential.

## You are responsible for what you send

- **AI assistants make mistakes, and state them confidently.** Check every fact,
  date and number before it goes to an employer. An application is your
  statement, not the assistant's.
- **You submit.** The kit's rule is that the assistant never submits an
  application or sends a message without your review. That is an instruction to
  the assistant, not a lock. Watch any tool that can act in your browser.
- **Work authorization, demographic and legal questions** are yours to answer.
- **Fit scores are estimates** made by an assistant from a job posting. They do
  not predict whether you will be hired, and a low score is not a reason you
  could not do the job.

## No warranty

The kit is free software under the MIT license in [LICENSE](LICENSE), which is
the text that governs. It comes as is, with no warranty, and the author is not
liable for what comes of using it. That includes a restricted account, a missed
or mistaken application, lost data, the cost of your assistant, or how a job
search turns out.

The kit is not affiliated with or endorsed by any site, employer or company it
names.
