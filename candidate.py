"""Extract local evidence only from the approved, configured résumé files."""

from pathlib import Path
import re

import pymupdf

import jobs
from gmail_draft import Composer
from mailer import check_attachment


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
