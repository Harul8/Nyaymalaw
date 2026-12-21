"""H75 public evidence and admission share one read-only local observation."""
from __future__ import annotations

import hashlib
import json

from nm import records
from nm.front_door import allowance, registration
from nm.shared import clock
from nm.shared.cards import Card, Task, fingerprint, group, many, one_of, optional, required, whole_number, words, yes_or_no
from nm.shared.failures import Failure
from nm.shared.web_discovery import AVAILABLE
from nm import web_page as public

NOTICE = group(name=required(one_of(*registration.NOTICES),"public notice"),title=required(words(),"notice title"),
               revision=required(whole_number(1),"exact published revision"),published=required(words(),"original publication time"))
H75 = Card("H75","Public state","front door","web page and new account admission",
    "Read the current verified public claims, or their conservative fallback.",
    {"read":Task("Read the same effective evidence used for new account admission.",{},
        {"verified":required(yes_or_no(),"public templates and current settings and notices verified"),
         "joining_open":required(yes_or_no(),"new invented account creation allowed"),
         "scripted_model":required(yes_or_no(),"current synthetic demonstration"),
         "owner_opened":optional(yes_or_no(),"joining opened by the owner's switch on an installed store"),
         "sign_in_mode":optional(one_of("scripted","password-only"),"qualified demonstration entry"),
         "as_of":required(words(),"current local evidence date"),
         "state":required(one_of("current","held","unavailable"),"effective claim status"),
         "trial":optional(whole_number(),"current synthetic initial allowance"),
         "daily":optional(whole_number(),"current shared activation ceiling"),
         "activation_available":optional(yes_or_no(),"current shared daily activation eligibility"),
         "settings_revision":optional(whole_number(),"current settings position"),
         "notice_digest":optional(fingerprint(),"exact current notice revisions and text"),
         "notices":required(many(NOTICE),"current and retained public notices only"),
         "epoch":optional(whole_number(1),"observed product withdrawal position"),
         "edition":optional(words(),"current invented edition only"),
         "processor":optional(words(),"current qualified synthetic adapter identity"),
         "observed":optional(words(),"exact synthetic observation time"),
         "expires":optional(words(),"original expiry"),
         "capacity":optional(whole_number(1),"approved isolated fixture capacity only"),
         "web_discovery":required(yes_or_no(),"current discovery decision"),
         "cap":required(whole_number(),"actual synthetic new work reservation cap"),
         "earning":required(whole_number(),"actual synthetic checked outcome settlement")})},
    failures=("store.busy","store.version_unknown"),side_effects="None",bound=3)


def fallback(now):
    return {"verified":False,"joining_open":False,"scripted_model":False,"as_of":clock.written(now)[:10],
            "state":"unavailable","notices":[],"web_discovery":AVAILABLE,"cap":allowance.CAP,"earning":allowance.EARNING}


def notice_evidence(db):
    rows=db.execute("SELECT name,revision,published,body FROM notice ORDER BY name,revision DESC").fetchall()
    if {row["name"] for row in rows} != set(registration.NOTICES):
        raise Failure("store.version_unknown",kind="PublicNotices")
    notices=[];current={}
    for row in rows:
        name=row["name"]
        item={"name":name,"title":registration.NOTICES[name],"revision":row["revision"],"published":row["published"]}
        notices.append(item)
        if name not in current:
            current[name]=item|{"body_digest":hashlib.sha256(row["body"].encode("utf-8")).hexdigest()}
    digest=hashlib.sha256(json.dumps(current,sort_keys=True,ensure_ascii=False).encode("utf-8")).hexdigest()
    return notices,digest


def _settings(db,positions):
    setting=allowance.read_settings(db)
    head=positions.read("allowance-settings") if positions is not None else None
    if (head.sequence if head else 0)!=setting["revision"]:
        raise Failure("store.busy",kind="PublicSettingsPosition")
    if head and any(head.payload.get(name)!=setting[name] for name in ("trial","daily","revision")):
        raise Failure("store.busy",kind="PublicSettingsPosition")
    return setting


def _qualification(claims, setting, digest, edition, processor, epoch, now, faults):
    expected=claims.qualification
    if not isinstance(expected,public.Qualification):
        return False
    try:
        observed,expires=clock.read(expected.observed),clock.read(expected.expires)
    except (ValueError,TypeError,OverflowError):
        records.record_failure(Failure("handover.refused",kind="PublicQualification"),part="front door",step="H75 state")
        return False
    if (not observed<=now<expires or type(epoch) is not int or epoch<1
            or type(expected.epoch) is not int or expected.epoch!=epoch or expected.notice_digest!=digest
            or type(expected.settings_revision) is not int or expected.settings_revision!=setting["revision"]
            or not edition or expected.edition!=edition
            or not processor or expected.processor!=processor or type(expected.capacity) is not int or expected.capacity<1):
        return False
    used={"model":processor,"reader":"stand-in-review","edition":edition}
    if any(records.contributor_matches(used, fault["selector"]) for fault in faults):
        return False
    return records.healthy()


def observe(db, *, claims, positions, edition, processor, activation_available, now):
    result=fallback(now)
    if not public.verified(claims,public.read_pages()):
        return result
    setting=_settings(db,positions)
    notices,digest=notice_evidence(db)
    result|={"verified":True,"state":"current","trial":setting["trial"],"daily":setting["daily"],
             "activation_available":activation_available(db,now),"settings_revision":setting["revision"],
             "notice_digest":digest,"notices":notices}
    if claims.scripted_model and claims.sign_in_mode:
        result["sign_in_mode"]=claims.sign_in_mode
    # Only the explicit synthetic composition may supply an invented edition.
    current_processor=processor() if processor and claims.scripted_model else None
    current_edition=edition() if edition and claims.scripted_model else None
    if current_edition is not None and (not isinstance(current_edition,str) or not current_edition.strip()):
        current_edition=None
    if current_processor is not None and (not isinstance(current_processor,str) or not current_processor.strip()):
        current_processor=None
    head=positions.read("private-fault-gate") if positions is not None else None
    epoch=None;faults=[]
    if head:
        try:
            live=records.current_register(positions)
        except Failure as error:
            records.record_failure(error,part="front door",step="H75 state")
            return result|{"state":"held"}
        epoch,faults=live["epoch"],live["faults"]
        result["epoch"]=epoch
    # Earlier explicitly invented account fixtures carry no real processor or
    # capacity assertion. An actual qualified observation needs an exact epoch.
    explicitly_synthetic=claims.scripted_model and (claims.sign_in_mode in ("scripted","password-only") or claims==public.INVENTED_DEMONSTRATION)
    # The owner's switch on an installed store (--open-joining; the owner's decision, 21 December 2026). It claims no capacity.
    owner_opened=claims==public.OWNER_OPENED
    if claims.joining_open and not (explicitly_synthetic or owner_opened):
        return result|{"state":"held"}
    if claims.qualification is not None:
        if not explicitly_synthetic or not _qualification(claims,setting,digest,current_edition,current_processor,epoch,now,faults):
            return result|{"state":"held"}
        proof=claims.qualification
        result|={"observed":proof.observed,"expires":proof.expires,"capacity":proof.capacity}
    elif claims.sign_in_mode and epoch is None:
        return result|{"state":"held"}
    used={"model":current_processor or "stand-in","reader":"stand-in-review","edition":current_edition}
    if any(records.contributor_matches(used,fault["selector"]) for fault in faults):
        return result|{"state":"held"}
    if (edition and claims.scripted_model and not current_edition) or (processor and claims.scripted_model and not current_processor):
        return result|{"state":"held"}
    result|={"joining_open":claims.joining_open and (explicitly_synthetic or owner_opened),"scripted_model":claims.scripted_model}
    if owner_opened:
        result["owner_opened"]=True
    if current_edition:
        result["edition"]=current_edition
    if current_processor:
        result["processor"]=current_processor
    if claims.sign_in_mode:
        result["sign_in_mode"]=claims.sign_in_mode
    return result
