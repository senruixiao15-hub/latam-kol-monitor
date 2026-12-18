"""Read-only Instagram Q&A. Run from the dashboard checkout with Python 3.11+.
Preview: python toki_qa.py 'Novakids这周发了什么' '哪条播放最高' '链接'
Service: pip install dingtalk-stream==0.24.3
Set TOKI_CLIENT_ID, TOKI_CLIENT_SECRET and TOKI_GROUPS (comma-separated
conversationIds) in the worker's secret store. Run python toki_qa.py --serve
on ONE persistent worker, with latam_social.json kept in sync with main.
Optional TOKI_SNAPSHOT points to an atomically updated local copy.
Never use the outgoing DING_WEBHOOK for replies. No LLM or live scraping.
"""
import asyncio, json, os, re, sys, time
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo
from latam_digest import ACCOUNTS, clean, key

DATA = Path(os.getenv('TOKI_SNAPSHOT', Path(__file__).with_name('latam_social.json')))
DAY = timedelta(days=1)
NAMES = ('Open English','Open English Junior','Novakid','Cambly','Harmon Hall','Preply')
PATTERNS = (r'openenglish(?!junior|jr)',r'openenglish(?:junior|jr)',r'novakids?',r'cambly',r'harmonhall',r'preply')
HELP = '我能查六家 Instagram 官号。试试「Novakid 本周亮点」「Open English 和 Cambly 上周对比」「近7天播放最高」，可追问「原帖」「那上周呢」。'
sessions, seen = {}, {}

def period(q, today):
    monday = today-DAY*today.weekday()
    first = today.replace(day=1)
    dates = re.findall(r'20\d\d-\d\d-\d\d', q)
    if dates:
        return date.fromisoformat(dates[0]), date.fromisoformat(dates[-1])
    if re.search('上周|上星期|lastweek|上一周',q): return monday-7*DAY,monday-DAY
    if re.search('这周|这一周|本周|本星期|thisweek',q): return monday,today
    if '昨天' in q or '昨日' in q or 'yesterday' in q: return today-DAY,today-DAY
    if '今天' in q or 'today' in q: return today,today
    if '上月' in q or '上个月' in q or 'lastmonth' in q: return (first-DAY).replace(day=1),first-DAY
    if '本月' in q or '这个月' in q or 'thismonth' in q: return first,today
    n = re.search(r'(?:近|过去|last)(\d{1,3})(?:天|days)',q)
    if n: return today-(int(n[1])-1)*DAY,today
    if '最近一周' in q: return today-6*DAY,today

def collect(d,brand,start,end):
    out={}
    for row in d['posts']+d['grid_posts']:
        if row[0]!=brand or row[1]!='@'+ACCOUNTS[NAMES.index(brand)] or not str(start)<=row[2]<=str(end): continue
        code=key(row)
        if not re.fullmatch(r'https://(?:www\.)?instagram\.com/(?:[\w.]+/)?(?:reel|p|tv)/[\w-]+/?',row[8]): continue
        title,desc,cta,v,l,c=d['post_details'].get(code,[None]*6)
        title=title or row[5] or row[4]
        if brand=='Preply' and not (d['metadata'].get(code,{}).get('spanish') or '西语' in title+row[3]): continue
        out[code]=(row[2],clean(title),row[8],v,l+c if None not in (l,c) else None,clean(cta))
    return sorted(out.values(),reverse=True)

def summarize(brand,rows,metric,only):
    label='播放' if metric==3 else '赞评合计'
    ranked=sorted([r for r in rows if r[metric] is not None],key=lambda r:-r[metric])
    lines=[f'**{brand}** · 收录 {len(rows)} 条，{len(ranked)} 条有{label}数据']
    if not rows: return lines,[]
    if not only:
        themes=[(sum(word in r[1] for r in rows),word) for word in ('圣诞','厨房','试听','旅行','手工','口语')]
        count,word=max(themes)
        if count>=2: lines.append(f'{count} 条围绕「{word}」，包括'+'、'.join(r[1] for r in rows if word in r[1])[:65]+'。')
        if sum('收藏' in r[5] for r in rows)>=2: lines.append('多条帖子邀请家长收藏，方便之后带孩子一起练习。')
    if len(rows)==1 and rows[0][5]: lines.append('互动引导 · '+rows[0][5])
    if not ranked: lines.append('指标不足，无法排名。以下按发布日期列举。')
    picks=(ranked if ranked else rows)[:1]
    if not only: picks += [r for r in rows if r not in picks][:2]
    for r in picks:
        value='' if r[metric] is None else f' · {label} {r[metric]:,}'
        lines.append(f'{r[0][5:]} [{r[1]}]({r[2]}){value}')
    return lines,picks

def answer(text,user,today=None):
    now=time.monotonic()
    for k in list(sessions):
        if sessions[k][0]<now: del sessions[k]
    today=today or datetime.now(ZoneInfo('Asia/Shanghai')).date()
    q=re.sub(r'\s+','',text.lower())[:400]
    if re.search('kol|达人|粉丝|广告|tiktok|facebook|youtube',q): return '当前只查 Instagram 官号，暂不能核实达人、广告、粉丝及其他平台数据。'
    prev=sessions.get(user)
    brands=[b for b,p in zip(NAMES,PATTERNS) if re.search(p,q)]
    if re.search('全部|六家|所有',q): brands=list(NAMES)
    try: span=period(q,today)
    except ValueError: return '请使用有效日期，例如 2026-12-07 至 2026-12-13。'
    if not brands and not span and re.search('原帖|链接|links?',q):
        if not prev or not prev[3]: return '还没有可引用的帖子，请先查询品牌和时间。'
        return '\n\n'.join(f'[{r[1]}]({r[2]})' for r in prev[3])
    if not brands and not span and not re.search('最高|最好|亮点|总结|播放|互动|赞评|best|top',q): return HELP
    if not brands: brands=prev[1] if prev else []
    if not brands: return HELP
    start,end=span or (prev[2] if prev else period('本周',today))
    if start>end or start>today: return '请检查日期范围，起始日不能晚于结束日或今天。'
    d=json.loads(DATA.read_text(encoding='utf-8'))
    cutoff=date.fromisoformat(d['as_of'])
    sessions[user]=(now+1200,brands,(start,end),[])
    if start>cutoff: return f'快照截至 {cutoff}，还没有覆盖所查日期，无法判断是否发帖。'
    out=[f'**Instagram 官号** · {start} 至 {min(end,cutoff)}',f'快照截至 {cutoff}'+('，所查时段尚未覆盖完整。' if end>cutoff else '，仅统计已收录帖子。')]
    metric=4 if re.search('互动|赞评|engagement',q) else 3
    only=bool(re.search('最高|最好|best|top',q))
    if only: out.append('按各账号已知指标取最高一条，缺失值不参与排名。')
    for b in brands:
        lines,picks=summarize(b,collect(d,b,start,min(end,cutoff)),metric,only or len(brands)>2)
        out+=lines
        sessions[user][3].extend(picks)
    out.append('[查看看板](https://latam-kol-monitor.streamlit.app/official)')
    return '\n\n'.join(out)

def receive(raw,allowed):
    group=raw.get('conversationId')
    user=raw.get('senderStaffId') or raw.get('senderId')
    mid=raw.get('msgId')
    if str(raw.get('conversationType'))!='2' or group not in allowed or not user or not mid or raw.get('msgtype')!='text': return
    if raw.get('isInAtList') is False or raw.get('senderId')==raw.get('chatbotUserId') and raw.get('senderId'): return
    now=time.monotonic()
    for k in list(seen):
        if seen[k]<now: del seen[k]
    if (group,mid) in seen: return
    seen[group,mid]=now+3600
    try: return answer(raw['text']['content'],(group,user))
    except (OSError,KeyError,ValueError,TypeError,IndexError): return '读取快照失败，请稍后再试。'

def serve():
    import dingtalk_stream as sdk
    allowed={s.strip() for s in os.environ['TOKI_GROUPS'].split(',') if s.strip()}
    if not allowed: raise SystemExit('Set TOKI_GROUPS first')
    class Handler(sdk.ChatbotHandler):
        async def process(self, callback):
            reply=receive(callback.data,allowed)
            if reply:
                message=sdk.ChatbotMessage.from_dict(callback.data)
                result=await asyncio.to_thread(self.reply_markdown,'Toki｜竞品问答',reply,message)
                if not result or result.get('errcode')!=0: print('Reply not confirmed',file=sys.stderr)
            return sdk.AckMessage.STATUS_OK,'OK'
    client=sdk.DingTalkStreamClient(sdk.Credential(os.environ['TOKI_CLIENT_ID'],os.environ['TOKI_CLIENT_SECRET']))
    client.register_callback_handler(sdk.ChatbotMessage.TOPIC, Handler())
    client.start_forever()

if __name__=='__main__':
    if sys.argv[1:]==['--serve']: serve()
    else:
        for query in sys.argv[1:]: print(answer(query,'local'))
