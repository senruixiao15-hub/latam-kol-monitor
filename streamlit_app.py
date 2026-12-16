import json
from pathlib import Path

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components


ROOT = Path(__file__).parent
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
DATE_PRESETS = {
    "近 7 天": (AS_OF - pd.Timedelta(days=6)).date().isoformat(),
    "近 30 天": RECENT_START,
    "近 3 个月": (AS_OF - pd.DateOffset(months=3) + pd.Timedelta(days=1)).date().isoformat(),
}
BRANDS = sorted(ACCOUNTS["品牌"].unique())

st.set_page_config(page_title="拉美竞品监测", layout="wide")
st.sidebar.title("拉美竞品监测")
st.sidebar.caption("墨西哥 · 美国西语裔 · 拉美西语账号")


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


def overview():
    st.title("拉美竞品监测总览")
    st.markdown(
        "这个看板帮助 51Talk 了解竞品在墨西哥和美国西语裔市场怎么做内容。"
        "「社媒」看品牌官号发什么、反响如何。「KOL」看竞品找谁合作、达人怎么讲产品、怎么引导用户。"
    )
    st.caption(f"监测 {len(BRANDS)} 个品牌 · 官号数据更新至 {RECENT_END}")
    recent = POSTS[POSTS["发布日期"].between(RECENT_START, RECENT_END)]
    st.subheader("品牌社媒总结")
    st.caption(f"{RECENT_START} 至 {RECENT_END} · 收录 {len(recent)} 条 Instagram 官号帖子")
    st.markdown(
        "- **Open English** 用美式口语和英语笑话吸引用户留言、收藏。\n"
        "- **Novakid** 用亲子圣诞手工和食谱吸引家长收藏，也用 25 分钟课堂答疑引导免费试听。\n"
        "- **Duolingo** 把年度学习回顾和西语流行梗做成内容，引导用户打开 App 或完成当天课程。"
    )
    st.page_link(official_page, label="查看社媒逐帖记录")
    st.subheader("KOL 合作总结")
    st.caption("根据 KOL 看板已收录的合作样本")
    st.markdown(
        "- **Open English** 让达人用足球或美国日常生活场景讲学英语的需求，带出真人直播课和品牌优惠。\n"
        "- **Preply** 让达人先教词汇或分享自己的学习经历，再介绍怎么挑老师，用专属码或主页链接给首课优惠。\n"
        "- **Novakid** 让亲子达人讲孩子玩中学和个性化课堂体验，用评论关键词引导预约免费试听。"
    )
    st.page_link(creators_page, label="查看 KOL 合作记录与周月报")


def creators():
    st.title("KOL 合作")
    dashboard = ROOT / "latam-kol-monitor.html"
    if not dashboard.is_file():
        dashboard = ROOT / "outputs/latam-kol-monitor.html"
        st.caption("本地留档的数据更新早于线上版本。")
    components.html(dashboard.read_text(encoding="utf-8"), height=900, scrolling=True)


def official():
    st.title("社媒官号动态")
    recent = POSTS[POSTS["发布日期"].between(RECENT_START, RECENT_END)]
    st.caption(f"近 30 天 · {RECENT_START} 至 {RECENT_END} · 已收录 {len(recent)} 条")
    with st.expander("各品牌收录情况", expanded=True):
        counts = recent.groupby("品牌").size().reindex(BRANDS, fill_value=0)
        st.dataframe(counts.rename("近 30 天已收录帖子").reset_index(), hide_index=True, use_container_width=True)
        st.caption("本轮查阅 Instagram 官号主页。计数是已收录条数，0 表示本轮没有收录。部分帖子的日期取自主页，内容可打开原帖查看。")
    with st.expander("官号目录", expanded=True):
        show_table(ACCOUNTS, ["主页"], "latam-accounts")
    filters = st.columns(4)
    brands = filters[0].multiselect("品牌", BRANDS)
    platform = filters[1].selectbox("平台", ["全部", *sorted(ACCOUNTS["平台"].unique())])
    form = filters[2].selectbox("内容形式", ["全部", *sorted(POSTS["形式"].unique())])
    period = filters[3].selectbox("发布日期", list(DATE_PRESETS), index=1)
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
    if query:
        posts = posts[posts[["账号", "主题", "内容", "行动引导"]].fillna("").agg(" ".join, axis=1)
                      .str.contains(query, case=False, regex=False)]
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
    st.title("下一步建议")
    st.markdown(
        "1. **墨西哥亲子体验**。用一段完整的外教互动回答「孩子听不懂怎么办」，片尾统一引导预约试听。"
        "\n2. **美国西语裔素材**。用西语字幕拍孩子在学校或课外活动用英语的场景，分别追踪预约和到课。"
        "\n3. **内容对照**。让同类型达人分别拍课堂体验和生活短剧，用相同的试听入口比较有效预约及实际到课。"
    )
    st.markdown("[Novakid 家长答疑](https://www.instagram.com/p/DcL_YWeD9je/) · "
                "[Open English 美国生活场景合作](https://www.instagram.com/reel/DdUzp78tM0g/)")


creators_page = st.Page(creators, title="KOL", icon=":material/groups:", default=True)
official_page = st.Page(official, title="社媒", icon=":material/campaign:", url_path="official")
st.navigation([
    st.Page(overview, title="总览", icon=":material/dashboard:", url_path="overview"),
    creators_page,
    official_page,
    st.Page(next_steps, title="下一步建议", icon=":material/insights:", url_path="insights"),
]).run()
