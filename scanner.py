"""公開 RSS / HTML 清單與零成本初篩。"""
import calendar
import logging
import re
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit

import feedparser
import requests
from bs4 import BeautifulSoup


@dataclass(frozen=True)
class Post:
    url: str
    title: str
    summary: str = ""
    published: int = 0


def normalize(value):
    value = unicodedata.normalize("NFKC", value).casefold()
    return re.sub(r"[\s_\-‐‑–—]+", "", value)


def matches(post, keywords):
    text = normalize(post.title + " " + post.summary)
    return any(normalize(word) in text for word in keywords if normalize(word))


def download(url):
    with requests.get(url, headers={"User-Agent": "FareWatch/1.0 (personal feed reader)"},
                      timeout=(5, 12), stream=True) as response:
        response.raise_for_status()
        data = bytearray()
        for block in response.iter_content(65536):
            data.extend(block)
            if len(data) > 4_000_000:
                raise ValueError("response too large")
        return response.url, bytes(data)


def parse(source, base, data):
    if "selector" in source:
        soup = BeautifulSoup(data.decode("utf-8", "replace"), "html.parser")
        for anchor in soup.select(source["selector"]):
            yield Post(urljoin(base, anchor["href"]), anchor.get_text(" ", strip=True))
        return

    feed = feedparser.parse(data)
    for entry in feed.entries:
        if not entry.get("link"):
            continue
        title = BeautifulSoup(entry.get("title", ""), "html.parser").get_text(" ", strip=True)
        body = BeautifulSoup(entry.get("summary", ""), "html.parser").get_text(" ", strip=True)
        date = entry.get("published_parsed") or entry.get("updated_parsed")
        yield Post(urljoin(base, entry.link), title, body[:4000],
                   calendar.timegm(date) if date else 0)


def scan_one(source):
    for endpoint in (source, source.get("fallback")):
        if not endpoint:
            continue
        try:
            base, data = download(endpoint["url"])
            posts = []
            for post in parse(endpoint, base, data):
                parts = urlsplit(post.url)
                if (parts.scheme in ("https", "http") and parts.hostname
                        and not parts.username and len(post.url) <= 1500 and post.title):
                    posts.append(post)
            if not posts:
                raise ValueError("no entries")
            logging.info("%s 讀取 %d 篇", source["name"], len(posts))
            return posts
        except Exception as exc:
            status = exc.response.status_code if isinstance(exc, requests.HTTPError) else ""
            logging.warning("%s %s 讀取失敗 %s %s", source["name"],
                            "HTML" if "selector" in endpoint else "RSS", type(exc).__name__, status)
    return []


def scan(config):
    with ThreadPoolExecutor(max_workers=6) as pool:
        batches = list(pool.map(scan_one, config["sources"]))
    if not any(batches):
        raise RuntimeError("所有來源皆無法讀取")
    cutoff = time.time() - 48 * 3600
    return [post for batch in batches for post in batch
            if (not post.published or post.published >= cutoff)
            and matches(post, config["keywords"])]
