import json
import os
import re
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path
from statistics import mean, median
from zoneinfo import ZoneInfo
import intel_rules as rules

DAY = timedelta(days=1)
TZ = ZoneInfo("Asia/Shanghai")
SOCIAL = Path("latam_social.json")
HTML = Path("latam-kol-monitor.html")
SEED = re.compile(r'<script id="seed" type="application/json">(.*?)</script>', re.S)
ARCHIVE = Path("intelligence")


def period(kind, today):
    end = today - DAY
    if kind == "weekly":
        end -= timedelta(days=today.weekday())
        return end - 6 * DAY, end
    if kind == "monthly":
        end = today.replace(day=1) - DAY
        return end.replace(day=1), end
    return end, end


def number(value):
    return int(str(value)) if str(value).isdecimal() else None


def records():
    data = json.loads((SOCIAL if SOCIAL.exists() else Path("data") / SOCIAL).read_text())
    html = (HTML if HTML.exists() else Path("outputs") / HTML).read_text()
    rows = {}
    for brand, handle, day, market, form, topic, summary, action, link, *_ in data["posts"] + data["grid_posts"]:
        account = handle.lstrip("@")
        if account not in rules.ACCOUNTS:
            continue
        code = link.rstrip("/").split("/")[-1]
        info = data.get("metadata", {}).get(code, {})
        title, text, prompt, views, likes, comments = data["post_details"].get(code, [None]*6)
        if account == "preply" and not (info.get("spanish") or "西语" in (title or topic or "") + market):
            continue
        rows[code] = dict(brand=brand, account=account, day=day, form=form, title=title or topic,
                          text=text or summary, action=prompt or action, url=link, views=views, likes=likes, comments=comments,
                          followers=info.get("followers"), observed=info.get("observed_at", data.get("post_details_as_of")), kol=False)
    for item in json.loads(SEED.search(html)[1]):
        link = item["post_url"]
        if item["brand"] not in rules.BRANDS or not item.get("published_at"):
            continue
        if not re.search(r"共创|#ad\b|广告|推广|佣金|合作|publicidad|优惠码|五折|折扣码", str(item.get("content_summary")) + str(item.get("verification_status")), re.I):
            continue
        code = link.rstrip("/").split("/")[-1]
        rows[code] = dict(brand=item["brand"], account=item["creator"], day=item["published_at"],
                          form=item.get("kind") or ("Reel" if "/reel/" in link else "未分类"),
                          title="", text=item.get("content_summary"), url=link, kol=True,
                          followers=item.get("creator_followers_approx"), observed=item.get("observed_at"),
                          genre=item.get("creator_type"), **{key:item.get(key) for key in ("views","likes","comments")})
    for row in rows.values():
        row["day"] = date.fromisoformat(row["day"])
        for key in ("views","likes","comments","followers"):
            row[key] = number(row[key])
        if None not in (row["likes"], row["comments"]):
            row["interaction"] = row["likes"] + row["comments"]
        row["copy"] = (row["title"] or "") + "。" + (row["text"] or "")
        row["topic"], row["why"], row["idea"] = next(
            (entry[1:] for entry in rules.TOPICS if re.search(entry[0], row["copy"])), ("其他","",""))
    return list(rows.values())


def rank(row, rows):
    past = [other for other in rows if other["account"] == row["account"]
            and row["day"] - 30*DAY <= other["day"] < row["day"] and row["form"] == other["form"]]
    if row["observed"] and row["form"] != "未分类":
        age = (date.fromisoformat(row["observed"][:10]) - row["day"]).days
        comparable = [other for other in past if other["observed"] and age >= 1
                      and abs((date.fromisoformat(other["observed"][:10])-other["day"]).days - age) <= max(1, age*.2)
                      and (not row["followers"] or not other["followers"] or .8 <= other["followers"]/row["followers"] <= 1.2)]
        for field, label in (("views","播放"), ("interaction","赞评")):
            values = [other[field] for other in comparable if other.get(field) is not None]
            if len(values) >= rules.MIN_HISTORY and mean(values) and (row.get(field) or 0) >= rules.BREAKOUT*mean(values):
                row["lift"] = f"{label}为近30天同类均值的{row[field]/mean(values):.1f}倍"
                return 0
    if re.search(rules.MAJOR, row["copy"], re.I):
        return 0
    if row["kol"] or (len(past) >= rules.MIN_HISTORY and all(other["topic"] != row["topic"] for other in past)):
        return 1
    return 2


def common(rows, field, limit=2):
    counts = Counter(row[field] for row in rows if row.get(field) and row[field] != "其他")
    return "、".join(f"{key} {count}条" for key,count in counts.most_common(limit))


def change(current, previous):
    if not current:
        return "未收录"
    return f"{current}条" + (f"（{current/previous-1:+.0%}）" if previous >= 3 else "")


def choose(rows, count):
    candidates = sorted(rows, key=lambda row:(row["priority"], not row["why"], -row["day"].toordinal()))
    chosen = []
    while candidates and len(chosen) < count:
        best = min(candidates, key=lambda row: (
            any(row["kol"] == old["kol"] for old in chosen),
            row["kol"] and not product_detail(row),
            any(row["topic"] == old["topic"] for old in chosen),
            any(row["brand"] == old["brand"] for old in chosen), row["priority"]))
        chosen.append(best)
        candidates.remove(best)
    return chosen


def reader_action(action):
    action = (action or "").strip().rstrip("。")
    if not re.search("[一-龥]", action):
        return "原帖记录里没写观众接下来要做什么"
    if "未见明确" in action:
        return "配文没有明确请观众做什么"
    return {
        "回答是哪一个": "请大家选出正确答案",
        "配文未给出明确领取步骤": "提到了优惠，但没说怎么领",
        "滑动轮播查看": "请大家往左滑，继续看下一张图",
        "留言补充词汇，关注账号": "请大家留言补充类似的词，再关注账号",
        "点爱心，留意下一集": "请大家点赞，接着看下一集",
        "评论「+」预约免费一对一试听": "想免费试一节一对一课，可以在评论区回复「+」",
    }.get(action, "请大家" + action if not action.startswith(("请", "想", "有共鸣")) else action)


def product_detail(row):
    return re.search("一对一|直播|排课|老师|导师|手机上课|游戏化|个性化|随时上课|自选|学习方式|歌曲", row["text"] or "")


def creator_story(row):
    story = (row["text"] or "").split("；按美国页面")[0]
    if not re.search("[一-龥]", story):
        return "现有记录没写达人怎么介绍品牌和课程"
    story = re.sub(r"，配文(?:标注|注明|明示|含)[^，。；]*", "", story)
    story = re.sub(r"从([^，。]+)切入", r"先从\1说起", story)
    story = story.replace("切入", "开场").replace("主推", "接着介绍").replace("24/7 真人直播课", "全天都能上的真人直播课")
    story = story.replace("用听不懂英语造成误会的足球情景做笑点", "先讲球场上听不懂英语闹出的笑话")
    story = story.replace("从一个难学的词说起，称", "拿一个学不会的词举例，再说").replace("赠首课五折", "还提到第一节课打五折")
    story = story.replace("把英语试镜失利当作开场，称接下来要跟", "先讲自己用英语试镜没过，再说打算跟着")
    story = story.replace("与 Cambly 固定月套餐", "再和 Cambly 的固定月套餐作比较")
    story = story.replace("用实用语法微课带出学英语，", "")
    story = story.replace("以各国语言的问路表达和容易误解的词做教学，推荐找", "先教大家用不同语言问路，指出哪些词容易让人误会，再推荐找")
    story = story.replace("导师学习，首课五折", "老师练习，第一节课打五折")
    story = story.replace("以教女友英语为场景", "教女友说英语时").replace("用英语词汇内容引出", "先讲英语单词，再推荐")
    story = story.replace("品牌共创", "这条帖子由达人和品牌一起发布")
    story = story.replace("共创。", "共同发布。").replace("宣传墨西哥 Buen Fin", "介绍墨西哥购物节 Buen Fin")
    story = story.replace("口播待核实", "视频里具体怎么说还不清楚").replace("课程细节待核验", "课程细节尚不清楚")
    if row["brand"] not in story and "共同发布" not in story and "一起发布" not in story:
        story = f"在这条{row['brand']}合作帖里，达人" + story
    if not product_detail(row) and not re.search("课程|上课|未核实|不清楚|没提到", story):
        story = story.rstrip("。") + "。现有记录没提到具体课程卖点"
    return story.rstrip("。")


def example(row, kind):
    who = (" @" + row["account"]) if row["kol"] else ""
    metric = row.get("lift") or " · ".join(f"{row[field]:,}{unit}" for field,unit in (("views","播放"),("likes","赞")) if row[field] is not None)
    if kind == "weekly" and not metric:
        metric = "表现未公开"
    extra = " · " + metric if metric else ""
    if kind in ("weekly", "monthly"):
        if row["kol"]:
            text = creator_story(row)
        else:
            text = row["title"] or re.split(r"[。；]", row["text"] or "")[0]
            if not re.search("[一-龥]", text):
                text = row["topic"] if row["topic"] != "其他" else "主题尚不清楚"
            text = text.replace("，让观众自己选答案", "")
            text += ("" if text.endswith(("。","？","！")) else "。") + reader_action(row.get("action"))
    else:
        text = row["title"] or re.split(r"[。；]",row["text"])[0]
        text = re.sub(r"[，,]?配文标注.*|[，,]?配文注明.*", "", text)
        if len(text) > 42:
            text = re.split("，",text)[0]
    if kind == "weekly" and row["why"]:
        text += "。" + row["why"]
    return f"▪️ **{row['brand']}**{who}｜{text}{extra} [原帖]({row['url']})"


def bulletin(kind, start, end, current, eligible):
    daily = kind == "daily"
    title = f"51Talk LATAM｜竞品{rules.TITLES[kind]}"
    dates = f"{end:%Y.%m.%d} · 周{'一二三四五六日'[end.weekday()]}" if daily else f"{start:%Y.%m.%d}–{end:%m.%d}"
    parts = [f"### 🌎 {title}", f"{dates} · 北京时间"]
    selected = []
    for creator in (False, True):
        selected.extend(choose([row for row in eligible if row["kol"] == creator], 4 if daily else 6))
    headlines = {}
    for row in selected:
        headline = row["title"] or (row["text"] or "").split("。")[0]
        headlines.setdefault(row["brand"], headline)
    lead = "；".join(f"{brand}：{topic}" for brand, topic in list(headlines.items())[:2])
    parts.append("**" + (lead or "本期暂无可展开的新案例") + "。**")
    groups = sorted({row["brand"] for row in current})
    table = ["指标｜" + "｜".join(groups + ["合计"])]
    columns = [[row for row in current if row["brand"] == group] for group in groups] + [current]
    for label, measure in [
        ("合作达人", lambda rows: len({row["account"].lower().lstrip("@") for row in rows if row["kol"]})),
        ("达人帖", lambda rows: sum(row["kol"] for row in rows)),
        ("IG Story", lambda rows: sum(row["kol"] and "stor" in row["form"].lower() for row in rows)),
        ("IG Reel", lambda rows: sum(row["kol"] and "/reel/" in row["url"] for row in rows)),
        ("官号发布", lambda rows: sum(not row["kol"] for row in rows)),
    ]:
        table.append(label + "｜" + "｜".join(str(measure(column) or "—") for column in columns))
    if daily and current:
        from urllib.request import urlopen
        image_url = f"https://raw.githubusercontent.com/senruixiao15-hub/weekly-overview-images/main/daily-overview-{end}.png"
        with urlopen(image_url, timeout=20) as response:
            if response.read(8) != b"\x89PNG\r\n\x1a\n":
                raise ValueError("日报图片无效")
        parts.append(f"![当日已收录]({image_url})")
        reviewed = json.loads(SOCIAL.read_text()).get("daily_collection", {})
        if reviewed.get("day") == str(end) and reviewed.get("brief"):
            parts[2] = reviewed["lead"]
            parts.append(reviewed["brief"])
            return title, "\n\n".join(parts), [row["url"] for row in current if row["url"] in reviewed["brief"]]
    else:
        parts.append("  \n".join(table) + "  \n— 表示暂无已核实记录")
    for creator, label in [(True, "🤝 达人合作"), (False, "📱 官号动态")]:
        parts.append("#### " + label)
        brands = sorted({row["brand"] for row in current if row["kol"] == creator})
        if not brands:
            parts.append("本期暂未查到可确认的合作帖。" if creator else "本期暂未查到可核实的官号帖。")
        for brand in brands:
            group = [row for row in current if row["kol"] == creator and row["brand"] == brand]
            cases = [row for row in selected if row in group]
            heading = f"{len({row['account'].lower().lstrip('@') for row in group})}位达人 · {len(group)}条内容" if creator else f"{len(group)}条 Instagram 更新"
            parts.append(f"**{brand}｜{heading}**")
            for row in cases:
                topic = "@" + row["account"].lstrip("@") if creator else row["title"] or row["form"]
                detail = creator_story(row) if creator else row["text"] or ""
                if not creator and row.get("action"):
                    detail = detail.rstrip("。") + "。" + reader_action(row["action"])
                parts.append(f"• **{topic}** [Instagram 原帖]({row['url']}) {detail.rstrip('。')}。")
            if not cases:
                parts.append("已收录，详情见看板。")
    parts.extend(["#### 📢 Meta 在投广告", "本期未核实广告投放情况。"])
    parts.append("#### 💡 今日洞察" if daily else "#### 💡 本周洞察")
    idea = next((row["idea"] for row in selected if row["idea"]), "")
    parts.append(f"**51Talk 可以试试** {idea}。" if idea else "现有案例不足以判断内容效果。")
    parts.append("🔗 [打开拉美竞品看板](https://latam-kol-monitor.streamlit.app/)")
    return title, "\n\n".join(parts), [row["url"] for row in selected]


def report(kind, today, rows, seen=()):
    start,end = period(kind,today)
    prior,_ = period(kind,start)
    current = [row for row in rows if start <= row["day"] <= end]
    before = [row for row in rows if prior <= row["day"] < start]
    official = [row for row in current if not row["kol"]]
    creators = [row for row in current if row["kol"]]
    for row in current:
        row["priority"] = rank(row,rows)
    eligible = [row for row in current if re.search("[一-龥]",row["copy"]) and
                re.fullmatch(r"https://(?:www\.)?(?:instagram\.com/(?:[\w.]+/)?(?:reel|p|tv)/[\w-]+/?|youtube\.com/watch\?v=[\w-]+)",row["url"]) and
                (row["url"] not in seen or row.get("lift"))]
    if kind in ("daily", "weekly"):
        return bulletin(kind, start, end, current, eligible)
    cases = choose(eligible, 3)
    ideas = list(dict.fromkeys(row["idea"] for row in cases if row["idea"]))
    title = f"{rules.NAME}｜竞品{rules.TITLES[kind]}"
    dates = str(start) if start == end else f"{start} – {end}"
    parts = [f"### 🐣 {title}", f"📅 {dates} · 看板收录样本"]
    def section(index, *lines):
        if any(lines):
            parts.append("**"+rules.SECTIONS[kind][index]+"**")
            parts.extend(line for line in lines if line)
    old_kol = sum(row["kol"] for row in before)
    totals = f"官号{change(len(official),len(before)-old_kol)}，KOL合作{change(len(creators),old_kol)}"
    active = common(current,"brand",1)
    examples = [example(row,kind) for row in cases]
    if kind == "monthly":
        overview = totals + (f"。收录最多的是{active}。" if active else "。")
        overview += "环比仅反映收录量，上期不足3条不算增幅。"
        if kind == "weekly":
            section(0,overview)
            section(1,*examples)
            lessons = []
            if official:
                lessons.append(f"官号以{common(official,'brand',1)}为主，涉及{common(official,'topic') or '多种主题'}。")
            if any(row["topic"]=="教材优惠" for row in official) and any(row["topic"]=="报名优惠" for row in official):
                lessons.append("同样做促销，一家讲教材能省多少钱，另一家解释哪些套餐打折。家长可以直接判断自己能否享受优惠。")
            if creators:
                lessons.append(f"{len(set(row['account'] for row in creators))}位达人参与推广，切入点包括{common(creators,'topic') or '品牌介绍'}。")
            if any(row.get("lift") for row in current):
                lessons.append("同账号同形式出现异常增长，值得复盘开场。")
            section(2,*lessons)
            section(3,*["- "+idea+"。" for idea in ideas[:2]])
        else:
            views = [row for row in current if row["views"] is not None]
            medians = {}
            for brand in {row["brand"] for row in official}:
                values = [row["views"] for row in official if row["brand"] == brand and row["views"] is not None]
                if len(values) >= 3:
                    medians[brand] = median(values)
            top = max(medians,key=medians.get) if len(medians)>1 else None
            performance = (f"{len(views)}条有播放数据，其中{sum(row['views']>=1000000 for row in views)}条过百万。" if views else "播放数据缺失。")
            performance += f"官号播放中位数最高为{top}（{medians[top]:,.0f}）。" if top else "可比官号不足，暂无法比较播放中位数。"
            section(0,overview+performance)
            moves = []
            for brand,_ in Counter(row["brand"] for row in current).most_common(3):
                subset = [row for row in current if row["brand"] == brand]
                topics = common(subset,"topic")
                if topics:
                    channels = common([dict(channel="达人" if row["kol"] else "官号") for row in subset],"channel")
                    moves.append(f"**{brand}**｜{channels}，涉及{topics}。")
            section(1,*moves or ["品牌样本不足。"])
            social = f"官号在{len(set(row['day'] for row in official))}天内有更新，{common(official,'form')}。" if official else "官号样本不足。"
            promos = [row for row in official if re.search(rules.MAJOR,row["copy"],re.I)]
            if promos:
                social += f"{len(promos)}条重点活动内容集中在{min(row['day'] for row in promos):%m月%d日}至{max(row['day'] for row in promos):%m月%d日}。"
            if any("进度报告" in row["copy"] and "八折" in row["copy"] for row in official):
                social += "有品牌把学习进度报告和八折方案放在一起，既讲孩子上课后家长能看到什么，也讲报名门槛。"
            section(2,social)
            tiers = Counter()
            for actor in {row["account"]:row for row in creators}.values():
                fans = actor["followers"]
                if fans is not None:
                    tiers[next(label for size,label in [(1000000,"Mega"),(500000,"Macro"),(100000,"Micro"),(0,"Nano")] if fans>=size)] += 1
            mix = "、".join(f"{label} {num}人" for label,num in tiers.items())
            genres = common(creators,"genre")
            codes = sum("五折" in row["copy"] for row in creators)
            section(3,(f"合作涉及{len(set(row['account'] for row in creators))}位达人。"+(f"已知粉丝量的有{mix}。" if mix else "")+(f"{codes}条推广提到五折，值得关注达人如何从学习难题引出试听价格。" if codes else "")+
                       (f"类型以{genres}为主。" if genres else "达人类型记录不足。")+f"内容涉及{common(creators,'topic') or '品牌介绍'}。") if creators else "合作样本不足。")
            section(4,*examples or ["缺少可核实案例。"])
            actions = [f"**{label}**｜{idea}。" for label,idea in zip(("社媒","KOL"),ideas)]
            if ideas:
                actions.append(f"**Campaign**｜面向{rules.MARKET}，围绕「{next(row['topic'] for row in cases if row['idea'])}」征集家庭故事，引导预约{rules.PRODUCT}。")
            section(5,*actions or ["待补充案例后再制定计划。"])
    parts.append(f"🔗 [查看完整看板]({rules.DASHBOARD})")
    return title,"\n\n".join(parts),[row["url"] for row in cases]
