import json
import re
from pathlib import Path

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components
from us_hispanic_insights import write_history
from html import escape
from urllib.parse import urlsplit, parse_qs
import sqlite3


ROOT = Path(__file__).parent
MODASH_URL = "https://marketer.modash.io/discovery/instagram"
SOCIAL_DATA = ROOT / "latam_social.json"
if not SOCIAL_DATA.is_file():
    SOCIAL_DATA = ROOT / "data/latam_social.json"
DATA = json.loads(SOCIAL_DATA.read_text(encoding="utf-8"))

BRANDS = ["Open English", "Open English Junior", "Novakid", "Cambly", "Harmon Hall", "Preply"]
PROFILES = {
    "@openenglish": ("Open English", 997000),
    "@openenglishjunior": ("Open English Junior", 162000),
    "@novakid_latam": ("Novakid", 57000),
    "@camblyamericas": ("Cambly", 35000),
    "@harmonhallmx": ("Harmon Hall", 22000),
    "@preply": ("Preply", 638000),
}
PROFILE_DATE = "2026-12-18"
AS_OF = pd.Timestamp(DATA["as_of"])
NA = "N/A"
METRICS = ["播放量", "互动数", "评论", "播放互动率", "粉丝互动率"]
DAY = pd.Timedelta(days=1)

def kol_dashboard():
    path = ROOT / "latam-kol-monitor.html"
    return path if path.is_file() else ROOT / "outputs/latam-kol-monitor.html"



DIRECTIONS = [
    ("家庭与育儿", "亲子|育儿|家长|妈妈|家庭|孩子", "从家长熟悉的生活问题切入，让家长更容易判断课程是否适合孩子。", "用家庭日常串起孩子实际用英语的时刻", "中层", "收藏、家长提问"),
    ("课程与优惠", "优惠|试听|促销|折扣|报名|五折|折扣码", "把体验条件说清楚，方便用户判断下一步需要付出多少时间和费用。", "把试听条件和上课流程放在一起说明", "下层", "预约、到课率"),
    ("节日与联动", "圣诞|节日|联动|年度|Wrapped|黑五", "借用户已经关注的日历事件，给学习话题一个具体的时间背景。", "围绕当地节日安排双语家庭任务", "上层", "分享、非粉丝触达"),
    ("短剧与娱乐", "情景|短剧|笑话|玩笑|梗|歌曲|趣味|搞笑|俚语|试镜", "先让观众看懂一个笑点，再把话题引回语言使用场景。", "用双语沟通中的误会引出实用表达", "上层", "完播、分享"),
    ("语言教学", "词汇|问答|语法|口语|表达|语言|发音|英语教学|词义", "可直接使用的例句给观众提供了收藏或补充答案的理由。", "围绕上学和家庭沟通建立实用口语栏目", "中层", "收藏、有效评论"),
    ("课程体验", "教师|老师|上课|课程|体验|学员|对比", "具体的学习经历能帮助用户理解老师如何提供支持。", "通过学员经历说明教师反馈与学习进步", "中层", "主页访问、课程咨询"),
    ("生活与兴趣", "足球|生活|旅行|采访|美国|工作", "把学习需求放进具体场景，观众可以对照自己的经历。", "由本地达人分享真实的语言使用难题", "上层", "分享、有效评论"),
]
RULES = {item[0]: item[2:] for item in DIRECTIONS}


def identity(url):
    parts = urlsplit(url)
    return parse_qs(parts.query).get("v", [parts.path.rstrip("/").split("/")[-1]])[0]


def describe(row):
    topic = row.get("主题") or ""
    content = row.get("内容") or ""
    text = topic + content
    category = next((name for name, pattern, *_ in DIRECTIONS if re.search(pattern, text)), "其他")
    row["分类"] = category
    row["层级"] = RULES[category][2] if category in RULES else NA
    row["主题"] = topic or category
    row["内容"] = content or "暂缺可核实的内容简介。"
    row["亮点"] = RULES[category][0] if category in RULES else "常规内容"
    if re.search("短剧|试镜|情景", text):
        row["类型"] = row.get("类型") or "剧情短剧（Drama）"
    row["类型"] = row.get("类型") or category
    row["卖点"] = "、".join(dict.fromkeys(re.findall(
        "真人外教|真人老师|一对一|自由选老师|自选老师|随时随地|免费试听|个性化|游戏化|母语老师|直播课|首课五折|灵活排课", text))) or NA
    return row


@st.cache_data(show_spinner=False)
def load_posts(data, html, version):
    rows = []
    for entry in data["posts"] + data["grid_posts"]:
        brand, handle, date, market, kind, topic, summary, cta, url, *source = entry
        if handle not in PROFILES or PROFILES[handle][0] != brand:
            continue
        match = re.fullmatch(r"/(?:([^/]+)/)?(?:reel|p|tv)/([^/]+)/?", urlsplit(url).path)
        if not match or match[1] and match[1] != handle[1:]:
            continue
        code = identity(url)
        extra = data.get("metadata", {}).get(code, {})
        values = data["post_details"].get(code, [None] * 6)
        if handle == "@preply" and not (extra.get("spanish") or "西语" in (values[0] or topic or "") + market):
            continue
        rows.append(describe(dict(品牌=brand, 账号=handle, 日期=date, 市场=market, 形式=kind,
            主题=values[0] or topic, 内容=values[1] or summary, CTA=plain_action(values[2] or cta),
            原帖=url, 来源="社媒官号", 日期来源=source[0] if source else "原帖", 平台="Instagram",
            播放量=values[3], 点赞=values[4], 评论=values[5], 分享=extra.get("shares"),
            粉丝=PROFILES[handle][1], 更新=extra.get("observed_at", data["post_details_as_of"]),
            配文=extra.get("caption"), 翻译=extra.get("translation"), 封面=extra.get("cover"),
            引导原文=extra.get("cta"), 开场=extra.get("hook"), 编号=code)))
    for post in json.loads(re.search(r'<script id="seed" type="application/json">(.*?)</script>', html, re.S)[1]):
        if not post.get("published_at") or post["brand"] in {"51Talk", "Duolingo"}:
            continue
        url = post["post_url"]
        rows.append(describe(dict(品牌=post["brand"], 平台=post["platform"],
            账号="@"+post["creator"].lstrip("@").lower(), 日期=post["published_at"][:10],
            市场=post.get("market") or NA, 来源="达人合作", 原帖=url, 编号=identity(url),
            类型=post.get("creator_type"), 内容=post.get("content_summary"), CTA=post.get("cta_type") or NA,
            形式=post.get("content_format") or ("视频" if "youtu" in url or "/reel/" in url else NA),
            更新=post.get("observed_at"), 播放量=post.get("views"), 点赞=post.get("likes"),
            评论=post.get("comments"), 分享=post.get("shares"), 粉丝=post.get("creator_followers_approx"),
            数据源=post.get("source"), 受众美国=post.get("audience_us_pct"), 受众墨西哥=post.get("audience_mexico_pct"),
            配文=post.get("caption"), 封面=post.get("cover"), 主页=post.get("creator_url"))))
    frame = pd.DataFrame(rows)
    frame["日期"] = pd.to_datetime(frame["日期"], errors="coerce")
    frame = frame.dropna(subset=["日期"]).sort_values("更新", kind="stable", na_position="first")
    frame = frame.drop_duplicates(["来源", "平台", "编号"], keep="last").sort_values("日期", ascending=False)
    for field in ["点赞", "评论", "分享", "播放量", "粉丝"]:
        frame[field] = pd.to_numeric(frame[field], errors="coerce")
    frame["互动数"] = frame["点赞"] + frame["评论"]
    if frame["分享"].notna().all():
        frame["互动数"] += frame["分享"]
    frame["含已知分享"] = frame["点赞"] + frame["评论"] + frame["分享"].fillna(0)
    for field, base in [("播放互动率", "播放量"), ("粉丝互动率", "粉丝")]:
        frame[field] = frame["互动数"].div(frame[base].where(frame[base] > 0)) * 100
    return frame


def fmt(value, field=""):
    if pd.isna(value) or value == "":
        return NA
    if isinstance(value, str):
        return value
    return f"{value:.2f}%" if "率" in field else f"{value:,.0f}"


def link(url, label="查看原帖"):
    if not isinstance(url, str) or not url.startswith("https://"):
        return NA
    return f'<a href="{escape(url)}" target="_blank" rel="noopener">{label} ↗</a>'


def stats(row):
    return " · ".join(field + " " + fmt(row[field], field) for field in ["播放量", "点赞", "评论"] if pd.notna(row[field])) or "表现数据 N/A"


def table(headers, rows):
    if not rows:
        st.caption("所选范围内暂无收录。")
        return
    header = "".join(f"<th>{field}</th>" for field in headers)
    body = "".join("<tr>" + "".join(f'<td data-label="{name}">{cell}</td>' for name,cell in zip(headers,row)) + "</tr>" for row in rows)
    st.html(f'<div class="radar"><table><thead><tr>{header}</tr></thead><tbody>{body}</tbody></table></div>')


def interval(frame, start, end):
    return frame[frame.日期.between(start, end)]


def weeks(start, end):
    monday = start - start.weekday() * DAY
    result = {}
    while monday <= end:
        sunday = monday + 6 * DAY
        left, right = max(monday, start), min(sunday, end)
        label = f"{monday:%m/%d} – {sunday:%m/%d}"
        if (left, right) != (monday, sunday):
            label += f"（统计 {left:%m/%d} – {right:%m/%d}）"
        result[label] = left, right
        monday += 7 * DAY
    return result


@st.cache_data(show_spinner=False)
def findings(frame, previous, period, version):
    if frame.empty:
        return []
    ordered = frame.sort_values(["互动数", "播放量", "日期"], ascending=False)
    cases = [frame.iloc[0], ordered.iloc[0]]
    if frame.播放量.notna().any():
        cases.append(frame.loc[frame.播放量.idxmax()])
    promo = frame[frame.主题.str.contains("联动|促销|圣诞|年度|黑五|节日")]
    if len(promo):
        cases.append(promo.iloc[0])
    if frame.来源.nunique() > 1:
        cases.insert(1, frame[frame.来源 == "达人合作"].iloc[0])
    cases.extend(row for _, row in ordered.drop_duplicates("品牌").iterrows())
    cases.extend(row for _, row in ordered.iterrows())
    seen, cards = set(), []
    for row in cases:
        if row.原帖 in seen:
            continue
        seen.add(row.原帖)
        group = frame[frame.品牌 == row.品牌]
        before = previous[previous.品牌 == row.品牌]
        cluster = group[group.分类 == row.分类]
        headline = f"{row.品牌} · {row.主题}"
        if row.来源 == "达人合作":
            headline = f"{row.品牌} 与 {row.账号} 合作 · {row.类型}"
        if pd.notna(row.互动数) and row.互动数 == frame.互动数.max() and frame.互动数.count() > 1:
            headline += "，互动数居首"
        elif pd.notna(row.播放量) and row.播放量 == frame.播放量.max() and frame.播放量.count() > 1:
            headline += "，播放量居首"
        note = f"该品牌收录的 {len(group)} 条中，{len(cluster)} 条涉及{row.分类}。"
        if len(before) and row.分类 != "其他":
            note += f"前一周期同类内容为 {sum(before.分类 == row.分类)}/{len(before)} 条。"
        if row.分类 == "其他":
            note = f"本期收录该品牌 {len(group)} 条。"
        cards.append(dict(title=headline, body=row.内容, note=note, date=str(row.日期.date()), url=row.原帖, metrics=stats(row)))
        if len(cards) == 5:
            break
    return cards


def report(frame, previous, period):
    cards = findings(frame, previous, period, VERSION)
    if not cards:
        st.caption("这段时间暂无收录，无法判断品牌发帖情况。")
    for card in cards:
        st.html(f"""<div class="story"><b>{escape(card['title'])}</b><br>{escape(card['body'])}
        {escape(card['note'])}<br><small>{card['date']}　{card['metrics']}　{link(card['url'])}</small></div>""")
    if 0 < len(cards) < 3:
        st.caption(f"仅有 {len(cards)} 条可引用原帖，暂作案例观察。")
    return cards


def plain_action(action):
    if not action or action == NA or "未见明确" in action:
        return "配文没有明确要求观众做什么"
    if "未给出" in action:
        return "提到了优惠，但没说明怎么领"
    return {
        "回答是哪一个": "请观众选出自己认为正确的答案",
        "滑动查看": "请观众向左滑，继续看下一张图",
        "滑动轮播查看": "请观众滑动图片看完整内容",
        "点爱心，留意下一集": "希望观众点赞，继续关注下一集",
        "留言选牌，@其他妈妈对比结果": "请妈妈们留言说选了哪张牌，再邀请其他妈妈一起对答案",
        "评论「+」预约免费一对一试听": "想免费试听一对一课程，可以在评论区回复“+”",
        "留言答对几条，@朋友，关注账号": "请观众留言说答对了几题，邀请朋友来挑战，并关注账号",
        "留言补充词汇，关注账号": "请观众在评论区补充例词，并关注账号",
        "用 PURPLE20 领折扣，点主页链接预约免费试听": "用优惠码 PURPLE20 享受折扣，免费试听可在主页预约",
    }.get(action, action.replace("点主页链接", "点击账号主页的链接").replace("@朋友", "邀请朋友"))


def social_summary(frame):
    if frame.empty:
        st.caption("这段时间还没有收录帖子。")
        return
    picks = {}
    for field, label in [("播放量", "播放最多"), ("互动数", "点赞和评论合计最多"), ("评论", "评论最多")]:
        valid = frame.dropna(subset=[field])
        if valid.empty:
            continue
        index = valid[field].idxmax()
        if len(valid) > 1:
            picks.setdefault(index, []).append(label)
        else:
            picks.setdefault(index, []).append(f"仅这条有{field}数据")
    for index in frame.sort_values(["互动数", "播放量"], ascending=False).index:
        if len(picks) >= 3:
            break
        picks.setdefault(index, ["其他值得关注的内容"])
    st.caption(f"有播放量的帖子 {frame.播放量.count()} 条，点赞和评论都有记录的帖子 {frame.互动数.count()} 条。")
    for index, labels in picks.items():
        row = frame.loc[index]
        action = row.CTA if "没有明确要求" not in row.CTA else ""
        st.html(f"""<div class="story"><b>{'、'.join(labels)} · {escape(row.品牌)}</b><br>
            {escape(row.内容)} {escape(action)}{'。' if action else ''}
            <br><small>{row.日期:%m/%d}　{stats(row)}　{link(row.原帖)}</small></div>""")
    if len(frame) < 3:
        st.caption("收录样本较少，暂时只能看个别案例。")


def reports(frame, key):
    left, right = st.columns(2)
    with left.container(border=True):
        st.subheader("年度总结 · Annual Report" if ANNUAL else "月报 · Monthly Report")
        st.caption(f"{START:%Y/%m/%d} – {END:%Y/%m/%d}　·　收录 {len(frame)} 条")
        social_summary(frame)
    with right.container(border=True):
        st.subheader("周报 · Weekly Report")
        options = weeks(START, END)
        if not options:
            st.caption("所选时间尚无数据。")
            return
        latest = frame.日期.max() if len(frame) else END
        default = next(index for index, bounds in enumerate(options.values()) if bounds[0] <= latest <= bounds[1])
        chosen = st.selectbox("自然周", list(options), index=default, key=f"{key}-{PERIOD}-{latest}", label_visibility="collapsed")
        start, end = options[chosen]
        week = interval(frame, start, end)
        st.caption(f"周一至周日 · 本期收录 {len(week)} 条")
        social_summary(week)


def records(frame, key, ranked=False):
    if frame.empty:
        st.info("暂无符合条件的记录。")
        return
    if len(frame) > 10:
        page = st.selectbox("页码", range(1, (len(frame)+9)//10+1), key=key+PERIOD+str(len(frame)))
        frame = frame.iloc[(page-1)*10:page*10]
    rows = []
    for rank, (_, row) in enumerate(frame.iterrows(), 1):
        prefix = f"#{rank} · " if ranked else ""
        detail = "　".join(f"{name} {escape(fmt(row.get(name), name))}" for name in [
            "点赞", "评论", "分享", "含已知分享", "播放互动率", "粉丝互动率", "分类", "形式", "层级",
            "开场", "卖点", "引导原文", "CTA", "配文", "翻译", "日期来源", "数据源", "更新", "编号"])
        body = f'<div class="recap"><b>{escape(row.主题)}</b><br>{escape(row.内容)}</div>'
        if row.来源 == "达人合作":
            body += f"<details><summary>展开详情</summary>{detail}</details>"
        label = f"{prefix}{row.日期:%Y-%m-%d}<br><strong>{escape(row.品牌)}</strong><br>{row.来源} · {row.平台}<br>{escape(row.账号)}"
        if row.来源 == "达人合作":
            label += f"<br>{escape(row.类型)}"
        metrics = "<br>".join(field+" "+fmt(row[field],field) for field in ["播放量","互动数","播放互动率","点赞","评论"])
        rows.append([label, body, f'<div class="highlight">{row.亮点}</div>', metrics, escape(row.CTA), link(row.原帖)])
    table(["发布日期 / 品牌","内容","Highlight","表现","希望观众做什么","原帖"], rows)


def pick(frame, fields, key):
    for column, field in zip(st.columns(len(fields)), fields):
        choice = column.selectbox(field, ["全部", *sorted(frame[field].dropna().unique())], key=key+field)
        if choice != "全部":
            frame = frame[frame[field] == choice]
    return frame


def top(frame, field, count):
    return frame.dropna(subset=[field]).nlargest(count, field)


def performance(frame):
    st.subheader("竞品官号表现")
    summary = []
    for (brand, platform), group in frame.groupby(["品牌","平台"]):
        views, interactions = group.播放量, group.互动数
        summary.append([brand, platform, len(group), views.sum(min_count=1), views.mean(), views.median(),
                        interactions.sum(min_count=1), interactions.mean(), group.播放互动率.mean(),
                        group.粉丝互动率.mean(), f"{views.count()} / {interactions.count()} / {group.播放互动率.count()}"])
    names = ["品牌","平台","发帖数","总播放量","平均播放量","播放中位数","总互动数","平均互动数","平均播放互动率","平均粉丝互动率","有效样本 播放 / 互动 / 播放率"]
    table(names, [[fmt(value, field) for field,value in zip(names,row)] for row in summary])
    if not summary:
        return
    results = pd.DataFrame(summary, columns=names).set_index("品牌")
    for col, field, metric in zip(st.columns(3), ["总播放量","总互动数","平均播放互动率"], ["播放量","互动数","播放互动率"]):
        with col:
            st.markdown(f"**{field}**")
            st.caption(f"{PERIOD} · 有效 {frame[metric].count()} 条")
            series = results[field].dropna().sort_values(ascending=False)
            if series.empty:
                st.caption("暂无有效数据")
                continue
            st.bar_chart(series, color="#2864B7", height=210, horizontal=True)
            group = frame[frame.品牌 == series.index[0]]
            best = top(group, metric, 1).iloc[0]
            st.markdown(f"**{best.品牌}** 领先。单帖最高的是「{best.主题}」，{metric} {fmt(best[metric],metric)}。[查看原帖]({best.原帖})")
            if metric == "播放量" and group.播放量.count() >= 2 and series.iloc[0] > 0:
                st.caption(f"这条占品牌已知播放的 {best.播放量/series.iloc[0]:.0%}，单帖中位数 {fmt(group.播放量.median())}。")


def official():
    st.subheader("社媒周报与月报")
    directory = pd.DataFrame([dict(品牌=brand, 平台="Instagram", 账号=handle, 粉丝=followers)
                              for handle,(brand,followers) in PROFILES.items()])
    panel = st.container()
    filters = st.container()
    with filters:
        st.subheader("品牌监测概览")
        directory = pick(directory, ["品牌","平台"], "directory")
    history = SOCIAL_ALL[SOCIAL_ALL.账号.isin(directory.账号)]
    frame = interval(history, START, END)
    with panel:
        reports(frame, "social")
    table(["品牌","平台","官方账号","主页","粉丝约数","账号收录","品牌合计","主页核对"], [
        [row.品牌,row.平台,row.账号,link("https://www.instagram.com/"+row.账号[1:]+"/","查看账号"),
         fmt(row.粉丝),sum(frame.账号 == row.账号),sum(frame.品牌 == row.品牌),PROFILE_DATE]
        for row in directory.itertuples()])
    st.caption("0 表示本期未收录。Preply 全球号只纳入明确涉及西语的帖子。Cambly 美洲号的历史记录停在 2023 年。")
    st.subheader("具体发帖")
    frame = pick(frame, ["分类","形式","层级"], "details")
    search, sort = st.columns([2,1])
    query = search.text_input("搜索账号、主题或内容")
    if query:
        frame = frame[frame[["账号","主题","内容","CTA"]].agg(" ".join,axis=1).str.contains(query,regex=False,case=False)]
    order = sort.selectbox("降序排列", ["发布日期", *METRICS])
    frame = frame.sort_values("日期" if order=="发布日期" else order, ascending=False)
    st.caption(f"收录 {len(frame)} 条 · 内容依据配文和公开记录整理。下方官号表现沿用这些筛选条件。")
    records(frame, "social-page")
    st.download_button("导出 CSV", frame.rename(columns={"日期":"发布日期"}).to_csv(index=False,na_rep=NA).encode("utf-8-sig"), f"social-{PERIOD}.csv")
    performance(frame)
    st.subheader("数据更新")
    st.caption("每周一核查公开来源。主页粉丝数为核对日约数，历史帖子按同一粉丝快照计算。")
    if st.button("重新读取数据并生成报告"):
        load_posts.clear()
        findings.clear()
        st.rerun()
    st.link_button("打开 Modash 查询官号", MODASH_URL)
    with st.expander("Modash 官号数据"):
        st.caption("2026-12-16 核对 · 以下是 Modash 账号报告中的 Reels 指标，使用报告自己的样本和口径。")
        modash = pd.DataFrame([
            ["@openenglish", 19563, 0.0, 15],
            ["@efenglishlive_espanol", 1492, 0.02, 1],
            ["@camblyamericas", 1102, 0.03, None],
        ], columns=["账号", "平均播放量", "互动率（报告显示）", "平均评论"])
        st.dataframe(
            modash[modash["账号"].isin(directory["账号"])], hide_index=True,
            column_config={"互动率（报告显示）": st.column_config.NumberColumn(format="%.2f%%", step=0.01)},
        )


def common(frame, field, count=2):
    counts = frame[field].dropna().value_counts()
    return "、".join(counts.drop(NA,errors="ignore").head(count).index) or NA


def overview():
    for index, (title, value) in enumerate([
        ("社媒监测品牌",len(BRANDS)), ("社媒发帖",len(SOCIAL)), ("合作达人",len(KOL.drop_duplicates(["平台","账号"]))),
        ("合作帖",len(KOL)), ("社媒播放量",fmt(SOCIAL.播放量.sum(min_count=1))), ("达人播放量",fmt(KOL.播放量.sum(min_count=1))),
        ("已知互动数",fmt(CURRENT.互动数.sum(min_count=1))), ("社媒更新", DATA["as_of"])]):
        if index % 4 == 0:
            cols = st.columns(4)
        cols[index % 4].metric(title, value)
    st.caption(f"播放量有效样本 · 社媒 {SOCIAL.播放量.count()}，达人 {KOL.播放量.count()}。互动有效 {CURRENT.互动数.count()} 条。社媒监测 {len(BRANDS)} 家，达人历史台账包含已停止监测的品牌。")
    st.subheader("近期核心发现" if not ANNUAL else "年度核心发现")
    report(CURRENT, interval(ALL, START-pd.DateOffset(months=12 if ANNUAL else 1), START-DAY), PERIOD)
    st.subheader("近期品牌重点")
    brands = list(dict.fromkeys(BRANDS + list(KOL.品牌.unique())))
    comparison = []
    for brand, tab in zip(brands, st.tabs(brands)):
        social = SOCIAL[SOCIAL.品牌 == brand]
        creators = KOL[KOL.品牌 == brand]
        combined = CURRENT[CURRENT.品牌 == brand]
        with tab:
            st.markdown("**社媒营销重点**")
            for _, row in social.drop_duplicates("分类").head(4).iterrows():
                st.markdown(f"**{row.主题}** · {row.形式}。{row.内容} [查看原帖]({row.原帖})")
            if social.empty:
                st.caption("本期未收录该品牌的官号内容。")
            st.markdown("**KOL 营销重点**")
            if creators.empty:
                st.caption("本期暂未发现可引用的合作帖。")
            else:
                st.write(f"收录 {len(creators.drop_duplicates(['平台','账号']))} 位达人，内容涉及{common(creators,'类型')}。")
                for _, row in creators.drop_duplicates("账号").head(3).iterrows():
                    st.markdown(f"{row.账号} · {row.内容} [查看原帖]({row.原帖})")
            if len(combined):
                best = combined.sort_values(["互动数","播放量"],ascending=False).iloc[0]
                st.html(f'<div class="highlight"><b>Highlight · {escape(best.主题)}</b>　{best.亮点} {stats(best)}　{link(best.原帖)}</div>')
        comparison.append([brand,common(social,"主题"),common(creators,"类型"),common(combined,"卖点"),common(combined,"CTA",1),common(combined,"亮点",1)])
    st.subheader("品牌横向对照")
    table(["品牌","社媒内容重点","达人合作重点","核心卖点","主要 CTA","营销亮点"],comparison)
    st.subheader("近期动态")
    source = st.radio("来源",["全部","达人合作","社媒官号"],horizontal=True)
    feed = CURRENT if source=="全部" else CURRENT[CURRENT.来源==source]
    if len(feed) and st.toggle("仅看最近 7 天",value=True):
        last = feed.日期.max()
        feed = interval(feed,last-6*DAY,last)
        st.caption(f"{last-6*DAY:%Y-%m-%d} 至 {last:%Y-%m-%d}")
    records(feed,"recent")


def directions(frame):
    rows = []
    for category in frame.分类.value_counts().index:
        if category not in RULES:
            continue
        group = frame[frame.分类 == category]
        case = group.sort_values(["互动数","播放量"], ascending=False).iloc[0]
        reason, idea, stage, metric = RULES[category]
        rows.append((case, len(group), reason, idea, stage, metric))
    return rows


def insights():
    st.subheader("达人视频 TOP 5")
    metric = st.radio("排序指标", [name for name in METRICS if name != "评论"], horizontal=True)
    videos = KOL[KOL.形式.str.contains("视频|Reel|video|Short",case=False) | KOL.播放量.notna()]
    leaders = top(videos,metric,5)
    records(leaders,"video",True)
    if len(leaders):
        st.info(f"榜内 {len(leaders)} 条以{common(leaders,'类型')}为主。{leaders.iloc[0].亮点} 播放和互动只能反映内容表现。")
    else:
        st.caption("缺少可排名的视频指标，以下保留内容参考。")
    st.subheader("近期建议关注的达人")
    candidates = KOL[KOL.分类.isin(RULES)].copy()
    candidates["相关"] = candidates.分类.isin(["家庭与育儿","语言教学","生活与兴趣"]).astype(int) + candidates.市场.isin(["美国西语裔","墨西哥"]).astype(int)
    choices = candidates.sort_values(["相关","互动数","播放量"],ascending=False).drop_duplicates(["平台","账号"]).head(5)
    rows = []
    for _, row in choices.iterrows():
        home = "https://www.instagram.com/"+row.账号[1:]+"/" if row.平台=="Instagram" else row.主页
        audience = f"美国 {fmt(row.受众美国)} · 墨西哥 {fmt(row.受众墨西哥)}" if any(pd.notna(value) and value != "" for value in [row.受众美国,row.受众墨西哥]) else "受众待核验"
        rows.append([row.账号+"<br>"+link(home,"查看账号"),row.市场+"<br>"+audience,row.类型,fmt(row.粉丝),
                     RULES[row.分类][1],escape(row.内容)+row.亮点,link(row.原帖)])
    table(["达人","市场","内容类型","粉丝","关注方向","推荐原因","案例"],rows)
    st.caption("优先参考家庭、语言学习和本地生活案例。达人方向依据合作内容推测，受众占比需另行核实。")
    st.subheader("社媒内容洞察")
    social = directions(SOCIAL)
    for case, size, reason, idea, stage, metric in social[:6]:
        with st.container(border=True):
            st.markdown(f"**{case.分类} · {size} 条{' · 案例观察' if size==1 else ''}**　{case.品牌} · {case.日期:%m/%d}")
            st.write(case.内容)
            st.markdown(f"**值得关注**　{reason}　{stats(case)}　[查看原帖]({case.原帖})")
    if not social:
        st.caption("没有足够的社媒内容可供分析。")
    st.subheader("51Talk 可以测试的方向")
    for label, cases in [("社媒",social),("KOL",directions(KOL))]:
        st.markdown(f"**{label}**")
        actions = []
        for case,size,reason,idea,stage,metric in cases[:5]:
            action = idea if label=="社媒" else f"优先考察{case.类型}达人，{idea}"
            actions.append([stage,case.分类,reason,case.品牌+"<br>"+link(case.原帖),action,metric,"优先研究" if size>=3 else "初步观察"])
        table(["层级","方向","依据","参考","51Talk 可以怎么做","验证指标","优先级"],actions)
    if st.button("重新生成洞察"):
        findings.clear()
        st.rerun()
    with st.expander("历史洞察"):
        try:
            history = write_history(ROOT/"data/us_hispanic_insight_history.sqlite3",
                                    [("综合",str(START.date()),str(END.date()),findings(CURRENT,ALL.iloc[:0],PERIOD,VERSION))])
            for label,start,end,payload,saved in history[:20]:
                st.write(f"{label} · {start} – {end} · {saved}")
                st.json(json.loads(payload),expanded=False)
        except (sqlite3.Error,OSError):
            st.caption("本次未能保存历史版本。")


def creators():
    KOL_YEAR_START = (AS_OF - pd.DateOffset(years=1) + DAY).date().isoformat()
    RECENT_END = AS_OF.date().isoformat()
    st.title("KOL 合作")
    dashboard = kol_dashboard()
    if dashboard.parent != ROOT:
        st.caption("当前预览使用已同步的 KOL 台账。")
    html = dashboard.read_text(encoding="utf-8")
    html = html.replace(
        'id="year-filter" class="control">',
        f'id="year-filter" class="control"><option value="rolling-year" selected>近一年</option>',
        1,
    ).replace(
        '(!yearFilter.value || (yearFilter.value === "unknown"',
        f'(!yearFilter.value || (yearFilter.value === "rolling-year" && '
        f'row.published_at >= "{KOL_YEAR_START}" && row.published_at <= "{RECENT_END}") || '
        '(yearFilter.value === "unknown"',
        1,
    ).replace('yearFilter.value = "2026";', 'yearFilter.value = "rolling-year";', 1)
    html = html.replace("</head>", """<style>
        :root{--paper:#f4f7fb;--line:#e2e8f0;--accent:#2864b7;--ink:#24364b;
              --muted:#64748b;--soft:#eaf2fc;--navy:#173b70;--yellow:#ffd43b}
        .wrap{width:min(1420px,calc(100% - 36px))}
        header{background:var(--navy);color:white;border-radius:12px 12px 0 0}
        .top{border-color:#42618e}.top strong{color:var(--yellow)}
        .top span,.top a,.hero p{color:#d6e7ff}.scope span{border-color:#7493bc}
        nav a,h2,h3,.tag,.stat span,td strong{color:var(--navy)}
        nav a:hover{color:var(--accent);text-decoration-color:var(--yellow)}
        th{background:var(--soft);color:var(--navy)}
        tbody tr:nth-child(even),.empty{background:#f8faff}
        .notice{background:#fff8df;color:#785311;border-color:var(--yellow)}
        .control{border-color:#cbd8e9}.bar{background:var(--accent)}
        :focus-visible,.file-label:focus-within{outline-color:var(--accent)!important}
        #kol-chart [role="img"]{background:var(--soft)!important}
        #kol-chart span[style*="#174e3b"]{background:var(--navy)!important}
        #kol-chart span[style*="#28866b"]{background:var(--accent)!important}
        #kol-chart span[style*="#567ab2"]{background:#9dc6fb!important;color:var(--navy)!important}
        #kol-chart span[style*="#a46b29"]{background:var(--yellow)!important;color:var(--navy)!important}
        .top{min-height:42px}.hero{padding:20px 0}.hero h1{font-size:clamp(25px,3vw,36px)}
        nav .wrap{gap:20px}.panel{border-radius:12px}main{padding-top:18px}
    </style></head>""", 1)
    components.html(html, height=1000, scrolling=True)


STYLE = """
<style>
.stApp{background:#f4f7fb;color:#24364b}
[data-testid=stMainBlockContainer]{max-width:1480px;padding:3.8rem 3.5% 4rem}
.mast{background:#173b70;color:white;display:flex;align-items:center;gap:16px;padding:16px 20px;border-radius:12px;font-size:19px}
.mast strong{color:#173b70;background:#ffd43b;border-radius:7px;padding:14px 10px}
.mast small{display:block;color:#d6e7ff;font-size:12px}
h1,h2,h3,.story b,.radar b,[data-testid=stMetricValue]{color:#173b70!important}
h1{font-size:1.65rem!important}h3{font-size:1.14rem!important}
[data-testid=stMetric],[data-testid=stVerticalBlockBorderWrapper],.story,.radar,[data-testid=stTabs]{
background:white;border:1px solid #e2e8f0;border-radius:12px;padding:15px}
[data-testid=stMetricValue]{font-size:1.5rem}
.story{line-height:1.7;font-size:14px}.story small{color:#64748b}
.radar{padding:0;overflow:hidden}.radar table{width:100%;font-size:13px;line-height:1.6;border-collapse:collapse}
.radar th,.radar td{padding:12px 9px;border:0;border-bottom:1px solid #e2e8f0;vertical-align:top;overflow-wrap:anywhere}
.radar th{background:#eaf2fc;color:#173b70;text-align:left}.radar tr:nth-child(even){background:#f8faff}
.radar td:has(.recap){width:33%}.radar td:has(.highlight){width:21%}
.radar strong{color:#173b70;background:#eaf2fc;padding:2px 4px;border-radius:4px}
.highlight{background:#fff8df;color:#785311;padding:10px;border-radius:7px}
.radar a,.story a,.radar summary{color:#2864b7;cursor:pointer;text-decoration:none}
button[role=tab][aria-selected=true]{background:#173b70;color:white;border-radius:6px;padding:6px 10px}
[data-baseweb=tab-highlight]{background:#ffd43b}
@media(max-width:850px){.radar thead{display:none}.radar td,.radar tr{display:block;width:100%!important}.radar td:before{content:attr(data-label);font-weight:bold;margin-right:8px}}
</style>"""


def run_dashboard(kol_home=False):
    global START, END, ALL, SOCIAL_ALL, KOL_ALL, CURRENT, SOCIAL, KOL, ANNUAL, PERIOD, VERSION
    st.set_page_config(page_title="51Talk · 拉美竞品监测", layout="wide", initial_sidebar_state="expanded")
    st.markdown(STYLE,unsafe_allow_html=True)
    st.html('<div class="mast"><strong>51Talk</strong><div>LATAM Marketing Radar<small>Competitor Intelligence Dashboard</small></div></div>')
    pages = [st.Page(overview,title="总览",default=True),st.Page(official,title="社媒",url_path="official"),
             st.Page(creators,title="KOL",url_path="creators"),st.Page(insights,title="洞察",url_path="insights")]
    selected = st.navigation(pages, position="sidebar")
    if selected.title == "KOL":
        selected.run()
        return
    now = pd.Timestamp.now(tz="Asia/Shanghai")
    title,year,month = st.columns([5,1.4,1.5])
    title.title(selected.title)
    years = sorted({now.year, AS_OF.year, *(int(row[2][:4]) for row in DATA["posts"]+DATA["grid_posts"])},reverse=True)
    chosen = year.selectbox("年份",years,index=years.index(now.year),key="year",label_visibility="collapsed")
    index = month.selectbox("统计周期",range(13),index=now.month,format_func=lambda value: f"{value}月" if value else "全年",key="month",label_visibility="collapsed")
    ANNUAL = index==0
    START = pd.Timestamp(chosen,index or 1,1)
    PERIOD = f"{chosen}年"+("全年" if ANNUAL else f"{index}月")
    html = kol_dashboard().read_text(encoding="utf-8")
    VERSION = (SOCIAL_DATA.stat().st_mtime_ns,kol_dashboard().stat().st_mtime_ns)
    ALL = load_posts(DATA,html,VERSION)
    SOCIAL_ALL = ALL[ALL.来源=="社媒官号"]
    KOL_ALL = ALL[ALL.来源=="达人合作"]
    END = min(START+pd.DateOffset(months=12 if ANNUAL else 1)-DAY, max(AS_OF,ALL.日期.max()))
    CURRENT = interval(ALL,START,END)
    SOCIAL = interval(SOCIAL_ALL,START,END)
    KOL = interval(KOL_ALL,START,END)
    st.caption(f"{PERIOD} · 按发布日期统计　社媒快照 {DATA['as_of']} · 达人最近采集 {KOL_ALL.更新.max()}　互动按赞和评论计算，分享缺失时单列。互动率按单帖取平均。")
    selected.run()


if __name__ == "__main__":
    run_dashboard()
