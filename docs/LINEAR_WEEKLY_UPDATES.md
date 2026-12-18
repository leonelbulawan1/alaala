# Linear Workspace & Weekly Updates

No real Linear links or completed updates are included — fill these in from your actual workspace.

## Part 1 — Recommended Linear workspace structure

**Team:** `ALAALA` · **Project:** *Alaala – CS 413 Final Project* · **Cycles:** one per week.
**Labels:** `component-1-oop`, `component-2-fp`, `component-3-modes`, `component-4-prolog`, `component-5-dsl`,
`component-6-ai`, `frontend`, `testing`, `docs`, `security`, `defense`.
**Statuses:** Backlog → Todo → In Progress → In Review → Done (a task is *Done* only after a second member verified it).

The repository already contains an implementation for most tasks; the team should **verify** each one before
moving it to *Done*. “Status” below is a suggested starting value, not a claim of verification.

| ID | Milestone | Task title | Description | Responsible role | Acceptance criteria | Related component | Suggested status |
|---|---|---|---|---|---|---|---|
| A-1 | Project setup | Environment check | Run `scripts/check_environment.py` on every member's machine | Back End | Script prints “Ready.” on all machines | — | Todo |
| A-2 | Project setup | Install SWI-Prolog on Windows machines | Follow README §SWI-Prolog setup | Back End | `swipl --version` works in a new terminal | 4 | Todo |
| A-3 | Architecture | Review architecture docs | Read SYSTEM_ARCHITECTURE.md, correct anything unclear | Documentator | Diagrams match code | all | In Review |
| B-1 | Diary model | Verify OOP model | Review `domain/`, run unit tests | Back End | Can explain encapsulation/inheritance/polymorphism with code | 1 | In Review |
| C-1 | Functional processing | Verify pipeline purity | Review `functional/`; add one new test | Q/A | New test passes; no function mutates input | 2 | In Review |
| C-2 | Functional processing | Hash-chain demo | Practise tamper demo | Q/A | Tamper detected and entry withheld | 2 | In Review |
| D-1 | Writing modes | Verify three modes | Try each mode in the UI | UI/UX Designer | Original always preserved | 3 | In Review |
| E-1 | Prolog authorization | Verify access rules | Run plunit; read `access.pl` | Back End | 27/27 pass; can explain deny-beats-allow | 4 | In Review |
| E-2 | Prolog authorization | Access-control test table | Regenerate `ACCESS_TEST_TABLE.md`; add 3 own cases | Q/A | All rows PASS | 4 | Todo |
| F-1 | Policy language | Parser test cases | Regenerate `PARSER_TESTS.md`; add 3 invalid cases | Q/A | All rejected with correct line/column | 5 | Todo |
| G-1 | AI integration | Adversarial AI tests | Try to make the assistant leak business entries | Q/A | Nothing leaks; findings logged | 6 | Todo |
| G-2 | AI integration | Optional: real model run | Configure `openai_compatible` with a test key | Back End | Six scenarios behave the same; results recorded separately from mock results | 6 | Backlog |
| H-1 | Frontend | Usability review | Walk every screen on phone and laptop | UI/UX Designer | Issues filed, fixed or accepted | — | Todo |
| H-2 | Frontend | Access-denied & disclaimer copy review | Check wording of neutral responses and disclaimer | UI/UX Designer | Exact disclaimer text present on landing, auth, app footer, legal page | — | In Review |
| I-1 | Testing | Run all suites | `scripts/test.sh` + `npm run test:e2e` | Q/A | All pass; results pasted in TEST_RESULTS.md | all | Todo |
| J-1 | Documentation | Fill TEAM_ROLES and AI_USE_LOG verification | Names, dates, sign-off | Documentator | Every row verified by a real member | — | Todo |
| J-2 | Documentation | Disclose extra features to instructor | Send PROJECT_FEATURES.md list | Documentator | Instructor acknowledged | — | Todo |
| K-1 | Final defense | Rehearse defense | Follow DEFENSE_GUIDE.md end to end | All | Each member answers the 10 questions | all | Todo |

## Part 2 — Weekly update template

Copy one block per member per week into the Linear project update (or this file).

```markdown
### Week N — <start date> to <end date>

#### <Member name> — Front End
- **What did I do?**
- **What am I doing right now?**
- **What am I doing next?**
- **Linear task(s):** <link to ALAALA-xx>

#### <Member name> — Back End
- **What did I do?**
- **What am I doing right now?**
- **What am I doing next?**
- **Linear task(s):** <link>

#### <Member name> — Q/A
- **What did I do?**
- **What am I doing right now?**
- **What am I doing next?**
- **Linear task(s):** <link>

#### <Member name> — UI/UX Designer
- **What did I do?**
- **What am I doing right now?**
- **What am I doing next?**
- **Linear task(s):** <link>

#### <Member name> — Documentator
- **What did I do?**
- **What am I doing right now?**
- **What am I doing next?**
- **Linear task(s):** <link>
```
