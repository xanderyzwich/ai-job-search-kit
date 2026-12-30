# Routing evals

One question: given a request phrased as a person would say it, does the session
read the skill that governs it, however far the request is from session start?

**Public cases test the method; private cases test the instance.** A case here
uses only invented employers and roles and can run without `private/`. With
`private/` present, a public case also measures the instance's own files. Cases
that need real data live in `private/dev/evals/` with their own names; neither suite
overrides the other.

## A case

| file | holds |
|---|---|
| `prompt.md` | run settings, then the request exactly as typed |
| `case.yaml` | `schema_version`, `name`, `expected_outcome` |
| `graders/NN-*.md` | one verifiable statement each |
| `route.yaml` | `expect: [paths]` and/or `avoid: [paths]`, and `split: train` or `test` |

The first three follow the layout `claude plugin eval` reads; `route.yaml` is
what `run_evals.py` grades from, so a case needs both a grader and a route that
say the same thing. The runner does not read the run settings in `prompt.md`.

**Pass:** every `expect` path was read, and no `avoid` path, while answering the
last message. A session that fails to run is an `error`, never a miss.
An `avoid` case is a near miss: it shares words with a skill and needs none.

Tune wording against `train`; report `test`. Changing a `test` case after seeing
its result makes it a `train` case.

## Running

    python3 framework/dev/scripts/run_evals.py --dry-run
    python3 framework/dev/scripts/run_evals.py --distance start,5,compact --runs 1 --max-usd 10
    python3 framework/dev/scripts/run_evals.py --distance 50 --runs 1 --max-usd 10

Needs a signed-in `claude` command. `--arms off` is the baseline (delivery hooks
silent), `on` the delivery under test. Results go to `private/run/evals/`, or the
system temporary folder without `private/`. A default run is every case at four
distances, three times, in both arms: hundreds of sessions, more than the default
spending cap. `run/` is swept, so copy the summary of a run worth keeping to
`private/data/analysis/`.

A session that hangs is killed at `--timeout` (default 900 seconds). A run stops
after three errors in a row and is reported INCOMPLETE; any error at all also makes
the run INCOMPLETE. Read the error reasons before rerunning.
