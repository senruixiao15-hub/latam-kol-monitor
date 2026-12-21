"""Weekly editorial rules for the DingTalk Markdown channel."""
import re
from collections import Counter, defaultdict
from urllib.parse import urlsplit

import intel_rules as rules

NAMES = {"Novakid": "Novakid LATAM", "Cambly": "Cambly Americas"}
SECTIONS = rules.SECTIONS["weekly"]
ANGLES = [
    ("饭后闲聊|亲家", "饭桌上的英语", "讲西语里常见、英语里却很难直译的说法"),
    ("两代人|口头禅|代沟", "两代人的口头禅", "对比两代人表达同一种感受的方式"),
    ("童年|小时候|海报", "童年回忆", "用童年回忆邀请家长聊自己的经历"),
    ("赢礼物|抽奖|有奖", "有奖挑战", "让家长和孩子一起参加挑战"),
    ("圣诞老人|呼叫", "评论区互动", "邀请观众参与故事"),
    ("开玩笑|调侃|搞笑", "趣味短片", "用幽默的方式聊学英语"),
    ("圣诞|过节|假期", "节日故事", "围绕节日讲故事"),
    ("街头|路人", "街头挑战", "让路人现场答题"),
    ("试听|预约|五折|优惠", "课程体验", "介绍上课方式和报名条件"),
    ("口语|聊天|说法|接不上话|表达|开口|英语怎么说", "日常口语", "教大家日常聊天时怎么接话"),
    ("猜|答题|选择题|测验", "互动问答", "让观众边看边答题"),
    ("课堂|老师|外教", "课堂体验", "介绍老师和上课方式"),
]
TESTS = [
    ("两代人|口头禅", "上层｜吸引新用户", "让爸妈和孩子分别用英语吐槽同一件尴尬事，请观众猜哪一句是孩子教给爸妈的。"),
    ("西语|两种语言", "上层｜吸引新用户", "请双语家庭演一段把西语习惯说法直接换成英语后闹出的笑话，让观众留言纠正。"),
    ("姜饼人|找一找|找出", "中层｜建立信任", "让外教用英语提示姜饼人藏在哪儿，保留孩子先听懂方位、再自己说出完整句子的过程。"),
    ("课堂|发音|口语|短语", "中层｜建立信任", "保留孩子第一次回答、外教提示和孩子第二次回答的原声，让家长听出具体变化。"),
    ("挑选|选老师|口音", "下层｜CTA", "在选老师的内容结尾放免费一对一试听入口，请家长预约时写下孩子最想练的发音。"),
    ("评论|留言|预约|试听", "下层｜CTA", "请家长留言孩子最想练的生活场景，再用对应的课堂示例回复，附免费试听入口。"),
]


def partnership(evidence):
    for clause in re.split(r"[。；，\n]", evidence):
        if re.search("未核实|未确认|非广告|未见|无法确认|疑似|无明确|待核验|未披露|没有", clause):
            continue
        if re.search(r"赞助方|付费合作|#ad\b|paid partnership|#publicidad|佣金链接|专属优惠码|品牌共创|共创账号|商业合作|赞助标识", clause, re.I):
            return True
    return False


def post_id(url):
    parts = urlsplit(url)
    if parts.scheme != "https":
        return None
    host = parts.netloc.removeprefix("www.")
    if host == "instagram.com" and re.fullmatch(r"/(?:(?:[\w.]+/)?(?:p|reel|tv)|stories/[\w.]+)/[\w-]+/?", parts.path):
        return host, parts.path.rstrip("/").split("/")[-1]
    if host == "youtube.com" and re.fullmatch(r"v=[\w-]+", parts.query):
        return host, parts.query
    return None


def describe(row):
    story = " ".join((row.get("text") or "").split()).rstrip("。")
    action = (row.get("action") or "").strip().rstrip("。")
    if not re.search("[一-龥]", story) or re.search("未交代|未列出|没有列出|无法判断|信息不足", story):
        return ""
    if not re.search("[一-龥]", action) or re.search("未明确|未见|不明|待核", action):
        action = ""
    story = story.removesuffix("。品牌请观众一起呼叫圣诞老人")
    story = story.removeprefix("帖子对比了不同年龄段的英语口头禅。比如")
    story = story.replace("，教大家把意思讲明白", "")
    story = story.replace("传达人人都可以学英语的想法", "说谁都能学英语")
    story = story.replace("请路人挑战英语题，也让观众对照自己的水平", "让路人在街头现场答英语题")
    if action and action not in story and not re.search(r"(五折|预约试听|优惠码|折扣码)", story):
        if action == "留言补充词汇，关注账号":
            action = "留言补充其他例子，再关注账号"
        elif action == "收藏、关注，留言自己会怎么说":
            action = "留言说说自己会用哪句，也可以收藏、关注"
        elif action == "留言分享并关注续集":
            action = "邀请大家留言分享，接着追下一集"
        prefix = "" if action.startswith(("请", "想", "在评论区", "邀请")) else "请大家"
        story += ("，" if "。" in story else "。") + prefix + action
    if len(story) > 130 or story.count("。") > 1:
        return ""
    return story + "。"


def candidates(rows, seen):
    excluded = {post_id(url) for url in seen}
    stories = {}
    selected = []
    for row in sorted(rows, key=lambda item: item["day"]):
        if post_id(row["url"]) in excluded:
            continue
        detail = describe(row)
        if not detail:
            continue
        angle, focus = next(((label, theme) for pattern, label, theme in ANGLES
                             if re.search(pattern, row["copy"])), (row.get("topic"), ""))
        if not row["kol"] and not focus and angle in (None, "其他"):
            continue
        case = dict(row, detail=detail, angle=angle, focus=focus, links=[row["url"]])
        if row["kol"] and re.search("story|stories|限时动态", row["form"], re.I):
            key = row["brand"], row["account"]
            previous = stories.get(key)
            if previous and (row["day"] - previous["last"]).days <= 1:
                previous["last"] = row["day"]
                previous["links"].append(row["url"])
                first = previous["detail"].split("。")[0]
                last = detail.rstrip("。").split("。")[-1]
                if last not in previous["detail"]:
                    previous["detail"] = first + "。" + last + "。"
                continue
            case["last"] = row["day"]
            stories[key] = case
        selected.append(case)
    return selected


def shortlist(pool, limit):
    result = []
    while pool and len(result) < limit:
        def score(row):
            count = sum(old["brand"] == row["brand"] for old in result)
            creative = bool(re.search("两代人|童年|小时候|饭后闲聊|礼物|圣诞老人|太空|挑战|联名|口音|试听", row["copy"]))
            response = bool(re.search("留言|标记|评论|预约|五折|报名", row["detail"]))
            specific = bool(re.search("两代人|饭后闲聊|赢礼物|圣诞老人|太空|口音", row["copy"]))
            return (creative + response, -count, specific, bool(row.get("action")), row["day"])
        pick = max(pool, key=score)
        result.append(pick)
        pool = [other for other in pool if other["detail"] != pick["detail"] and
                (other["brand"] != pick["brand"] or
                 (other["account"] != pick["account"] if pick["kol"] else other["angle"] != pick["angle"]))]
    return result


def grouped(rows):
    groups = defaultdict(list)
    for row in rows:
        groups[row["brand"]].append(row)
    return groups


def findings(official, creators):
    points = []
    for brand, posts in grouped(official).items():
        copy = " ".join(row["copy"] for row in posts)
        if "圣诞老人" in copy and "姜饼人" in copy and "评论" in " ".join(row["detail"] for row in posts):
            points.append(f"{brand} 把圣诞故事变成亲子游戏，家长和孩子可以边看边玩，还能在评论区答题")
        elif "两代人" in copy and "西语" in copy:
            points.append(f"{brand} 从两代人的口头禅和西语家庭的饭桌聊天入手，教大家说更自然的英语")
    if not points and official:
        themes = Counter(row["angle"] for row in official if row["angle"])
        if themes:
            points.append("本周值得关注的内容有" + "和".join(key for key, _ in themes.most_common(2)))
    if len(points) < 2 and creators:
        case = creators[0]
        if "发音" in case["detail"] and "挑选" in case["detail"]:
            points.append(case["brand"] + " 的达人先教发音，再介绍怎么选老师")
        elif not points:
            points.append("本周可核实的达人内容来自" + "、".join(grouped(creators)))
    return "。".join(points[:2]) + "。" if points else "看板中的可核实信息不足，暂时无法判断本周的营销重点。"


def compose(start, end, zone, totals, creators, official):
    title = rules.NAME + "｜竞品周报"
    finish = end.strftime("%m.%d" if start.year == end.year else "%Y.%m.%d")
    parts = [f"🌎 **{title}**", f"{start:%Y.%m.%d}–{finish} · 周一至周日 · 北京时间（{zone}）",
             f"**{SECTIONS[0]}**", "**" + findings(official, creators) + "**", f"**{SECTIONS[1]}**"]
    for brand, cases in grouped(creators).items():
        posts = totals[brand]
        parts.append(f"**{brand}**｜{len({row['account'] for row in posts})} 位达人 · {len(posts)} 条内容")
        for case in cases:
            note = "连续 Story · " if len(case["links"]) > 1 else ""
            parts.append(f"• [@{case['account']}]({case['url']})｜{note}{case['detail']}")
    if not creators:
        parts.append("本周可核实的达人案例不足，无法据此判断实际合作量。")
    elif any("未知" in (row.get("market") or "") for row in creators):
        parts.append("以上仅统计看板已核实的合作，尚未确认美国西语裔受众占比。")
    parts.append(f"**{SECTIONS[2]}**")
    for brand, cases in grouped(official).items():
        focus = "，也".join(row["focus"] for row in cases[:2] if row["focus"])
        parts.append(f"**{brand}**｜{focus or cases[0]['angle']}。")
        for case in cases:
            parts.append(f"• {case['angle']}｜{case['detail']} [原帖]({case['url']})")
    if not official:
        parts.append("暂缺内容和来源都清楚的官号案例。")
    context = " ".join(row["detail"] for row in official + creators)
    ideas = {}
    for pattern, stage, idea in TESTS:
        if stage not in ideas and re.search(pattern, context):
            ideas[stage] = idea
    parts.append(f"**{SECTIONS[3]}**")
    parts.extend(f"• **{stage}**｜{idea}" for stage, idea in ideas.items())
    if not ideas:
        parts.append("本周案例不足，暂不提出测试建议。")
    parts.append("🔗 [打开LATAM竞品监测看板](https://latam-kol-monitor.streamlit.app/)")
    return title, "\n\n".join(parts)


def weekly_rows(start, end, rows):
    unique = {}
    for row in rows:
        key = post_id(row["url"])
        if not key or not start <= row["day"] <= end:
            continue
        if row["kol"] and not partnership(row.get("evidence", "")):
            continue
        account = row["account"].strip().lstrip("@").casefold()
        brand = NAMES.get(row["brand"], row["brand"])
        if account and (key not in unique or row["kol"]):
            unique[key] = dict(row, account=account, brand=brand)
    return list(unique.values())


def render(start, end, rows, seen, zone):
    current = weekly_rows(start, end, rows)
    totals = grouped(row for row in current if row["kol"])
    pool = candidates(current, seen)
    creators = shortlist([row for row in pool if row["kol"]], 5)
    official = shortlist([row for row in pool if not row["kol"]], 6)
    while True:
        title, body = compose(start, end, zone, totals, creators, official)
        if len(re.findall("[一-龥]", body)) <= 900 and len(body.encode()) < 18000:
            break
        if len(official) > 4 or len(official) > len(creators):
            official.pop()
        elif creators:
            creators.pop()
        else:
            break
    return title, body, [link for row in creators + official for link in row["links"]]
