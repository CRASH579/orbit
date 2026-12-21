# Orbit

Orbit keeps Utkarsh’s AI study voyage and job search on this Mac. Open [Voyage](http://127.0.0.1:8765/), [Library](http://127.0.0.1:8765/#library) or [Jobs](http://127.0.0.1:8765/#jobs). The interface adapts to a narrow screen. The server listens only on this computer, with no public endpoint or phone sync.

## Run locally

On the original Mac, run `cd ~/job` and `.venv/bin/python -B application_server.py`. Open [Orbit](http://127.0.0.1:8765/).

For a new checkout, install Git LFS, uv, npm, Tesseract with English data and shasum. Git LFS downloads the 10,402-page guide when you clone the private repository. Setup verifies its checksum before installing dependencies.

```sh
git lfs install
git clone https://github.com/CRASH579/orbit.git
cd orbit
./setup.sh
.venv/bin/python -B application_server.py
```

If the PDF is a small pointer file, run `git lfs pull` in the checkout. The first launch builds a local search index if needed. When moving to another Mac, stop the server and privately transfer `frontier-applications.md` and the local records listed below. Without a tracker the pipeline starts from the included starter list. Restore your history before any outreach to avoid duplicate applications. A checkout never creates a schedule or sends mail by itself.

## Play a study day

1. Choose 45 or 15 minutes on Voyage. The first full day covers the roadmap, a Python device selector, the research library and the three-pass paper method.
2. Open the current mission. Read the original pages next to the challenge or switch between Source and Challenge on a small screen. Use the page controls to zoom, save notes, bookmark or mark pages read. Page reading and passing the challenge are separate records.
3. Answer each question or save work that meets the shown criteria. Retry misses for free. A missed question is due for review the following day once its mission is cleared. Successful reviews move it out three days and then seven. A third success retires it.
4. Pause the timer or finish the day whenever needed. The next session keeps the mission, question and page. The first clear earns XP and unlocks the Solar flare engine. Equip parts in the hangar. Clear the boss to advance to the next planet.

The Library holds page lookup, full-text search, coverage, paper notes and saved links. Use the phase map to inspect any mission. Practice outside the current mission leaves the voyage in place. Each paper has a shared scan, analysis and reconstruction record.

Orbit uses the Catppuccin Mocha palette throughout. The reader darkens pages on screen. Use **Open PDF** to see the original colors, especially for diagrams. Extracted text and OCR support search and generate some of the practice, so check the printed page when a prompt looks odd. Page 10,028 lists an unfinished Agents chapter. It remains available and flagged as a source gap. There is no invented chapter to clear.

Short code challenges run in a fresh local Pyodide worker with a 30-second limit. The NumPy wheel ships in `assets/`. Run only code you trust. For larger labs, run the experiment in your own environment and save your code or measurements in the answer. Written work uses your own assessment against the rubric.

## Ask AI

Highlight text in the reader, a challenge or Jobs and choose **Ask AI**. For equations, diagrams or scanned pages, use **Select area** and drag a box. The paperclip attaches the whole displayed page. Review or edit the quoted text, then type a question or choose a suggested prompt. Enter sends and Shift+Enter adds a line. Collapse the panel to keep working. History reopens saved conversations.

Choose **Codex** or **Claude Code**. Orbit runs the selected command-line client on this Mac. If needed, run `codex login` or `claude auth login` in Terminal, then click **Check sign-in**. Switching providers starts a separate conversation. The app uses the client’s existing credentials and usage limits. The browser never needs an API key.

Selecting text stays local. Sending a question shares it, the selected text or image, its page number when available, and up to six recent turns of text with the chosen service. Check for private details before sending. The assistant runs in a temporary folder with tools disabled. It cannot submit jobs or change scores.

Ask for videos or turn on **YouTube** to search with topic keywords. With `yt-dlp` installed on this Mac, Orbit can show up to three results. When lookup is unavailable, use the generated YouTube search link. **Save to Library** keeps a link under **Resources** even if you delete the conversation.

## Work the queue

Jobs reconciles the private tracker when opened. **All tracked** includes applications and cold emails. Search by company, role, recipient or words from a message. Each view keeps its filters while you switch between lists. On a narrow screen, use **Back to results** to return to the list.

- [Find openings](http://127.0.0.1:8765/#jobs/openings) groups similar listings. Select a location, open the posting with **View & apply**, or **Shortlist** the role to track it. Opening a site or shortlisting a role gives no application credit.
- In [Applications](http://127.0.0.1:8765/#jobs/applications), use **Apply on site** or **Continue application**. Use **Record outcome** to log the date and evidence. Choose **Check delivery** for an unconfirmed attempt. **Activity** holds the timeline, application answers and receipts.
- [Cold emails](http://127.0.0.1:8765/#jobs/cold) opens the saved message alongside the list. **New cold email** saves the employer and source before opening the draft editor. Use [the writing and reply workflow](frontier-applications.md#application-writing-and-replies) for tailored messages.
- [Next actions](http://127.0.0.1:8765/#jobs/actions) prioritizes interviews, replies, follow-ups and unresolved attempts. Use **Edit details** under **Overview** to set a follow-up date or add private notes.

From 15 December 2026 the daily targets are **30 applications and 15 separate cold emails** in India time. Earlier days keep the previous 10 and 5 targets. Choose a date and open **Activity** beside the daily totals to see individual submissions, email threads and exclusions. Each opening counts once. Drafts, checks in progress, failed deliveries and follow-ups earn no credit. A later bounce removes credit on the original date. Gmail Sent establishes dispatch only. Check delivery notices in All Mail and Spam, including the actual failed recipient for a forwarded message.

**Find openings** reads public employer listings from Greenhouse, Ashby, Lever and SmartRecruiters. **Refresh** reuses successful board checks for 20 minutes, rebuilding older summaries after a parser update. It fetches up to 32 missing SmartRecruiters descriptions per pass. The list groups the same employer and title, filters the individual postings and ranks Gurugram, Delhi NCR, remote India and Bengaluru first. Choose a posting age or hide employers contacted in the past 30 days. Employer names and recruiting site accounts identify recent contacts across different openings. Stretch roles are hidden initially. The tags come from listing text and can miss requirements. Read the employer’s posting before applying. Annual rupee bands convert to lakhs without rounding. A published base salary may exclude bonuses and equity. A known maximum below ₹16 LPA requires manual review before batch inclusion. Editing pay resets that decision.

The interview goal tracks the first invitation per role from 15 December 2026 through 15 January 2027. The target is 5–10. First-round formats distinguish AI, live and recorded interviews. Record **Interview completed** after personally taking the round. A later invitation can bring the same role back to the queue without increasing the first-invitation count. The hiring goal runs through 15 February 2027. Recording an offer amount shows the change from ₹12 LPA. The stretch goal is ₹30 LPA or more.

Open **Results** to compare first contacts over the past 30 days by channel and résumé. Both tables describe the same contacts. A direct reply, invitation or offer is a response. Acknowledgements alone do not indicate employer interest. Use repeated patterns to guide the next batch. A single invitation gives little evidence about which résumé works best.

The job action on Voyage opens the role. An invitation opens **Interview prep** with the employer thread, the original application answers where available, a preparation plan and role-specific questions. Save each answer before changing questions. The next visit resumes at the first unanswered question. **Mock interview** loads a draft into Ask AI. Review it before sending. Practice is separate from the book campaign. Close preparation materials and follow the employer’s rules during the real exercise. The candidate completes all interviews and assessments personally.

## Send reviewed emails

Save a draft only after checking the posting and the published recruiting address. Confirm the recipient and message to make it eligible. Use **Review & send** for one role or filter the pipeline, choose a limit from 1 to 50 and use **Preview batch**. The preview includes matching eligible roles across result pages, up to that limit and each channel’s available slots. A pending Gmail draft reserves a slot but counts only after a verified send. Repeat recipients, previous attempts, salary holds and stale versions stay out of a new batch.

**Prepare in Gmail** uses the account already signed into Orca. The local file `~/.local/share/interview-dashboard/gmail.json` stores the `sender` email, the default `resume` PDF path and optional `alternates` PDF paths. Keep the file private with mode 600. Restart Orbit after changing this configuration. Choose the appropriate attachment in the preview. The AI version is the default. The backend version suits Python platform, identity and infrastructure roles. Only configured local PDFs up to 10 MB are eligible.

Orbit checks the active sender, empty editor, recipient, subject, message and uploaded file. Inspect the saved draft in Gmail. If a check times out, look in Drafts and Sent before taking any action. After sending in Gmail, use **Record outcome** in Orbit with the exact text, recipient and a direct conversation link from Sent or All Mail. A search or draft URL is insufficient. When the Gmail sender is configured, Orbit opens evidence links with that account even if its tab number differs between browsers. **Return unsent draft to editing** is for a verified unsent message after discarding the Gmail draft. Opening the dashboard or creating a preview never sends anything.

The existing Orca routine **Daily jobs and interview prep** runs at 08:30 Asia/Kolkata. Keep the Mac awake, Orca running and the right account signed in. The routine can use verified employer forms and Gmail under the user’s directions. Check the current day’s evidence first, resume pending forms, and hold ambiguous submissions or missing personal declarations. Record outcomes as they happen and reconcile the tracker before reporting. A scheduled run can fall short if employers, access or quality checks limit the pool.

For optional direct SMTP sending, configure the following variables in the launching shell or secret manager before starting Orbit. Only the final SMTP send control contacts that mail server. SMTP uses its own configured attachment. Drafting, tracking and preview work without credentials. Keep passwords out of this folder.

| Variable | Value |
| --- | --- |
| `JOB_SMTP_HOST` | Outgoing SMTP server |
| `JOB_SMTP_PORT` | 465 for implicit TLS by default, or a STARTTLS port such as 587 |
| `JOB_SMTP_USER` | SMTP account name |
| `JOB_SMTP_PASSWORD` | SMTP credential or app password |
| `JOB_SMTP_FROM` | Optional sender address, defaults to the account name |
| `JOB_RESUME_PDF` | Absolute path to a valid résumé PDF of at most 10 MB |

An SMTP acceptance is recorded as emailed. An ambiguous send stays on hold until the mailbox has been checked. The sender checks the preview against the latest saved draft and uses a persistent delivery ledger. Employer forms are completed on their own sites.

## Private tracker format

Append to the correct `## 15 December 2026 job search` style date heading, using the actual date. Keep each table on physical lines. Use the original employer posting URL, including a requisition ID when available. Avoid private interview start links, tax identifiers, home addresses, sign-in tokens and credentials. Store a link to the invitation email instead.

- A portal row has columns `Employer | Role | Résumé | Lead example | Status`. Separate role and location with ` · `. Use `Form started` at the start of the status for an unfinished form. Record a confirmed submission with `Submitted`, its time and a `[Posting](...)` link. Use `Not submitted` for holds and `Unconfirmed` for uncertain outcomes. A separate table with `Posting | Receipt` links adds evidence to an existing submission without changing the stage.
- Store confirmation images under `~/.local/share/interview-dashboard/receipts/YYYY-MM-DD/`. Use a short lowercase filename with digits or hyphens and record `Saved name.png in the private receipts folder` in the confirmed status. Only linked PNGs for that job and day are available through the local interface.
- For email use `Employer and purpose | Location | Posting or recruiting source | Recipient | Résumé | Lead example | Status and evidence`. Use `Company · Role` in the first cell. Write `Application emailed` or `Cold email sent` and link to the Sent conversation. On a hard bounce, correct the original row to `Application failed · excluded` or `Cold email failed · excluded`, preserve the Sent link and add the delivery notice last.
- In a `### Exact sent copy` or `### Exact application copy` section, give each message a `**Company · Application**` or `**Company · Cold email**` heading, a `Subject · …` line, and the exact text as Markdown quote lines. For a follow-up, keep it in its own dated thread. For an older record, the table `First contact | Posting | Purpose | Résumé | Sent thread` can fill missing evidence using the original ISO date and a matching existing role.
- For an invitation use `Interview invitation | Posting | Format | Minutes | Next step`. The first two cells are links, then `AI interview`, `Live interview` or `Recorded interview`, a whole number of minutes when known, and concise practical instructions. Record employer decisions in the matching role.
- Under `### Interview digest · Company, topic` put `Practice for [Company](posting-url)`. Each question and suggested answer occupies one line in the form `**Question?** Answer. [Source](...)`. Prefix an answer with `Plan · ` to keep the rehearsal plan out of the scored question count. Use a separate digest for daily learning concepts and drills.

## Local records and verification

The app imports the previous dashboard’s saved links and jobs once from the same browser and address. Treat `frontier-applications.md` as a private input. New work stays in SQLite and does not rewrite that file. Back up the project folder and `~/.local/share/interview-dashboard/` with the server stopped.

| File | Contents |
| --- | --- |
| `orbit.sqlite3` | Sessions, progress, notes, answers, paper logs, roles, drafts, events, chat text, page coordinates and video results |
| `guide.sqlite3` | Searchable index and curriculum derived from this edition of the PDF |
| `applications.sqlite3` | Delivery reservations and outcomes, created when sending |

To regenerate the index from the original PDF with the server stopped, run `.venv/bin/python -B guide_index.py`. For curriculum changes using the same PDF, append `--reuse`. Back up progress before changing the edition or mission identifiers. Run `.venv/bin/python -B -m unittest discover -v` with the index built to check coverage, progression, private routes, reconciliation and the sender without contacting employers.

With Playwright and its Chromium browser available, `node --test test_jobs.cjs` exercises the Jobs UI against a temporary local tracker. The test blocks external navigation and mail requests.

## Glossary

### Learning

**Guide**<br>
The complete study volume in its original order. It contains 54 authored pages, 6,951 textbook pages and 3,397 paper pages.

**Phase**<br>
One of the guide’s 11 numbered groups of modules, books and papers, represented by a planet. Phase 9 includes all 2,861 reference pages.

**Lesson**<br>
A study unit tied to a specific passage, figure, derivation or code example and a corresponding practice activity.

**Coverage**<br>
The accounting of every original page and the practice attached to every substantive section. A page can contain several topics, and one lab can span several pages.

**Study day**<br>
A resumable 45-minute session with a 15-minute option. It can end mid-lesson. A missed calendar date does not move the learner forward.

**Clear**<br>
The first successful demonstration for a lesson, through a checked answer, passing tests or saved work evaluated against the lesson rubric. Mistakes can be retried and return for later review.

**Lab**<br>
A hands-on exercise with a specific result to demonstrate. Small Python challenges have in-browser tests. Larger experiments accept code or results from an external environment.

**Lookup**<br>
Reading any page outside the current lesson. A lookup leaves the next required lesson in place.

**Voyage**<br>
The ordered journey through all 11 planets. The home screen shows the ship, the current planet, the next lesson and the next job action.

**Boss challenge**<br>
The test of a phase’s skills that unlocks the next planet. Replaying a completed challenge leaves its reward balance intact.

**Ship part**<br>
An earned upgrade that the learner can equip on the ship. XP records progress separately from the upgrades worn.

**Paper practice**<br>
Three passes through one paper, covering its central question, the evidence and a reconstruction. Practice includes source pages, hints, feedback and saved notes.

### Jobs

**Application**<br>
A submission for a particular opening. A recruiter inquiry, follow-up or additional delivery to the same opening is a separate event.

**Cold email**<br>
An initial inquiry that starts a conversation with a potential employer outside a specific application.

**Receipt**<br>
Evidence that an employer received an application. An interview invitation requires a separate invitation from the employer.

**Action queue**<br>
The work Utkarsh can act on now, including employer questions, follow-ups and holds that need a decision. The pipeline contains the complete history.

**Pay hold**<br>
An opening with a disclosed maximum below ₹16 LPA that needs a manual decision before it can enter a batch. An opening with undisclosed pay has no known ceiling.

## Design decisions

### 0001 Retain the complete source and follow its order

The voyage follows the physical sequence of all 10,402 pages, including reference texts. Original pages remain readable alongside practice, including figures and code that text extraction misses. Job activity and lookups cannot reorder the voyage. The guide’s 24-week outline gives context while the actual pace follows completed study days.

### 0002 Keep the first release local

Orbit runs locally. The private repository includes the study guide through Git LFS. Progress and account settings stay on the computer. Keep the repository and its history private.

### 0003 Keep outreach and application outcomes distinct

The job workflow puts Gurugram first and tracks 30 new applications and 15 separate cold emails per day. Follow-ups and failed deliveries do not meet either target. A salary ceiling below the target requires review because a previous batch included an opening capped at ₹8 LPA.

### 0004 Reconcile the private record when opening Jobs

The private tracker contains real submissions and corrections that the original starter list misses. Reconcile receipts with their opening, preserve drafts and sent copy, and hold uncertain deliveries for a check before another attempt. Role-specific practice lives in Jobs, so it can be used at any point in the voyage.
