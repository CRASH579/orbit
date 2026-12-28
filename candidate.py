"""Extract local evidence only from the approved, configured résumé files."""

import hashlib
import json
import os
from pathlib import Path
import re
import tempfile

import pymupdf

import jobs
from gmail_draft import Composer
from mailer import EMAIL, check_attachment


def resume_text(path, tracker):
    if not path or path.stat().st_size>10*1024*1024:
        raise ValueError("Check the configured PDF.")
    document = path.read_bytes()
    check_attachment(tracker,path,document)
    with pymupdf.open(stream=document,filetype="pdf") as pdf:
        if not pdf.page_count:
            raise ValueError("Check the configured PDF.")
        return pdf[0].get_text().splitlines()


def skills(storage):
    if not isinstance(storage.path,Path):
        return set()
    profile = Composer(storage.path.parent)
    terms = set()
    for path in [profile.resume,*profile.alternates]:
        try:
            lines = resume_text(path,storage.tracker)
            start = lines.index("Technical Skills")+1
        except (OSError,ValueError,RuntimeError,IndexError):
            continue
        continuation = False
        for line in lines[start:]:
            _,sep,values = line.partition(":")
            if not sep and not continuation:
                break
            terms.update(v.strip() for v in (values if sep else line).split(",") if 1<len(v.strip())<=50)
            continuation = line.endswith(",")
    return terms


def contact(folder, tracker):
    profile = Composer(folder)
    lines = resume_text(profile.resume,tracker)
    if len(lines)<3:
        raise ValueError("Check the contact section in the approved résumé.")
    name = lines[0].strip()
    contact_line = [s.strip() for s in lines[1].split("|")]
    if (len(contact_line)!=3 or not profile.account or contact_line[2]!=profile.account
            or not re.fullmatch(r"[^\W\d_]+(?:[ '-][^\W\d_]+)+",name)
            or not re.fullmatch(r"\+\d{1,3} \d{7,12}",contact_line[1])):
        raise ValueError("Check the name, phone and sender against the approved résumé.")
    fields = {"full name":name,"email":profile.account,"phone":contact_line[1]}
    if len(name.split())==2:
        fields["first name"],fields["last name"] = name.split()
    for link in lines[2].split("|"):
        if match := re.fullmatch(r"(github|linkedin)\.com/(?:in/)?[\w.-]+",link.strip()):
            fields[match[1]] = "https://"+link.strip()
    return fields


def mark_contacts(storage, fields):
    """Annotate the public labels locally, without returning the contact values."""
    try:
        labels = contact(storage.path.parent,storage.tracker).keys()
    except (OSError,ValueError,RuntimeError):
        labels = ()
    for field in fields:
        if field["kind"]=="Answer":
            label = field["label"].strip("* \t\n")
            field["kind"] = jobs.form_signal(label) or ("Contact" if label.casefold() in labels else "Answer")


def reviewed_file(path):
    if (not path.is_file() or not path.name.endswith(".pdf") or not path.name.isprintable()
            or "`" in path.name or path.stat().st_size>10*1024*1024):
        raise ValueError("Choose a local .pdf file up to 10 MB.")
    document = path.read_bytes()
    if not document.startswith(b"%PDF-"):
        raise ValueError("Check the selected PDF.")
    with pymupdf.open(stream=document,filetype="pdf") as pdf:
        if not pdf.page_count or pdf.needs_pass:
            raise ValueError("Choose an unencrypted résumé with at least one page.")
    return f"- `{path.name}` · {len(document):,} bytes · SHA-256 `{hashlib.sha256(document).hexdigest()}`"


def configure(folder,tracker):
    import fcntl
    if not tracker.is_file():
        raise ValueError("Restore your private tracker or start a new one in Orbit Settings first.")
    with (folder/"daily-outreach.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        dest = folder/"gmail.json"
        sender = input("Gmail address for drafts (no password) ").strip()
        if not EMAIL.fullmatch(sender):
            raise ValueError("Check the Gmail address.")
        paths = []
        while True:
            name = input("Another PDF path (Enter to finish) " if paths else "Default résumé PDF path ").strip()
            if not name and paths:
                break
            path = Path(name.strip("'\"")).expanduser().resolve(strict=True)
            if any(p.name==path.name for p in paths):
                raise ValueError("Each résumé must have a different filename.")
            paths.append(path)
        manifest = [reviewed_file(p) for p in paths]
        print("Replace local draft settings." if dest.exists() else "Create local draft settings.")
        print("Sender",sender)
        for path,line in zip(paths,manifest):
            print(path,line,sep="\n")
        if input("Type APPROVE to save this profile and approve these exact PDFs for applications. ").strip()!="APPROVE":
            return False
        if [reviewed_file(p) for p in paths]!=manifest:
            raise ValueError("A file changed during review. Check it again.")
        with tempfile.NamedTemporaryFile(dir=folder,mode="w",encoding="utf-8",delete=False) as output:
            json.dump(dict(sender=sender,resume=str(paths[0]),alternates=list(map(str,paths[1:]))),output)
        pending = Path(output.name)
        try:
            with os.fdopen(os.open(tracker,os.O_APPEND|os.O_WRONLY|os.O_NOFOLLOW),"a",encoding="utf-8") as log:
                log.write("\n\n### Approved résumé files · "+jobs.today().isoformat()+"\n\n"+"\n".join(manifest)+"\n")
            pending.replace(dest)
        finally:
            pending.unlink(missing_ok=True)
    return True


if __name__=="__main__":
    import sys
    from application_server import STATE_DIR
    if not sys.stdin.isatty():
        sys.exit("Use an interactive terminal to review your profile.")
    try:
        if configure(STATE_DIR,jobs.TRACKER):
            print("Profile saved locally. Restart Orbit to use the new draft settings.")
        else:
            print("No change to your profile.")
    except BlockingIOError:
        sys.exit("Wait until the outreach run finishes before changing the profile.")
    except (OSError,ValueError,RuntimeError,EOFError) as error:
        sys.exit(str(error))
