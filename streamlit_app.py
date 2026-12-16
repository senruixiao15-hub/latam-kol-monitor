import json
import re
from pathlib import Path

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components
from us_hispanic_insights import render_insights


ROOT = Path(__file__).parent
MODASH_URL = "https://marketer.modash.io/discovery/instagram"
SOCIAL_DATA = ROOT / "latam_social.json"
if not SOCIAL_DATA.is_file():
    SOCIAL_DATA = ROOT / "data/latam_social.json"
DATA = json.loads(SOCIAL_DATA.read_text(encoding="utf-8"))
ACCOUNTS = pd.DataFrame(DATA["accounts"], columns=["品牌", "平台", "账号", "覆盖范围", "主页"])
POSTS = pd.DataFrame(
    [*([*row, "原帖"] for row in DATA["posts"]), *DATA.get("grid_posts", [])],
    columns=["品牌", "账号", "发布日期", "内容范围", "形式", "主题", "内容", "行动引导", "原帖", "日期来源"],
)
post_ids = POSTS["原帖"].str.rstrip("/").str.rsplit("/", n=1).str[-1]
POSTS = POSTS.set_index(post_ids.rename("帖子 ID"))
POSTS = POSTS.loc[~POSTS.index.duplicated()].sort_values("发布日期", ascending=False)
details = pd.DataFrame.from_dict(
    DATA["post_details"], orient="index", columns=["主题", "内容", "行动引导", "播放量", "点赞", "评论"],
).reindex(POSTS.index)
for column in ["主题", "内容", "行动引导"]:
    POSTS[column] = details[column].combine_first(POSTS[column])
for column in ["播放量", "点赞", "评论"]:
    POSTS[column] = details[column].astype("Int64")
POSTS["互动量"] = POSTS["点赞"] + POSTS["评论"]
POSTS["平台"] = "Instagram"
AS_OF = pd.Timestamp(DATA["as_of"])
RECENT_START = (AS_OF - pd.Timedelta(days=29)).date().isoformat()
RECENT_END = AS_OF.date().isoformat()
KOL_YEAR_START = (AS_OF - pd.DateOffset(years=1) + pd.Timedelta(days=1)).date().isoformat()
DATE_PRESETS = {
    "近 7 天": (AS_OF - pd.Timedelta(days=6)).date().isoformat(),
    "近 30 天": RECENT_START,
    "近 3 个月": (AS_OF - pd.DateOffset(months=3) + pd.Timedelta(days=1)).date().isoformat(),
}
BRANDS = sorted(ACCOUNTS["品牌"].unique())
BRAND_PRIORITY = {
    "Novakid": "P0 核心竞品", "Open English": "P0 核心竞品",
    "Preply": "P1 产品竞品", "Cambly": "P1 产品竞品", "EF English Live": "P1 产品竞品",
    "Harmon Hall": "P1 产品竞品", "Duolingo": "P2 营销参考", "Lingokids": "P2 营销参考",
}


def kol_dashboard():
    path = ROOT / "latam-kol-monitor.html"
    return path if path.is_file() else ROOT / "outputs/latam-kol-monitor.html"


def kol_posts():
    match = re.search(r'<script id="seed" type="application/json">(.*?)</script>',
                      kol_dashboard().read_text(encoding="utf-8"), re.DOTALL)
    records = json.loads(match[1]) if match else []
    columns = {
        "brand": "品牌", "platform": "平台", "creator": "账号", "published_at": "发布日期",
        "post_url": "原帖", "views": "播放量", "content_summary": "内容", "cta_type": "行动引导",
        "market": "目标市场", "collaboration_evidence": "合作依据", "content_format": "形式",
        "creator_followers_approx": "粉丝量", "audience_us_pct": "美国受众%",
        "audience_spanish_pct": "西语受众%", "language": "语言",
    }
    posts = pd.DataFrame(records).reindex(columns=list(columns)).rename(columns=columns)
    posts["发布日期"] = pd.to_datetime(posts["发布日期"], errors="coerce", utc=True).dt.strftime("%Y-%m-%d")
    posts["播放量"] = pd.to_numeric(posts["播放量"], errors="coerce")
    posts["账号"] = posts["账号"].astype("string").str.strip().str.lstrip("@").str.lower().replace("", pd.NA)
    return posts[posts["品牌"].isin(BRANDS)].drop_duplicates(["品牌", "平台", "原帖"])


def account_performance(posts):
    keys = ["品牌", "平台", "账号"]
    matched = posts[posts["互动量"].notna() & posts["播放量"].gt(0)]
    grouped = posts.groupby(keys)
    stats = grouped.agg(
        已收录帖子=("原帖", "size"), 有播放数据=("播放量", "count"),
        播放中位数=("播放量", "median"), 有评论数据=("评论", "count"),
        评论中位数=("评论", "median"),
    )
    stats["总播放量"] = grouped["播放量"].sum(min_count=1)
    stats["评论总数"] = grouped["评论"].sum(min_count=1)
    rate = matched.groupby(keys)[["互动量", "播放量"]].sum()
    stats["播放互动率"] = rate["互动量"] / rate["播放量"]
    stats["互动率样本"] = matched.groupby(keys).size()
    return stats.reset_index()

def show_table(frame, links, key, columns=None):
    if frame.empty:
        st.info("当前筛选没有已收录的记录。")
        return
    st.dataframe(
        frame, hide_index=True, use_container_width=True,
        column_config={
            **(columns or {}),
            **{column: st.column_config.LinkColumn(display_text="打开") for column in links},
        },
    )
    st.download_button("下载当前表格 CSV", frame.to_csv(index=False).encode("utf-8-sig"),
                       f"{key}.csv", "text/csv", key=key)


def overview(official_page, creators_page):
    st.title("拉美竞品监测总览")
    st.caption("51Talk LATAM · 墨西哥与美国西语裔市场")
    st.markdown(
        "这个看板帮助 51Talk 了解竞品在墨西哥和美国西语裔市场怎么做内容。"
        "「社媒」看品牌官号发什么、反响如何；「KOL」看竞品找谁合作、达人怎么讲产品、怎么引导用户。"
    )
    period = st.radio("发布日期", list(DATE_PRESETS), index=1, horizontal=True, key="overview-period")
    start = DATE_PRESETS[period]
    priorities = st.multiselect("竞品优先级", list(dict.fromkeys(BRAND_PRIORITY.values())), key="overview-priority")
    brands = [brand for brand in BRANDS if not priorities or BRAND_PRIORITY[brand] in priorities]
    social = POSTS[POSTS["发布日期"].between(start, RECENT_END) & POSTS["品牌"].isin(brands)]
    creator_archive = kol_posts()
    creator_archive = creator_archive[
        creator_archive["发布日期"].between(KOL_YEAR_START, RECENT_END) & creator_archive["品牌"].isin(brands)
    ]
    creators = creator_archive[creator_archive["发布日期"].between(start, RECENT_END)]
    st.caption(f"{start} 至 {RECENT_END} · 只统计已收录且日期明确的帖子")
    for column, (label, value) in zip(st.columns(4), [
        ("监测品牌", len(brands)), ("官号帖子", len(social)), ("KOL 帖子", len(creators)),
        ("KOL 账号", len(creators.dropna(subset=["账号"]).drop_duplicates(["平台", "账号"]))),
    ]):
        column.metric(label, value)

    st.subheader("近期品牌重点")
    focus = {
        "Open English": ("用足球和美国生活短剧讲真人直播课，配品牌优惠。", "用美式口语和英语笑话引导留言、收藏。"),
        "Novakid": ("亲子达人用真实体验讲游戏化一对一课，用评论关键词承接免费试听。", "用圣诞手工、家庭短剧做互动，用 25 分钟课堂答疑承接试听。"),
        "Preply": ("用教学、学习经历或平台对比讲自选导师和首课优惠。", "用播客片段突出老师如何推动和鼓励学员。"),
        "Duolingo": ("达人曾用原创西语歌推广品牌。", "用西语流行梗和年度学习回顾引导打开 App。"),
    }
    visible_focus = {brand: focus[brand] for brand in focus if brand in brands}
    for tab, (kol_note, social_note) in zip(st.tabs(list(visible_focus)) if visible_focus else [], visible_focus.values()):
        with tab:
            st.markdown(f"**达人合作**　{kol_note}")
            st.markdown(f"**社媒发布**　{social_note}")
    st.caption("品牌重点参考已收录的代表案例，案例发布日期可在明细查看。")

    st.subheader("品牌对照")
    comparison = pd.DataFrame({
        "官号帖": social.groupby("品牌").size(),
        "KOL 帖": creators.groupby("品牌").size(),
        "KOL 账号": creators.dropna(subset=["账号"]).drop_duplicates(["品牌", "平台", "账号"]).groupby("品牌").size(),
    }).reindex(brands).fillna(0).astype(int)
    comparison.insert(0, "优先级", comparison.index.map(BRAND_PRIORITY))
    chart, directory = st.columns(2)
    with chart:
        st.bar_chart(comparison[["官号帖", "KOL 帖"]], horizontal=True, stack=False, color=["#176b55", "#79ae93"])
    with directory:
        st.caption("已收录样本 · 0 表示当前筛选没有收录")
        show_table(comparison.rename_axis("品牌").reset_index(), [], "latam-brand-comparison")

    with st.expander("账号目录与数据覆盖"):
        accounts = ACCOUNTS[ACCOUNTS["品牌"].isin(brands)].assign(优先级=lambda frame: frame["品牌"].map(BRAND_PRIORITY))
        st.caption(f"官号快照截至 {RECENT_END} · 当前筛选有播放数据 {social['播放量'].count()}/{len(social)} 条。")
        show_table(accounts[["品牌", "优先级", "平台", "账号", "覆盖范围", "主页"]], ["主页"], "latam-overview-accounts")

    st.subheader("近期动态")
    source = st.radio("动态来源", ["全部", "达人合作", "社媒官号"], horizontal=True)
    recent_creators = creators
    if source != "社媒官号" and creators.empty:
        recent_creators = (
            creator_archive[creator_archive["发布日期"].le(RECENT_END)]
            .sort_values("发布日期", ascending=False).head(6)
        )
        if not recent_creators.empty:
            st.caption(f"所选日期没有收录达人合作帖。下方显示台账中最近 {len(recent_creators)} 条有发布日期的合作，日期筛选仍用于上方统计。")
    activity = pd.concat([recent_creators.assign(来源="达人合作"), social.assign(来源="社媒官号")])
    if source == "全部":
        activity = activity.sort_values("发布日期", ascending=False).groupby("来源", sort=False).head(6)
    else:
        activity = activity[activity["来源"].eq(source)]
    activity["内容"] = activity["内容"].replace("", pd.NA).fillna(activity["账号"])
    show_table(activity.sort_values("发布日期", ascending=False).head(12)[
        ["发布日期", "品牌", "来源", "平台", "账号", "内容", "行动引导", "原帖"]
    ], ["原帖"], "latam-recent-activity")
    st.page_link(official_page, label="查看社媒逐帖记录")
    st.page_link(creators_page, label="查看 KOL 合作记录与周月报")


def creators():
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
        :root{--paper:#f4f7f3;--line:#dce8df;--accent:#176b55}
        .wrap{width:min(1420px,calc(100% - 36px))}
        header{background:#163b30;border-radius:15px 15px 0 0}
        .top{min-height:42px}.hero{padding:20px 0}.hero h1{font-size:clamp(25px,3vw,36px)}
        nav .wrap{gap:20px}.panel{border-radius:15px}main{padding-top:18px}
    </style></head>""", 1)
    components.html(html, height=1000, scrolling=True)


def social_reports():
    st.subheader("社媒周报与月报")
    week_end = AS_OF.normalize() - pd.Timedelta(days=AS_OF.weekday() + 1)
    month_start = AS_OF.normalize().replace(day=1)
    periods = [
        ("上周", week_end - pd.Timedelta(days=6), week_end),
        ("上月", month_start - pd.DateOffset(months=1), month_start - pd.Timedelta(days=1)),
    ]
    for tab, (label, start, end) in zip(st.tabs(["周报", "月报"]), periods):
        with tab:
            start_date, end_date = start.date().isoformat(), end.date().isoformat()
            posts = POSTS[POSTS["发布日期"].between(start_date, end_date)]
            st.caption(f"{label} · {start_date} 至 {end_date} · 已收录 {len(posts)} 条官号帖")
            if posts.empty:
                st.info("这个周期暂无已收录的官号帖。")
                continue
            counts = posts.groupby("品牌").size().sort_values(ascending=False)
            leading = [f"{brand} {count} 条" for brand, count in counts.head(3).items()]
            st.write(f"这段时间收录了 {len(counts)} 个品牌的帖子，发帖较多的有{'、'.join(leading)}。")
            for number_column, description in [("播放量", "播放最多"), ("评论", "评论最多")]:
                measured = posts.dropna(subset=[number_column])
                if not measured.empty:
                    top = measured.loc[measured[number_column].idxmax()]
                    topic = top["主题"] if pd.notna(top["主题"]) else "官号帖"
                    st.markdown(
                        f"**{description}**　{top['品牌']}的「{topic}」有 {top[number_column]:,} 次"
                        f"{'播放' if number_column == '播放量' else '评论'}。"
                        f"（有数据的 {len(measured)} 条中） [看原帖]({top['原帖']})"
                    )
            examples = (
                ("Dg3GiqshKCp", "DgxjUzhBnyb", "DgqLSXlEu8m") if label == "上周"
                else ("DgVNRMeh9uh", "DgNwmrBDfh-", "Df-Ckk7jfSQ")
            )
            highlights = posts.reindex(examples).dropna(subset=["原帖", "内容", "行动引导"])
            if not highlights.empty:
                st.markdown("**品牌怎么发、怎么引导**")
                for _, post in highlights.iterrows():
                    st.markdown(
                        f"- **{post['品牌']}**　{post['内容']} 引导动作：{post['行动引导']}。"
                        f" [看原帖]({post['原帖']})"
                    )
            st.caption(f"按发布日期统计，以 {RECENT_END} 的收录数据为准。播放和评论为已取得的快照。")


def official():
    st.title("社媒官号动态")
    social_reports()
    recent = POSTS[POSTS["发布日期"].between(RECENT_START, RECENT_END)]
    st.caption(f"近 30 天 · {RECENT_START} 至 {RECENT_END} · 已收录 {len(recent)} 条")
    with st.expander("各品牌收录情况", expanded=True):
        counts = recent.groupby("品牌").size().reindex(BRANDS, fill_value=0)
        st.dataframe(counts.rename("近 30 天已收录帖子").reset_index(), hide_index=True, use_container_width=True)
        st.caption("本轮查阅 Instagram 官号主页。计数是已收录条数，0 表示本轮没有收录。部分帖子的日期取自主页，内容可打开原帖查看。")
    with st.expander("官号目录", expanded=True):
        show_table(ACCOUNTS, ["主页"], "latam-accounts")
    filters = st.columns(5)
    priorities = filters[0].multiselect("竞品优先级", list(dict.fromkeys(BRAND_PRIORITY.values())))
    available_brands = [brand for brand in BRANDS if not priorities or BRAND_PRIORITY[brand] in priorities]
    brands = filters[1].multiselect("品牌", available_brands) or available_brands
    platform = filters[2].selectbox("平台", ["全部", *sorted(ACCOUNTS["平台"].unique())])
    form = filters[3].selectbox("内容形式", ["全部", *sorted(POSTS["形式"].unique())])
    period = filters[4].selectbox("发布日期", list(DATE_PRESETS), index=1)
    query = st.text_input("搜索账号、内容或优惠").strip()
    posts = POSTS
    if brands:
        posts = posts[posts["品牌"].isin(brands)]
    if platform != "全部":
        posts = posts[posts["平台"].eq(platform)]
    if form != "全部":
        posts = posts[posts["形式"].eq(form)]
    start = DATE_PRESETS[period]
    posts = posts[posts["发布日期"].between(start, RECENT_END)]
    st.subheader("竞品官号表现")
    directory = ACCOUNTS[["品牌", "平台", "账号", "主页"]]
    if brands:
        directory = directory[directory["品牌"].isin(brands)]
    if platform != "全部":
        directory = directory[directory["平台"].eq(platform)]
    stats = directory.merge(account_performance(posts), on=["品牌", "平台", "账号"], how="left")
    count_columns = ["已收录帖子", "有播放数据", "有评论数据", "互动率样本"]
    stats[count_columns] = stats[count_columns].fillna(0).astype(int)
    st.caption(
        f"{start} 至 {RECENT_END} · 合计与中位数只使用已取得的数值。"
        "播放互动率 = 同一批有完整数据的帖子（点赞 + 评论）之和 ÷ 播放之和。空白为缺数据。"
    )
    show_table(stats[["品牌", "平台", "账号", "已收录帖子", "总播放量", "播放中位数", "播放互动率",
                      "评论总数", "评论中位数", "有播放数据", "有评论数据", "互动率样本", "主页"]],
               ["主页"], "latam-account-performance", {
                   "播放互动率": st.column_config.NumberColumn(format="percent"),
               })
    st.link_button("打开 Modash 查询官号", MODASH_URL)
    with st.expander("Modash 官号数据"):
        st.caption("2026-12-16 核对 · 以下是 Modash 账号报告中的 Reels 指标，使用报告自己的样本和口径。")
        reports = pd.DataFrame([
            ["@openenglish", 19563, 0.0, 15],
            ["@efenglishlive_espanol", 1492, 0.02, 1],
            ["@camblyamericas", 1102, 0.03, None],
        ], columns=["账号", "平均播放量", "互动率（报告显示）", "平均评论"])
        st.dataframe(
            reports[reports["账号"].isin(directory["账号"])], hide_index=True,
            column_config={"互动率（报告显示）": st.column_config.NumberColumn(format="%.2f%%", step=0.01)},
        )
    if query:
        posts = posts[posts[["账号", "主题", "内容", "行动引导"]].fillna("").agg(" ".join, axis=1)
                      .str.contains(query, case=False, regex=False)]
    trend, ranking = st.tabs(["内容发布趋势", "播放榜"])
    with trend:
        if posts.empty:
            st.info("当前筛选暂无已收录帖子。")
        else:
            daily = posts.groupby(["发布日期", "品牌"]).size().unstack(fill_value=0)
            daily.index = pd.to_datetime(daily.index)
            days = pd.date_range(start, RECENT_END, name="发布日期")
            st.line_chart(daily.reindex(days, fill_value=0), x_label="发布日期", y_label="已收录帖数")
            st.caption("按收录样本统计，有可能存在未收录帖子。")
    with ranking:
        top = posts.dropna(subset=["播放量"]).nlargest(10, "播放量")
        show_table(top[["发布日期", "品牌", "主题", "播放量", "评论", "行动引导", "原帖"]],
                   ["原帖"], "latam-social-top-views")
    st.subheader(f"官号帖子 · {len(posts)} 条")
    st.caption(f"发布日期 {start} 至 {RECENT_END} · 已整理内容 {posts['内容'].count()} 条")
    st.caption(
        f"互动量 = 点赞 + 评论，两项都有数字才计算。空白表示未取得数据。"
        f"本批公开数据采集于 {DATA['post_details_as_of']}，平台以「万」显示的数字为约数。"
    )
    display = posts[[
        "发布日期", "品牌", "账号", "平台", "形式", "主题", "内容", "行动引导",
        "播放量", "点赞", "评论", "互动量", "原帖", "内容范围", "日期来源",
    ]].rename(columns={"内容": "帖子内容", "行动引导": "CTA（行动引导）"})
    show_table(display, ["原帖"], "latam-official-posts", {
        "帖子内容": st.column_config.TextColumn(width="large"),
        "CTA（行动引导）": st.column_config.TextColumn(width="medium"),
        **{column: st.column_config.NumberColumn(format="localized")
           for column in ["播放量", "点赞", "评论", "互动量"]},
    })


def next_steps():
    render_insights(POSTS, kol_posts(), BRANDS, AS_OF, show_table)


def run_dashboard(kol_home=False):
    st.set_page_config(page_title="拉美竞品监测", layout="wide")
    st.markdown("""<style>
        [data-testid="stAppViewContainer"] {font-family: "Inter", "PingFang SC", "Microsoft YaHei", sans-serif;}
        [data-testid="stSidebar"] {background: #edf4ef; border-right: 1px solid #dce8df; color: #17362e;}
        [data-testid="stSidebar"] h1, [data-testid="stSidebar"] a {color: #17362e;}
        [data-testid="stMainBlockContainer"] {padding-top: 2.6rem;}
        [data-testid="stHeading"] h1 {font-weight: 750; letter-spacing: -.035em;}
        [data-testid="stMetric"] {border: 1px solid #dce8df; border-top: 3px solid #31846a;
          border-radius: 13px; padding: 13px 15px; }
        [data-testid="stMetricValue"] {font-variant-numeric: tabular-nums;}
    </style>""", unsafe_allow_html=True)
    st.sidebar.title("51Talk LATAM")
    st.sidebar.caption("墨西哥 · 美国西语裔 · 拉美西语账号")
    st.sidebar.caption(f"官号数据快照 {RECENT_END}")

    creators_page = st.Page(creators, title="KOL", icon=":material/groups:", url_path="creators", default=kol_home)
    official_page = st.Page(official, title="社媒", icon=":material/campaign:", url_path="official")

    def render_overview():
        overview(official_page, creators_page)

    st.navigation([
        st.Page(render_overview, title="总览", icon=":material/dashboard:", url_path="overview", default=not kol_home),
        official_page,
        creators_page,
        st.Page(next_steps, title="洞察", icon=":material/insights:", url_path="insights"),
    ]).run()


if __name__ == "__main__":
    run_dashboard(kol_home=True)
