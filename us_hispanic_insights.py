"""Decision views for the U.S. Hispanic market."""
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from urllib.parse import urlsplit

import pandas as pd
import streamlit as st

LANGUAGE_SOURCE = "https://www.pewresearch.org/race-and-ethnicity/2023/09/20/latinos-views-of-and-experiences-with-the-spanish-language/"
PLATFORM_SOURCE = "https://www.pewresearch.org/internet/fact-sheet/social-media/"
US_MARKET = "美国西语裔"
MISSING_TARGETING = "当前台账未记录足够的美国西语裔定向证据。"


def references(frame):
    links = []
    for position, url in enumerate(frame["原帖"].dropna().drop_duplicates().head(3), 1):
        parsed = urlsplit(url)
        if parsed.scheme in {"http", "https"} and parsed.netloc:
            links.append(f"[原帖 {position}]({url})")
    return " · ".join(links)


def cta_group(series):
    text = series.fillna("")
    result = pd.Series("其他或未核实", index=series.index)
    for label, pattern in [
        ("站内互动", r"关注|点赞|收藏|分享|留言|评论"),
        ("主页或外链", r"主页|链接|简介"),
        ("优惠", r"优惠|折扣|折|优惠码"),
        ("试听", r"试听|试课"),
        ("评论关键词", r"评论.{0,5}(?:[A-Z]{2,}|[+＋])"),
    ]:
        result = result.mask(text.str.contains(pattern, regex=True), label)
    return result


def insight_cards(social, kol, start, end):
    cards = []
    window = f"{start} 至 {end}"
    for label, frame in [("官号", social), ("达人", kol)]:
        if frame.empty:
            continue
        counts = frame.groupby("品牌").size().sort_values(ascending=False)
        leaders = counts[counts.eq(counts.iloc[0])].index
        brand = "、".join(leaders)
        sample = frame[frame["品牌"].isin(leaders)]
        measured = frame["播放量"].notna().sum()
        cards.append({
            "finding": f"{label}样本中，{brand} 的可见记录最多",
            "evidence": f"{window} · {len(frame)} 条、{len(counts)} 家品牌。{brand} 各有 {counts.iloc[0]} 条。播放数据 {measured}/{len(frame)}。{references(sample)}",
            "why": "这可能反映该品牌的内容节奏，也可能受账号覆盖和披露方式影响。",
            "learning": "可优先拆解有重复出现的表达，品牌收录量只能作为观察线索。",
            "strategy": "按同等的账号和日期范围复核内容节奏，单独记录定位、卖点和承接路径。",
            "confidence": "初步观察",
        })
        ctas = cta_group(frame["行动引导"])
        known = frame.assign(CTA=ctas)[ctas.ne("其他或未核实")]
        if len(known) >= 2:
            counts = known["CTA"].value_counts()
            if counts.iloc[0] >= 2 and (len(counts) == 1 or counts.iloc[0] > counts.iloc[1]):
                leading = counts.index[0]
                cards.append({
                    "finding": f"{label}样本反复使用「{leading}」承接",
                    "evidence": f"{window} · {len(known)} 条有可归类 CTA，其中 {counts.iloc[0]} 条属于「{leading}」。{references(known[known['CTA'].eq(leading)])}",
                    "why": "重复使用可能是为了让用户理解下一步。现有台账没有点击或预约数据。",
                    "learning": "把内容任务和承接任务分开评估，记录从内容到咨询或试听的每一步。",
                    "strategy": "先确保社媒主页、私信和预约入口的语言与预期一致，再决定何时扩大导流。",
                    "confidence": "初步观察",
                })
    cards.append({
        "finding": "美国西语裔家庭需要可选择的沟通语言",
        "evidence": f"2023-09-20 发布，3,029 名美国拉丁裔成年人。63% 至少有时使用 Spanglish，双语人群为 77%。[Pew 研究]({LANGUAGE_SOURCE})",
        "why": "研究记录的是自报语言实践。对课程沟通的影响仍需用家长反馈验证。",
        "learning": "美国西语裔家庭内部有明显的语言差异，需要了解家长与孩子各自的语言习惯。",
        "strategy": "西语内容承接家长沟通，提供清晰的英文与西语信息入口。",
        "confidence": "已验证研究 · 策略待验证",
    })
    cards.append({
        "finding": "渠道投入应区分全国平台趋势与目标家长触达",
        "evidence": f"Pew 2026-10-19 发布的美国成人调查显示，YouTube 与 Facebook 使用较广，约半数使用 Instagram。[全国平台调查]({PLATFORM_SOURCE})",
        "why": "平台覆盖可能提供接触机会。目标家长使用习惯及转化还需另行核实。",
        "learning": "用覆盖趋势确定候选渠道，用美国西语裔家长反馈和试听链路判断投入。",
        "strategy": "优先完善 Instagram 品牌主页及常见问题承接，其他平台根据目标受众和咨询数据再扩展。",
        "confidence": "全国调查 · 目标市场待验证",
    })
    if len(cards) < 3:
        cards.insert(0, {
            "finding": "当前周期适合核验覆盖，暂难判断竞品变化",
            "evidence": f"{window} · 有明确市场归属的官号 {len(social)} 条、达人 {len(kol)} 条。{references(pd.concat([social, kol]))}",
            "why": "全球或西语通用内容缺少明确的美国西语裔市场证据。发布时间或互动也可能缺失。",
            "learning": "竞品空白需要与采集空白分开处理。",
            "strategy": "先补充美国定向的官方内容、达人披露和家长评论，再调整资源优先级。",
            "confidence": "覆盖评估",
        })
    return cards[:5]


def write_history(path, reports, manual=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path, timeout=10)) as connection, connection:
        connection.execute("""CREATE TABLE IF NOT EXISTS reports (
            period TEXT, start TEXT, end TEXT, payload TEXT,
            saved TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
            UNIQUE(period,start,end,payload))""")
        for label, start, end, cards in [*reports, *([manual] if manual else [])]:
            connection.execute(
                "INSERT OR IGNORE INTO reports(period,start,end,payload) VALUES (?,?,?,?)",
                (label, start, end, json.dumps(cards, ensure_ascii=False)),
            )
        return connection.execute(
            "SELECT period,start,end,payload,saved FROM reports ORDER BY end DESC, saved DESC, rowid DESC"
        ).fetchall()


def render_card(card):
    with st.container(border=True):
        st.caption(card["confidence"])
        st.markdown(f"**Finding｜{card['finding']}**")
        for key, title in [("evidence", "Evidence"), ("why", "Why"), ("learning", "Learning"), ("strategy", "Strategy")]:
            st.markdown(f"**{title}**　{card[key]}")


def render_social(social, related, brands, show_table):
    st.subheader("竞品横向对比")
    summary = social.groupby("品牌").agg(官号帖=("原帖", "size"), 有播放=("播放量", "count"), 播放中位数=("播放量", "median"))
    summary = summary.reindex(brands)
    summary[["官号帖", "有播放"]] = summary[["官号帖", "有播放"]].fillna(0).astype(int)
    show_table(summary.rename_axis("品牌").reset_index(), [], "us-insights-social-comparison")
    if social.empty:
        st.info(MISSING_TARGETING)
    if not social.empty:
        categories = social.assign(主题=social["主题"].fillna("未分类")).groupby("主题").agg(
            帖数=("原帖", "size"), 有播放=("播放量", "count"), 播放中位数=("播放量", "median"))
        st.subheader("内容类型及表现")
        st.bar_chart(categories["帖数"], horizontal=True)
        show_table(categories.reset_index(), [], "us-insights-social-types")
        measured = categories[categories["有播放"].ge(2)]
        if not measured.empty:
            st.bar_chart(measured["播放中位数"], horizontal=True)
            st.caption("仅比较至少有两条播放记录的主题。")
        monthly = social.assign(月份=social["发布日期"].str[:7]).groupby(["月份", "品牌"]).size().unstack(fill_value=0)
        st.bar_chart(monthly, x_label="月份", y_label="已收录官号帖")
        st.bar_chart(social.assign(CTA=cta_group(social["行动引导"]))["CTA"].value_counts(), horizontal=True)
        show_table(social[["发布日期", "品牌", "主题", "形式", "内容", "行动引导", "播放量", "原帖"]],
                   ["原帖"], "us-insights-social-evidence")
    if not related.empty:
        st.subheader("美国场景案例 · 市场归属待核")
        st.caption("内容涉及美式表达。美国题材是本地化线索，以下案例在上方目标市场统计之外。")
        show_table(related[["发布日期", "品牌", "主题", "内容", "行动引导", "播放量", "原帖"]],
                   ["原帖"], "us-insights-social-related")
    st.caption("层级、口播 Hook、叙事、出镜人物、品牌 IP 和投放归因需要逐条核验。现有分类依据为台账主题与 CTA。")


def render_kol(selected, annual, brands, start, end, show_table):
    st.subheader("合作规模、节奏与达人组合")
    st.caption(f"当前筛选 {start} 至 {end} · 近一年回顾单列")
    comparison = selected.groupby("品牌").agg(合作帖=("原帖", "size"), 有播放=("播放量", "count"), 播放中位数=("播放量", "median"))
    comparison["达人账号"] = selected.drop_duplicates(["品牌", "平台", "账号"]).groupby("品牌").size()
    comparison = comparison.reindex(brands)
    count_columns = ["合作帖", "达人账号", "有播放"]
    comparison[count_columns] = comparison[count_columns].fillna(0).astype(int)
    show_table(comparison.rename_axis("品牌").reset_index(), [], "us-insights-kol-comparison")
    if selected.empty:
        st.info("所选周期没有收录有明确市场归属的达人合作。")
    if not annual.empty:
        monthly = annual.assign(月份=annual["发布日期"].str[:7]).groupby(["月份", "品牌"]).size().unstack(fill_value=0)
        month_index = pd.period_range(annual.attrs["start"], end, freq="M").astype(str)
        st.bar_chart(monthly.reindex(month_index, fill_value=0), x_label="发布日期月份", y_label="已收录合作帖")
        st.caption(f"近一年回顾 {annual.attrs['start']} 至 {end} · {len(annual)} 条已收录合作。空月表示未收录。")
        repeats = annual.groupby(["品牌", "平台", "账号"]).size()
        st.write(f"同品牌重复出现的达人账号 {int(repeats.gt(1).sum())} 个。长期合作与季节性需要更长且更完整的观测。")
        last = annual.sort_values("发布日期").drop_duplicates(["平台", "账号"], keep="last").copy()
        followers = pd.to_numeric(last["粉丝量"], errors="coerce")
        last["等级"] = pd.cut(followers, [-1, 99999, 499999, 999999, float("inf")],
                           labels=["Nano", "Micro", "Macro", "Mega"]).astype("string").fillna("粉丝数未知")
        show_table(last.groupby("等级").size().rename("账号数").reset_index(), [], "us-insights-kol-tiers")
        st.subheader("代表性合作与 CTA")
        show_table(annual.sort_values("发布日期", ascending=False)[
            ["发布日期", "品牌", "账号", "内容", "行动引导", "播放量", "合作依据", "原帖"]
        ], ["原帖"], "us-insights-kol-cases")
    st.subheader("KOL Selection Criteria")
    st.write("优先核实美国受众占比、美国生活语境、家庭或教育内容相关性，以及近期日常内容的播放中位数。"
             "把这些信息与美国西语裔家长的实际触达交叉验证，再决定达人等级组合。")
    st.subheader("KOL Content Strategy")
    st.write("选择擅长用真实生活讲学习需求的创作者，明确适用人群、课程体验和预约承接。"
             "按真实合作表现和试听质量判断是否复投。当前样本不足以比较达人类型、内容形式或植入方式的表现。")


def render_audience(kol, show_table):
    st.subheader("已验证事实")
    st.markdown(f"- **语言与身份**　63% 至少有时使用 Spanglish，78% 认为会说西语并非拥有西语裔身份的必要条件。3,029 名美国拉丁裔成年人，2023-09-20 发布。[Pew 研究]({LANGUAGE_SOURCE})")
    st.markdown(f"- **平台趋势**　YouTube、Facebook 在美国成年人中较常用，约半数使用 Instagram。调查面向全美成年人，2026-10-19 发布。[Pew 平台调查]({PLATFORM_SOURCE})")
    st.subheader("台账观察")
    profile = kol.copy()
    for column in ["美国受众%", "西语受众%"]:
        profile[column] = pd.to_numeric(profile[column].astype("string").str.rstrip("%"), errors="coerce")
    profile = profile.dropna(subset=["美国受众%"]).sort_values("发布日期", ascending=False).drop_duplicates(["平台", "账号"])
    st.caption("Modash 的国家比例与语言比例为两个单独维度。台账缺少两者交集，也未核实族裔口径。")
    if not profile.empty:
        show_table(profile[["品牌", "账号", "平台", "美国受众%", "西语受众%", "原帖"]], ["原帖"], "us-insights-audience")
    else:
        st.info("所选范围内没有可用的达人美国受众比例。")
    st.subheader("待验证假设")
    st.write("美国学校沟通、孩子开口信心和家长理解课程安排，可能是值得研究的需求。"
             "现有台账只有部分评论数量，缺少可核实的家长评论文本。幽默偏好、节日热点、付费顾虑和品牌信任因素，需用带日期的评论、访谈或咨询数据验证。")


def render_strategy(annual, start, end):
    st.subheader("阶段重点")
    st.caption(f"{start} 至 {end} · 启动阶段建议，频次与内容比例属于运营起点。")
    items = [
        ("P0", "明确家庭价值和语言承接", "以孩子在美国学校及生活中的英语开口能力为传播方向。用清晰西语说明适龄范围、师资、课堂体验、订阅和试听流程，提供英文信息入口。", "主页到有效咨询率、预约完成率"),
        ("P0", "先建立社媒内容和广告承接", "以 Instagram 作为内容主阵地，每周先发布 3 次。常设美国学校与家庭场景、课堂与教学方法、家长答疑三个栏目。Facebook 承接常见问题，YouTube 视长内容需求推进。", "主页访问、有效咨询与实际到课"),
        ("P1", "先信任，再扩大合作", "起步内容配比建议为吸引 30%、产品与信任 50%、试听 20%。优先招募符合美国受众证据的 Nano 和 Micro 家庭及教育达人。Macro 或 Mega 等到承接稳定后再评估。", "目标人群占比、有效预约与到课质量"),
    ]
    for priority, title, decision, indicator in items:
        with st.container(border=True):
            st.markdown(f"**{priority}｜{title}**")
            st.write(decision)
            st.caption(f"复盘指标 · {indicator}")
    st.caption(f"策略证据 · Pew 语言及平台研究，近一年 {len(annual)} 条有市场归属的达人样本。")
    st.markdown(f"[语言研究]({LANGUAGE_SOURCE}) · [平台研究]({PLATFORM_SOURCE})" + (f" · {references(annual)}" if len(annual) else ""))
    if not annual.empty:
        brand = annual["品牌"].value_counts()
        st.write(f"近一年证据集中在 {brand.index[0]}（{brand.iloc[0]}/{len(annual)} 条）。"
                 "优先用已核实的合作拆解美国生活语境和引导动作，再用家庭教育类达人验证与 51Talk 的匹配度。")
    with st.expander("Next Steps"):
        st.write("先核对美国西语裔家长常问问题、核验达人受众和对齐预约口径。内容拍摄及测试方案在渠道、受众和承接确认后再排期。")


def render_insights(posts, creators, brands, as_of, show_table):
    st.title("洞察与策略建议")
    cutoff = as_of.normalize()
    st.caption(f"美国西语裔 · 官号快照 {cutoff:%Y-%m-%d} · KOL 回顾最多近一年")
    option = st.radio("发布日期", ["近 7 天", "近 30 天", "近 90 天", "自定义"], index=1, horizontal=True)
    if option == "自定义":
        dates = st.date_input("自定义日期范围", (cutoff.date() - pd.Timedelta(days=29), cutoff.date()), max_value=cutoff.date())
        if len(dates) != 2:
            st.info("请选择起止日期。")
            return
        start, end = (pd.Timestamp(date) for date in dates)
    else:
        start, end = cutoff - pd.Timedelta(days=int(option.split()[1]) - 1), cutoff
    start_date, end_date = start.date().isoformat(), end.date().isoformat()
    annual_start = (end - pd.DateOffset(years=1) + pd.Timedelta(days=1)).date().isoformat()
    social_scope = posts["内容范围"].eq(US_MARKET)
    kol_scope = creators["目标市场"].eq(US_MARKET)
    social = posts[social_scope & posts["发布日期"].between(start_date, end_date)]
    annual = creators[kol_scope & creators["发布日期"].between(annual_start, end_date)].copy()
    annual.attrs["start"] = annual_start
    kol = annual[annual["发布日期"].ge(start_date)]
    lookback = creators[creators["发布日期"].between(start_date, end_date)
                        & creators["发布日期"].ge(annual_start)
                        & creators["目标市场"].fillna("").isin(["", "待核验", US_MARKET])]
    related = posts[~social_scope & posts["发布日期"].between(start_date, end_date)
                    & posts["主题"].fillna("").str.contains(r"美式|美国", regex=True)]
    reports = []
    week_end = cutoff - pd.Timedelta(days=cutoff.weekday() + 1)
    month_start = cutoff.replace(day=1)
    for title, left, right in [
        ("周报", week_end - pd.Timedelta(days=6), week_end),
        ("月报", month_start - pd.DateOffset(months=1), month_start - pd.Timedelta(days=1)),
    ]:
        first, last = left.date().isoformat(), right.date().isoformat()
        reports.append((title, first, last, insight_cards(
            posts[social_scope & posts["发布日期"].between(first, last)],
            creators[kol_scope & creators["发布日期"].between(first, last)], first, last)))
    cards = insight_cards(social, kol, start_date, end_date)
    core, social_tab, kol_tab, audience, strategy = st.tabs(
        ["核心 Learning", "社媒洞察", "KOL 洞察", "本地用户洞察", "51Talk 策略建议"]
    )
    with core:
        st.caption(f"{start_date} 至 {end_date} · 官号 {len(social)} 条 · 达人 {len(kol)} 条有明确市场归属")
        regenerate = st.button("重新生成并保存当前洞察")
        path = Path(__file__).parent / "data" / "us_hispanic_insight_history.sqlite3"
        try:
            history = write_history(path, reports, ("自定义快照", start_date, end_date, cards) if regenerate else None)
            if regenerate:
                st.success("当前洞察已重新计算并保存。同周期、同内容保留一版。")
        except (OSError, sqlite3.Error):
            history = []
            st.warning("当前运行环境无法保存历史版本。")
        selected = st.radio("洞察周期", ["当前筛选", "最近完整周", "最近完整月"], horizontal=True)
        report_cards = cards
        if selected != "当前筛选":
            _, first, last, report_cards = reports[0 if selected == "最近完整周" else 1]
            st.caption(f"{first} 至 {last}")
        for card in report_cards:
            render_card(card)
        with st.expander("历史洞察"):
            if history:
                position = st.selectbox("保存版本", range(len(history)),
                                        format_func=lambda i: f"{history[i][0]}  {history[i][1]} 至 {history[i][2]}  ·  {history[i][4]}")
                for card in json.loads(history[position][3]):
                    render_card(card)
            else:
                st.info("暂无可读取的历史版本。")
            st.caption("周、月快照在打开页面时按最新数据截止日生成。")
    with social_tab:
        render_social(social, related, brands, show_table)
    with kol_tab:
        render_kol(kol, annual, brands, start_date, end_date, show_table)
    with audience:
        render_audience(lookback, show_table)
    with strategy:
        render_strategy(annual, start_date, end_date)
