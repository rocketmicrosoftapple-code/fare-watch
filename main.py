"""每次執行一次。Actions 使用 --commit，手動預覽使用 --dry-run。"""
import argparse
import hashlib
import json
import logging
import os
import subprocess
import time
import uuid
from pathlib import Path
from urllib.parse import urldefrag

import yaml

import judge
import notify
from scanner import scan

ROOT = Path(__file__).resolve().parent
DAY = 86400


def post_id(url):
    return hashlib.sha256(urldefrag(url).url.encode()).hexdigest()


def save(path, state, commit):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    tmp.replace(path)
    if commit:
        def git(*args):
            subprocess.run(["git", *args], cwd=ROOT, check=True)

        git("add", "--", "state.json")
        git("commit", "-m", "Update fare monitor state", "--", "state.json")
        git("push", "origin", "HEAD:refs/heads/" + os.environ["GITHUB_REF_NAME"])


def run(args):
    path = ROOT / ("state.json" if args.commit or args.dry_run else "local-state.json")
    state = json.loads(path.read_text("utf-8")) if path.exists() else {"seen": {}, "pending": None}
    now = int(time.time())
    seen = state["seen"]
    pending = state["pending"]
    if pending and not args.dry_run:
        if now - pending["created"] >= 23 * 3600:
            logging.warning("待確認的推播已逾時，保留去重紀錄")
        elif notify.remaining():
            notify.push(pending["message"], pending["retry"])
            logging.info("LINE 已接受先前的推播")
        else:
            logging.warning("本月 LINE 額度已用完")
            return
        state["pending"] = None
        save(path, state, args.commit)
        return
    original = dict(seen)
    for key, stamp in original.items():
        if stamp < now - 90 * DAY:
            del seen[key]

    config = yaml.safe_load((ROOT / "sources.yaml").read_text("utf-8"))
    posts = {post_id(post.url): post for post in scan(config)}
    fresh = {key: post for key, post in posts.items() if key not in seen}
    logging.info("關鍵字命中 %d 篇，新增 %d 篇", len(posts), len(fresh))
    if args.dry_run:
        return

    provider = os.getenv("AI_PROVIDER") or "gemini"
    if provider not in ("gemini", "openai", "keyword"):
        raise ValueError("invalid AI_PROVIDER")
    if not fresh:
        if original != seen:
            save(path, state, args.commit)
        return
    if not notify.remaining():
        logging.warning("本月 LINE 額度已用完")
        return

    alerts = []
    failures = 0
    for key, post in list(fresh.items())[:5]:
        try:
            message = judge.classify(post, provider)
        except Exception as exc:
            logging.warning("判讀失敗，稍後重試 %s", type(exc).__name__)
            failures += 1
            if getattr(getattr(exc, "response", None), "status_code", None) == 429:
                break
            continue
        if message:
            if sum(len(item) + 2 for item in alerts) + len(message) > 4500:
                break
            alerts.append(message)
        seen[key] = now

    if alerts:
        message = "\n\n".join(alerts)
        # 推播前先持久化同一份訊息與重試鍵。
        retry = str(uuid.uuid4())
        state["pending"] = {"message": message, "created": now, "retry": retry}
        save(path, state, args.commit)
        notify.push(message, retry)
        state["pending"] = None
        logging.info("LINE 接受一則推播，包含 %d 篇", len(alerts))
    if alerts or original != seen:
        save(path, state, args.commit)
    if failures:
        raise RuntimeError("some classifications failed")


def main():
    parser = argparse.ArgumentParser()
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--dry-run", action="store_true")
    modes.add_argument("--commit", action="store_true")
    modes.add_argument("--test-line", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    try:
        if args.test_line:
            if not notify.remaining():
                raise RuntimeError("quota exhausted")
            notify.push("機票監控測試成功。這是一則測試訊息。", str(uuid.uuid4()))
            logging.info("LINE 已接受測試推播")
        else:
            run(args)
    except Exception as exc:
        logging.error("執行失敗 %s", type(exc).__name__)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
