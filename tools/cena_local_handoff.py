"""Read-only review packet for publisher-verified CENA metadata.

No network in replay, no credential storage, no article snapshot writes.
A packet is a local collector attestation, not a signature or a publication grant.
"""
from __future__ import annotations
from collections import Counter
from datetime import datetime, timedelta, timezone
import hashlib
import json
import re
import unicodedata

SOURCE="cena-official-rss"
FEED="https://www.cena.com.cn/index.rss"
PUBLISHER="电子信息产业网"
TOPICS={
    "半导体":r"半导体|集成电路|芯片|晶圆|先进封装|光刻|功率器件",
    "AI / AGI":r"人工智能|大模型|(?<![A-Za-z0-9])AI(?![A-Za-z0-9])|算力|智能体",
    "机器人":r"机器人|具身智能",
}
NOISE=re.compile(r"报名|招募|优惠|促销|广告|推广|邀您|扫码|招商|加盟|培训",re.I)
SPEC={"id":SOURCE,"name":PUBLISHER,"url":FEED,"platform":"专业媒体","sourceLevel":"媒体报道","region":"中国"}
REASONS={"invalid-metadata","conflicting-url","duplicate-url","outside-freshness-window","duplicate-title","topic-or-noise-hold","sector-disagreement-hold","detail-cap-hold","robots-denied-original","original-identity-or-date-hold","original-unverified","parser-accepted"}
HEX=re.compile(r"^[0-9a-f]{64}$")
MAX_PACKET=32_768

def digest(data):
    return hashlib.sha256(data).hexdigest()

def encoded(value):
    return (json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":"))+"\n").encode()

def require(condition,code):
    if not condition:raise ValueError(code)

def exact(row,keys,code):
    require(isinstance(row,dict) and set(row)==set(keys),code)

def stamp(value):
    require(isinstance(value,str) and bool(re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|[+-]\d{2}:\d{2})",value)),"invalid-timestamp")
    result=datetime.fromisoformat(value.replace("Z","+00:00"))
    require(result.utcoffset() is not None,"timezone-required")
    return result

def title_key(value):
    return re.sub(r"[^a-z0-9\u3400-\u9fff]","",unicodedata.normalize("NFKC",value).casefold())

def article_url(value):
    return isinstance(value,str) and re.fullmatch(r"https://www\.cena\.com\.cn/[A-Za-z0-9_-]+/\d{8}/\d+\.html",value) is not None and len(value)<=1600

def topic(title):
    matches=[k for k,p in TOPICS.items() if re.search(p,title,re.I)]
    return matches[0] if len(matches)==1 and not NOISE.search(title) else None

def validate(packet,baseline_bytes,now):
    require(isinstance(baseline_bytes,bytes) and 0<len(baseline_bytes)<=8*1024*1024,"invalid-baseline")
    require(now.tzinfo is not None,"invalid-now")
    require(len(encoded(packet))<=MAX_PACKET,"oversized-packet")
    exact(packet,("schemaVersion","kind","sourceId","feedUrl","observedAt","baselineSha256","feedSha256","robotsSha256","rawCount","reasons","items","publicationAllowed"),"invalid-packet-fields")
    require(type(packet["schemaVersion"]) is int and packet["schemaVersion"]==1 and packet["kind"]=="cena-local-review-packet" and packet["sourceId"]==SOURCE and packet["feedUrl"]==FEED and packet["publicationAllowed"] is False,"invalid-provenance")
    require(all(isinstance(packet[k],str) and HEX.fullmatch(packet[k]) for k in ("baselineSha256","feedSha256","robotsSha256")),"invalid-digest")
    require(digest(baseline_bytes)==packet["baselineSha256"],"stale-baseline")
    observed=stamp(packet["observedAt"])
    require(timedelta(0)<=now-observed<=timedelta(hours=24),"expired-or-future-receipt")
    raw=packet["rawCount"];counts=packet["reasons"];items=packet["items"]
    require(type(raw) is int and 0<=raw<=100 and isinstance(counts,dict) and set(counts)<=REASONS and all(type(v) is int and v>=0 for v in counts.values()) and sum(counts.values())==raw,"invalid-audit-counts")
    require(isinstance(items,list) and len(items)<=3 and counts.get("parser-accepted",0)==len(items),"invalid-candidate-count")
    seen_url=set();seen_title=set()
    for row in items:
        exact(row,("title","url","rssPublishedAt","originalPublishedText","originalSha256","sector"),"invalid-candidate-fields")
        title=row["title"];url=row["url"]
        require(isinstance(title,str) and 0<len(title)<=220 and title==title.strip() and bool(title_key(title)) and not re.search(r"[<>\x00-\x1f\x7f]",title),"invalid-title")
        require(article_url(url),"invalid-original-url")
        require(row["sector"]==topic(title) and row["sector"] in TOPICS,"invalid-topic")
        require(isinstance(row["originalSha256"],str) and HEX.fullmatch(row["originalSha256"]),"invalid-original-digest")
        publication=stamp(row["rssPublishedAt"])
        require(timedelta(0)<=observed-publication<=timedelta(days=7) and timedelta(0)<=now-publication<=timedelta(days=7),"outside-publication-window")
        visible=row["originalPublishedText"]
        require(isinstance(visible,str) and re.fullmatch(r"20\d\d-\d{2}-\d{2} \d{2}:\d{2}(?::\d{2})?",visible),"invalid-original-date")
        local=datetime.fromisoformat(visible);expected=publication.replace(tzinfo=None)
        require(local.date()==expected.date() and abs(local-expected)<=timedelta(minutes=2),"original-date-disagreement")
        require(url not in seen_url and title_key(title) not in seen_title,"duplicate-packet-material")
        seen_url.add(url);seen_title.add(title_key(title))
    return observed

def replay(packet,baseline_bytes,now,*,native,source_evidence,publication_gate,observation,tracking_quality,retention,enabled_tracks,quarantined_ids=(),wechat_items=()):
    """Reconstruct only candidates, hold duplicates, never alter baseline."""
    observed=validate(packet,baseline_bytes,now)
    require(SOURCE not in quarantined_ids,"publication-quarantined")
    baseline=json.loads(baseline_bytes)
    require(isinstance(baseline,dict) and isinstance(baseline.get("articles"),list) and baseline.get("articleCount")==len(baseline["articles"]),"invalid-baseline-shape")
    existing=baseline["articles"];enabled=set(enabled_tracks);reasons=Counter();incoming=[]
    urls={retention.canonical_article_url(row) for row in existing}
    ids={row.get("id") for row in existing}
    for row in packet["items"]:
        if row["sector"] not in enabled:
            reasons["disabled-track"]+=1;continue
        published=stamp(row["rssPublishedAt"])
        # Do not re-publish the same material already selected by WeChat.
        # Exact titles are a conservative cross-platform hold, not proof
        # of semantic same-event identity.
        if any(
            row["url"]==other.get("href")
            or (
                len(title_key(row["title"]))>=8
                and title_key(row["title"])==title_key(str(other.get("title","")))
                and abs(published-stamp(other["publishedAt"]))<=timedelta(days=3)
            )
            for other in wechat_items
        ):
            reasons["wechat-duplicate-hold"]+=1;continue
        item=native._external_article(SPEC,title=row["title"],summary="",url=row["url"],published_at=published.date().isoformat())
        if item["sector"]!=row["sector"]:
            reasons["native-sector-disagreement"]+=1;continue
        item["source"]["publisherRssPublishedAt"]=published.astimezone(timezone.utc).isoformat()
        item["source"]["publisherDateEvidence"]="rss-timezone-and-original-local-minute"
        if item["id"] in ids or retention.canonical_article_url(item) in urls:
            reasons["existing-material"]+=1;continue
        feature=tracking_quality._event_features(item)
        if any(feature[2] is not None and other[2] is not None and tracking_quality._same_event_features((True,*feature[1:]),other) for other in map(tracking_quality._event_features,existing+incoming)):
            reasons["same-event-review-hold"]+=1;continue
        incoming.append(item);ids.add(item["id"]);urls.add(retention.canonical_article_url(item))
    incoming=native.repair_media_company_attribution(incoming)
    incoming=source_evidence.enrich_article_sources(incoming)
    accepted,gate=publication_gate.filter_publishable_articles(incoming)
    accepted=observation.apply_incoming_observations(existing,accepted,observed.isoformat())
    for article in accepted:
        require(not native.validate_article(article),"native-invalid-article")
        require(article["source"].get("evidenceGrade")=="C" and article["source"].get("sourceRole")=="corroboration","invalid-source-evidence")
    return accepted,{"baselineCount":len(existing),"inputCount":len(packet["items"]),"duplicateOrPolicyHolds":dict(reasons),"nativeGate":gate,"candidateCount":len(accepted),"publicationAllowed":False}
