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
ACCOUNTS = pd.DataFrame(DATA["accounts"], columns=["鍝佺墝", "骞冲彴", "璐﹀彿", "瑕嗙洊鑼冨洿", "涓婚〉"])
POSTS = pd.DataFrame(
    [*([*row, "鍘熷笘"] for row in DATA["posts"]), *DATA.get("grid_posts", [])],
    columns=["鍝佺墝", "璐﹀彿", "鍙戝竷鏃ユ湡", "鍐呭鑼冨洿", "褰㈠紡", "涓婚", "鍐呭", "琛屽姩寮曞", "鍘熷笘", "鏃ユ湡鏉ユ簮"],
)
post_ids = POSTS["鍘熷笘"].str.rstrip("/").str.rsplit("/", n=1).str[-1]
POSTS = POSTS.set_index(post_ids.rename("甯栧瓙 ID"))
POSTS = POSTS.loc[~POSTS.index.duplicated()].sort_values("鍙戝竷鏃ユ湡", ascending=False)
details = pd.DataFrame.from_dict(
    DATA["post_details"], orient="index", columns=["涓婚", "鍐呭", "琛屽姩寮曞", "鎾斁閲�", "鐐硅禐", "璇勮"],
).reindex(POSTS.index)
for column in ["涓婚", "鍐呭", "琛屽姩寮曞"]:
    POSTS[column] = details[column].combine_first(POSTS[column])
for column in ["鎾斁閲�", "鐐硅禐", "璇勮"]:
    POSTS[column] = details[column].astype("Int64")
POSTS["浜掑姩閲�"] = POSTS["鐐硅禐"] + POSTS["璇勮"]
POSTS["骞冲彴"] = "Instagram"
AS_OF = pd.Timestamp(DATA["as_of"])
RECENT_START = (AS_OF - pd.Timedelta(days=29)).date().isoformat()
RECENT_END = AS_OF.date().isoformat()
KOL_YEAR_START = (AS_OF - pd.DateOffset(years=1) + pd.Timedelta(days=1)).date().isoformat()
DATE_PRESETS = {
    "杩� 7 澶�": (AS_OF - pd.Timedelta(days=6)).date().isoformat(),
    "杩� 30 澶�": RECENT_START,
    "杩� 3 涓湀": (AS_OF - pd.DateOffset(months=3) + pd.Timedelta(days=1)).date().isoformat(),
}
BRANDS = sorted(ACCOUNTS["鍝佺墝"].unique())
BRAND_PRIORITY = {
    "Novakid": "P0 鏍稿績绔炲搧", "Open English": "P0 鏍稿績绔炲搧",
    "Preply": "P1 浜у搧绔炲搧", "Cambly": "P1 浜у搧绔炲搧", "EF English Live": "P1 浜у搧绔炲搧",
    "Harmon Hall": "P1 浜у搧绔炲搧", "Duolingo": "P2 钀ラ攢鍙傝€�", "Lingokids": "P2 钀ラ攢鍙傝€�",
}


def kol_dashboard():
    path = ROOT / "latam-kol-monitor.html"
    return path if path.is_file() else ROOT / "outputs/latam-kol-monitor.html"


def kol_posts():
    match = re.search(r'<script id="seed" type="application/json">(.*?)</script>',
                      kol_dashboard().read_text(encoding="utf-8"), re.DOTALL)
    records = json.loads(match[1]) if match else []
    columns = {
        "brand": "鍝佺墝", "platform": "骞冲彴", "creator": "璐﹀彿", "published_at": "鍙戝竷鏃ユ湡",
        "post_url": "鍘熷笘", "views": "鎾斁閲�", "content_summary": "鍐呭", "cta_type": "琛屽姩寮曞",
        "market": "鐩爣甯傚満", "collaboration_evidence": "鍚堜綔渚濇嵁", "content_format": "褰㈠紡",
        "creator_followers_approx": "绮変笣閲�", "audience_us_pct": "缇庡浗鍙椾紬%",
        "audience_spanish_pct": "瑗胯鍙椾紬%", "language": "璇█",
    }
    posts = pd.DataFrame(records).reindex(columns=list(columns)).rename(columns=columns)
    posts["鍙戝竷鏃ユ湡"] = pd.to_datetime(posts["鍙戝竷鏃ユ湡"], errors="coerce", utc=True).dt.strftime("%Y-%m-%d")
    posts["鎾斁閲�"] = pd.to_numeric(posts["鎾斁閲�"], errors="coerce")
    posts["璐﹀彿"] = posts["璐﹀彿"].astype("string").str.strip().str.lstrip("@").str.lower().replace("", pd.NA)
    return posts[posts["鍝佺墝"].isin(BRANDS)].drop_duplicates(["鍝佺墝", "骞冲彴", "鍘熷笘"])


def account_performance(posts):
    keys = ["鍝佺墝", "骞冲彴", "璐﹀彿"]
    matched = posts[posts["浜掑姩閲�"].notna() & posts["鎾斁閲�"].gt(0)]
    grouped = posts.groupby(keys)
    stats = grouped.agg(
        宸叉敹褰曞笘瀛�=("鍘熷笘", "size"), 鏈夋挱鏀炬暟鎹�=("鎾斁閲�", "count"),
        鎾斁涓綅鏁�=("鎾斁閲�", "median"), 鏈夎瘎璁烘暟鎹�=("璇勮", "count"),
        璇勮涓綅鏁�=("璇勮", "median"),
    )
    stats["鎬绘挱鏀鹃噺"] = grouped["鎾斁閲�"].sum(min_count=1)
    stats["璇勮鎬绘暟"] = grouped["璇勮"].sum(min_count=1)
    rate = matched.groupby(keys)[["浜掑姩閲�", "鎾斁閲�"]].sum()
    stats["鎾斁浜掑姩鐜�"] = rate["浜掑姩閲�"] / rate["鎾斁閲�"]
    stats["浜掑姩鐜囨牱鏈�"] = matched.groupby(keys).size()
    return stats.reset_index()

def show_table(frame, links, key, columns=None):
    if frame.empty:
        st.info("褰撳墠绛涢€夋病鏈夊凡鏀跺綍鐨勮褰曘€�")
        return
    st.dataframe(
        frame, hide_index=True, use_container_width=True,
        column_config={
            **(columns or {}),
            **{column: st.column_config.LinkColumn(display_text="鎵撳紑") for column in links},
        },
    )
    st.download_button("涓嬭浇褰撳墠琛ㄦ牸 CSV", frame.to_csv(index=False).encode("utf-8-sig"),
                       f"{key}.csv", "text/csv", key=key)


def overview(official_page, creators_page):
    st.title("鎷夌編绔炲搧鐩戞祴鎬昏")
    st.caption("51Talk LATAM 路 澧ㄨタ鍝ヤ笌缇庡浗瑗胯瑁斿競鍦�")
    st.markdown(
        "杩欎釜鐪嬫澘甯姪 51Talk 浜嗚В绔炲搧鍦ㄥⅷ瑗垮摜鍜岀編鍥借タ璇甯傚満鎬庝箞鍋氬唴瀹广€�"
        "銆岀ぞ濯掋€嶇湅鍝佺墝瀹樺彿鍙戜粈涔堛€佸弽鍝嶅浣曪紱銆孠OL銆嶇湅绔炲搧鎵捐皝鍚堜綔銆佽揪浜烘€庝箞璁蹭骇鍝併€佹€庝箞寮曞鐢ㄦ埛銆�"
    )
    period = st.radio("鍙戝竷鏃ユ湡", list(DATE_PRESETS), index=1, horizontal=True, key="overview-period")
    start = DATE_PRESETS[period]
    priorities = st.multiselect("绔炲搧浼樺厛绾�", list(dict.fromkeys(BRAND_PRIORITY.values())), key="overview-priority")
    brands = [brand for brand in BRANDS if not priorities or BRAND_PRIORITY[brand] in priorities]
    social = POSTS[POSTS["鍙戝竷鏃ユ湡"].between(start, RECENT_END) & POSTS["鍝佺墝"].isin(brands)]
    creator_archive = kol_posts()
    creator_archive = creator_archive[
        creator_archive["鍙戝竷鏃ユ湡"].between(KOL_YEAR_START, RECENT_END) & creator_archive["鍝佺墝"].isin(brands)
    ]
    creators = creator_archive[creator_archive["鍙戝竷鏃ユ湡"].between(start, RECENT_END)]
    st.caption(f"{start} 鑷� {RECENT_END} 路 鍙粺璁″凡鏀跺綍涓旀棩鏈熸槑纭殑甯栧瓙")
    for column, (label, value) in zip(st.columns(4), [
        ("鐩戞祴鍝佺墝", len(brands)), ("瀹樺彿甯栧瓙", len(social)), ("KOL 甯栧瓙", len(creators)),
        ("KOL 璐﹀彿", len(creators.dropna(subset=["璐﹀彿"]).drop_duplicates(["骞冲彴", "璐﹀彿"]))),
    ]):
        column.metric(label, value)

    st.subheader("杩戞湡鍝佺墝閲嶇偣")
    focus = {
        "Open English": ("鐢ㄨ冻鐞冨拰缇庡浗鐢熸椿鐭墽璁茬湡浜虹洿鎾锛岄厤鍝佺墝浼樻儬銆�", "鐢ㄧ編寮忓彛璇拰鑻辫绗戣瘽寮曞鐣欒█銆佹敹钘忋€�"),
        "Novakid": ("浜插瓙杈句汉鐢ㄧ湡瀹炰綋楠岃娓告垙鍖栦竴瀵逛竴璇撅紝鐢ㄨ瘎璁哄叧閿瘝鎵挎帴鍏嶈垂璇曞惉銆�", "鐢ㄥ湥璇炴墜宸ャ€佸搴煭鍓у仛浜掑姩锛岀敤 25 鍒嗛挓璇惧爞绛旂枒鎵挎帴璇曞惉銆�"),
        "Preply": ("鐢ㄦ暀瀛︺€佸涔犵粡鍘嗘垨骞冲彴瀵规瘮璁茶嚜閫夊甯堝拰棣栬浼樻儬銆�", "鐢ㄦ挱瀹㈢墖娈电獊鍑鸿€佸笀濡備綍鎺ㄥ姩鍜岄紦鍔卞鍛樸€�"),
        "Duolingo": ("杈句汉鏇剧敤鍘熷垱瑗胯姝屾帹骞垮搧鐗屻€�", "鐢ㄨタ璇祦琛屾鍜屽勾搴﹀涔犲洖椤惧紩瀵兼墦寮€ App銆�"),
    }
    visible_focus = {brand: focus[brand] for brand in focus if brand in brands}
    for tab, (kol_note, social_note) in zip(st.tabs(list(visible_focus)) if visible_focus else [], visible_focus.values()):
        with tab:
            st.markdown(f"**杈句汉鍚堜綔**銆€{kol_note}")
            st.markdown(f"**绀惧獟鍙戝竷**銆€{social_note}")
    st.caption("鍝佺墝閲嶇偣鍙傝€冨凡鏀跺綍鐨勪唬琛ㄦ渚嬶紝妗堜緥鍙戝竷鏃ユ湡鍙湪鏄庣粏鏌ョ湅銆�")

    st.subheader("鍝佺墝瀵圭収")
    comparison = pd.DataFrame({
        "瀹樺彿甯�": social.groupby("鍝佺墝").size(),
        "KOL 甯�": creators.groupby("鍝佺墝").size(),
        "KOL 璐﹀彿": creators.dropna(subset=["璐﹀彿"]).drop_duplicates(["鍝佺墝", "骞冲彴", "璐﹀彿"]).groupby("鍝佺墝").size(),
    }).reindex(brands).fillna(0).astype(int)
    comparison.insert(0, "浼樺厛绾�", comparison.index.map(BRAND_PRIORITY))
    chart, directory = st.columns(2)
    with chart:
        st.bar_chart(comparison[["瀹樺彿甯�", "KOL 甯�"]], horizontal=True, stack=False, color=["#176b55", "#79ae93"])
    with directory:
        st.caption("宸叉敹褰曟牱鏈� 路 0 琛ㄧず褰撳墠绛涢€夋病鏈夋敹褰�")
        show_table(comparison.rename_axis("鍝佺墝").reset_index(), [], "latam-brand-comparison")

    with st.expander("璐﹀彿鐩綍涓庢暟鎹鐩�"):
        accounts = ACCOUNTS[ACCOUNTS["鍝佺墝"].isin(brands)].assign(浼樺厛绾�=lambda frame: frame["鍝佺墝"].map(BRAND_PRIORITY))
        st.caption(f"瀹樺彿蹇収鎴嚦 {RECENT_END} 路 褰撳墠绛涢€夋湁鎾斁鏁版嵁 {social['鎾斁閲�'].count()}/{len(social)} 鏉°€�")
        show_table(accounts[["鍝佺墝", "浼樺厛绾�", "骞冲彴", "璐﹀彿", "瑕嗙洊鑼冨洿", "涓婚〉"]], ["涓婚〉"], "latam-overview-accounts")

    st.subheader("杩戞湡鍔ㄦ€�")
    source = st.radio("鍔ㄦ€佹潵婧�", ["鍏ㄩ儴", "杈句汉鍚堜綔", "绀惧獟瀹樺彿"], horizontal=True)
    recent_creators = creators
    if source != "绀惧獟瀹樺彿" and creators.empty:
        recent_creators = (
            creator_archive[creator_archive["鍙戝竷鏃ユ湡"].le(RECENT_END)]
            .sort_values("鍙戝竷鏃ユ湡", ascending=False).head(6)
        )
        if not recent_creators.empty:
            st.caption(f"鎵€閫夋棩鏈熸病鏈夋敹褰曡揪浜哄悎浣滃笘銆備笅鏂规樉绀哄彴璐︿腑鏈€杩� {len(recent_creators)} 鏉℃湁鍙戝竷鏃ユ湡鐨勫悎浣滐紝鏃ユ湡绛涢€変粛鐢ㄤ簬涓婃柟缁熻銆�")
    activity = pd.concat([recent_creators.assign(鏉ユ簮="杈句汉鍚堜綔"), social.assign(鏉ユ簮="绀惧獟瀹樺彿")])
    if source == "鍏ㄩ儴":
        activity = activity.sort_values("鍙戝竷鏃ユ湡", ascending=False).groupby("鏉ユ簮", sort=False).head(6)
    else:
        activity = activity[activity["鏉ユ簮"].eq(source)]
    activity["鍐呭"] = activity["鍐呭"].replace("", pd.NA).fillna(activity["璐﹀彿"])
    show_table(activity.sort_values("鍙戝竷鏃ユ湡", ascending=False).head(12)[
        ["鍙戝竷鏃ユ湡", "鍝佺墝", "鏉ユ簮", "骞冲彴", "璐﹀彿", "鍐呭", "琛屽姩寮曞", "鍘熷笘"]
    ], ["鍘熷笘"], "latam-recent-activity")
    st.page_link(official_page, label="鏌ョ湅绀惧獟閫愬笘璁板綍")
    st.page_link(creators_page, label="鏌ョ湅 KOL 鍚堜綔璁板綍涓庡懆鏈堟姤")


def creators():
    st.title("KOL 鍚堜綔")
    dashboard = kol_dashboard()
    if dashboard.parent != ROOT:
        st.caption("褰撳墠棰勮浣跨敤宸插悓姝ョ殑 KOL 鍙拌处銆�")
    html = dashboard.read_text(encoding="utf-8")
    html = html.replace(
        'id="year-filter" class="control">',
        f'id="year-filter" class="control"><option value="rolling-year" selected>杩戜竴骞�</option>',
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
    st.subheader("绀惧獟鍛ㄦ姤涓庢湀鎶�")
    week_end = AS_OF.normalize() - pd.Timedelta(days=AS_OF.weekday() + 1)
    month_start = AS_OF.normalize().replace(day=1)
    periods = [
        ("涓婂懆", week_end - pd.Timedelta(days=6), week_end),
        ("涓婃湀", month_start - pd.DateOffset(months=1), month_start - pd.Timedelta(days=1)),
    ]
    for tab, (label, start, end) in zip(st.tabs(["鍛ㄦ姤", "鏈堟姤"]), periods):
        with tab:
            start_date, end_date = start.date().isoformat(), end.date().isoformat()
            posts = POSTS[POSTS["鍙戝竷鏃ユ湡"].between(start_date, end_date)]
            st.caption(f"{label} 路 {start_date} 鑷� {end_date} 路 宸叉敹褰� {len(posts)} 鏉″畼鍙峰笘")
            if posts.empty:
                st.info("杩欎釜鍛ㄦ湡鏆傛棤宸叉敹褰曠殑瀹樺彿甯栥€�")
                continue
            counts = posts.groupby("鍝佺墝").size().sort_values(ascending=False)
            leading = [f"{brand} {count} 鏉�" for brand, count in counts.head(3).items()]
            st.write(f"杩欐鏃堕棿鏀跺綍浜� {len(counts)} 涓搧鐗岀殑甯栧瓙锛屽彂甯栬緝澶氱殑鏈墈'銆�'.join(leading)}銆�")
            for number_column, description in [("鎾斁閲�", "鎾斁鏈€澶�"), ("璇勮", "璇勮鏈€澶�")]:
                measured = posts.dropna(subset=[number_column])
                if not measured.empty:
                    top = measured.loc[measured[number_column].idxmax()]
                    topic = top["涓婚"] if pd.notna(top["涓婚"]) else "瀹樺彿甯�"
                    st.markdown(
                        f"**{description}**銆€{top['鍝佺墝']}鐨勩€寋topic}銆嶆湁 {top[number_column]:,} 娆�"
                        f"{'鎾斁' if number_column == '鎾斁閲�' else '璇勮'}銆�"
                        f"锛堟湁鏁版嵁鐨� {len(measured)} 鏉′腑锛� [鐪嬪師甯朷({top['鍘熷笘']})"
                    )
            examples = (
                ("Dg3GiqshKCp", "DgxjUzhBnyb", "DgqLSXlEu8m") if label == "涓婂懆"
                else ("DgVNRMeh9uh", "DgNwmrBDfh-", "Df-Ckk7jfSQ")
            )
            highlights = posts.reindex(examples).dropna(subset=["鍘熷笘", "鍐呭", "琛屽姩寮曞"])
            if not highlights.empty:
                st.markdown("**鍝佺墝鎬庝箞鍙戙€佹€庝箞寮曞**")
                for _, post in highlights.iterrows():
                    st.markdown(
                        f"- **{post['鍝佺墝']}**銆€{post['鍐呭']} 寮曞鍔ㄤ綔锛歿post['琛屽姩寮曞']}銆�"
                        f" [鐪嬪師甯朷({post['鍘熷笘']})"
                    )
            st.caption(f"鎸夊彂甯冩棩鏈熺粺璁★紝浠� {RECENT_END} 鐨勬敹褰曟暟鎹负鍑嗐€傛挱鏀惧拰璇勮涓哄凡鍙栧緱鐨勫揩鐓с€�")


def official():
    st.title("绀惧獟瀹樺彿鍔ㄦ€�")
    social_reports()
    recent = POSTS[POSTS["鍙戝竷鏃ユ湡"].between(RECENT_START, RECENT_END)]
    st.caption(f"杩� 30 澶� 路 {RECENT_START} 鑷� {RECENT_END} 路 宸叉敹褰� {len(recent)} 鏉�")
    with st.expander("鍚勫搧鐗屾敹褰曟儏鍐�", expanded=True):
        counts = recent.groupby("鍝佺墝").size().reindex(BRANDS, fill_value=0)
        st.dataframe(counts.rename("杩� 30 澶╁凡鏀跺綍甯栧瓙").reset_index(), hide_index=True, use_container_width=True)
        st.caption("鏈疆鏌ラ槄 Instagram 瀹樺彿涓婚〉銆傝鏁版槸宸叉敹褰曟潯鏁帮紝0 琛ㄧず鏈疆娌℃湁鏀跺綍銆傞儴鍒嗗笘瀛愮殑鏃ユ湡鍙栬嚜涓婚〉锛屽唴瀹瑰彲鎵撳紑鍘熷笘鏌ョ湅銆�")
    with st.expander("瀹樺彿鐩綍", expanded=True):
        show_table(ACCOUNTS, ["涓婚〉"], "latam-accounts")
    filters = st.columns(5)
    priorities = filters[0].multiselect("绔炲搧浼樺厛绾�", list(dict.fromkeys(BRAND_PRIORITY.values())))
    available_brands = [brand for brand in BRANDS if not priorities or BRAND_PRIORITY[brand] in priorities]
    brands = filters[1].multiselect("鍝佺墝", available_brands) or available_brands
    platform = filters[2].selectbox("骞冲彴", ["鍏ㄩ儴", *sorted(ACCOUNTS["骞冲彴"].unique())])
    form = filters[3].selectbox("鍐呭褰㈠紡", ["鍏ㄩ儴", *sorted(POSTS["褰㈠紡"].unique())])
    period = filters[4].selectbox("鍙戝竷鏃ユ湡", list(DATE_PRESETS), index=1)
    query = st.text_input("鎼滅储璐﹀彿銆佸唴瀹规垨浼樻儬").strip()
    posts = POSTS
    if brands:
        posts = posts[posts["鍝佺墝"].isin(brands)]
    if platform != "鍏ㄩ儴":
        posts = posts[posts["骞冲彴"].eq(platform)]
    if form != "鍏ㄩ儴":
        posts = posts[posts["褰㈠紡"].eq(form)]
    start = DATE_PRESETS[period]
    posts = posts[posts["鍙戝竷鏃ユ湡"].between(start, RECENT_END)]
    st.subheader("绔炲搧瀹樺彿琛ㄧ幇")
    directory = ACCOUNTS[["鍝佺墝", "骞冲彴", "璐﹀彿", "涓婚〉"]]
    if brands:
        directory = directory[directory["鍝佺墝"].isin(brands)]
    if platform != "鍏ㄩ儴":
        directory = directory[directory["骞冲彴"].eq(platform)]
    stats = directory.merge(account_performance(posts), on=["鍝佺墝", "骞冲彴", "璐﹀彿"], how="left")
    count_columns = ["宸叉敹褰曞笘瀛�", "鏈夋挱鏀炬暟鎹�", "鏈夎瘎璁烘暟鎹�", "浜掑姩鐜囨牱鏈�"]
    stats[count_columns] = stats[count_columns].fillna(0).astype(int)
    st.caption(
        f"{start} 鑷� {RECENT_END} 路 鍚堣涓庝腑浣嶆暟鍙娇鐢ㄥ凡鍙栧緱鐨勬暟鍊笺€�"
        "鎾斁浜掑姩鐜� = 鍚屼竴鎵规湁瀹屾暣鏁版嵁鐨勫笘瀛愶紙鐐硅禐 + 璇勮锛変箣鍜� 梅 鎾斁涔嬪拰銆傜┖鐧戒负缂烘暟鎹€�"
    )
    show_table(stats[["鍝佺墝", "骞冲彴", "璐﹀彿", "宸叉敹褰曞笘瀛�", "鎬绘挱鏀鹃噺", "鎾斁涓綅鏁�", "鎾斁浜掑姩鐜�",
                      "璇勮鎬绘暟", "璇勮涓綅鏁�", "鏈夋挱鏀炬暟鎹�", "鏈夎瘎璁烘暟鎹�", "浜掑姩鐜囨牱鏈�", "涓婚〉"]],
               ["涓婚〉"], "latam-account-performance", {
                   "鎾斁浜掑姩鐜�": st.column_config.NumberColumn(format="percent"),
               })
    st.link_button("鎵撳紑 Modash 鏌ヨ瀹樺彿", MODASH_URL)
    with st.expander("Modash 瀹樺彿鏁版嵁"):
        st.caption("2026-12-16 鏍稿 路 浠ヤ笅鏄� Modash 璐﹀彿鎶ュ憡涓殑 Reels 鎸囨爣锛屼娇鐢ㄦ姤鍛婅嚜宸辩殑鏍锋湰鍜屽彛寰勩€�")
        reports = pd.DataFrame([
            ["@openenglish", 19563, 0.0, 15],
            ["@efenglishlive_espanol", 1492, 0.02, 1],
            ["@camblyamericas", 1102, 0.03, None],
        ], columns=["璐﹀彿", "骞冲潎鎾斁閲�", "浜掑姩鐜囷紙鎶ュ憡鏄剧ず锛�", "骞冲潎璇勮"])
        st.dataframe(
            reports[reports["璐﹀彿"].isin(directory["璐﹀彿"])], hide_index=True,
            column_config={"浜掑姩鐜囷紙鎶ュ憡鏄剧ず锛�": st.column_config.NumberColumn(format="%.2f%%", step=0.01)},
        )
    if query:
        posts = posts[posts[["璐﹀彿", "涓婚", "鍐呭", "琛屽姩寮曞"]].fillna("").agg(" ".join, axis=1)
                      .str.contains(query, case=False, regex=False)]
    trend, ranking = st.tabs(["鍐呭鍙戝竷瓒嬪娍", "鎾斁姒�"])
    with trend:
        if posts.empty:
            st.info("褰撳墠绛涢€夋殏鏃犲凡鏀跺綍甯栧瓙銆�")
        else:
            daily = posts.groupby(["鍙戝竷鏃ユ湡", "鍝佺墝"]).size().unstack(fill_value=0)
            daily.index = pd.to_datetime(daily.index)
            days = pd.date_range(start, RECENT_END, name="鍙戝竷鏃ユ湡")
            st.line_chart(daily.reindex(days, fill_value=0), x_label="鍙戝竷鏃ユ湡", y_label="宸叉敹褰曞笘鏁�")
            st.caption("鎸夋敹褰曟牱鏈粺璁★紝鏈夊彲鑳藉瓨鍦ㄦ湭鏀跺綍甯栧瓙銆�")
    with ranking:
        top = posts.dropna(subset=["鎾斁閲�"]).nlargest(10, "鎾斁閲�")
        show_table(top[["鍙戝竷鏃ユ湡", "鍝佺墝", "涓婚", "鎾斁閲�", "璇勮", "琛屽姩寮曞", "鍘熷笘"]],
                   ["鍘熷笘"], "latam-social-top-views")
    st.subheader(f"瀹樺彿甯栧瓙 路 {len(posts)} 鏉�")
    st.caption(f"鍙戝竷鏃ユ湡 {start} 鑷� {RECENT_END} 路 宸叉暣鐞嗗唴瀹� {posts['鍐呭'].count()} 鏉�")
    st.caption(
        f"浜掑姩閲� = 鐐硅禐 + 璇勮锛屼袱椤归兘鏈夋暟瀛楁墠璁＄畻銆傜┖鐧借〃绀烘湭鍙栧緱鏁版嵁銆�"
        f"鏈壒鍏紑鏁版嵁閲囬泦浜� {DATA['post_details_as_of']}锛屽钩鍙颁互銆屼竾銆嶆樉绀虹殑鏁板瓧涓虹害鏁般€�"
    )
    display = posts[[
        "鍙戝竷鏃ユ湡", "鍝佺墝", "璐﹀彿", "骞冲彴", "褰㈠紡", "涓婚", "鍐呭", "琛屽姩寮曞",
        "鎾斁閲�", "鐐硅禐", "璇勮", "浜掑姩閲�", "鍘熷笘", "鍐呭鑼冨洿", "鏃ユ湡鏉ユ簮",
    ]].rename(columns={"鍐呭": "甯栧瓙鍐呭", "琛屽姩寮曞": "CTA锛堣鍔ㄥ紩瀵硷級"})
    show_table(display, ["鍘熷笘"], "latam-official-posts", {
        "甯栧瓙鍐呭": st.column_config.TextColumn(width="large"),
        "CTA锛堣鍔ㄥ紩瀵硷級": st.column_config.TextColumn(width="medium"),
        **{column: st.column_config.NumberColumn(format="localized")
           for column in ["鎾斁閲�", "鐐硅禐", "璇勮", "浜掑姩閲�"]},
    })


def next_steps():
    render_insights(POSTS, kol_posts(), BRANDS, AS_OF, show_table)


def run_dashboard(kol_home=False):
    st.set_page_config(page_title="鎷夌編绔炲搧鐩戞祴", layout="wide")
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
    st.sidebar.caption("澧ㄨタ鍝� 路 缇庡浗瑗胯瑁� 路 鎷夌編瑗胯璐﹀彿")
    st.sidebar.caption(f"瀹樺彿鏁版嵁蹇収 {RECENT_END}")

    creators_page = st.Page(creators, title="KOL", icon=":material/groups:", url_path="creators", default=kol_home)
    official_page = st.Page(official, title="绀惧獟", icon=":material/campaign:", url_path="official")

    def render_overview():
        overview(official_page, creators_page)

    st.navigation([
        st.Page(render_overview, title="鎬昏", icon=":material/dashboard:", url_path="overview", default=not kol_home),
        official_page,
        creators_page,
        st.Page(next_steps, title="娲炲療", icon=":material/insights:", url_path="insights"),
    ]).run()


if __name__ == "__main__":
    run_dashboard(kol_home=True)
