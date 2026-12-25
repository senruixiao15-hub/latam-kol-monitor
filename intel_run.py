import json
import os
import re
import subprocess
import time
from datetime import date, datetime
from pathlib import Path
from intel import ARCHIVE, DAY, HTML, SEED, SOCIAL, TZ, period, records, report, rules


def sync(end):
    import latam_digest as existing
    endpoint = os.getenv("FEED_URL")
    if not endpoint:
        raise RuntimeError("缺少 FEED_URL，无法确认官号及 KOL 采集，已停止推送")
    headers = {}
    if os.getenv("FEED_TOKEN"):
        headers["Authorization"] = "Bearer " + os.environ["FEED_TOKEN"]
    for attempt in range(3):
        try:
            feed = existing.request(endpoint, headers)
            break
        except RuntimeError:
            if attempt == 2:
                raise
            time.sleep(3 * (attempt + 1))
    data = json.loads(SOCIAL.read_text())
    existing.merge(data, feed, end)
    if feed.get("kol_through") != str(end) or not isinstance(feed.get("kol"), list):
        raise ValueError("达人采集范围未确认")
    html = HTML.read_text()
    seed = SEED.search(html)
    by_url = {row["post_url"].rstrip("/"): row for row in json.loads(seed[1])}
    for item in feed["kol"]:
        url = item["post_url"].rstrip("/")
        if not re.fullmatch(r"https://www.instagram.com/(?:p|reel)/[\w-]+", url):
            raise ValueError("达人原帖地址无效")
        if item["brand"] not in rules.BRANDS or not feed["since"] <= item["published_at"] <= str(end):
            raise ValueError("达人品牌或日期超出范围")
        date.fromisoformat(item["published_at"])
        if not item.get("creator") or not item.get("content_summary") or not item.get("source"):
            raise ValueError("缺少达人或原帖依据")
        if re.search("[<>]", json.dumps(item)):
            raise ValueError("输入含 HTML")
        by_url[url] = {**by_url.get(url,{}), **{key:value for key,value in item.items() if value not in (None,"")}, "platform":"Instagram"}
    encoded = json.dumps(list(by_url.values()), ensure_ascii=False).replace("<",r"\u003c")
    HTML.write_text(html[:seed.start(1)] + encoded + html[seed.end(1):])
    SOCIAL.write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n")
    subprocess.run(["git","add","--",str(HTML),str(SOCIAL)],check=True)


SCHEDULES = {"0 3 * * *": "daily", "0 3 1 * *": "monthly"}


def main():
    now = datetime.now(TZ)
    schedule = os.getenv("SCHEDULE")
    kind = SCHEDULES[schedule] if schedule else os.getenv("KIND", "daily")
    today = now.date()
    preview = not schedule
    if preview and os.getenv("AS_OF"):
        today = date.fromisoformat(os.environ["AS_OF"])
    start,end = period(kind,today)
    key = f"{kind}-{end}"
    lock = Path(".latam-delivery") / key
    if not preview:
        if os.getenv("ENABLE_INTEL") != "approved" or os.getenv("GITHUB_REF") != "refs/heads/main":
            raise ValueError("正式推送尚未启用")
        if lock.exists():
            if os.getenv("FORCE_RESEND") == "true":
                lock.unlink()
            elif lock.read_text().strip() == "sent":
                print("Already delivered")
                return
            else:
                raise RuntimeError("发送结果待核实，防止重复推送")
        if os.getenv("FEED_URL"):
            sync(today-DAY)
    seen = set()
    if not preview:
        for file in ARCHIVE.glob("*.json"):
            marker = lock.parent/file.stem
            if marker.exists() and marker.read_text().strip() == "sent":
                seen.update(json.loads(file.read_text())["urls"])
    rows = records()
    title,body,urls = report(kind,today,rows,seen)
    current = [row for row in rows if start <= row["day"] <= end]
    if not current:
        body = (f"### 🐣 {title}\n\n📅 {start} · 北京时间\n\n"
                "**📌 昨日核心发现**\n\n"
                "昨天暂未收录到可核实的竞品动态，不能据此判断竞品没有发布内容。\n\n"
                "**🤝 达人合作**\n\n"
                "昨天暂未收录到可确认的达人合作帖。\n\n"
                "**📱 官号动态**\n\n"
                "昨天暂未收录到可核实的官号帖子。\n\n"
                "**💡 51Talk可以测试什么**\n\n"
                "• 等数据补齐后，再根据真实案例提炼测试方向。\n\n"
                f"🔗 [打开LATAM竞品监测看板]({rules.DASHBOARD})")
    elif not os.getenv("FEED_URL"):
        notice = "仅统计看板已收录内容，数据可能不完整。"
        if not any(row["kol"] for row in current):
            notice += "本期暂未监测到竞品发布 KOL 合作帖。"
        body = body.replace("看板收录样本", notice, 1)
    if preview:
        Path(f"{kind}.md").write_text(body+"\n")
        if os.getenv("GITHUB_STEP_SUMMARY"):
            with open(os.environ["GITHUB_STEP_SUMMARY"],"a") as output:
                print(body,file=output)
        return
    import latam_digest as existing
    ARCHIVE.mkdir(exist_ok=True)
    archive = ARCHIVE / (key+".json")
    archive.write_text(json.dumps(dict(start=str(start),end=str(end),body=body,urls=urls),ensure_ascii=False,indent=2))
    existing.commit(archive,"Refresh dashboard and archive "+key)
    existing.send(title,body,key)
    if lock.read_text().strip() != "sent":
        raise RuntimeError("钉钉未确认送达")


if __name__ == "__main__":
    main()
