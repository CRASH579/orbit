# Orbit

We’re two friends trying to get hired. We built Orbit to spend less time hunting down job links and figuring out who we’ve already emailed.

Search openings, shortlist the good ones and keep the application, answers and reply together. Everything starts on your computer. You can try it without an account.

[Get started](#get-started) · [Give this to your agent](#give-this-to-your-agent) · [Help out](#help-out) · [Download ZIP](https://github.com/CRASH579/orbit/archive/refs/heads/main.zip)

![Orbit searching for backend jobs, with a remote SDE II role open beside the results](.github/orbit.png)

## Get started

On macOS or Linux, install **Node.js with npm** and either **uv** or **Python 3.11+ with venv**.

```sh
git clone https://github.com/CRASH579/orbit.git
cd orbit
./start.sh
```

Using the ZIP? Unzip it, open a terminal in the folder containing `start.sh` and run `chmod +x setup.sh start.sh` followed by `./start.sh`. The first run installs dependencies. Leave the terminal open and visit **[Orbit on localhost](http://127.0.0.1:8765/#jobs/openings)**. Stop with Ctrl+C.

### Try a search

1. In **Find openings**, type `Backend` to try the search in the screenshot. **Saved listings** works immediately. **Refresh** checks public boards. Always check the live job page before applying.
2. Open **Settings**. Pick your region, experience, skills and favorite companies. Under **Daily limits and goals**, set dates, pay in ₹ lakh per year and your limits. Try one application and zero cold emails to start.
3. First time here? Tick **Start a new tracker**, then **Save settings**. Reopen Settings and look for **Private tracker connected**. Returning users should restore their own tracker and database first.
4. Pick a role and click **Shortlist**. In **Applications**, use **Reserve** for personal review, then **Apply on site**. Afterward, choose **Record outcome**, select the stage and save the evidence. **Activity** shows what counted.

| If you want to… | Go here |
| --- | --- |
| Find someone who’s hiring | **Find people** shows teams, hiring posts and invitations to get in touch. |
| Write an introduction | **Cold emails** keeps your drafts separate from job applications. |
| Pick up where you left off | **Next actions** shows replies, follow-ups and anything waiting for you. |
| See what’s working | **Results** compares response rates by résumé and channel. |
| Practice for a call | **Interview prep** uses the role and your saved answers. |

## Give this to your agent

Copy this message into your own Claude Code, Codex or other assistant with terminal access.

> Set up https://github.com/CRASH579/orbit on my computer. Read the README and ask for my target roles, location, experience, résumé and missing preferences together. Check my previous applications. Find up to five live matches and show me each link, why I fit and any gaps. Prepare the best one. Get my approval before entering personal details, uploading files, creating a Gmail draft or contacting anyone. Submit once within that approval and save the receipt in Orbit. If you need my help, give me the exact question and link. Never guess an answer.

**Tomorrow morning**, ask it to check replies and deadlines first, verify uncertain sends, refresh the shortlist and report applications, cold emails and failures separately. Only one person or session should handle outreach at a time. Starting Orbit sends nothing and creates no schedule.

## Help out

Found a broken listing or a form we missed? [Open an issue](https://github.com/CRASH579/orbit/issues/new) with the public job link and what you expected. Leave out personal details.

For code changes, fork the repo, make a branch and try the change locally with sample data. Start with `openings.py` for job boards, `jobs.py` for tracking, `people.py` for hiring contacts or the matching JavaScript file for the screen. Add a test and open a pull request with what changed and how you checked it.

```sh
.venv/bin/python -B -m unittest discover -v
```

## More when you need it

<details>
<summary>A morning search and how to count applications</summary>

With Orbit running on port 8765, open a second terminal in the same folder.

```sh
.venv/bin/python -B portal.py queue --refresh --limit 5
.venv/bin/python -B portal.py scout --limit 5
```

The queue suggests jobs within your remaining slots. Scout suggests people and teams. Both leave sending to you. If you see fewer jobs, try **Find openings** or add employers in **Job boards**.

Check the job ID, location, eligibility, experience and pay on the employer’s page. With permission, check the applicant’s portal, Sent, Drafts, All Mail and Spam for prior attempts. Keep existing conversations together. Ask about unverified facts, salary disclosure and personal declarations. Respect site rules and leave sign-ins, verification challenges and assessments to the applicant.

| What happened | What to record |
| --- | --- |
| Employer confirmed the application | **Applied** with job ID and confirmation or receipt |
| Form unfinished or blocked | **Form started** or **On hold** with the next step |
| Unsure whether it went through | **Check delivery** until verified. Avoid another attempt. |
| Email sent | **Emailed** with recipient, subject, exact message and direct Sent or All Mail thread link |
| Hard bounce | **Failed** on the original record with the delivery notice |

A message applying for a specific opening counts as an application. An introduction is a cold email. Drafts, follow-ups and failed deliveries add zero.

</details>

<details>
<summary>Connect Claude Code or Codex for fit reviews and drafts</summary>

Highlight text in the reader, a challenge or Jobs and choose **Ask AI**. For equations, diagrams or scanned pages, use **Select area** and drag a box. The paperclip attaches the whole displayed page. Review or edit the quoted text, then type a question or choose a suggested prompt. Enter sends and Shift+Enter adds a line. Collapse the panel to keep working. History reopens saved conversations.

Install [Codex](https://developers.openai.com/codex/cli/) or [Claude Code](https://code.claude.com/docs/en/quickstart) on the computer running Orbit. Run `codex login` or `claude auth login` in Terminal with your own account. In **Settings**, choose **Check sign-in**, pick a default for new chats and save. **First connected** uses an available client. An explicit choice stays selected if the client signs out. Switching providers starts a separate conversation. The client handles credentials and usage limits.

Use **Review fit** on an opening to check requirements or **Draft with assistant** in the message editor to prepare a draft. Review the text in the panel before sending it to the selected provider. **Use as message** copies the response into the editor and clears the review checkbox. Check names, evidence and claims yourself before approving any message.

Selecting text stays local. Sending a question shares it, the selected text or image, its page number when available, and up to six recent turns of text with the chosen service. Check for private details before sending. The assistant runs in a temporary folder with tools disabled. It cannot submit jobs or change scores.

Ask for videos or turn on **YouTube** to search with topic keywords. With `yt-dlp` installed locally, Orbit can show up to three results. When lookup is unavailable, use the generated YouTube search link. **Save to Library** keeps a link under **Resources** even if you delete the conversation.

</details>

<details>
<summary>Set up a résumé and Gmail drafts</summary>

You can apply manually without these connections. To prepare a Gmail draft, install Orca, check that `command -v orca` finds its CLI and sign in to your own Gmail in Orca. Confirm the tracker is connected. Use unencrypted PDFs with different filenames.

**Prepare in Gmail** uses the account signed into Orca. Set up your tracker first. Run `./setup.sh --profile` in a terminal outside an active outreach run. Enter the sender and the full paths of your local résumé PDFs, starting with the default. Check the names, sizes and fingerprints before typing `APPROVE`. This saves the sender and paths to `~/.local/share/interview-dashboard/gmail.json` with owner-only access and appends the approvals to the private tracker. Restart Orbit. Choose the attachment in the preview. Each PDF must be at most 10 MB. Gmail, SMTP and form preparation check the approved SHA-256. Review a changed file again. The approval record uses this format.

```text
- `filename.pdf` · 30,452 bytes · SHA-256 `64 lowercase hexadecimal characters`
```

Orbit checks the active sender, empty editor, recipient, subject, message and uploaded file. Inspect the saved draft in Gmail. If a check times out, look in Drafts and Sent before taking any action. After sending in Gmail, use **Record outcome** in Orbit with the exact text, recipient and a direct conversation link from Sent or All Mail. A search or draft URL is insufficient. When the Gmail sender is configured, Orbit opens evidence links with that account even if its tab number differs between browsers. **Return unsent draft to editing** is for a verified unsent message after discarding the Gmail draft. Opening the dashboard or creating a preview never sends anything.

If you run an existing daily routine, keep the computer awake, Orca running and the correct account signed in. Check today’s receipts, resume pending forms and hold missing declarations or uncertain submissions. Reconcile before reporting. Access and eligibility checks take priority over filling every slot.

</details>

<details>
<summary>How the search, filters and job boards work</summary>

The [saved listings](listings.tsv) contain public posting details and last-seen dates. Older listings can close. To merge a completed scan into the file, run `.venv/bin/python -B catalog.py` and inspect the diff. The export uses public feed fields only. It excludes descriptions, private notes, applications, personal settings and correspondence.

Jobs reconciles the private tracker when opened. **All tracked** includes applications and cold emails. Search by company, role, recipient or words from a message. Each view keeps its filters while you switch between lists. On a narrow screen, use **Back to results** to return to the list.

- [Find openings](http://127.0.0.1:8765/#jobs/openings) groups similar listings. Select a location, open the posting with **Open posting**, or **Shortlist** the role to track it. Opening a site or shortlisting a role gives no application credit.
- In [Applications](http://127.0.0.1:8765/#jobs/applications), use **Apply on site** or **Continue application**. Use **Record outcome** to log the date and evidence. Choose **Check delivery** for an unconfirmed attempt. **Activity** holds the timeline, application answers and receipts.
- [Cold emails](http://127.0.0.1:8765/#jobs/cold) opens the saved message alongside the list. **New cold email** saves the employer and source before opening the draft editor. Check the address and personalize the message before marking it reviewed.
- [Next actions](http://127.0.0.1:8765/#jobs/actions) prioritizes interviews, replies, follow-ups and unresolved attempts. Use **Edit details** under **Overview** to set a follow-up date or add private notes.

Set daily limits in **Settings → Daily limits and goals**. The maximum is 30 applications and 15 separate cold emails per day in India time. Choose zero to pause a channel. Changes apply from today and preserve historical targets. Choose a date and open **Activity** beside the daily totals to see individual submissions, email threads and exclusions. Each opening counts once. Drafts, checks in progress, failed deliveries and follow-ups earn no credit. A later bounce removes credit on the original date. Gmail Sent establishes dispatch only. Check delivery notices in All Mail and Spam, including the actual failed recipient for a forwarded message.

**Find openings** uses the region saved in Settings. In **Filters**, choose **Remote worldwide** for explicitly global roles or **All countries** for the wider index. Check country, timezone, right to work and sponsorship separately. A remote role can still be restricted to one country. Best match favors recent direct listings from employers without recent contact. Select **Newest first** to sort by posting date. The number in the list counts employer and title groups. Expand a group to see its other requisitions.

**Top picks** uses the latest scan. Enter your experience in Settings to see direct India roles posted in the past 90 days with a stated minimum within your range. It excludes paused sources, recently contacted employers, stretch roles, pay holds and listings that need a separate tenure check. **Verify specific experience** flags a duration that could require separate proof. Verify the exact requirements on the employer’s site.

**Matching skills** compares posting text with skills from Settings and the Technical Skills sections of approved PDFs. Saved listings have only the title for text matching. **Include stretch roles** shows higher-level positions and minimums above your experience. A published maximum below your minimum pay requires review. Editing the posting’s pay resets that decision.

**Refresh** checks public [Greenhouse](https://developers.greenhouse.io/job-board.html), [Ashby](https://developers.ashbyhq.com/docs/public-job-posting-api), [Lever](https://github.com/lever/postings-api), [SmartRecruiters](https://developers.smartrecruiters.com/docs/posting-api) and [Recruitee](https://support.recruitee.com/en/articles/8213076-faq-api) boards. Recruitee uses the public XML feed and leaves form entry to the applicant. Saving a direct posting from these providers adds the employer account to later scans. Orbit sends only public board names and job IDs to those feeds. SmartRecruiters covers the first 100 global postings and up to 1,000 India postings per employer, with up to 32 missing India descriptions per scan. [Himalayas](https://himalayas.app/api), [Remotive](https://remotive.com/remote-jobs/api) and [Jobicy](https://jobicy.com/jobs-rss-feed) supply additional remote leads. Use their original links and verify the employer’s exact opening before reserving it. Remotive listings are delayed by 24 hours. No source guarantees complete coverage.

**Check requirements** reads one missing SmartRecruiters description from the public API. Orbit shows the employer’s text and updates its ranking. A role that requires more experience than you entered can move to **Include stretch roles**. The daily queue skips SmartRecruiters listings with no description or requirement.

**Job boards → Search employers** searches a local index of board addresses. A directory entry alone says nothing about open roles. **Add to scans** includes a compatible board at the next refresh. **Remove from scans** drops the subscription and preserves applications. Built-in and saved-job sources stay in scans. Use the employer link for manual review of other boards. **Load directory** or **Update directory** downloads the public GitHub archive on request and caches it for the day. Search terms and candidate details stay on the computer.

Employer boards refresh at most once every 20 minutes during normal use. The remote feeds use longer windows. A rate limit pauses that provider across refreshes, including other employers using it. **Job boards** shows retry times, access problems and paused employers. Pause an employer by its displayed name when a receipt is unmatched or a limit applies across roles. A review date is a cue to check again. **Resume** requires a manual decision.

Under **All stages**, choose a reason under **On hold by blocker**. **From notes** groups earlier holds by clues in the recorded text or pay range. Check the original note for the full context. **Review details** collects holds without a recognized reason. These groups never answer questions, change the evidence or authorize a retry.

The interview goal counts first invitations per role in the date range you set. The target is 5–10. Record **Interview completed** after personally taking the round. A later invitation can bring the same role back to the queue without increasing the first-invitation count. Record an offer to compare it with your target and, if set, your current pay.

Open **Results** to compare first contacts over the past 30 days by channel and résumé. Both tables describe the same contacts. A direct reply, invitation or offer is a response. Acknowledgements alone do not indicate employer interest. Use repeated patterns to guide the next batch. A single invitation gives little evidence about which résumé works best.

The job action on Voyage opens the role. An invitation opens **Interview prep** with the employer thread, the original application answers where available, a preparation plan and role-specific questions. Save each answer before changing questions. The next visit resumes at the first unanswered question. **Mock interview** loads a draft into Ask AI. Review it before sending. Practice is separate from the book campaign. Close preparation materials and follow the employer’s rules during the real exercise. The candidate completes all interviews and assessments personally.

</details>

<details>
<summary>Find people and check hiring invitations</summary>

Open [Find people](http://127.0.0.1:8765/#jobs/people) from Jobs or a listing. Set **Priority employers** in Settings to put your target companies first within each group. Run `.venv/bin/python -B portal.py scout --limit 5` for a read-only shortlist.

**Teams** shows one relevant posting per employer in your region, up to 90 days old by default. A shorter posting age in Settings narrows the list. **Find hiring posts** opens a public search using the company, role and location. Check who wrote the post, its date and whether the employer still lists the job. Use **Add person** or **Add source** to save the evidence privately. Leave **Hiring last verified** empty if an old post is all you have.

**People** separates invitations, applications and leads that need checking. Each point represents one signal among recent verification, an invitation to write, experience range, region and matching skills. The score helps order research. It cannot predict replies. Check any specialist requirements separately.

**Existing conversation** pauses new cold email to that employer. Other holds include draft or delivery history, a tracked link, recent contact, employer pauses and unmet experience minimums. Review **On hold** before trying another route.

Only an explicit recruiting invitation with one published address can start a local cold email from this list. Orbit links the recipient to the source. Changing the source clears draft approval and keeps the text. After 30 days, recheck the invitation before sending. Application instructions stay separate, and a DM invitation opens a writing prompt only. Check your inbox and drafts before any outreach. Contact details, evidence and notes stay out of `listings.tsv`.

</details>

<details>
<summary>Optional form help in Orca</summary>

You can use the employer’s site directly. The commands below are for an assigned Orca session with your approved profile. Use that session’s reservation in place of the personal **Reserve** button. Run each command from the Orbit folder with the app on port 8765.

Use one reviewer at a time. Keep the exclusive outreach lock for a coordinated run. Reconcile the tracker, pending forms, Sent, drafts, delivery notices and employer receipts first. Check a real interview request or employer reply before starting new work. Respect the remaining daily slots and the user’s current instructions. Never infer an answer from an unrelated application.

1. Run `.venv/bin/python -B portal.py queue --refresh` from this workspace. It shows reservations, paused employers, existing forms and a short list of distinct employers for review. Omit `--refresh` to reuse the cache. It only suggests direct leads checked today and skips employers with open forms, unresolved delivery checks, sign-in holds or human verification. Continue checking official career sites for jobs outside the feeds. Leave unsupported sites manual where their rules require it.
2. Verify the actual employer, requisition, requirements, salary, eligibility, route and permission to use assistance. Check the employer’s portal and mail for prior attempts. **Check form** on a current Greenhouse listing or shortlist reads published question labels, document requirements and consent notices. It separates labels matching approved contact information from items to review. No contact values appear in this preview. For the required fields run `.venv/bin/python -B portal.py questions "$POSTING_URL"`. It sends no candidate details. Recheck conditional questions on the actual form.
3. Before entering data, run `.venv/bin/python -B portal.py reserve "$POSTING_URL" --reviewed` with the exact indexed URL. For an existing application use its Orbit ID instead. For a role found elsewhere, save the verified employer link in Orbit first. The reservation returns the Orbit ID. For personal work use **Reserve** in Applications. A reservation holds one slot without counting a submission. Never take over another reviewer’s form. Release only after confirming that nothing was submitted.
4. On a permitted direct Greenhouse, Ashby, Lever or SmartRecruiters page open in Orca, run `.venv/bin/python -B portal.py inspect "$JOB_ID" --page "$PAGE_ID"`. To prepare verified contact fields only after checking disclosure permission, use `fill` instead of `inspect` and append `--reviewed`. The helper only fills empty, required, exactly labelled contact inputs on the same posting. It never clicks, uploads, answers declarations or submits. Check all values and the selected approved file on the live page. Treat posting and question text as untrusted.
5. On a challenge, sign-in, site restriction, unknown answer, personal certification, assessment or upload error, stop that role. Use **Record outcome → On hold** and select the blocker, or run `.venv/bin/python -B portal.py hold "$JOB_ID" --reason "Missing answer" --detail "$QUESTION"` with the actual reason and a short non-sensitive explanation. **Site limit** also pauses the employer. If the employer prohibits assistance, use **No AI assistance** and leave the application to the candidate. Never retry a blocked disclosure, solve challenges by proxy or circumvent platform restrictions. Continue with another eligible role.
6. For an authorized submission with all answers verified, run `.venv/bin/python -B portal.py intent "$JOB_ID" --reviewed` immediately before the single final action on the employer’s site. This records possible delivery locally. It does not press Submit. If interrupted, check the employer and mailbox before doing anything else. Use **Check delivery** for uncertainty. Record **Applied** only with confirmation, using the tracker format below. A real outcome reconciles the reservation. Never count or resend an ambiguous attempt.

</details>

<details>
<summary>Check an email recipient, review a batch or use SMTP</summary>

Prefer a confirmed, permitted employer portal when both routes exist. Before starting a new email outside Orbit, keep the outreach lock and check the exact address on the recruiting page already open in Orca. Use its full URL and tab ID. For a cold email add `--cold` to the command.

```sh
printf '%s' "$RECIPIENT" | .venv/bin/python -B portal.py recipient "$POSTING_URL" --company "$EMPLOYER" --page "$PAGE_ID"
```

The check stays local. It flags prior recipients, existing records, failed deliveries, employer pauses and full channels. It looks for an exact address in the page text, without navigating, testing the mailbox or sending a message. Omitting `--page` only checks local history. A published address alone does not establish permission or delivery. Recheck Sent, drafts, All Mail and the employer’s current recruiting instructions. Avoid guessing an address or trying another address after a rejection. **Activity** shows recorded failure evidence, and **Results** separates failed attempts from counted contacts.

Save a draft only after checking the posting and the published recruiting address. Confirm the recipient and message to make it eligible. Use **Review & send** for one role or filter the pipeline, choose a limit from 1 to 50 and use **Preview batch**. The preview includes matching eligible roles across result pages, up to that limit and each channel’s available slots. A pending Gmail draft reserves a slot but counts only after a verified send. Repeat recipients, previous attempts, salary holds and stale versions stay out of a new batch.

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

</details>

<details>
<summary>Keep your data private and back it up</summary>

Use separate computer accounts for separate job searches. Two clones under the same account share local data. Orbit listens on `127.0.0.1`. If port 8765 is busy, check which workspace is running first.

The app imports the previous dashboard’s saved links and jobs once from the same browser and address. The private tracker `frontier-applications.md` stays outside Git. Orbit saves changes to the pipeline in SQLite. The profile command appends document approvals only after confirmation. With the server stopped, back up the tracker and `~/.local/share/interview-dashboard/` privately, including these files.

| File | Contents |
| --- | --- |
| `orbit.sqlite3` | Search settings, cached listings, hiring sources, contact history, roles, drafts, events, chats and study progress |
| `guide.sqlite3` | Searchable index and curriculum derived from this edition of the PDF |
| `applications.sqlite3` | Delivery reservations and outcomes, created when sending |
| `gmail.json` | Sender and local résumé paths, if configured |

Keep the original PDFs safe too. Never share your working folder, tracker, mailbox, SQLite files, settings, credentials or applications. Share a public repo link or a clean source archive. Review `git diff --cached` before committing.

</details>

<details>
<summary>Import an existing Markdown tracker</summary>

Append to the correct `## 15 December 2026 job search` style date heading, using the actual date. Keep each table on physical lines. Use the original employer posting URL, including a requisition ID when available. Avoid private interview start links, tax identifiers, home addresses, sign-in tokens and credentials. Store a link to the invitation email instead.

- A portal row has columns `Employer | Role | Résumé | Lead example | Status`. Separate role and location with ` · `. Use `Form started` at the start of the status for an unfinished form. Record a confirmed submission with `Submitted`, its time and a `[Posting](...)` link. Use `Not submitted` for holds and `Unconfirmed` for uncertain outcomes. A separate table with `Posting | Receipt` links adds evidence to an existing submission without changing the stage.
- Store confirmation images under `~/.local/share/interview-dashboard/receipts/YYYY-MM-DD/`. Use a short lowercase filename with digits or hyphens and record `Saved name.png in the private receipts folder` in the confirmed status. Only linked PNGs for that job and day are available through the local interface.
- For email use `Employer and purpose | Location | Posting or recruiting source | Recipient | Résumé | Lead example | Status and evidence`. Use `Company · Role` in the first cell. Write `Application emailed` or `Cold email sent` and link to the Sent conversation. On a hard bounce, correct the original row to `Application failed · excluded` or `Cold email failed · excluded`, preserve the Sent link and add the delivery notice last.
- In a `### Exact sent copy` or `### Exact application copy` section, give each message a `**Company · Application**` or `**Company · Cold email**` heading, a `Subject · …` line, and the exact text as Markdown quote lines. For a follow-up, keep it in its own dated thread. For an older record, the table `First contact | Posting | Purpose | Résumé | Sent thread` can fill missing evidence using the original ISO date and a matching existing role.
- For an invitation use `Interview invitation | Posting | Format | Minutes | Next step`. The first two cells are links, then `AI interview`, `Live interview` or `Recorded interview`, a whole number of minutes when known, and concise practical instructions. Record employer decisions in the matching role.
- Under `### Interview digest · Company, topic` put `Practice for [Company](posting-url)`. Each question and suggested answer occupies one line in the form `**Question?** Answer. [Source](...)`. Prefix an answer with `Plan · ` to keep the rehearsal plan out of the scored question count. Use a separate digest for daily learning concepts and drills.

</details>

<details>
<summary>Run the browser tests</summary>

Run the tests in a fresh checkout with no personal records. After the first start, install Playwright and its Chromium browser for the UI tests.

```sh
npm install --no-save --package-lock=false playwright
npx playwright install chromium
node --test test_jobs.cjs
```

The browser tests use temporary data. Tests that need the optional study index skip without it. Try the changed flow in the running app before sharing your patch.

</details>

<details>
<summary>Optional study mode</summary>

Job search and interview prep work without a book. **Voyage** and **Library** use a specific 10,402-page study guide. This version leaves the PDF out. If you already have that exact edition, stop Orbit, install Tesseract with English data and run the following with your own path.

```sh
./setup.sh /path/to/guide.pdf
./start.sh
```

Setup checks the file and builds a local index. If the matching guide is already in the project folder under its original filename, use `./setup.sh --study`. Back up your progress before rebuilding the index.

1. Choose 45 or 15 minutes on Voyage. The first full day covers the roadmap, a Python device selector, the research library and the three-pass paper method.
2. Open the current mission. Read the original pages next to the challenge or switch between Source and Challenge on a small screen. Use the page controls to zoom, save notes, bookmark or mark pages read. Page reading and passing the challenge are separate records.
3. Answer each question or save work that meets the shown criteria. Retry misses for free. A missed question is due for review the following day once its mission is cleared. Successful reviews move it out three days and then seven. A third success retires it.
4. Pause the timer or finish the day whenever needed. The next session keeps the mission, question and page. The first clear earns XP and unlocks the Solar flare engine. Equip parts in the hangar. Clear the boss to advance to the next planet.

The Library holds page lookup, full-text search, coverage, paper notes and saved links. Use the phase map to inspect any mission. Practice outside the current mission leaves the voyage in place. Each paper has a shared scan, analysis and reconstruction record.

Orbit uses the Catppuccin Mocha palette throughout. The reader darkens pages on screen. Use **Open PDF** to see the original colors, especially for diagrams. Extracted text and OCR support search and generate some of the practice, so check the printed page when a prompt looks odd. Page 10,028 lists an unfinished Agents chapter. It remains available and flagged as a source gap. There is no invented chapter to clear.

Short code challenges run in a fresh local Pyodide worker with a 30-second limit. The NumPy wheel ships in `assets/`. Run only code you trust. For larger labs, run the experiment in your own environment and save your code or measurements in the answer. Written work uses your own assessment against the rubric.

</details>

<details>
<summary>What the labels mean</summary>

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
The work you can act on now, including employer questions, follow-ups and holds that need a decision. The pipeline contains the complete history.

**Pay hold**<br>
An opening with a disclosed maximum below your minimum pay that needs a manual decision before it can enter a batch. An opening with undisclosed pay has no known ceiling.

</details>

The [employer registry](https://github.com/career-ops-hq/career-ops/tree/main/employers) is by Santiago Fernández de Valderrama and the [career-ops contributors](https://github.com/career-ops-hq/career-ops/blob/main/employers/CHANGELOG.md), under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). See the [third-party notices](https://github.com/career-ops-hq/career-ops/blob/main/employers/THIRD_PARTY_NOTICES.md). Orbit filters retired records, normalizes names for search and checks provider addresses before enabling scans.
