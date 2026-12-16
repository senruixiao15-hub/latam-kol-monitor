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
US_MARKET = "缇庡浗瑗胯瑁�"
MISSING_TARGETING = "褰撳墠鍙拌处鏈褰曡冻澶熺殑缇庡浗瑗胯瑁斿畾鍚戣瘉鎹€�"


def references(frame):
    links = []
    for position, url in enumerate(frame["鍘熷笘"].dropna().drop_duplicates().head(3), 1):
        parsed = urlsplit(url)
        if parsed.scheme in {"http", "https"} and parsed.netloc:
            links.append(f"[鍘熷笘 {position}]({url})")
    return " 路 ".join(links)


def cta_group(series):
    text = series.fillna("")
    result = pd.Series("鍏朵粬鎴栨湭鏍稿疄", index=series.index)
    for label, pattern in [
        ("绔欏唴浜掑姩", r"鍏虫敞|鐐硅禐|鏀惰棌|鍒嗕韩|鐣欒█|璇勮"),
        ("涓婚〉鎴栧閾�", r"涓婚〉|閾炬帴|绠€浠�"),
        ("浼樻儬", r"浼樻儬|鎶樻墸|鎶榺浼樻儬鐮�"),
        ("璇曞惉", r"璇曞惉|璇曡"),
        ("璇勮鍏抽敭璇�", r"璇勮.{0,5}(?:[A-Z]{2,}|[+锛媇)"),
    ]:
        result = result.mask(text.str.contains(pattern, regex=True), label)
    return result


def insight_cards(social, kol, start, end):
    cards = []
    window = f"{start} 鑷� {end}"
    for label, frame in [("瀹樺彿", social), ("杈句汉", kol)]:
        if frame.empty:
            continue
        counts = frame.groupby("鍝佺墝").size().sort_values(ascending=False)
        leaders = counts[counts.eq(counts.iloc[0])].index
        brand = "銆�".join(leaders)
        sample = frame[frame["鍝佺墝"].isin(leaders)]
        measured = frame["鎾斁閲�"].notna().sum()
        cards.append({
            "finding": f"{label}鏍锋湰涓紝{brand} 鐨勫彲瑙佽褰曟渶澶�",
            "evidence": f"{window} 路 {len(frame)} 鏉°€亄len(counts)} 瀹跺搧鐗屻€倇brand} 鍚勬湁 {counts.iloc[0]} 鏉°€傛挱鏀炬暟鎹� {measured}/{len(frame)}銆倇references(sample)}",
            "why": "杩欏彲鑳藉弽鏄犺鍝佺墝鐨勫唴瀹硅妭濂忥紝涔熷彲鑳藉彈璐﹀彿瑕嗙洊鍜屾姭闇叉柟寮忓奖鍝嶃€�",
            "learning": "鍙紭鍏堟媶瑙ｆ湁閲嶅鍑虹幇鐨勮〃杈撅紝鍝佺墝鏀跺綍閲忓彧鑳戒綔涓鸿瀵熺嚎绱€€�",
            "strategy": "鎸夊悓绛夌殑璐﹀彿鍜屾棩鏈熻寖鍥村鏍稿唴瀹硅妭濂忥紝鍗曠嫭璁板綍瀹氫綅銆佸崠鐐瑰拰鎵挎帴璺緞銆�",
            "confidence": "鍒濇瑙傚療",
        })
        ctas = cta_group(frame["琛屽姩寮曞"])
        known = frame.assign(CTA=ctas)[ctas.ne("鍏朵粬鎴栨湭鏍稿疄")]
        if len(known) >= 2:
            counts = known["CTA"].value_counts()
            if counts.iloc[0] >= 2 and (len(counts) == 1 or counts.iloc[0] > counts.iloc[1]):
                leading = counts.index[0]
                cards.append({
                    "finding": f"{label}鏍锋湰鍙嶅浣跨敤銆寋leading}銆嶆壙鎺�",
                    "evidence": f"{window} 路 {len(known)} 鏉℃湁鍙綊绫� CTA锛屽叾涓� {counts.iloc[0]} 鏉″睘浜庛€寋leading}銆嶃€倇references(known[known['CTA'].eq(leading)])}",
                    "why": "閲嶅浣跨敤鍙兘鏄负浜嗚鐢ㄦ埛鐞嗚В涓嬩竴姝ャ€傜幇鏈夊彴璐︽病鏈夌偣鍑绘垨棰勭害鏁版嵁銆�",
                    "learning": "鎶婂唴瀹逛换鍔″拰鎵挎帴浠诲姟鍒嗗紑璇勪及锛岃褰曚粠鍐呭鍒板挩璇㈡垨璇曞惉鐨勬瘡涓€姝ャ€�",
                    "strategy": "鍏堢‘淇濈ぞ濯掍富椤点€佺淇″拰棰勭害鍏ュ彛鐨勮瑷€涓庨鏈熶竴鑷达紝鍐嶅喅瀹氫綍鏃舵墿澶у娴併€�",
                    "confidence": "鍒濇瑙傚療",
                })
    cards.append({
        "finding": "缇庡浗瑗胯瑁斿搴渶瑕佸彲閫夋嫨鐨勬矡閫氳瑷€",
        "evidence": f"2023-09-20 鍙戝竷锛�3,029 鍚嶇編鍥芥媺涓佽鎴愬勾浜恒€�63% 鑷冲皯鏈夋椂浣跨敤 Spanglish锛屽弻璇汉缇や负 77%銆俒Pew 鐮旂┒]({LANGUAGE_SOURCE})",
        "why": "鐮旂┒璁板綍鐨勬槸鑷姤璇█瀹炶返銆傚璇剧▼娌熼€氱殑褰卞搷浠嶉渶鐢ㄥ闀垮弽棣堥獙璇併€�",
        "learning": "缇庡浗瑗胯瑁斿搴唴閮ㄦ湁鏄庢樉鐨勮瑷€宸紓锛岄渶瑕佷簡瑙ｅ闀夸笌瀛╁瓙鍚勮嚜鐨勮瑷€涔犳儻銆�",
        "strategy": "瑗胯鍐呭鎵挎帴瀹堕暱娌熼€氾紝鎻愪緵娓呮櫚鐨勮嫳鏂囦笌瑗胯淇℃伅鍏ュ彛銆�",
        "confidence": "宸查獙璇佺爺绌� 路 绛栫暐寰呴獙璇�",
    })
    cards.append({
        "finding": "娓犻亾鎶曞叆搴斿尯鍒嗗叏鍥藉钩鍙拌秼鍔夸笌鐩爣瀹堕暱瑙﹁揪",
        "evidence": f"Pew 2026-10-19 鍙戝竷鐨勭編鍥芥垚浜鸿皟鏌ユ樉绀猴紝YouTube 涓� Facebook 浣跨敤杈冨箍锛岀害鍗婃暟浣跨敤 Instagram銆俒鍏ㄥ浗骞冲彴璋冩煡]({PLATFORM_SOURCE})",
        "why": "骞冲彴瑕嗙洊鍙兘鎻愪緵鎺ヨЕ鏈轰細銆傜洰鏍囧闀夸娇鐢ㄤ範鎯強杞寲杩橀渶鍙﹁鏍稿疄銆�",
        "learning": "鐢ㄨ鐩栬秼鍔跨‘瀹氬€欓€夋笭閬擄紝鐢ㄧ編鍥借タ璇瀹堕暱鍙嶉鍜岃瘯鍚摼璺垽鏂姇鍏ャ€�",
        "strategy": "浼樺厛瀹屽杽 Instagram 鍝佺墝涓婚〉鍙婂父瑙侀棶棰樻壙鎺ワ紝鍏朵粬骞冲彴鏍规嵁鐩爣鍙椾紬鍜屽挩璇㈡暟鎹啀鎵╁睍銆�",
        "confidence": "鍏ㄥ浗璋冩煡 路 鐩爣甯傚満寰呴獙璇�",
    })
    if len(cards) < 3:
        cards.insert(0, {
            "finding": "褰撳墠鍛ㄦ湡閫傚悎鏍搁獙瑕嗙洊锛屾殏闅惧垽鏂珵鍝佸彉鍖�",
            "evidence": f"{window} 路 鏈夋槑纭競鍦哄綊灞炵殑瀹樺彿 {len(social)} 鏉°€佽揪浜� {len(kol)} 鏉°€倇references(pd.concat([social, kol]))}",
            "why": "鍏ㄧ悆鎴栬タ璇€氱敤鍐呭缂哄皯鏄庣‘鐨勭編鍥借タ璇甯傚満璇佹嵁銆傚彂甯冩椂闂存垨浜掑姩涔熷彲鑳界己澶便€�",
            "learning": "绔炲搧绌虹櫧闇€瑕佷笌閲囬泦绌虹櫧鍒嗗紑澶勭悊銆�",
            "strategy": "鍏堣ˉ鍏呯編鍥藉畾鍚戠殑瀹樻柟鍐呭銆佽揪浜烘姭闇插拰瀹堕暱璇勮锛屽啀璋冩暣璧勬簮浼樺厛绾с€�",
            "confidence": "瑕嗙洊璇勪及",
        })
    return cards[:5]


def write_history(path, reports, manual=None):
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
        st.markdown(f"**Finding锝渰card['finding']}**")
        for key, title in [("evidence", "Evidence"), ("why", "Why"), ("learning", "Learning"), ("strategy", "Strategy")]:
            st.markdown(f"**{title}**銆€{card[key]}")


def render_social(social, related, brands, show_table):
    st.subheader("绔炲搧妯悜瀵规瘮")
    summary = social.groupby("鍝佺墝").agg(瀹樺彿甯�=("鍘熷笘", "size"), 鏈夋挱鏀�=("鎾斁閲�", "count"), 鎾斁涓綅鏁�=("鎾斁閲�", "median"))
    summary = summary.reindex(brands)
    summary[["瀹樺彿甯�", "鏈夋挱鏀�"]] = summary[["瀹樺彿甯�", "鏈夋挱鏀�"]].fillna(0).astype(int)
    show_table(summary.rename_axis("鍝佺墝").reset_index(), [], "us-insights-social-comparison")
    if social.empty:
        st.info(MISSING_TARGETING)
    if not social.empty:
        categories = social.assign(涓婚=social["涓婚"].fillna("鏈垎绫�")).groupby("涓婚").agg(
            甯栨暟=("鍘熷笘", "size"), 鏈夋挱鏀�=("鎾斁閲�", "count"), 鎾斁涓綅鏁�=("鎾斁閲�", "median"))
        st.subheader("鍐呭绫诲瀷鍙婅〃鐜�")
        st.bar_chart(categories["甯栨暟"], horizontal=True)
        show_table(categories.reset_index(), [], "us-insights-social-types")
        measured = categories[categories["鏈夋挱鏀�"].ge(2)]
        if not measured.empty:
            st.bar_chart(measured["鎾斁涓綅鏁�"], horizontal=True)
            st.caption("浠呮瘮杈冭嚦灏戞湁涓ゆ潯鎾斁璁板綍鐨勪富棰樸€�")
        monthly = social.assign(鏈堜唤=social["鍙戝竷鏃ユ湡"].str[:7]).groupby(["鏈堜唤", "鍝佺墝"]).size().unstack(fill_value=0)
        st.bar_chart(monthly, x_label="鏈堜唤", y_label="宸叉敹褰曞畼鍙峰笘")
        st.bar_chart(social.assign(CTA=cta_group(social["琛屽姩寮曞"]))["CTA"].value_counts(), horizontal=True)
        show_table(social[["鍙戝竷鏃ユ湡", "鍝佺墝", "涓婚", "褰㈠紡", "鍐呭", "琛屽姩寮曞", "鎾斁閲�", "鍘熷笘"]],
                   ["鍘熷笘"], "us-insights-social-evidence")
    if not related.empty:
        st.subheader("缇庡浗鍦烘櫙妗堜緥 路 甯傚満褰掑睘寰呮牳")
        st.caption("鍐呭娑夊強缇庡紡琛ㄨ揪銆傜編鍥介鏉愭槸鏈湴鍖栫嚎绱紝浠ヤ笅妗堜緥鍦ㄤ笂鏂圭洰鏍囧競鍦虹粺璁′箣澶栥€�")
        show_table(related[["鍙戝竷鏃ユ湡", "鍝佺墝", "涓婚", "鍐呭", "琛屽姩寮曞", "鎾斁閲�", "鍘熷笘"]],
                   ["鍘熷笘"], "us-insights-social-related")
    st.caption("灞傜骇銆佸彛鎾� Hook銆佸彊浜嬨€佸嚭闀滀汉鐗┿€佸搧鐗� IP 鍜屾姇鏀惧綊鍥犻渶瑕侀€愭潯鏍搁獙銆傜幇鏈夊垎绫讳緷鎹负鍙拌处涓婚涓� CTA銆�")


def render_kol(selected, annual, brands, start, end, show_table):
    st.subheader("鍚堜綔瑙勬ā銆佽妭濂忎笌杈句汉缁勫悎")
    st.caption(f"褰撳墠绛涢€� {start} 鑷� {end} 路 杩戜竴骞村洖椤惧崟鍒�")
    comparison = selected.groupby("鍝佺墝").agg(鍚堜綔甯�=("鍘熷笘", "size"), 鏈夋挱鏀�=("鎾斁閲�", "count"), 鎾斁涓綅鏁�=("鎾斁閲�", "median"))
    comparison["杈句汉璐﹀彿"] = selected.drop_duplicates(["鍝佺墝", "骞冲彴", "璐﹀彿"]).groupby("鍝佺墝").size()
    comparison = comparison.reindex(brands)
    count_columns = ["鍚堜綔甯�", "杈句汉璐﹀彿", "鏈夋挱鏀�"]
    comparison[count_columns] = comparison[count_columns].fillna(0).astype(int)
    show_table(comparison.rename_axis("鍝佺墝").reset_index(), [], "us-insights-kol-comparison")
    if selected.empty:
        st.info("鎵€閫夊懆鏈熸病鏈夋敹褰曟湁鏄庣‘甯傚満褰掑睘鐨勮揪浜哄悎浣溿€�")
    if not annual.empty:
        monthly = annual.assign(鏈堜唤=annual["鍙戝竷鏃ユ湡"].str[:7]).groupby(["鏈堜唤", "鍝佺墝"]).size().unstack(fill_value=0)
        month_index = pd.period_range(annual.attrs["start"], end, freq="M").astype(str)
        st.bar_chart(monthly.reindex(month_index, fill_value=0), x_label="鍙戝竷鏃ユ湡鏈堜唤", y_label="宸叉敹褰曞悎浣滃笘")
        st.caption(f"杩戜竴骞村洖椤� {annual.attrs['start']} 鑷� {end} 路 {len(annual)} 鏉″凡鏀跺綍鍚堜綔銆傜┖鏈堣〃绀烘湭鏀跺綍銆�")
        repeats = annual.groupby(["鍝佺墝", "骞冲彴", "璐﹀彿"]).size()
        st.write(f"鍚屽搧鐗岄噸澶嶅嚭鐜扮殑杈句汉璐﹀彿 {int(repeats.gt(1).sum())} 涓€傞暱鏈熷悎浣滀笌瀛ｈ妭鎬ч渶瑕佹洿闀夸笖鏇村畬鏁寸殑瑙傛祴銆�")
        last = annual.sort_values("鍙戝竷鏃ユ湡").drop_duplicates(["骞冲彴", "璐﹀彿"], keep="last").copy()
        followers = pd.to_numeric(last["绮変笣閲�"], errors="coerce")
        last["绛夌骇"] = pd.cut(followers, [-1, 99999, 499999, 999999, float("inf")],
                           labels=["Nano", "Micro", "Macro", "Mega"]).astype("string").fillna("绮変笣鏁版湭鐭�")
        show_table(last.groupby("绛夌骇").size().rename("璐﹀彿鏁�").reset_index(), [], "us-insights-kol-tiers")
        st.subheader("浠ｈ〃鎬у悎浣滀笌 CTA")
        show_table(annual.sort_values("鍙戝竷鏃ユ湡", ascending=False)[
            ["鍙戝竷鏃ユ湡", "鍝佺墝", "璐﹀彿", "鍐呭", "琛屽姩寮曞", "鎾斁閲�", "鍚堜綔渚濇嵁", "鍘熷笘"]
        ], ["鍘熷笘"], "us-insights-kol-cases")
    st.subheader("KOL Selection Criteria")
    st.write("浼樺厛鏍稿疄缇庡浗鍙椾紬鍗犳瘮銆佺編鍥界敓娲昏澧冦€佸搴垨鏁欒偛鍐呭鐩稿叧鎬э紝浠ュ強杩戞湡鏃ュ父鍐呭鐨勬挱鏀句腑浣嶆暟銆�"
             "鎶婅繖浜涗俊鎭笌缇庡浗瑗胯瑁斿闀跨殑瀹為檯瑙﹁揪浜ゅ弶楠岃瘉锛屽啀鍐冲畾杈句汉绛夌骇缁勫悎銆�")
    st.subheader("KOL Content Strategy")
    st.write("閫夋嫨鎿呴暱鐢ㄧ湡瀹炵敓娲昏瀛︿範闇€姹傜殑鍒涗綔鑰咃紝鏄庣‘閫傜敤浜虹兢銆佽绋嬩綋楠屽拰棰勭害鎵挎帴銆�"
             "鎸夌湡瀹炲悎浣滆〃鐜板拰璇曞惉璐ㄩ噺鍒ゆ柇鏄惁澶嶆姇銆傚綋鍓嶆牱鏈笉瓒充互姣旇緝杈句汉绫诲瀷銆佸唴瀹瑰舰寮忔垨妞嶅叆鏂瑰紡鐨勮〃鐜般€�")


def render_audience(kol, show_table):
    st.subheader("宸查獙璇佷簨瀹�")
    st.markdown(f"- **璇█涓庤韩浠�**銆€63% 鑷冲皯鏈夋椂浣跨敤 Spanglish锛�78% 璁や负浼氳瑗胯骞堕潪鎷ユ湁瑗胯瑁旇韩浠界殑蹇呰鏉′欢銆�3,029 鍚嶇編鍥芥媺涓佽鎴愬勾浜猴紝2023-09-20 鍙戝竷銆俒Pew 鐮旂┒]({LANGUAGE_SOURCE})")
    st.markdown(f"- **骞冲彴瓒嬪娍**銆€YouTube銆丗acebook 鍦ㄧ編鍥芥垚骞翠汉涓緝甯哥敤锛岀害鍗婃暟浣跨敤 Instagram銆傝皟鏌ラ潰鍚戝叏缇庢垚骞翠汉锛�2026-10-19 鍙戝竷銆俒Pew 骞冲彴璋冩煡]({PLATFORM_SOURCE})")
    st.subheader("鍙拌处瑙傚療")
    profile = kol.copy()
    for column in ["缇庡浗鍙椾紬%", "瑗胯鍙椾紬%"]:
        profile[column] = pd.to_numeric(profile[column].astype("string").str.rstrip("%"), errors="coerce")
    profile = profile.dropna(subset=["缇庡浗鍙椾紬%"]).sort_values("鍙戝竷鏃ユ湡", ascending=False).drop_duplicates(["骞冲彴", "璐﹀彿"])
    st.caption("Modash 鐨勫浗瀹舵瘮渚嬩笌璇█姣斾緥涓轰袱涓崟鐙淮搴︺€傚彴璐︾己灏戜袱鑰呬氦闆嗭紝涔熸湭鏍稿疄鏃忚鍙ｅ緞銆�")
    if not profile.empty:
        show_table(profile[["鍝佺墝", "璐﹀彿", "骞冲彴", "缇庡浗鍙椾紬%", "瑗胯鍙椾紬%", "鍘熷笘"]], ["鍘熷笘"], "us-insights-audience")
    else:
        st.info("鎵€閫夎寖鍥村唴娌℃湁鍙敤鐨勮揪浜虹編鍥藉彈浼楁瘮渚嬨€�")
    st.subheader("寰呴獙璇佸亣璁�")
    st.write("缇庡浗瀛︽牎娌熼€氥€佸瀛愬紑鍙ｄ俊蹇冨拰瀹堕暱鐞嗚В璇剧▼瀹夋帓锛屽彲鑳芥槸鍊煎緱鐮旂┒鐨勯渶姹傘€�"
             "鐜版湁鍙拌处鍙湁閮ㄥ垎璇勮鏁伴噺锛岀己灏戝彲鏍稿疄鐨勫闀胯瘎璁烘枃鏈€傚菇榛樺亸濂姐€佽妭鏃ョ儹鐐广€佷粯璐归【铏戝拰鍝佺墝淇′换鍥犵礌锛岄渶鐢ㄥ甫鏃ユ湡鐨勮瘎璁恒€佽璋堟垨鍜ㄨ鏁版嵁楠岃瘉銆�")


def render_strategy(annual, start, end):
    st.subheader("闃舵閲嶇偣")
    st.caption(f"{start} 鑷� {end} 路 鍚姩闃舵寤鸿锛岄娆′笌鍐呭姣斾緥灞炰簬杩愯惀璧风偣銆�")
    items = [
        ("P0", "鏄庣‘瀹跺涵浠峰€煎拰璇█鎵挎帴", "浠ュ瀛愬湪缇庡浗瀛︽牎鍙婄敓娲讳腑鐨勮嫳璇紑鍙ｈ兘鍔涗负浼犳挱鏂瑰悜銆傜敤娓呮櫚瑗胯璇存槑閫傞緞鑼冨洿銆佸笀璧勩€佽鍫備綋楠屻€佽闃呭拰璇曞惉娴佺▼锛屾彁渚涜嫳鏂囦俊鎭叆鍙ｃ€�", "涓婚〉鍒版湁鏁堝挩璇㈢巼銆侀绾﹀畬鎴愮巼"),
        ("P0", "鍏堝缓绔嬬ぞ濯掑唴瀹瑰拰骞垮憡鎵挎帴", "浠� Instagram 浣滀负鍐呭涓婚樀鍦帮紝姣忓懆鍏堝彂甯� 3 娆°€傚父璁剧編鍥藉鏍′笌瀹跺涵鍦烘櫙銆佽鍫備笌鏁欏鏂规硶銆佸闀跨瓟鐤戜笁涓爮鐩€侳acebook 鎵挎帴甯歌闂锛孻ouTube 瑙嗛暱鍐呭闇€姹傛帹杩涖€�", "涓婚〉璁块棶銆佹湁鏁堝挩璇笌瀹為檯鍒拌"),
        ("P1", "鍏堜俊浠伙紝鍐嶆墿澶у悎浣�", "璧锋鍐呭閰嶆瘮寤鸿涓哄惛寮� 30%銆佷骇鍝佷笌淇′换 50%銆佽瘯鍚� 20%銆備紭鍏堟嫑鍕熺鍚堢編鍥藉彈浼楄瘉鎹殑 Nano 鍜� Micro 瀹跺涵鍙婃暀鑲茶揪浜恒€侻acro 鎴� Mega 绛夊埌鎵挎帴绋冲畾鍚庡啀璇勪及銆�", "鐩爣浜虹兢鍗犳瘮銆佹湁鏁堥绾︿笌鍒拌璐ㄩ噺"),
    ]
    for priority, title, decision, indicator in items:
        with st.container(border=True):
            st.markdown(f"**{priority}锝渰title}**")
            st.write(decision)
            st.caption(f"澶嶇洏鎸囨爣 路 {indicator}")
    st.caption(f"绛栫暐璇佹嵁 路 Pew 璇█鍙婂钩鍙扮爺绌讹紝杩戜竴骞� {len(annual)} 鏉℃湁甯傚満褰掑睘鐨勮揪浜烘牱鏈€�")
    st.markdown(f"[璇█鐮旂┒]({LANGUAGE_SOURCE}) 路 [骞冲彴鐮旂┒]({PLATFORM_SOURCE})" + (f" 路 {references(annual)}" if len(annual) else ""))
    if not annual.empty:
        brand = annual["鍝佺墝"].value_counts()
        st.write(f"杩戜竴骞磋瘉鎹泦涓湪 {brand.index[0]}锛坽brand.iloc[0]}/{len(annual)} 鏉★級銆�"
                 "浼樺厛鐢ㄥ凡鏍稿疄鐨勫悎浣滄媶瑙ｇ編鍥界敓娲昏澧冨拰寮曞鍔ㄤ綔锛屽啀鐢ㄥ搴暀鑲茬被杈句汉楠岃瘉涓� 51Talk 鐨勫尮閰嶅害銆�")
    with st.expander("Next Steps"):
        st.write("鍏堟牳瀵圭編鍥借タ璇瀹堕暱甯搁棶闂銆佹牳楠岃揪浜哄彈浼楀拰瀵归綈棰勭害鍙ｅ緞銆傚唴瀹规媿鎽勫強娴嬭瘯鏂规鍦ㄦ笭閬撱€佸彈浼楀拰鎵挎帴纭鍚庡啀鎺掓湡銆�")


def render_insights(posts, creators, brands, as_of, show_table):
    st.title("娲炲療涓庣瓥鐣ュ缓璁�")
    cutoff = as_of.normalize()
    st.caption(f"缇庡浗瑗胯瑁� 路 瀹樺彿蹇収 {cutoff:%Y-%m-%d} 路 KOL 鍥為【鏈€澶氳繎涓€骞�")
    option = st.radio("鍙戝竷鏃ユ湡", ["杩� 7 澶�", "杩� 30 澶�", "杩� 90 澶�", "鑷畾涔�"], index=1, horizontal=True)
    if option == "鑷畾涔�":
        dates = st.date_input("鑷畾涔夋棩鏈熻寖鍥�", (cutoff.date() - pd.Timedelta(days=29), cutoff.date()), max_value=cutoff.date())
        if len(dates) != 2:
            st.info("璇烽€夋嫨璧锋鏃ユ湡銆�")
            return
        start, end = (pd.Timestamp(date) for date in dates)
    else:
        start, end = cutoff - pd.Timedelta(days=int(option.split()[1]) - 1), cutoff
    start_date, end_date = start.date().isoformat(), end.date().isoformat()
    annual_start = (end - pd.DateOffset(years=1) + pd.Timedelta(days=1)).date().isoformat()
    social_scope = posts["鍐呭鑼冨洿"].eq(US_MARKET)
    kol_scope = creators["鐩爣甯傚満"].eq(US_MARKET)
    social = posts[social_scope & posts["鍙戝竷鏃ユ湡"].between(start_date, end_date)]
    annual = creators[kol_scope & creators["鍙戝竷鏃ユ湡"].between(annual_start, end_date)].copy()
    annual.attrs["start"] = annual_start
    kol = annual[annual["鍙戝竷鏃ユ湡"].ge(start_date)]
    lookback = creators[creators["鍙戝竷鏃ユ湡"].between(start_date, end_date)
                        & creators["鍙戝竷鏃ユ湡"].ge(annual_start)
                        & creators["鐩爣甯傚満"].fillna("").isin(["", "寰呮牳楠�", US_MARKET])]
    related = posts[~social_scope & posts["鍙戝竷鏃ユ湡"].between(start_date, end_date)
                    & posts["涓婚"].fillna("").str.contains(r"缇庡紡|缇庡浗", regex=True)]
    reports = []
    week_end = cutoff - pd.Timedelta(days=cutoff.weekday() + 1)
    month_start = cutoff.replace(day=1)
    for title, left, right in [
        ("鍛ㄦ姤", week_end - pd.Timedelta(days=6), week_end),
        ("鏈堟姤", month_start - pd.DateOffset(months=1), month_start - pd.Timedelta(days=1)),
    ]:
        first, last = left.date().isoformat(), right.date().isoformat()
        reports.append((title, first, last, insight_cards(
            posts[social_scope & posts["鍙戝竷鏃ユ湡"].between(first, last)],
            creators[kol_scope & creators["鍙戝竷鏃ユ湡"].between(first, last)], first, last)))
    cards = insight_cards(social, kol, start_date, end_date)
    core, social_tab, kol_tab, audience, strategy = st.tabs(
        ["鏍稿績 Learning", "绀惧獟娲炲療", "KOL 娲炲療", "鏈湴鐢ㄦ埛娲炲療", "51Talk 绛栫暐寤鸿"]
    )
    with core:
        st.caption(f"{start_date} 鑷� {end_date} 路 瀹樺彿 {len(social)} 鏉� 路 杈句汉 {len(kol)} 鏉℃湁鏄庣‘甯傚満褰掑睘")
        regenerate = st.button("閲嶆柊鐢熸垚骞朵繚瀛樺綋鍓嶆礊瀵�")
        path = Path(__file__).parent / "data" / "us_hispanic_insight_history.sqlite3"
        try:
            history = write_history(path, reports, ("鑷畾涔夊揩鐓�", start_date, end_date, cards) if regenerate else None)
            if regenerate:
                st.success("褰撳墠娲炲療宸查噸鏂拌绠楀苟淇濆瓨銆傚悓鍛ㄦ湡銆佸悓鍐呭淇濈暀涓€鐗堛€�")
        except sqlite3.Error:
            history = []
            st.warning("褰撳墠杩愯鐜鏃犳硶淇濆瓨鍘嗗彶鐗堟湰銆�")
        selected = st.radio("娲炲療鍛ㄦ湡", ["褰撳墠绛涢€�", "鏈€杩戝畬鏁村懆", "鏈€杩戝畬鏁存湀"], horizontal=True)
        report_cards = cards
        if selected != "褰撳墠绛涢€�":
            _, first, last, report_cards = reports[0 if selected == "鏈€杩戝畬鏁村懆" else 1]
            st.caption(f"{first} 鑷� {last}")
        for card in report_cards:
            render_card(card)
        with st.expander("鍘嗗彶娲炲療"):
            if history:
                position = st.selectbox("淇濆瓨鐗堟湰", range(len(history)),
                                        format_func=lambda i: f"{history[i][0]}  {history[i][1]} 鑷� {history[i][2]}  路  {history[i][4]}")
                for card in json.loads(history[position][3]):
                    render_card(card)
            else:
                st.info("鏆傛棤鍙鍙栫殑鍘嗗彶鐗堟湰銆�")
            st.caption("鍛ㄣ€佹湀蹇収鍦ㄦ墦寮€椤甸潰鏃舵寜鏈€鏂版暟鎹埅姝㈡棩鐢熸垚銆�")
    with social_tab:
        render_social(social, related, brands, show_table)
    with kol_tab:
        render_kol(kol, annual, brands, start_date, end_date, show_table)
    with audience:
        render_audience(lookback, show_table)
    with strategy:
        render_strategy(annual, start_date, end_date)
