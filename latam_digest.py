"""51Talk LATAM • Instagram official accounts. Python 3.11+, standard library."""
import base64, hashlib, hmac, json, os, re, subprocess, time
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import quote_plus, urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler
from zoneinfo import ZoneInfo

ROOT = Path('latam_social.json')
ENV = os.environ.get
DAY = timedelta(days=1)
ACCOUNTS = ('openenglish','openenglishjunior','novakid_latam','camblyamericas','harmonhallmx','preply')
TZ = ZoneInfo('Asia/Shanghai')

def require(ok, msg):
    if not ok:
        raise ValueError(msg)

class Direct(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None

def request(url, headers, body=None):
    try:
        require(urlsplit(url).scheme == 'https', 'HTTPS required')
        req = Request(url, body, headers)
        with build_opener(Direct).open(req, timeout=35) as response:
            raw = response.read(8000001)
            require(len(raw)<=8000000, 'response too large')
            return json.loads(raw)
    except Exception:
        raise RuntimeError('请求失败，请检查接口地址、权限、超时或 JSON 格式。') from None

def key(r):
    return urlsplit(r[8]).path.rstrip('/').split('/')[-1]

def merge(d, feed, end):
    # FEED_URL returns a complete rolling snapshot, inclusive dates in Beijing.
    # {"through":"YYYY-MM-DD","since":"YYYY-MM-DD","accounts":{"openenglish":[
    # {"code":"IGshortcode","date":"YYYY-MM-DD","kind":"Reel","caption":"...",
    # "topic":"中文短标题","summary":"中文摘要","cta":"...","views":42,"likes":1,
    # "comments":0,"spanish":true} ], ...}}  Include [] for a checked empty account.
    # Required: code, date, caption or topic. Preply requires boolean spanish.
    prior = date.fromisoformat(d['as_of'])
    require(prior<=end and feed['through']==str(end), '快照过期或日期异常')
    start = date.fromisoformat(feed['since'])
    require(start<=min(end-6*DAY,prior+DAY), '时间范围不足，需覆盖上次快照以来及近七天')
    ac = feed['accounts']
    labels = {a[2][1:]:a[0] for a in d['accounts'] if a[1]=='Instagram'}
    existing = {key(r):r for r in d['posts']+d['grid_posts']}
    seen = set()
    for h in ACCOUNTS:
        require(isinstance(ac.get(h),list), '缺少官号 '+h)
        for item in ac[h]:
            code = item['code']
            require(re.fullmatch('[A-Za-z0-9_-]{5,32}',code) and code not in seen, '帖子编号无效或重复')
            seen.add(code)
            require(start<=date.fromisoformat(item['date'])<=end, '发帖日期超出采集区间')
            if h=='preply':
                require(type(item.get('spanish')) is bool,'Preply 缺少语言标记')
                if not item['spanish']:
                    continue
            def field(name, size):
                v = item.get(name) or ''
                require(isinstance(v,str) and '<' not in v and '>' not in v,'文本字段无效')
                return ' '.join(v.split())[:size]
            caption,topic = field('caption',2200),field('topic',100)
            require(caption or topic,'缺少标题或配文')
            kind = item.get('kind','帖子')
            require(kind in ['Reel','图片','轮播','视频','帖子'],'帖子类型无效')
            if code in existing:
                require(existing[code][1]=='@'+h,'账号不匹配')
            else:
                path='reel' if kind=='Reel' else 'p'
                url=f'https://www.instagram.com/{h}/{path}/{code}/'
                d['grid_posts'].append([labels[h],'@'+h,item['date'],'西语',kind,topic or caption[:45],
                    field('summary',350) or caption[:350],field('cta',100),url,'官号接口'])
            detail = d['post_details'].setdefault(code,[None]*6)
            for i,k in enumerate(['views','likes','comments'],3):
                n=item.get(k)
                if n is not None:
                    require(type(n) is int and n>=0,'指标必须为非负整数或 null')
                    detail[i]=n
            meta=d['metadata'].setdefault(code,{})
            meta['observed_at']=str(end+DAY)
            if caption: meta['caption']=caption
            if h=='preply': meta['spanish']=True
    d['as_of']=str(end)

def clean(s):
    return re.sub(r'[^\w ，。？！、：éáíóúñ¿¡]', ' ', s or '').strip()[:36]

def report(d,end,weekly):
    begin=end-6*DAY if weekly else end
    title='51Talk LATAM｜官号'+('周报' if weekly else '日报')
    rows={}
    for r in d['posts']+d['grid_posts']:
        code=key(r)
        if r[1][1:] not in ACCOUNTS or not str(begin)<=r[2]<=str(end): continue
        topic,summary,_,views,likes,comments=d['post_details'].get(code,[None]*6)
        if r[1]=='@preply' and not (d['metadata'].get(code,{}).get('spanish') or '西语' in (topic or r[5] or '')+r[3]): continue
        score=likes+comments if likes is not None and comments is not None else -1
        rows[code]=(score,r,clean(topic or r[5] or summary or r[6] or r[4]))
    period=f'{begin} 至 {end}' if weekly else str(end)
    ranked=sorted(rows.values(),key=lambda x:x[0],reverse=True)
    full=sum(x[0]>=0 for x in ranked)
    lines=['### '+title,period+' · 北京时间',f'6 个 Instagram 官号共收录 {len(rows)} 条，{full} 条有完整赞评。']
    if ranked:
        score,r,topic=ranked[0]
        label=f'已知赞评合计最高，{score} 次' if score>=0 else '选帖参考，数据不足以排名'
        require(re.fullmatch(r'https://(www\.)?instagram\.com/([\w.]+/)?(reel|p|tv)/[\w-]+/?',r[8]),'原帖链接异常')
        lines.append(f'**{r[0]}** · {label}  \n[{topic}]({r[8]})')
        for pattern,action in [('圣诞|Navidad','让家长猜孩子用英语许了什么圣诞愿望，结尾揭晓。'),('邀请|接话|表达|怎么说','拍一组亲子对话，先让家长猜怎么接话，再由孩子示范。'),('测验|选答案|quiz','做一道亲子英语二选一，停两秒再揭晓答案。')]:
            if re.search(pattern,topic,re.I):
                lines.append('**51Talk 可测试** '+action)
                break
    lines.append('[查看完整看板](https://latam-kol-monitor.streamlit.app/official)')
    return title,'\n\n'.join(lines)

def commit(path,msg):
    subprocess.run(['git','add','--',str(path)],check=True)
    if subprocess.run(['git','diff','--cached','--quiet']).returncode:
        subprocess.run(['git','commit','-m',msg],check=True)
        subprocess.run(['git','push','origin','HEAD:main'],check=True)

def send(title,text,end):
    url,secret=ENV('DING_WEBHOOK'),ENV('DING_SECRET')
    require(url and secret and url.startswith('https://oapi.dingtalk.com/robot/send?access_token='),'请配置加签群机器人')
    stamp=str(int(time.time()*1000))
    sig=base64.b64encode(hmac.new(secret.encode(),(stamp+'\n'+secret).encode(),hashlib.sha256).digest())
    body=json.dumps({'msgtype':'markdown','markdown':{'title':title,'text':text}}).encode()
    lock=Path('.latam-delivery')/str(end)
    if lock.exists(): return
    lock.parent.mkdir(exist_ok=True)
    lock.write_text('pending\n')
    commit(lock,'Reserve LATAM bulletin '+str(end))
    result=request(url+'&timestamp='+stamp+'&sign='+quote_plus(sig),{'Content-Type':'application/json'},body)
    require(result.get('errcode')==0,'钉钉未确认送达，请核查群记录及 pending 标记后再重试')
    lock.write_text('sent\n')
    commit(lock,'Confirm LATAM bulletin '+str(end))

def main():
    d=json.loads(ROOT.read_text())
    live=ENV('EVENT')=='schedule'
    sync=live or ENV('MODE')=='sync'
    end=datetime.now(TZ).date()-DAY if sync else date.fromisoformat(d['as_of'])
    if sync:
        headers={}
        if ENV('FEED_TOKEN'): headers['Authorization']='Bearer '+ENV('FEED_TOKEN')
        require(ENV('FEED_URL'),'未配置 FEED_URL，未修改看板')
        merge(d,request(ENV('FEED_URL'),headers),end)
        ROOT.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n')
        commit(ROOT,'Refresh Instagram snapshot through '+str(end))
    title,text=report(d,end,False)
    preview='## '+('同步结果' if sync else '历史快照预览，未发送')+'\n\n'+text
    if not sync or end.weekday()==6:
        preview+='\n\n'+report(d,end,True)[1]
    with open(ENV('GITHUB_STEP_SUMMARY'),'a') as out: print(preview,file=out)
    if live and ENV('ENABLE_SEND')=='yes':
        send(title,text,end)

if __name__=='__main__': main()
