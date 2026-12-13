# CodeMind fix work: rules

The working agreement for all fix work on this repository. Agreed 2026-12-13.
Register: `audit/ISSUES.md` · progress, decisions and baseline: `audit/STATE.md`.

## 1. Scope

- Localhost-only, single user (Decisions in `audit/STATE.md`).
- Threat model:
  - malicious repository content;
  - malicious web pages reaching localhost (cross-site requests, DNS rebinding);
  - secret leakage;
  - vulnerable dependencies.
- Out of scope: public deployment, Docker builds.

## 2. Workflow per issue

a. Re-read the register row and the code.

b. Write a failing test. If the issue has a strict-xfail test, flip it. Otherwise add one under `tests/audit/security/` or the frontend `tests/` folder.

c. Make the minimal fix.

d. Run the affected tests and the full suite.

e. Make one commit per logical fix, with the message `CM-xxx: summary`.

f. Update the `ISSUES.md` row: status, commit hash, evidence, and anything still open. Put `Resume point: <next issue ID>` in `STATE.md`.

Never mix unrelated fixes in one commit.

## 3. Status vocabulary

| Status | Required with it |
|---|---|
| fixed | commit hash + test |
| partially fixed | what is still open |
| deferred | reason, target phase |
| not-applicable | reason |
| duplicate | of CM-xxx |
| accepted | the date the user approved it |

"accepted" is allowed only after the user explicitly approves it in chat. Record the date.

## 4. Severity rubric

At the start of each section, fill the Severity and Type columns and show them to the user before fixing.

| Severity | Meaning |
|---|---|
| Critical | A malicious web page or repo can read, write or delete files outside the repo area, steal a secret, or run code. Or the app cannot run. |
| High | Data exposure or destruction reachable cross-site or via repo content. Or a core feature is broken. |
| Medium | A weakness that needs local access or user action; a data-integrity or reliability defect; misleading UI. |
| Low | Cosmetic, hygiene, defence-in-depth. |

Type is one of: confirmed vulnerability / potential vulnerability / weakness / bug / recommendation.

## 5. New problems

- New problems found while fixing go into `ISSUES.md` as new rows (CM-100 onward), with evidence.
- Fix them only if they are trivial or inside the current section. Otherwise report them.

## 6. Decisions

Where a prompt says DECISION:
- present the options with a recommendation, in one message;
- wait for the user's answer before coding that item.

## 7. Safety

- Never print or write secrets.
- No real Gemini calls, unless the user sets `CM_REAL_KEY` and says so. Even then, stay within the stated caps.
- Never touch the old Desktop folder "Codebase RAG Assistant".
- Never force-push, never modify `main`, never push without asking the user.
- Do not change files outside this repo, except `C:\cm-local` and `C:\qdrant` for the local run.

## 8. Practical

- Commit after every issue, so a usage-limit cut-off loses nothing.
- If a tool crashes with out-of-memory, run `audit\local\stop-all.ps1` and retry. Do not change code to work around it.
- Run the live app only when a fix needs it, and stop it afterwards.

## 9. Definition of done for a section

A section is done only when all three hold:
- every row in it has a final status;
- the full test suite passes;
- the user has a summary of what changed, what is deferred, and why.
