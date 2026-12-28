"""Local helper for Orbit's daily run. Never clicks, uploads or submits a form."""

import argparse
from collections import Counter
from datetime import date, timedelta
from http.client import HTTPConnection
import json
import os
import re
import sys
from urllib.parse import urlsplit

import candidate
import jobs
import openings
from application_server import STATE_DIR
from gmail_draft import Composer
from mailer import EMAIL

PORT = 8765


def orbit(route, data=None):
    conn = HTTPConnection("127.0.0.1",PORT,timeout=240)
    try:
        conn.request("POST" if data else "GET","/api/"+route,json.dumps(data) if data else None,
                     {"Origin":f"http://127.0.0.1:{PORT}","Content-Type":"application/json"})
        response = conn.getresponse()
        result = json.loads(response.read())
        if response.status!=200 or result.get("warning"):
            raise ValueError(result.get("error") or result.get("warning") or "Check Orbit before continuing.")
        return result
    finally:
        conn.close()


def queue(refresh, limit):
    feed = orbit("openings",{"action":"refresh"} if refresh else None)
    state = orbit("jobs")
    slots = state["available"]["applications"]
    print(f"{slots} application slots available. Check the live posting, prior contact and requirements first.")
    holds = Counter(j["holdReason"] for j in state["jobs"] if j.get("holdReason"))
    if holds:
        print("On hold ·",", ".join(f"{count} {reason}" for reason,count in holds.most_common()))
    for pause in state["pauses"]:
        print("Paused ·",pause["company"],"·",pause["reason"],pause["review_on"])
    for job in state["jobs"]:
        if job.get("owner") or (job["stage"]=="Form started" and not job["blocked"] and not job["pause"]):
            step = "Verify submission" if job.get("pending") else job.get("owner") or "Review saved form"
            print(step,"·",job["company"],"·",job["title"],"·",job["id"])
    if feed.get("source")=="saved":
        print("Showing saved listings only. Run queue --refresh to check live openings.")
        return
    if refresh and state["available"]["cold"]:
        report = orbit("people")
        invitations = [p for p in report["people"] if p["draft"]]
        for person in invitations[:min(limit,report["slots"])]:
            print("Review invitation ·",person["company"],"·",person["name"],"·",person["source"])
    if not slots:
        return
    age = state["preferences"]["age"]
    earliest = (date.fromisoformat(state["date"])-timedelta(days=age-1)).isoformat() if age else ""
    excluded = {j["company"].casefold() for j in state["jobs"] if j["owner"] or j["stage"]=="Form started"
                or j["delivery"]=="Check delivery" or j.get("holdReason") in ("Human verification","Sign-in","Site limit","No AI assistance")}
    seen = set()
    for group in feed["openings"]:
        for row in [group,*group["alternatives"]]:
            employer = row["company"].casefold()
            if (employer in excluded or employer in seen or row["discovery"] or row["contacted"] or row["pause"]
                    or row["sourcePaused"] or row["needsDetails"] or row["below"] or row["stretch"]
                    or not (row["priority"] or row["ai"] or row["level"] or row["skills"])
                    or row["checked"][:10]!=state["date"] or age and not earliest<=row["posted"]<=state["date"]):
                continue
            seen.add(employer)
            print("\n"+row["company"],"·",row["title"],"·",row["location"])
            print(("Verify specific experience · " if row["checkTenure"] else "")+
                  (row["requirement"] or "Review the experience requirement on the employer’s site."))
            if row["skills"]:
                print("Matching skills ·",", ".join(row["skills"]))
            print(row["url"])
            if len(seen)>=min(slots,limit):
                return
            break


def scout(limit):
    report = orbit("people")
    leads = [p for p in report["people"] if not p["hold"]]
    print(f'{len(leads)} leads to review · {len(report["people"])-len(leads)} on hold · {report["slots"]} cold email slots')
    for p in leads[:limit]:
        print("\n"+p["company"],"·",p["name"],"·",p["title"])
        print(p["status"],"·",p["route"],"·",str(p["score"])+"/5","·",", ".join(p["factors"]))
        print(p["source"])
        if p["question"]:
            print(p["question"])
        if p["opening"]:
            print(p["opening"])
    print("\nTeams to research")
    for team in report["teams"][:limit]:
        print(team["company"],"·",team["title"],"·",team["location"],"·",team["url"])


def questions(url):
    check = orbit("openings",dict(action="questions",posting=jobs.identity(url)))
    if check["issue"]:
        raise ValueError(check["issue"])
    for field in check["fields"]:
        if field["required"]:
            print(field["kind"],"·",field["label"])


def browser_session():
    browser = Composer(STATE_DIR)
    browser.program = os.environ.get("ORCA_CLI_COMMAND") or browser.program
    return browser


def check_recipient(url, company, cold, recipient, page=None):
    """Check manual mail against the same local records without probing a recipient's mail server."""
    if len(recipient)>254 or not EMAIL.fullmatch(recipient) or not company.strip():
        raise ValueError("Check the employer and provide one published recipient on standard input.")
    if not url.startswith("https://") or jobs.lead_site(url):
        raise ValueError("Verify the employer’s direct recruiting source.")
    keys = jobs.listing_keys(url)
    state = orbit("jobs")
    key = jobs.company_key(company)
    if any(jobs.company_key(p["company"])==key for p in state["pauses"]):
        raise ValueError("This employer is paused. Check Job boards.")
    if cold and key in state["conversations"]:
        raise ValueError("Use the existing conversation. Check Find people.")
    address = recipient.casefold()
    failed = {j["id"] for j in state["jobs"] if j["delivery"]=="Failed"}
    for event in state["events"]:
        if address in (x.casefold() for x in EMAIL.findall(event["recipient"] or "")):
            if event["job"] in failed:
                raise ValueError("Delivery failed at this address. Do not retry.")
            raise ValueError("Prior contact or draft found. Check the original thread.")
    for job in state["jobs"]:
        if address in ((job["recipient"] or "").casefold(),(job["contact"] or "").casefold()):
            raise ValueError("Address already tracked. Review the existing record.")
        if keys.intersection(jobs.listing_keys(job["url"])):
            raise ValueError("Posting already tracked. Review the role and its existing activity.")
    if not state["available"]["cold" if cold else "applications"]:
        raise ValueError("All slots in this channel are used or reserved.")
    if page:
        source = inspect_page(browser_session(),page,url)
        stop = blocker(source,form=False)
        if stop or re.search(r"\b(?:no unsolicited (?:e?mails?|applications?|resumes?)|do not (?:send )?e-?mail|apply (?:online|through the portal) only)\b",source["text"],re.I):
            raise ValueError("Check the recruiting instructions personally. This route is on hold.")
        if address not in {s.casefold() for s in EMAIL.findall(source["text"])}:
            raise ValueError("The exact address was not found in the recruiting page text. Do not guess it.")
        print("Exact address found on the open page. Confirm the employer invites this type of email.")
    else:
        print("Local history only. The recruiting page has not been checked.")
    print("No local conflict. Check Gmail history. A published address does not establish deliverability.")


# Inspect visible controls only. Never return a field value, cookie, token or document text to the log.
INSPECT = r"""(() => {
  const visible=e=>e.checkVisibility({visibilityProperty:true,opacityProperty:true}) &&
    e.getBoundingClientRect().width>0 && e.getBoundingClientRect().height>0;
  const any=q=>[...document.querySelectorAll(q)].some(visible);
  const controls=[...document.querySelectorAll('input:not([type=hidden]),select,textarea')].filter(visible);
  const fields=controls.slice(0,150).map(e=>{
    const label=e.labels?.[0]?.innerText||e.getAttribute('aria-label')||'';
    const id=/^[a-zA-Z][a-zA-Z0-9_-]{0,99}$/.test(e.id)&&document.querySelectorAll('#'+e.id).length===1?e.id:'';
    const empty=e.type==='checkbox'||e.type==='radio'?!e.checked:!e.value;
    return {id,label:label.trim().slice(0,240),type:e.type,empty,
      required:e.required||e.getAttribute('aria-required')==='true'||label.includes('*'),
      writable:!!e.form && !e.disabled && !e.readOnly && !e.closest('[inert],[aria-hidden=true]') &&
       new URL(e.form.action,location.href).origin===location.origin};
  });
  const body=document.body.innerText;
  return JSON.stringify({url:location.href,text:body.slice(0,80000),fields,
    challenge:any('iframe[title*="captcha" i],iframe[title*="challenge" i],.h-captcha,.g-recaptcha,.cf-turnstile'),
    login:any('input[type=password],input[autocomplete="one-time-code"]'),
    invalid:any('[aria-invalid=true],[role=alert]:not(:empty)'),large:controls.length>150||body.length>80000});
})()"""


def blocker(page, form=True):
    text = page["text"]
    if page.get("challenge"):
        return "Human verification"
    if page.get("login"):
        return "Sign-in"
    if re.search(r"already (?:applied|submitted)|application (?:was |has been )?(?:received|submitted|sent)|thank(?:s| you) for applying",text,re.I):
        return "Duplicate"
    if signal := jobs.form_signal(text):
        return signal
    if page.get("invalid") or page.get("large") or (form and not page["fields"]):
        return "Form error"


def plan(page, profile):
    """Only unambiguous required, empty, exactly labelled contact inputs are eligible."""
    if reason := blocker(page):
        return reason,[],[]
    matches,unknown = [],[]
    for field in page["fields"]:
        if not field["required"] or not field["empty"]:
            continue
        label = field["label"].strip("* \t\n").casefold()
        if (field["writable"] and field["id"] and label in profile and
                field["type"] in ("text","email","tel","url") and
                (field["type"]=="text" or field["type"]=="email" and label=="email"
                 or field["type"]=="tel" and label=="phone" or field["type"]=="url" and label in ("linkedin","github"))):
            matches.append((field["id"],label))
        else:
            unknown.append(label or "Unlabelled field")
    if len(set(key for _,key in matches))!=len(matches):
        return "Form error",[],["Repeated contact fields"]
    return ("Missing answer" if unknown else ""),matches,unknown


def inspect_page(browser, page, url):
    try:
        result = browser.run("eval","--expression",INSPECT,"--page",page,"--expect-url",url)
        state = json.loads(result["result"])
    except (ValueError,TypeError,KeyError):
        raise ValueError("Orbit could not verify the open page. Check the tab and exact address.") from None
    if state["url"]!=url:
        raise ValueError("The page moved. Recheck the tab.")
    return state


def read_page(browser, page, job, expected=None):
    url = expected or browser.run("eval","--expression","location.href","--page",page)["result"]
    board = jobs.board_post(url)
    if (not board or board[0] not in ("greenhouse","smart","ashby","lever") or board!=jobs.board_post(job["url"])
            or urlsplit(url).hostname!=urlsplit(job["url"]).hostname or urlsplit(url).path.rstrip("/").endswith("/confirmation")):
        raise ValueError("The open tab does not match this employer and requisition. Check it personally.")
    return inspect_page(browser,page,url)


def prepare(browser, page, job, profile, fill, verify):
    state = read_page(browser,page,job)
    url = state["url"]
    reason,fields,unknown = plan(state,profile)
    if reason:
        print("Hold ·",reason)
        for label in unknown:
            print("Review ·",label)
        return False
    if not fill:
        print("Matched contact fields ·",", ".join(label for _,label in fields) or "None")
        return True
    for index,(control,label) in enumerate(fields):
        verify()
        current = read_page(browser,page,job,url)
        stop,remaining,_ = plan(current,profile)
        if stop or remaining!=fields[index:]:
            raise ValueError("The form changed. Inspect it again before entering more information.")
        browser.run("fill","--page",page,"--expect-url",url,"--selector","#"+control,
                    "--value-stdin",stdin=profile[label])
    after = read_page(browser,page,job,url)
    if blocker(after) or plan(after,profile)[1:]!=([],[]) or any(
            not any(f["id"]==key and not f["empty"] for f in after["fields"]) for key,_ in fields):
        raise ValueError("Check the partially filled form. Do not retry automatically.")
    print(f"Prepared {len(fields)} contact fields. Review the values and any additional steps on the site. Nothing submitted.")
    return True


def active(key, owner=None):
    if not re.fullmatch(r"[0-9a-f]{24}",key):
        raise ValueError("Use the Orbit ID from the role link.")
    job = orbit("jobs?card="+key)
    if not job or job["purpose"]!="Application" or job["blocked"] or job["payHold"] or job["pending"] or job["pause"]:
        raise ValueError("Check this role and its history in Orbit. No further attempt allowed.")
    if owner and job["owner"]!=owner:
        raise ValueError("This run does not own the reservation.")
    return job


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action",required=True)
    search = commands.add_parser("queue")
    search.add_argument("--refresh",action="store_true")
    search.add_argument("--limit",type=int,default=10,choices=range(1,31))
    commands.add_parser("scout",help="Rank hiring signals against local activity").add_argument("--limit",type=int,default=10,choices=range(1,31))
    commands.add_parser("questions").add_argument("role",help="Indexed Greenhouse posting URL")
    email = commands.add_parser("recipient",help="Check one proposed address locally. Read it from standard input.")
    email.add_argument("role",help="Direct posting or recruiting source URL")
    email.add_argument("--company",required=True)
    email.add_argument("--page",help="The open recruiting page in Orca. Checks visible text without navigating.")
    email.add_argument("--cold",action="store_true")
    for action in ("reserve","inspect","fill","hold","intent"):
        command = commands.add_parser(action)
        command.add_argument("role",help="Orbit ID, or the exact listing URL for a new reservation")
        if action in ("inspect","fill"):
            command.add_argument("--page",required=True)
        if action in ("fill","intent","reserve"):
            command.add_argument("--reviewed",required=True,action="store_true")
        if action=="hold":
            command.add_argument("--reason",choices=jobs.FORM_STOPS,required=True)
            command.add_argument("--detail",required=True)
    args = parser.parse_args()
    action = args.action
    if action=="queue":
        return queue(args.refresh,args.limit)
    if action=="scout":
        return scout(args.limit)
    if action=="questions":
        return questions(args.role)
    if action=="recipient":
        return check_recipient(args.role,args.company,args.cold,sys.stdin.read().strip(),args.page)
    owner = os.environ.get("ORCA_TERMINAL_HANDLE") or os.environ.get("ORCA_AGENT_SESSION_ID")
    if not owner:
        raise ValueError("Run from the assigned Orca session or reserve for personal review in Orbit.")
    if action=="reserve" and args.role.startswith("https://"):
        result = orbit("openings",dict(action=action,owner=owner,posting=jobs.identity(args.role)))
    else:
        job = active(args.role,None if action=="reserve" else owner)
        data = dict(action=action,id=job["id"],version=job["version"],owner=owner)
        if action in ("inspect","fill"):
            def verify():
                if active(args.role,owner)["version"]!=job["version"]:
                    raise ValueError("The reservation changed. Stop and check the role.")
            browser = browser_session()
            profile = candidate.contact(STATE_DIR,jobs.TRACKER)
            try:
                if not prepare(browser,args.page,job,profile,action=="fill",verify):
                    raise SystemExit(2)
            except ValueError as exc:
                if "Gmail" in str(exc):
                    raise ValueError("Orbit lost contact with the tab. Check the open form before proceeding.") from None
                raise
            return
        if action=="hold":
            data.update(action="stage",stage="On hold",reason=args.reason,detail=args.detail)
        if action=="intent":
            data["reviewed"] = args.reviewed
        result = orbit("jobs",data)
    print(result["company"],"·",result["title"],"·",result["id"])
    print("Verify delivery before any retry." if result["pending"] else result["stop"] or "Reserved for this run.")


if __name__=="__main__":
    try:
        main()
    except (OSError,ValueError,KeyError,TypeError) as error:
        raise SystemExit(str(error)) from None
