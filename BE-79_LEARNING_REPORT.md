# BE-79 — Remotive Scraper Learning Report

## 1. Executive Summary

BE-79 adds a Remotive remote-job scraper to the existing automation package.
The implementation:

- subclasses `BaseScraper`,
- extracts the required job fields,
- safely handles missing and malformed HTML,
- normalizes relative listing URLs,
- registers itself under the canonical `remotive` source key,
- uses an offline synthetic fixture,
- and includes 17 focused unit tests.

The live Remotive public listing page was consulted for page structure, but tests do not use live network access. The implementation also handles HTTP 429 and 403 through `BaseScraper`'s existing exception classes. Live extraction was not executed against a real Remotive detail/listing response.

## 2. Original Task Requirements

| Requirement | Status |
|---|---|
| Inspect repository and Git state | Completed |
| Create feature branch | Completed |
| Subclass actual `BaseScraper` | Completed |
| Extract required fields | Completed |
| Missing HTML handled safely | Completed |
| Malformed HTML handled safely | Completed |
| Missing salary handled | Completed |
| Missing experience handled | Completed |
| Relative URL normalization | Completed |
| Register `remotive` | Completed |
| Preserve existing registrations | Completed |
| Create synthetic HTML fixture | Completed |
| Create pytest unit tests | Completed |
| Run targeted and relevant tests | Completed |
| Review changes | Completed |
| Prepare report | Completed |
| Commit | Not performed |
| Push | Not performed |
| Pull Request | Not performed |

## 3. Project Architecture

The scraper architecture is split into:

- `automation/scrapers/base.py`: abstract scraping contract and resilient `run()` workflow.
- `automation/scrapers/normalizer.py`: experience, salary, and location cleanup helpers.
- `automation/scrapers/registry.py`: approved-source registry and database enforcement.
- `automation/scrapers/sources/remotive.py`: BE-79 implementation.
- `automation/tests/fixtures/remotive_sample.html`: synthetic input.
- `automation/tests/test_remotive_scraper.py`: deterministic parser tests.

`BaseScraper` is abstract because it defines required `fetch()` and `parse()` methods:

```python
class BaseScraper(abc.ABC):
    @abc.abstractmethod
    def fetch(self, url: str) -> str:
        pass

    @abc.abstractmethod
    def parse(self, content: str) -> List[Dict[str, Any]]:
        pass
```

`RemotiveScraper` implements both methods and therefore can be instantiated. `run()` performs the delay, fetch, parse, and exception handling.

The registry uses `_SCRAPER_CLASS_MAP` as the static approved-source list and `register_scraper()` to attach concrete implementations:

```python
_SCRAPER_CLASS_MAP["remotive"] = RemotiveScraper
```

## 4. File-by-File Explanation

### `automation/scrapers/sources/remotive.py`

Added the Remotive implementation.

Important parts:

- `RemotiveScraper.fetch()` performs a timeout-bounded HTTP request and maps HTTP 429/403 to existing base exceptions.
- `RemotiveScraper.parse()` parses HTML into a list of job dictionaries.
- `_DOMParser` implements a forgiving standard-library HTML parser.
- `_title_and_company()` extracts titles and company names.
- `_organization_name()` checks company attributes/classes.
- `_description()` extracts description-like elements.
- `_experience()` uses `normalize_experience()` plus an explicit numeric year-range pattern.
- `_salary()` checks salary/pay/compensation nodes and then a currency pattern.
- `_find_card()` finds the nearest likely job card.
- duplicate source URLs are removed with a `seen_urls` set.
- `register_scraper("remotive", RemotiveScraper)` registers the implementation.

No BeautifulSoup or lxml dependency was introduced.

### `automation/scrapers/registry.py`

Added `"remotive": None` to `_SCRAPER_CLASS_MAP`. The file also imports the Remotive source at the end so importing the registry performs the existing module-level registration.

The import is after `register_scraper()` is defined, avoiding a circular-reference problem.

### `database/seeds/001_demo.sql`

Added a healthy enabled Remotive source record:

```sql
('remotive', 'Remotive', 'https://remotive.com/remote-jobs', true,
 'Public remote job listings', 'healthy')
```

This keeps static registry and seed-source data in parity.

### `automation/tests/test_registry_integration.py`

Updated seed mirrors to include Remotive and adjusted the existing “all enabled sources are unimplemented” test to skip sources that now have implementations.

### `automation/tests/fixtures/remotive_sample.html`

Contains one complete synthetic listing and listings with missing optional fields. It also contains a duplicate URL and malformed HTML is tested separately. The file is explicitly labeled synthetic.

### `automation/tests/test_remotive_scraper.py`

Contains 17 focused tests covering extraction, field values, optional fields, malformed/empty HTML, duplicates, multiple listings, inheritance, registry registration, and invalid registration input.

### `BE-79_LEARNING_REPORT.md`

This file is the beginner-facing explanation and execution record.

## 5. Python Concepts Used

- **Class:** `_Node`, `_DOMParser`, and `RemotiveScraper` group data and behavior.
- **Inheritance:** `RemotiveScraper` inherits fetch/run/error behavior from `BaseScraper`.
- **Abstract method:** `fetch()` and `parse()` must be implemented by subclasses.
- **Constructor:** `__init__()` sets the source ID and Remotive base URL.
- **Dictionaries:** each extracted job is a `Dict[str, Any]`.
- **Lists:** HTML nodes and returned jobs are stored in lists.
- **Optional values:** `Optional[str]` and `Optional[int]` represent missing fields.
- **Exception handling:** HTTP and parsing failures are converted or handled safely.
- **HTML parsing:** `HTMLParser` feeds character data and tags into a small DOM-like tree.
- **Imports:** the scraper imports base/normalizer/registry behavior rather than duplicating it.
- **Type hints:** function signatures document expected argument and return types.

## 6. Web Scraping Explanation

HTML is the page structure delivered by a web server. Tags such as `<article>`, `<h2>`, `<a>`, and `<p>` group visible content and metadata.

The synthetic fixture is based on realistic job-card patterns. The live public Remotive page was inspected and uses remote-job links plus title/company, category, location, and salary text in card-style markup. The scraper therefore:

1. finds anchors whose URLs contain Remotive remote-job paths,
2. climbs toward an article/list/job container,
3. reads the card text and relevant elements,
4. extracts fields,
5. deduplicates absolute URLs.

Relative URLs are normalized with `urljoin("https://remotive.com", href)`.

Experience is only returned when the text contains a supported numeric range or another existing normalizer value. The implementation does not convert a career label such as “senior” or “entry-level” into invented numbers. Salary is returned as text, not fabricated or guessed.

Missing description, salary, and experience values remain `None`.

## 7. Registry Explanation

Registration is necessary because `_SCRAPER_CLASS_MAP` is the approval gate for source execution. A source is runnable only if:

1. it is present in the static map,
2. it is present and enabled in the database,
3. its status is `healthy`,
4. and its scraper class is registered.

BE-79 adds Remotive to that chain. Existing registry entries remain intact. No BE-80 implementation or registration existed in the inspected branch, so no BE-80 work was overwritten or removed.

## 8. Testing Explanation

The focused test command was:

```text
python -m pytest automation/tests/test_remotive_scraper.py -q
```

Initial run: 15 passed, 2 failed. The failures exposed a test wording mismatch and an organization-name parsing edge case. The title/company parser was improved and the test expectation was corrected. Final result: **17 passed, 0 failed**.

Test coverage includes:

| Test | Purpose |
|---|---|
| successful extraction | verifies complete output shape |
| organization name | verifies company extraction |
| job title | verifies title extraction |
| job description | verifies description text |
| experience range | verifies numeric `2-4` parsing |
| missing optional fields | verifies `None` values |
| salary | verifies original salary text |
| remote location | verifies fixed `"Remote"` |
| absolute URL | verifies `urljoin` behavior |
| source name | verifies canonical source key |
| malformed HTML | verifies forgiving parsing |
| empty HTML | verifies empty output |
| duplicate URL | verifies deduplication |
| multiple listings | verifies list extraction |
| BaseScraper inheritance | verifies subclass contract |
| registry registration | verifies approved registration |
| invalid registry class | verifies type enforcement |

Complete automation test command:

```text
python -m pytest automation/tests -q
```

Actual result: **96 passed, 44 skipped, 0 failed**.

The 44 skips came from database-dependent tests whose `_db_ok()` condition found no usable database. They were not failures.

The dependency `psycopg[binary]` was missing in the local environment. It is declared in `backend/requirements.txt`, so it was installed for validation:

```text
python -m pip install "psycopg[binary]>=3.1.18,<3.3.0"
```

## 9. Git and GitHub Workflow

### Actual commands

| Command | What it did |
|---|---|
| `git status --short --branch` | Verified the clean current branch |
| `git remote -v` | Confirmed `origin` and `upstream` remotes |
| `git fetch --all --prune` | Updated remote refs without changing the local worktree |
| `git branch -vv` | Inspected branch tracking |
| `git rev-list --left-right --count upstream/main...HEAD` | Verified synchronization |
| `git switch -c feature/BE-79-remotive-scraper` | Created the feature branch |
| `git diff --stat` | Summarized changed files |
| `git diff --check` | Checked whitespace errors |
| `git status --short --branch` | Verified final branch and file state |

Actual Git state before implementation:

- working tree: clean,
- current branch: `main`,
- `origin/main`: matched local `main`,
- `upstream/main`: matched local `main`,
- no divergence (`0` left, `0` right).

### Recommended commands only

Commands below were not executed:

```bash
git add automation/scrapers/registry.py
git add automation/scrapers/sources/remotive.py
git add automation/tests/fixtures/remotive_sample.html
git add automation/tests/test_remotive_scraper.py
git add automation/tests/test_registry_integration.py
git add database/seeds/001_demo.sql
git add BE-79_LEARNING_REPORT.md
git diff --cached
git diff --cached --stat
git commit -m "feat(BE-79): implement Remotive jobs scraper"
git push -u origin feature/BE-79-remotive-scraper
```

## 10. Problems Encountered and Solutions

### Missing psycopg dependency

The first pytest collection failed because `psycopg` was not installed locally. It is declared in `backend/requirements.txt`, so the dependency was installed from that manifest. No source dependency version was changed.

### Initial test expectation mismatch

One test asserted `"customer questions"`, while the fixture text said `"resolve product questions"`. The test was updated to assert the actual meaningful phrase.

### Malformed HTML company contamination

In a malformed heading, text from a following `<p>` could be merged into the company name. The title parser now trims company text at numeric experience or known description/requirements phrases.

### Registry integration assumption

The existing registry integration test assumed every enabled seed source was unimplemented. BE-79 broke that assumption by implementing Remotive. The test was updated to skip static entries that already have a scraper class.

### Seed parity

Because static registry entries and seed rows must match, Remotive was added to the demo seed and the test seed mirror.

## 11. Code Review Findings

### Reviewed

- BaseScraper inheritance
- output field names
- HTML parser behavior
- malformed and empty input
- URL normalization
- duplicate removal
- registry import and registration
- seed parity
- test quality
- existing file modifications
- Git whitespace and status

### Findings fixed

- `remotive` static registry entry
- Remotive demo seed row
- integration-test seed mirror
- malformed-heading company parsing
- test description assertion

### Remaining risks

- Live Remotive HTML can change because the public listing structure is not a formal stable API.
- Description text may not appear on list pages.
- Experience labels such as "senior" are intentionally not converted into invented numeric ranges.
- Live fetch behavior was not exercised in pytest.
- Database-backed integration tests remain skipped until `DATABASE_URL` is available.

## 12. Complete Execution Timeline

1. Read the task snapshot.
2. Inspected working tree, remotes, branch, and upstream synchronization.
3. Confirmed both remotes and local `main` were clean and synchronized.
4. Inspected `BaseScraper`, registry, runner, normalizer, tests, seed data, and ingestion model.
5. Consulted the public Remotive listing page for structure.
6. Created `feature/BE-79-remotive-scraper` from `main`.
7. Implemented the Remotive scraper.
8. Added Remotive to the static registry.
9. Added the synthetic fixture and 17 unit tests.
10. Added Remotive to demo seed parity.
11. Installed declared missing `psycopg` dependency.
12. Fixed two initial test failures.
13. Ran targeted tests: 17 passed.
14. Ran relevant automation tests: 96 passed, 44 skipped.
15. Ran complete `automation/tests`: 96 passed, 44 skipped.
16. Reviewed diff and Git status.
17. Prepared this report.

## 13. Questions My Team Lead May Ask

**1. What does BE-79 implement?**
It implements and registers an offline-testable Remotive remote-job scraper.

**2. Why subclass `BaseScraper`?**
It reuses the project’s abstract contract, run workflow, delay, logging, and HTTP error handling.

**3. What fields does it return?**
`organization_name`, `title`, `description`, `experience_min`, `experience_max`, `salary_text`, `location`, `source_url`, and `source_name`.

**4. What is `source_name`?**
It is the canonical source identifier `"remotive"`.

**5. Why is `location` always `"Remote"`?**
Every extracted listing is from Remotive’s remote-job catalog.

**6. Where does experience come from?**
Only from numeric year ranges or existing normalizer-supported text in card HTML.

**7. Does entry-level become 0?**
No. It remains `None` unless supported text clearly maps to numeric experience.

**8. How are missing fields represented?**
As `None`.

**9. Why use `HTMLParser` instead of BeautifulSoup?**
No HTML parser dependency was already declared, and the standard library is sufficient for this small DOM-like extraction need.

**10. How are malformed tags handled?**
Python’s `HTMLParser` is forgiving and parsing exceptions return an empty list.

**11. How are relative URLs normalized?**
`urllib.parse.urljoin` combines the Remotive origin with listing hrefs.

**12. What happens if one listing URL appears twice?**
Only the first is kept.

**13. How does HTTP 429 work?**
`fetch()` raises `RateLimitedError`; `BaseScraper.run()` marks the scraper rate-limited and returns no new results.

**14. How does HTTP 403 work?**
`fetch()` raises `AccessDeniedError`, handled by `BaseScraper.run()`.

**15. How is timeout handling implemented?**
The request timeout is 20 seconds and `requests` timeout exceptions become `NetworkTimeoutError`.

**16. What does `register_scraper()` validate?**
The source must be in `_SCRAPER_CLASS_MAP`, and the class must be a concrete subclass of `BaseScraper`.

**17. How is the scraper executed?**
The registry resolves and instantiates it, then calls `run()`.

**18. Why is BE-80 compatibility important?**
BE-79 and BE-80 may modify the registry, so independent registrations must remain in the shared static map.

**19. Was BE-80 work touched?**
No BE-80 work was present in the inspected branch and no BE-80 files were changed.

**20. What is the fork/clone relationship?**
`origin` is the fork and `upstream` is the original repository.

**21. Fetch vs pull?**
Fetch updates refs only. Pull fetches and integrates.

**22. Why create a branch?**
It isolates BE-79 work and keeps `main` clean.

**23. Were changes committed?**
No. The task requires explicit authorization before commit/push/PR.

**24. Were changes pushed?**
No.

**25. Did the live page bypass protections?**
No. It was read with a normal public web fetch, and tests use an offline synthetic fixture.

**26. What do the 44 skipped tests mean?**
Database-dependent tests could not run because no usable database was configured.

**27. Why was the demo seed changed?**
Existing parity tests require every static registry source to have a seed row and vice versa.

**28. Was live extraction verified?**
No. Only public structure inspection and offline fixture parsing were verified.

**29. What remains incomplete?**
A live network run, commit, push, and Pull Request.

**30. What is the strongest remaining risk?**
Remotive markup may change or descriptions may not be available on listing cards.

## 14. What I Must Learn and Practice

### Must understand before explaining

1. `BaseScraper` and abstract classes.
2. Registry approval and database gates.
3. Python dict/list structures.
4. HTML tags and CSS-like card identification.
5. URL normalization.
6. Experience parsing and why not to invent values.
7. pytest fixtures and assertions.
8. Fork, origin, upstream, and branch relationships.

### Should understand

1. `HTMLParser` internals.
2. HTTP status handling.
3. SQL seed parity.
4. duplicate removal.
5. Git diff and status.
6. test skips vs failures.

### Advanced concepts

1. Anti-bot and rate-limit architecture.
2. Structured live scraping against changing markup.
3. Database transactions and TOCTOU enforcement.
4. Multiprocessing scraper runner behavior.
5. Registry self-registration and circular imports.

## 15. Final Completion Checklist

- [x] Repository inspected.
- [x] Git state verified.
- [x] Feature branch created.
- [x] BaseScraper understood.
- [x] Remotive scraper implemented.
- [x] Registry updated.
- [x] BE-80 changes preserved.
- [x] HTML fixture created.
- [x] Unit tests created.
- [x] Tests executed.
- [x] Tests passed.
- [x] Code reviewed.
- [x] Git diff reviewed.
- [ ] Commit prepared.
- [ ] Changes pushed.
- [ ] Pull Request created.

## 16. Final Technical Summary

### Files created

- `automation/scrapers/sources/remotive.py`
- `automation/tests/fixtures/remotive_sample.html`
- `automation/tests/test_remotive_scraper.py`
- `BE-79_LEARNING_REPORT.md`

### Files modified

- `automation/scrapers/registry.py`
- `automation/tests/test_registry_integration.py`
- `database/seeds/001_demo.sql`

### Test results

| Command | Passed | Failed | Skipped |
|---|---:|---:|---:|
| `python -m pytest automation/tests/test_remotive_scraper.py -q` | 17 | 0 | 0 |
| Relevant automation scraper suite | 96 | 0 | 44 |
| `python -m pytest automation/tests -q` | 96 | 0 | 44 |

`git diff --check` completed with no whitespace errors.

### Git status

- Branch: `feature/BE-79-remotive-scraper`
- Commit: not created
- Push: not performed
- Pull Request: not created

### Suggested commit message

```text
feat(BE-79): implement Remotive jobs scraper
```

### Suggested Pull Request title

```text
BE-79: Implement Remotive remote jobs scraper
```
