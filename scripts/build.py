# -*- coding: utf-8 -*-
"""
Consolidated generator for the QX / Shadowrocket ad-block ruleset.

Pulls every upstream subscription (hwind2021, 墨鱼, 神机/DivineEngine, 番茄小说/zqzess, AWAvenue),
merges + de-duplicates, applies the security/regex fixes, and rewrites:
  QX-Splash-AdBlock.list
  QX-MITM-Hosts.conf / QX-Splash-Rewrite.conf
  shadowrocket/Shadowrocket-AdBlock.conf / .list
  README.md / shadowrocket/README.md numeric aggregates
No third-party deps (stdlib only) so it runs in GitHub Actions.

Env:
  QX_ROOT          repo root (default: parent of this script)
  QX_LOCAL_DIR     if set, read sources from this local dir instead of downloading
  QX_SYNC_JS       if truthy, refresh scripts/js/ mirrors from upstream (manual / PR flow)

Design notes (v2):
  * 零风险死规则清理：被分流层 REJECT 的重写、主机被安全策略剔除的重写，构建时直接删除。
  * MITM 主机只保留"真正有活的、未拦截重写需要解密"的域；并对具体主机做补全。
  * scripts/js/ 是"已提交镜像"，日常构建只读不写；只有 QX_SYNC_JS=1 才会刷新，
    避免上游被投毒时每日静默上线（见 NOTICE.md）。
"""
import io, os, re, sys, time, json, fnmatch, datetime, hashlib, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor, as_completed

ROOT = os.environ.get('QX_ROOT') or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOCAL = os.environ.get('QX_LOCAL_DIR', '').strip()
SYNC_JS = os.environ.get('QX_SYNC_JS', '').strip().lower() in ('1', 'true', 'yes', 'on')
UA_QX = 'Quantumult-X/1.0'

GH = 'https://raw.githubusercontent.com'
CDN = 'https://cdn.jsdelivr.net/gh'

# 资源解析器（QX 解析远程资源版本用）；本地单文件版仅内置这一条解析器 JS，
# 不订阅任何上游规则/重写链接（resource_parser_url 不参与分流/重写规则内容）。
RESOURCE_PARSER_URL = CDN + '/KOP-XIAO/QuantumultX@cce2996b0064361829b16c2866b5cfc98a1b13b9/Scripts/resource-parser.js'

# 本仓库地址：用于把重写里引用的第三方 JS 指向仓库内镜像（scripts/js/）
SELF_REPO = os.environ.get('GITHUB_REPOSITORY') or 'peach240151/qx-splash-rules'
SELF_RAW = GH + '/' + SELF_REPO + '/main'
JS_DIR = os.path.join(ROOT, 'scripts', 'js')

SOURCES = {
    'splash':      (GH + '/hwind2021/QuantumultX-AdBlock-CN/main/quantumultx/filter/Splash-Killer.list',
                    CDN + '/hwind2021/QuantumultX-AdBlock-CN@main/quantumultx/filter/Splash-Killer.list'),
    'httpdns':     (GH + '/hwind2021/QuantumultX-AdBlock-CN/main/quantumultx/filter/BlockHttpDNS.list',
                    CDN + '/hwind2021/QuantumultX-AdBlock-CN@main/quantumultx/filter/BlockHttpDNS.list'),
    'splash_rw':   (GH + '/hwind2021/QuantumultX-AdBlock-CN/main/quantumultx/rewrite/AdBlock-Splash.conf',
                    CDN + '/hwind2021/QuantumultX-AdBlock-CN@main/quantumultx/rewrite/AdBlock-Splash.conf'),
    'mitm':        (GH + '/hwind2021/QuantumultX-AdBlock-CN/main/quantumultx/mitm/MITM.list',
                    CDN + '/hwind2021/QuantumultX-AdBlock-CN@main/quantumultx/mitm/MITM.list'),
    'moyu':        ('https://ddgksf2013.top/rewrite/StartUpAds.conf', None),
    'shenji_list': (GH + '/HengLiu2282/DivineEngine/master/Quantumult/Filter/Guard/Advertising.list',
                    CDN + '/HengLiu2282/DivineEngine@master/Quantumult/Filter/Guard/Advertising.list'),
    'shenji_rw':   (GH + '/HengLiu2282/DivineEngine/master/Quantumult/Rewrite/Block/Advertising.conf',
                    CDN + '/HengLiu2282/DivineEngine@master/Quantumult/Rewrite/Block/Advertising.conf'),
    'fanqie_snip': (GH + '/zqzess/rule_for_quantumultX/master/QuantumultX/snippet/FanQieNovel.snippet',
                    CDN + '/zqzess/rule_for_quantumultX@master/QuantumultX/snippet/FanQieNovel.snippet'),
    'fanqie_rw':   (GH + '/zqzess/rule_for_quantumultX/master/QuantumultX/rewrite/FanQieNovel.qxrewrite',
                    CDN + '/zqzess/rule_for_quantumultX@master/QuantumultX/rewrite/FanQieNovel.qxrewrite'),
    'awa':         (GH + '/TG-Twilight/AWAvenue-Ads-Rule/main/Filters/AWAvenue-Ads-Rule-QuantumultX.list',
                    CDN + '/TG-Twilight/AWAvenue-Ads-Rule@main/Filters/AWAvenue-Ads-Rule-QuantumultX.list'),
}
LOCAL_MAP = {
    'splash': 'Splash-Killer.list', 'httpdns': 'BlockHttpDNS.list',
    'splash_rw': 'AdBlock-Splash.conf', 'mitm': 'MITM.list',
    'moyu': 'StartUpAds-QX-UA.txt', 'shenji_list': 'shenji-advertising.list',
    'shenji_rw': 'shenji-advertising.conf',
    'fanqie_snip': os.path.join('zqzess', 'FanQieNovel.snippet'),
    'fanqie_rw': os.path.join('zqzess', 'FanQieNovel.qxrewrite'),
    'awa': 'AWAvenue-Ads-Rule-QuantumultX.list',
}

# ---------- sensitive-domain policy (unified) ----------
# 命中任意一项即"不做 MITM / 不落地其重写"。用于保护金融、政务、医疗、支付、
# 邮箱、SSO 登录、网盘等高风险域，避免解密敏感流量或误杀正常业务。
BANK = ['ccb.com', 'bankcomm', 'spdb', 'ecitic', 'pingan.com', 'boc.cn', 'icbc.com', 'abchina',
        'cmbchina', '95559', '95588', '95533', 'cebbank', 'psbc', 'bankofchina', 'citicbank',
        'hxb.com', 'cgbchina', '95555', '95595', '95599', '95566', '95528', '95580', '95568']
GOV = ['gov.cn', '.gov', 'nhsa', '122.gov']
MED = ['91160', 'hospital', 'patientgate', '.health', 'haodf', 'xywy.com', 'dxy', 'guahao', 'jk.cn',
       'medlive', 'medsci', 'yimaitong']
PAY = ['unionpay', '95516', 'alipay.com', 'alipay.cn', 'tenpay.com', 'wechatpay', 'helipay',
       'yeepay', 'paypal', '99bill']
# 金融/证券/基金：解密持仓交易类流量风险高，且开屏广告极少
FIN = ['eastmoney', 'chinastock', '10jqka', 'xueqiu', 'jr.jd.com', 'hexun.com', 'cnstock', 'sse.com.cn', 'szse.cn']
# 邮箱：解密含邮件正文/凭据
MAIL = ['mail.163.com', 'mail.10086.cn', 'mail.qq.com', 'mail.sina', 'mail.126.com']
# 登录/SSO：解密凭据风险高
AUTH = ['sso.', 'passport.', 'oauth.', 'login.', 'auth.', 'accounts.', 'appleid.apple.com']
# 网盘：文件传输内容，非广告
NETDISK = ['pan.baidu.com']

SENSITIVE_BUCKETS = (BANK + GOV + MED + PAY + FIN + MAIL + AUTH + NETDISK)


def bad_host(h):
    x = h.strip().lower()
    if not x:
        return 'empty'
    if x in ('*', '*.*') or (x.startswith('*.') and (x.count('.') < 2 or x[2:] in ('com.cn', 'net.cn', 'org.cn'))):
        return 'broad-wildcard'
    if x.startswith('-'):
        return 'leading-dash'
    if '..' in x:
        return 'double-dot'
    if 'ailbaba' in x:
        return 'typo'
    if re.fullmatch(r'[0-9]{1,3}(\.[0-9]{1,3}){3}', x):
        return 'ip-literal'
    for b in BANK:
        if b in x:
            return 'bank'
    for g in GOV:
        if g in x:
            return 'gov'
    for m in MED:
        if m in x:
            return 'medical'
    for p in PAY:
        if p in x:
            return 'payment'
    for f in FIN:
        if f in x:
            return 'finance'
    for m in MAIL:
        if m in x:
            return 'mail'
    for a in AUTH:
        if a in x:
            return 'auth'
    for n in NETDISK:
        if n in x:
            return 'netdisk'
    # 按 DNS 标签再兜一层：任意标签含 bank / pay 即视为金融/支付（如 zjmbank、waitwaitpay）
    for lab in x.replace('*', '').split('.'):
        if 'bank' in lab:
            return 'bank'
        if 'pay' in lab:
            return 'payment'
    if not re.fullmatch(r'[a-z0-9.*?_-]+', x):
        return 'invalid-char'
    if ('.' not in x) and (not x.startswith('*')):
        return 'no-dot'
    return None


def is_sensitive(h):
    """兼容旧接口：等价于 bad_host 命中任一安全类。"""
    return bad_host(h) is not None


def filter_hosts(hosts):
    keep, dropped, seen = [], {}, set()
    for h in hosts:
        hh = h.strip()
        if not hh:
            continue
        r = bad_host(hh)
        if r:
            dropped[r] = dropped.get(r, 0) + 1
            continue
        k = hh.lower()
        if k in seen:
            dropped['dup'] = dropped.get('dup', 0) + 1
            continue
        seen.add(k)
        keep.append(hh)
    return keep, dropped


# ---------- rewrite pattern -> host token ----------
def _strip_scheme(pat):
    p = pat.strip()
    p = re.sub(r'^\(\?[a-zA-Z]+\)', '', p)      # 去掉 (?i) 等内联标志
    p = re.sub(r'^\^', '', p)                    # 去掉行首锚点
    p = re.sub(r'^\s*https?\??\s*:', '', p)      # 去掉 http: / https?: / http\?:
    p = p.replace('\\/', '/')                    # 只还原被转义的斜杠（保留 \d \w 等）
    p = re.sub(r'^/*', '', p)                    # 去掉开头的斜杠
    return p


def _strip_port(h):
    # 主机名不合法地包含 ':' 时只能是端口，截断（含 \:8081 / :8083 / :\d{4} / (:8443)? 等）
    h = re.split(r'\(?\\?:', h, maxsplit=1)[0]
    return h.rstrip('\\')


def _needs_https(pat):
    """判断重写规则是否可能匹配 HTTPS（严格 ^http:// 开头的纯明文规则无需 MITM）。"""
    p = re.sub(r'^\(\?[a-zA-Z]+\)', '', pat.strip())
    if re.match(r'^\^http:(?:/|\\/)', p, re.I):
        return False
    return True


def _extract_host_frag(pat):
    """提取重写 pattern 中的主机片段。

    注意：不能在未转义的 '?' 处截断，因为主机正则里常含 '?' 量词
    （如 api\\d?\\.musical\\.ly、ads.?service），仅在 '/'、转义 '\\?' 或可选路径组 '(\\/' 处截断。
    """
    p = _strip_scheme(pat)
    h = re.split(r'(?:/|\\\?|\(\\?/)', p, maxsplit=1)[0]
    h = _strip_port(h).strip()
    if h == '' or h in ('https', 'http'):
        return ''
    # 处理主机后紧跟 .* 且没有斜杠的写法（如 list-app-m\.i4\.cn.*adinfo）
    m_dotstar = re.match(r'^([a-z0-9-]+(?:\\?\.[a-z0-9-]+)+)\.\*', h, re.I)
    if m_dotstar:
        return m_dotstar.group(1)
    return h


def _domain_suffix(h):
    """从含正则的主机片段里，提取尾部连续的字面量域名（至少两级，TLD 为纯字母）。

    同时支持转义点 '\\.' 与未转义点 '.'，以及前缀带 '.*' / '.+' / ']*' / '\\.?' 的写法
    （如 .*fenbi\\.com、pinggai.*caixin\\.com、partner?\\.?gifshow\\.com、interface(\\d)?.music.163.com）。
    """
    m = re.search(
        r'(?:^|\\?\.\?|\\?\.|\.\*|\.\+|\]\*|\]\+)([a-z0-9-]+(?:\\?\.[a-z0-9-]+)+)$',
        h, re.I
    )
    if not m:
        return None
    dom = m.group(1).replace('\\.', '.').lower()
    parts = dom.split('.')
    if len(parts) < 2 or not re.fullmatch(r'[a-z]{2,}', parts[-1]):
        return None
    if not all(re.fullmatch(r'[a-z0-9-]+', p) for p in parts):
        return None
    return dom


def _tok(pat):
    """把一条重写 pattern 解析为 ('exact'|'wild', host) 令牌；无法解析返回 None。

    修复点：
      * 不再用 replace('\\\\','') 粗暴删除反斜杠（会破坏 \\d \\w 等转义）；
      * 不在主机内正则量词 '?' 处错误截断（修复 ads.?service 产生非法 'ads.' 的 bug）；
      * 先剥离端口（:8083 / \\:8081 / :\\d{4}），避免带端口规则整条丢失；
      * 支持 .*domain.tld、未转义点、可选路径分组等写法。
    """
    h = _extract_host_frag(pat)
    if not h:
        return None
    # 纯字面量主机（可能带 \\. 转义）
    plain = h.replace('\\.', '.').replace('\\-', '-')
    if '\\' not in plain and not re.search(r'[\[\](){}|+*?]', plain):
        if re.fullmatch(r'\d+\.\d+\.\d+\.\d+', plain):
            return ('exact', plain)
        if re.fullmatch(r'[a-z0-9.\-]+', plain, re.I) and '.' in plain and not plain.startswith('.') and not plain.endswith('.'):
            return ('exact', plain.lower())
        return None
    # 含正则：退化为尾部字面量域名
    dom = _domain_suffix(h)
    if dom:
        return ('wild', dom)
    return None


def _expand_alt(h):
    """把 (a|b|c) 这样的字面量交替组展开为多个主机串；无法无损展开时返回 None。"""
    m = re.search(r'\(([^()]+)\)(\+|\*|\?)?', h)
    if not m:
        return [h]
    alts = m.group(1).split('|')
    if m.group(2) or not all(re.fullmatch(r'[a-z0-9-]+', a, re.I) for a in alts):
        return None
    out = []
    for a in alts:
        sub = _expand_alt(h[:m.start()] + a + h[m.end():])
        if sub is None:
            return None
        out.extend(sub)
    return out


def _toks(pat):
    """返回一条重写 pattern 可能对应的主机令牌列表（优先精确展开 (a|b) 交替，再退化到 _tok）。"""
    h = _extract_host_frag(pat)
    if h and '(' in h and '|' in h:
        hosts = _expand_alt(h)
        if hosts:
            toks = []
            for hh in hosts:
                plain = hh.replace('\\.', '.').replace('\\-', '-')
                if ('\\' not in plain and not re.search(r'[\[\](){}|+*?]', plain)
                        and re.fullmatch(r'[a-z0-9.\-]+', plain, re.I)
                        and '.' in plain and not plain.startswith('.') and not plain.endswith('.')):
                    toks.append(('exact', plain.lower()))
            if len(toks) == len(hosts):
                return toks
    tk = _tok(pat)
    return [tk] if tk else []


def _host_matches_glob(host, pattern):
    """QX/Shadowrocket MITM 通配主机匹配（正确支持前缀/中段 * 及 ?）。"""
    h = host.lower()
    p = pattern.lower()
    if '*' not in p and '?' not in p:
        return h == p
    return fnmatch.fnmatchcase(h, p)


def _covers(e, tok):
    ee = e.lower()
    kind, val = tok
    val = val.lower()
    if kind == 'exact':
        return _host_matches_glob(val, ee)
    if '*' in ee or '?' in ee:
        if ee == val or ee.endswith('.' + val) or _host_matches_glob(val, ee):
            return True
        s = ee.lstrip('*').lstrip('.')
        return val == s or val.endswith('.' + s) or s.endswith('.' + val)
    return ee == val or ee.endswith('.' + val)


def make_filter_index(buckets):
    return (
        {v.lower() for v in buckets['HOST']},
        [v.lower() for v in buckets['HOST-SUFFIX']],
        [v.lower() for v in buckets['HOST-KEYWORD']],
    )


def is_rejected(host, buckets, idx=None):
    h = host.lower()
    exact, suf, kws = idx if idx is not None else make_filter_index(buckets)
    if h in exact:
        return True
    for s in suf:
        if h == s or h.endswith('.' + s):
            return True
    for k in kws:
        if k in h:
            return True
    return False


def prune_hosts(entries, buckets, rw_blocks, idx=None):
    idx = idx if idx is not None else make_filter_index(buckets)
    tokens = []
    for _, lines in rw_blocks:
        for s in lines:
            pat = re.split(r'\s+url\s+', s)[0].strip()
            if not _needs_https(pat):
                continue
            tokens.extend(_toks(pat))
    ntok = [tk for tk in tokens if not is_rejected(tk[1], buckets, idx)]
    uniq = []
    seenE = set()
    for e in entries:
        ee = e.strip()
        if not ee:
            continue
        if ee.lower() in seenE:
            continue
        seenE.add(ee.lower())
        uniq.append(ee)
    keep = [e for e in uniq if any(_covers(e, tk) for tk in ntok)]
    # ---- 零风险：被本列表内通配条目（含前缀/中段 * 及 ?）覆盖的普通主机重复，删除 ----
    wilds = [e for e in keep if ('*' in e or '?' in e)]
    if wilds:
        keep = [e for e in keep
                if ('*' in e or '?' in e) or not any(_host_matches_glob(e, w) for w in wilds)]
    risk = []
    for tk in ntok:
        if any(_covers(e, tk) for e in uniq) and not any(_covers(e, tk) for e in keep):
            risk.append(tk)
    return keep, len(uniq), len(tokens), len(ntok), risk


# ---------- zero-risk de-dup: drop rules fully covered by a broader rule ----------
def dedupe_filter(buckets):
    """删除被"更宽规则"完全覆盖的分流条目（行为不变）。

    QX 分流语义（包含关系）：
        HOST-KEYWORD  ⊇  HOST-SUFFIX  ⊇  HOST
    * HOST,x           被 HOST-SUFFIX 或 HOST-KEYWORD 覆盖时冗余；
    * HOST-SUFFIX,x    被更短 HOST-SUFFIX（x 是 a.x 的后缀）或 HOST-KEYWORD 覆盖时冗余；
    * HOST-KEYWORD,k   只有当存在更短的关键词 b（b in k）时冗余 —— 绝不因 suffix 而删。
    旧版把"能被 HOST-SUFFIX 命中的 HOST-KEYWORD"也删掉，方向反了，会收窄拦截。
    """
    kws = [v.lower() for v in buckets['HOST-KEYWORD']]
    sufs = [v.lower() for v in buckets['HOST-SUFFIX']]

    def kw_hit(h):
        return next((k for k in kws if k in h.lower()), None)

    def suf_hit(h, self_val=None):
        hl = h.lower()
        for s in sufs:
            if self_val is not None and s == self_val:
                continue
            if hl == s or hl.endswith('.' + s):
                return s
        return None

    dropped = {}

    # HOST
    keep, gone = [], []
    for v in buckets['HOST']:
        if kw_hit(v) or suf_hit(v):
            gone.append((v, 'covered'))
        else:
            keep.append(v)
    buckets['HOST'] = keep
    dropped['HOST'] = gone

    # HOST-SUFFIX（被更短 suffix 或 keyword 覆盖）
    keep, gone = [], []
    for v in buckets['HOST-SUFFIX']:
        vl = v.lower()
        s = suf_hit(v, self_val=vl)
        if kw_hit(v):
            gone.append((v, 'keyword'))
        elif s:
            gone.append((v, s))
        else:
            keep.append(v)
    buckets['HOST-SUFFIX'] = keep
    dropped['HOST-SUFFIX'] = gone

    # HOST-KEYWORD（仅被更短 keyword 覆盖时删）
    keep, gone = [], []
    for v in buckets['HOST-KEYWORD']:
        vl = v.lower()
        shorter = next((k for k in kws if k != vl and k in vl), None)
        if shorter:
            gone.append((v, shorter))
        else:
            keep.append(v)
    buckets['HOST-KEYWORD'] = keep
    dropped['HOST-KEYWORD'] = gone
    return dropped


def filter_covered_hosts(hosts, buckets):
    """删掉已被分流层 REJECT 的 MITM 主机（连接在握手前就被丢弃，MITM 永不触发）。"""
    exact = {v.lower() for v in buckets['HOST']}
    suf = [v.lower() for v in buckets['HOST-SUFFIX']]
    kws = [v.lower() for v in buckets['HOST-KEYWORD']]
    keep, dropped = [], []
    for h in hosts:
        hl = h.lower()
        if '*' in hl:                      # 通配主机可能覆盖未拦截子域，保守保留
            keep.append(h)
            continue
        hit = hl in exact
        if not hit:
            for s in suf:
                if hl == s or hl.endswith('.' + s):
                    hit = True
                    break
        if not hit:
            for k in kws:
                if k in hl:
                    hit = True
                    break
        if hit:
            dropped.append(h)
        else:
            keep.append(h)
    return keep, dropped


# ---------- JS mirror: scripts/js/ 是已提交镜像（日常构建只读） ----------
SCRIPT_RE = re.compile(r'(url\s+script[\w-]*\s+)(https?://\S+)')
DEAD_SCRIPTS = {
    # 主机不在 MITM / 已被分流 REJECT / 上游为泛主机通配，脚本与规则一并移除：
    'abchina.js', 'quark.js', '12306.js', '555Ad.js', 'amdc.js',
    'ahfs.js', 'fly.js', 'hanglvzongheng.js',
}
# 纯返回空 body 的脚本，等价于 reject-dict —— 用原生动作替代，免 JS 引擎且跨客户端生效
NATIVE_DICT_SCRIPTS = {'dict.js'}
# 与"去开屏广告"无关、混入进来的规则（响应体改写 / 测试环境等），构建时剔除
OFFTOPIC_HOSTS = ('testflight.apple.com', 'beta-api.crunchyroll.com', 'itunes.apple.com')


def script_name(s):
    m = SCRIPT_RE.search(s)
    if not m:
        return None
    return m.group(2).rstrip('/').split('/')[-1].split('?')[0]


def _cdn_of(url):
    if url.startswith(GH + '/') and '/refs/heads/' in url:
        return url.replace(GH + '/', CDN + '/', 1).replace('/refs/heads/', '@', 1)
    return None


def _download(url):
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (ruleset-builder)'})
    with urllib.request.urlopen(req, timeout=45) as resp:
        if resp.geturl() != url:
            raise ValueError('Unexpected script redirect')
        data = resp.read()
    if not data or len(data) < 8 or data.startswith(b'404:') or data.lstrip()[:1] == b'<':
        return None
    return data


def mirror_scripts(rw_blocks):
    """只允许已知来源，日常构建必须使用现有镜像。"""
    os.makedirs(JS_DIR, exist_ok=True)
    stats = dict(rewritten=0, refreshed=[])
    out = []
    for label, lines in rw_blocks:
        new_lines = []
        for s in lines:
            action = re.split(r'\s+url\s+', s, maxsplit=1)[1]
            if not action.lower().startswith('script'):
                new_lines.append(s)
                continue
            m = SCRIPT_RE.search(s)
            if not m or m.end() != len(s) or not action.startswith('script-response-body '):
                raise ValueError('Unsupported script rule: ' + s[:120])
            url = m.group(2)
            name = url.split('/')[-1]
            if not re.fullmatch(r'[\w-]+\.js', name):
                raise ValueError('Invalid JS name')
            origin = ('app2smile/rules/master/js/' if name == 'baidumap.js'
                      else 'ddgksf2013/Scripts/master/')
            if url.replace('/refs/heads/', '/') != GH + '/' + origin + name:
                raise ValueError('Unapproved JS source: ' + name)
            path = os.path.join(JS_DIR, name)
            if SYNC_JS:
                data = None
                for u in (url, _cdn_of(url)):
                    if not u:
                        continue
                    try:
                        data = _download(u)
                    except Exception:
                        data = None
                    if data:
                        break
                if not data:
                    raise RuntimeError('Failed to refresh mirror: ' + name)
                old = None
                if os.path.exists(path):
                    with io.open(path, 'rb') as f:
                        old = f.read()
                if old != data:
                    with io.open(path, 'wb') as f:
                        f.write(data)
                    stats['refreshed'].append(name)
            if not os.path.isfile(path) or os.path.getsize(path) < 8:
                raise ValueError('Missing reviewed JS mirror: ' + name)
            new_lines.append(s[:m.start(2)] + SELF_RAW + '/scripts/js/' + name)
            stats['rewritten'] += 1
        out.append((label, new_lines))
    return out, stats


def native_dict_swap(rw_blocks):
    """把引用 dict.js（$done({body:'{}'})）的规则改为原生 url reject-dict。"""
    n = 0
    out = []
    for label, lines in rw_blocks:
        kept = []
        for s in lines:
            if script_name(s) in NATIVE_DICT_SCRIPTS:
                pat = re.split(r'\s+url\s+', s)[0].strip()
                kept.append(pat + ' url reject-dict')
                n += 1
            else:
                kept.append(s)
        out.append((label, kept))
    return out, n


# ---------- regex safety ----------
def fix_regex(pat):
    """修复常见非法正则，绝不破坏合法字符范围（如 [0-9]、[a-zA-Z]）。

    仅处理字符类里紧跟在转义字符集（\\w/\\d/\\s 等）后的非法 '-'（如 [\\w-.] -> [\\w.-]）。
    """
    def repl(m):
        body = m.group(1)
        if not re.search(r'(\\[wdsWDS])-(?=.)', body):
            return '[' + body + ']'
        body2 = re.sub(r'(\\[wdsWDS])-(?=.)', r'\1', body)
        if not body2.endswith('-') and not body2.endswith('\\-'):
            body2 += '-'
        return '[' + body2 + ']'
    return re.sub(r'\[([^\]\[]+)\]', repl, pat)


def _valid_regex(pat):
    try:
        re.compile(pat)
        return True
    except re.error:
        return False


# ---------- fetch ----------
def fetch(key):
    if LOCAL:
        p = os.path.join(LOCAL, LOCAL_MAP[key])
        with io.open(p, 'r', encoding='utf-8-sig', errors='replace') as f:
            return f.read()
    raw, cdn = SOURCES[key]
    urls = [u for u in (raw, cdn) if u]
    ua = UA_QX if key == 'moyu' else 'Mozilla/5.0 (ruleset-builder)'
    last = None
    for attempt in range(4):
        for u in urls:
            try:
                r = urllib.request.Request(u, headers={'User-Agent': ua})
                with urllib.request.urlopen(r, timeout=60) as resp:
                    if resp.geturl().split('/', 3)[:3] != u.split('/', 3)[:3]:
                        raise ValueError('Unexpected upstream redirect: ' + key)
                    text = resp.read().decode('utf-8-sig')
                    if not text.strip() or text.lstrip().startswith('<'):
                        raise ValueError('Empty or HTML upstream response: ' + key)
                    return text
            except Exception as e:
                last = e
        time.sleep(1 + attempt)
    raise RuntimeError('fetch failed %s: %s' % (key, last))


def fetch_all(keys):
    out = {}
    with ThreadPoolExecutor(max_workers=min(8, len(keys))) as ex:
        futs = {ex.submit(fetch, k): k for k in keys}
        for fut in as_completed(futs):
            k = futs[fut]
            out[k] = fut.result()
    return out


# ---------- parsers ----------
TYPE_MAP = {'HOST': 'HOST', 'HOST-SUFFIX': 'HOST-SUFFIX', 'HOST-KEYWORD': 'HOST-KEYWORD',
            'DOMAIN': 'HOST', 'DOMAIN-SUFFIX': 'HOST-SUFFIX', 'DOMAIN-KEYWORD': 'HOST-KEYWORD',
            'IP-CIDR': 'IP-CIDR', 'IP6-CIDR': 'IP6-CIDR', 'IP-CIDR6': 'IP6-CIDR', 'USER-AGENT': 'USER-AGENT'}


def parse_filter(text):
    rules = []
    for line in text.split('\n'):
        s = line.strip()
        if not s or s.startswith('#') or s.startswith(';') or s.startswith('//'):
            continue
        if s.lower().startswith('hostname'):
            continue
        parts = [p.strip() for p in s.split(',')]
        if len(parts) < 2:
            continue
        t = parts[0].upper()
        v = parts[1]
        action = parts[2].lower() if len(parts) >= 3 else 'reject'
        if t not in TYPE_MAP:
            continue
        if action != 'reject':
            continue
        tt = TYPE_MAP[t]
        if v.startswith('*') and tt == 'HOST':
            tt, v = 'HOST-SUFFIX', v.lstrip('*.')
        if not v:
            continue
        rules.append((tt, v))
    return rules


def parse_rewrites(text):
    out = []
    for line in text.split('\n'):
        s = line.strip()
        if not s or s.startswith('#') or s.startswith(';') or s.startswith('//'):
            continue
        if s.lower().startswith('hostname'):
            continue
        if ' url ' not in s and not s.endswith(' url reject'):
            continue
        out.append(s)
    return out


def parse_userscript(text):
    rewrites, filters, hosts = [], [], []
    for line in text.split('\n'):
        s = line.strip()
        if not s or s.startswith('#') or s.startswith(';') or s.startswith('//'):
            continue
        if s.lower().startswith('hostname'):
            rhs = s.split('=', 1)[1] if '=' in s else ''
            hosts += [h.strip() for h in rhs.split(',') if h.strip()]
            continue
        if ' url ' in s:
            rewrites.append(s)
            continue
        parts = [p.strip() for p in s.split(',')]
        if len(parts) >= 3 and parts[0].lower() in ('host', 'host-suffix', 'ip-cidr', 'host-keyword'):
            if parts[2].lower() == 'reject':
                t = {'host': 'HOST', 'host-suffix': 'HOST-SUFFIX', 'host-keyword': 'HOST-KEYWORD', 'ip-cidr': 'IP-CIDR'}[parts[0].lower()]
                v = parts[1]
                if v.startswith('*') and t == 'HOST':
                    t, v = 'HOST-SUFFIX', v.lstrip('*.')
                filters.append((t, v))
    return rewrites, filters, hosts


def parse_mitm_list(text):
    hosts = []
    for line in text.split('\n'):
        s = line.strip()
        if not s or s.startswith('#'):
            continue
        if s.lower().startswith('hostname'):
            rhs = s.split('=', 1)[1] if '=' in s else ''
            hosts += [h.strip() for h in rhs.split(',') if h.strip()]
            continue
        for h in s.split(','):
            h = h.strip()
            if h:
                hosts.append(h)
    return hosts


def parse_hostname_conf(text):
    hosts = []
    for line in text.split('\n'):
        s = line.strip()
        if s.lower().startswith('hostname'):
            rhs = s.split('=', 1)[1] if '=' in s else ''
            hosts += [h.strip() for h in rhs.split(',') if h.strip()]
    return hosts


# Source-specific minimum parsed entries, before deduplication.
SOURCE_MIN = dict(splash=300, httpdns=30, splash_rw=60, mitm=100, moyu=300,
                  shenji_list=400, shenji_rw=150, fanqie_snip=10, fanqie_rw=8, awa=600)


def check_sources(src):
    counts = {}
    for key in SOURCES:
        text = src[key].lstrip('\ufeff \r\n\t')
        parser = (parse_mitm_list if key == 'mitm' else
                  parse_rewrites if key.endswith('_rw') or key == 'moyu' else parse_filter)
        counts[key] = len(set(parser(text)))
        if text.startswith('<') or counts[key] < SOURCE_MIN[key]:
            raise ValueError(f'{key}: invalid source or too few entries ({counts[key]})')
    return counts


def apply_allowlist(buckets):
    path = os.path.join(ROOT, 'allowlist.txt')
    with open(path, encoding='utf-8') as f:
        allow = {line.split('#')[0].strip().lower() for line in f} - {''}
    for host in allow:
        if not re.fullmatch(r'[a-z0-9-]+(?:\.[a-z0-9-]+)+', host):
            raise ValueError('Expected a domain in allowlist.txt: ' + host)
    for kind in ('HOST', 'HOST-SUFFIX'):
        buckets[kind] = [h for h in buckets[kind] if h.lower() not in allow]
    for host in allow:
        if is_rejected(host, buckets):
            raise ValueError('Allowlist still covered by broader rule: ' + host)


def guard_release(r):
    from pathlib import Path
    root = Path(ROOT)
    before = (root / 'QX-Splash-AdBlock.list').read_text().splitlines()
    old_filter = {line for line in before if line and not line.startswith('#')}
    new_filter = {f'{kind},{v},REJECT' for kind, vals in r['buckets'].items() for v in vals}
    old_rw = set(parse_rewrites((root / 'QX-Splash-Rewrite.conf').read_text()))
    new_rw = {line for _, lines in r['rw_blocks'] for line in lines}
    old_hosts = set(parse_hostname_conf((root / 'QX-MITM-Hosts.conf').read_text()))
    report = ['## 规则变更', '', '|类型|新增|删除|现有|', '|---|---:|---:|---:|']
    failures = []
    for label, old, new in [('分流', old_filter, new_filter), ('重写', old_rw, new_rw),
                            ('MITM', old_hosts, set(r['keep_hosts']))]:
        report.append(f'|{label}|{len(new-old)}|{len(old-new)}|{len(new)}|')
        if not old or len(old-new) > len(old) * 0.15:
            failures.append(label)
    direct = {line.split(', ')[1] for line in routing_local_rules()
              if line.startswith('host-suffix, ') and line.endswith(', direct')}
    ads = r['buckets']['HOST'] + r['buckets']['HOST-SUFFIX']
    overlaps = [h for h in ads if any(h == d or h.endswith('.' + d) for d in direct)]
    report += ['', f'直连域名覆盖 {len(overlaps)} 条广告域名规则（不等于漏拦）。',
               '去重及覆盖清理 ' + str(sum(map(len, r['dropped_rules'].values()))) + ' 条。',
               '上游解析条数 ' + str(r['source_counts'])]
    if failures:
        report.append('停止发布 ' + ', '.join(failures))
    print('\n'.join(report))
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'], 'a', encoding='utf-8') as f:
            f.write('\n'.join(report) + '\n')
    if failures:
        raise ValueError('Missing baseline or >15% of previous entries removed: ' + ', '.join(failures))


# ---------- build merge ----------
def build():
    keys = list(SOURCES.keys())
    src = fetch_all(keys)
    splash = src['splash']; httpdns = src['httpdns']; splash_rw = src['splash_rw']; mitm = src['mitm']
    source_counts = check_sources(src)
    moyu_txt = src['moyu']; shenji_list = src['shenji_list']; shenji_rw = src['shenji_rw']
    fq_snip = src['fanqie_snip']; fq_rw = src['fanqie_rw']; awa = src['awa']

    moyu_rw, moyu_filters, moyu_hosts = parse_userscript(moyu_txt)

    # ---- filter rules ----
    rule_sources = [
        ('hwind2021 Splash-Killer.list', parse_filter(splash)),
        ('hwind2021 BlockHttpDNS.list', parse_filter(httpdns)),
        ('DivineEngine Advertising.list', parse_filter(shenji_list)),
        ('zqzess FanQieNovel.snippet', parse_filter(fq_snip)),
        ('TG-Twilight AWAvenue-Ads-Rule', parse_filter(awa)),
    ]
    if moyu_filters:
        rule_sources.append(('ddgksf2013 StartUpAds.conf', moyu_filters))

    order = ['HOST', 'HOST-SUFFIX', 'HOST-KEYWORD', 'IP-CIDR', 'IP6-CIDR', 'USER-AGENT']
    buckets = {t: [] for t in order}
    seen = set()
    for name, rules in rule_sources:
        for t, v in rules:
            if t not in buckets:
                continue
            k = (t, v.lower())
            if k in seen:
                continue
            seen.add(k)
            buckets[t].append(v)

    apply_allowlist(buckets)
    dropped_rules = dedupe_filter(buckets)
    counts = {t: len(buckets[t]) for t in order}
    total = sum(counts.values())
    fidx = make_filter_index(buckets)

    # ---- rewrite rules ----
    rw_sources = [
        ('hwind2021 AdBlock-Splash.conf', parse_rewrites(splash_rw)),
        ('ddgksf2013 StartUpAds.conf (墨鱼去开屏2.0)', moyu_rw),
        ('DivineEngine Advertising.conf (神机)', parse_rewrites(shenji_rw)),
        ('zqzess FanQieNovel.qxrewrite', parse_rewrites(fq_rw)),
    ]
    rw_blocks = []
    seen_pat = set()
    bad_regex_dropped = []
    offtopic_dropped = 0
    for label, lines in rw_sources:
        kept = []
        for s in lines:
            if ('2026.08.29' in s) or ('/d+' in s) or ('BbsImg' in s):
                continue
            if s.startswith('^https?://'):
                s = '^https?:\\/\\/' + s[len('^https?://'):]
            elif re.match(r'https?\??:', s):
                # 以 http(s):// 开头但漏写行首锚点：补 ^（host 无关的路径类宽匹配不动）
                s = '^' + s
            if '  url ' in s:
                s = s.replace('  url ', ' url ')
            # 修复上游已知脏正则：\s.youtube.com（误把 s 转义成空白符）、末尾 /*（原意 /.*）
            if r'\/\/\s.youtube.com/' in s:
                s = s.replace(r'\/\/\s.youtube.com/', r'\/\/s\.youtube\.com/')
            pat = re.split(r'\s+url\s+', s)[0].strip()
            if not pat or pat in seen_pat:
                continue
            if pat.endswith('/*') and not pat.endswith('/.*'):
                newpat = pat[:-1] + '.*'
                s = newpat + s[len(pat):]
                pat = newpat
            elif pat.endswith(r'\/*') and not pat.endswith(r'\/.*'):
                newpat = pat[:-1] + '.*'
                s = newpat + s[len(pat):]
                pat = newpat
            # 剔除与去开屏无关的规则（先还原转义点，避免 testflight\.apple\.com 漏网）
            s_norm = s.lower().replace('\\.', '.')
            tks_pre = _toks(pat)
            if (any(x in s_norm for x in OFFTOPIC_HOSTS)
                    or any(t[1] in OFFTOPIC_HOSTS for t in tks_pre)):
                offtopic_dropped += 1
                continue
            # 修正非法正则（如 [\w-.]+）
            if not _valid_regex(pat):
                newpat = fix_regex(pat)
                if _valid_regex(newpat):
                    s = newpat + s[len(pat):]
                    pat = newpat
                else:
                    bad_regex_dropped.append(pat)
                    continue
            seen_pat.add(pat)
            kept.append(s)
        if kept:
            rw_blocks.append((label, kept))

    # ---- 移除永不触发的 script 规则 ----
    dead_rw = []
    nb = []
    for label, lines in rw_blocks:
        kept = []
        for s in lines:
            nm = script_name(s)
            if nm in DEAD_SCRIPTS:
                dead_rw.append(nm)
                continue
            kept.append(s)
        if kept:
            nb.append((label, kept))
    rw_blocks = nb

    # ---- dict.js -> 原生 reject-dict ----
    rw_blocks, dict_swapped = native_dict_swap(rw_blocks)

    # ---- 零风险死规则：删除已被分流 REJECT / 主机被安全剔除 的重写 ----
    dead_by_filter = []
    kept_blocks = []
    for label, lines in rw_blocks:
        kept = []
        for s in lines:
            pat = re.split(r'\s+url\s+', s)[0].strip()
            tks = _toks(pat)
            if tks and all((is_rejected(t[1], buckets, fidx) or bad_host(t[1])) for t in tks):
                dead_by_filter.append(s)
                continue
            kept.append(s)
        if kept:
            kept_blocks.append((label, kept))
    rw_blocks = kept_blocks

    # ---- 第三方 JS 镜像（在死规则过滤之后执行，避免为已剔除的安全/分流规则查找或下载脚本） ----
    rw_blocks, mir = mirror_scripts(rw_blocks)
    rw_count = sum(len(x[1]) for x in rw_blocks)

    # ---- hostnames: union upstream -> prune -> safety filter ----
    all_hosts = []
    all_hosts += parse_mitm_list(mitm)
    all_hosts += parse_hostname_conf(splash_rw)
    all_hosts += parse_hostname_conf(shenji_rw)
    all_hosts += moyu_hosts
    all_hosts += parse_hostname_conf(fq_rw)
    pruned, n_entries, n_tokens, n_ntok, risk = prune_hosts(all_hosts, buckets, rw_blocks, fidx)
    keep_hosts, host_drop = filter_hosts(pruned)
    keep_hosts, covered_hosts = filter_covered_hosts(keep_hosts, buckets)
    if risk:
        raise RuntimeError('MITM prune risk nonzero (%d): %s' % (len(risk), risk[:10]))

    # ---- MITM 补全：仍有活重写的具体主机若未被覆盖，补进来（使规则真正生效）----
    added_hosts = []
    seen_hosts = {h.lower() for h in keep_hosts}
    wild_globs = [h for h in keep_hosts if ('*' in h or '?' in h)]

    def covered_by_mitm(host):
        hl = host.lower()
        if hl in seen_hosts:
            return True
        if any(_host_matches_glob(hl, w) for w in wild_globs):
            return True
        return False

    for label, lines in rw_blocks:
        for s in lines:
            pat = re.split(r'\s+url\s+', s)[0].strip()
            if not _needs_https(pat):
                continue
            for tk in _toks(pat):
                if tk[0] != 'exact':
                    continue
                host = tk[1]
                if covered_by_mitm(host):
                    continue
                if is_rejected(host, buckets, fidx) or bad_host(host):
                    continue
                keep_hosts.append(host)
                seen_hosts.add(host.lower())
                added_hosts.append(host)

    # ---- hostname 语法清洗（在补全之后做，含 backfill 追加的主机）：丢弃非法/半截主机名（如 `ads.`），并大小写无关去重 ----
    bad_host_tokens = [h for h in keep_hosts if not _valid_hostname_token(h)]
    seen_ck = set()
    clean_hosts = []
    for h in keep_hosts:
        if not _valid_hostname_token(h):
            continue
        k = h.lower()
        if k in seen_ck:
            continue
        seen_ck.add(k)
        clean_hosts.append(h)
    keep_hosts = clean_hosts

    MH = len(keep_hosts)
    host_drop['rejected_by_filter'] = len(covered_hosts)
    host_drop['prune_removed'] = n_entries - len(pruned)
    host_drop['backfilled'] = len(added_hosts)
    host_drop['invalid_hostname'] = len(bad_host_tokens)
    host_drop['risk'] = len(risk)

    today = datetime.date.today().isoformat()
    return dict(source_counts=source_counts, counts=counts, total=total, buckets=buckets, rw_blocks=rw_blocks, rw_count=rw_count,
                keep_hosts=keep_hosts, MH=MH, host_drop=host_drop, today=today, mir=mir,
                dropped_rules=dropped_rules, covered_hosts=covered_hosts, dead_rw=dead_rw,
                dead_by_filter=dead_by_filter, bad_regex_dropped=bad_regex_dropped,
                offtopic_dropped=offtopic_dropped, dict_swapped=dict_swapped)


def _valid_hostname_token(h):
    """QX/Shadowrocket hostname 合法 token：允许 * ? 通配，必须含至少一个点，且无空段/首尾点。"""
    h = (h or '').strip()
    if not h or h.count('.') < 1 or h.startswith('.') or h.endswith('.') or '..' in h:
        return False
    return re.fullmatch(r'[A-Za-z0-9_*?\-]+(?:\.[A-Za-z0-9_*?\-]+)+', h) is not None


def write_if_changed(path, text):
    def norm(s):
        return [l for l in s.split('\n')
                if not re.match(r'(?i)\s*#?\s*.*UPDATED:', l) and 'UPDATED:' not in l]

    old = None
    if os.path.exists(path):
        with io.open(path, 'r', encoding='utf-8-sig') as f:
            old = f.read()
    if old is not None and norm(old) == norm(text):
        return False
    with io.open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)
    return True


# ============================================================
# 分流策略（国内外流量划分）
# 两份懒人配置共用服务分组，原版在通用远程规则之前加载，三订阅版内联。
# 维护：直接增删下面的域名即可；所有 host-suffix 规则均为「域名后缀匹配」。
# ============================================================
LAN_DOMAINS = ('local', 'lan', 'home.arpa', 'localdomain')
LAN_CIDRS = ('10.0.0.0/8', '100.64.0.0/10', '127.0.0.0/8', '169.254.0.0/16', '172.16.0.0/12',
             '192.168.0.0/16', '224.0.0.0/4', '255.255.255.255/32')
LAN6_CIDRS = ('::1/128', 'fc00::/7', 'fe80::/10', 'ff00::/8')

CN_DIRECT_GROUPS = [
    ('腾讯 / 微信', ('qq.com', 'tencent.com', 'qcloud.com', 'myqcloud.com', 'gtimg.com',
                  'weixin.com', 'wechat.com', 'weixinbridge.com', 'tenpay.com')),
    ('阿里 / 蚂蚁', ('taobao.com', 'tmall.com', 'alicdn.com', 'alipay.com', 'alipayobjects.com', 'aliyun.com',
                  'aliyuncs.com', 'amap.com', 'autonavi.com', 'dingtalk.com', '1688.com', 'youku.com', 'ele.me')),
    ('字节跳动', ('bytedance.com', 'douyin.com', 'douyincdn.com', 'douyinvod.com', 'douyinpic.com', 'toutiao.com',
               'toutiaoimg.com', 'pstatp.com', 'snssdk.com', 'ixigua.com', 'byteimg.com', 'bytednsdoc.com')),
    ('百度', ('baidu.com', 'bdstatic.com', 'bdimg.com', 'bcebos.com', 'baidupcs.com')),
    ('网易', ('163.com', '126.com', 'netease.com', '126.net', '127.net', 'ydstatic.com', 'youdao.com')),
    ('哔哩哔哩', ('bilibili.com', 'hdslb.com', 'bilivideo.com', 'biliimg.com', 'biliapi.net', 'biliapi.com', 'acgvideo.com')),
    ('微博', ('weibo.com', 'weibocdn.com')),
    ('电商', ('jd.com', '360buyimg.com', 'jdcloud.com', 'pinduoduo.com', 'yangkeduo.com', 'pddpic.com')),
    ('本地生活 / 出行', ('meituan.com', 'meituan.net', 'dianping.com', 'sankuai.com', 'ctrip.com', 'qunar.com')),
    ('手机 / 硬件', ('mi.com', 'xiaomi.com', 'xiaomi.net', 'miui.com', 'huawei.com', 'hicloud.com', 'vmall.com')),
    ('社区 / 资讯', ('zhihu.com', 'zhimg.com', 'douban.com', 'doubanio.com', 'kuaishou.com', 'douyu.com', 'huya.com',
                  'iqiyi.com', 'ximalaya.com', 'ifeng.com', 'sohu.com', 'csdn.net', 'gitee.com', 'oschina.net', 'cnblogs.com')),
]

DIRECT_OVERSEAS_GROUPS = [
    ('Apple', ('apple.com', 'icloud.com', 'mzstatic.com', 'aaplimg.com', 'cdn-apple.com', 'apple-dns.net', 'itunes.com')),
    ('Microsoft', ('microsoft.com', 'microsoftonline.com', 'windowsupdate.com', 'windows.com', 'windows.net',
                   'msftconnecttest.com', 'msftncsi.com', 'office.com', 'office365.com', 'live.com', 'msn.com',
                   'bing.com', 'bing.net', 'xbox.com', 'xboxlive.com', 'sharepoint.com', 'visualstudio.com',
                   'msedge.net')),
    ('Steam 下载', ('steampowered.com', 'steamstatic.com', 'steamcontent.com')),
]

PROXY_DOMAIN_GROUPS = [
    ('Google / YouTube', ('google.com', 'google.com.hk', 'googleapis.com', 'gstatic.com', 'googleusercontent.com',
                          'google-analytics.com', 'googleadservices.com', 'googlesyndication.com', 'googletagmanager.com',
                          'googlevideo.com', 'gmail.com', 'youtube.com', 'youtu.be', 'ytimg.com', 'ggpht.com',
                          'gvt1.com', 'gvt2.com', 'g.co', 'goo.gl', 'googlesource.com', 'recaptcha.net', 'withgoogle.com',
                          'android.com', 'blogger.com', 'blogspot.com', 'appspot.com', 'deepmind.com')),
    ('Meta / Instagram / WhatsApp', ('facebook.com', 'fb.com', 'fb.me', 'fbcdn.net', 'fbsbx.com', 'instagram.com',
                                     'cdninstagram.com', 'whatsapp.com', 'whatsapp.net', 'wa.me', 'messenger.com',
                                     'meta.com', 'threads.net')),
    ('X / Twitter', ('twitter.com', 'x.com', 'twimg.com', 't.co')),
    ('Telegram', ('telegram.org', 'telegram.me', 't.me', 'telegra.ph', 'telegram-cdn.org')),
    ('GitHub', ('github.com', 'githubusercontent.com', 'github.io', 'githubassets.com', 'githubapp.com', 'ghcr.io', 'git.io')),
    ('AI 服务', ('openai.com', 'chatgpt.com', 'oaistatic.com', 'oaiusercontent.com', 'anthropic.com', 'claude.ai',
                'huggingface.co', 'hf.co')),
    ('维基 / 社区 / 论坛', ('wikipedia.org', 'wikimedia.org', 'reddit.com', 'redd.it', 'redditmedia.com', 'redditstatic.com',
                       'redditusercontent.com', 'quora.com', 'quoracdn.net', 'discord.com', 'discord.gg', 'discordapp.com',
                       'discordapp.net', 'medium.com')),
    ('流媒体 / 音乐', ('netflix.com', 'netflix.net', 'nflxvideo.net', 'nflximg.net', 'nflxext.com', 'nflxso.net', 'fast.com',
                  'spotify.com', 'scdn.co', 'spotifycdn.com', 'twitch.tv', 'ttvnw.net', 'jtvnw.net', 'twitchcdn.net',
                  'tiktok.com', 'tiktokv.com', 'tiktokcdn.com')),
    ('社交 / 通讯', ('pinterest.com', 'pinimg.com', 'tumblr.com', 'line.me', 'line-apps.com', 'line-scdn.net', 'kakao.com',
                 'kakaocdn.net', 'signal.org', 'signal.me', 'whispersystems.org', 'proton.me', 'protonmail.com',
                 'viber.com', 'duckduckgo.com')),
    ('开发者 / 云服务', ('docker.com', 'docker.io', 'npmjs.org', 'npmjs.com', 'pypi.org', 'pythonhosted.org', 'crates.io',
                   'rust-lang.org', 'golang.org', 'go.dev', 'pkg.go.dev', 'stackoverflow.com', 'stackexchange.com',
                   'readthedocs.io', 'vercel.app', 'netlify.app', 'dropbox.com', 'dropboxusercontent.com', 'dropboxapi.com',
                   'notion.so', 'notion.site', 'figma.com', 'archive.org', 'steamcommunity.com')),
    ('国际媒体', ('bbc.com', 'bbc.co.uk', 'nytimes.com', 'bloomberg.com', 'reuters.com', 'wsj.com', 'ft.com', 'economist.com')),
]


LAZY_GROUPS = ('AI', 'Apple', 'Media', 'Telegram', 'Dev', 'Games', 'Downloads', 'Overseas')
LAZY_REMOTE = SELF_RAW + '/QX-Lazy-Services.list, tag=独立服务分流, update-interval=86400, enabled=true'


def lazy_policies():
    # QX forbids redefining built-in "proxy" or mixing candidate names with server-tag-regex.
    lines = ['static=Nodes, server-tag-regex=.+']
    for group in LAZY_GROUPS:
        choices = 'direct, proxy, Nodes' if group in ('Apple', 'Games', 'Downloads') else 'proxy, Nodes, direct'
        lines.append(f'static={group}, {choices}')
    return lines


def lazy_services():
    # Keep the two ad-only Google suffixes out of the proxy groups.
    return [f'host-suffix, {host}, {group}' for host, group in service_routes() if group != 'direct'
            and host not in ('google-analytics.com', 'googlesyndication.com')]


def routing_local_rules(inline=True):
    out = ['# 局域网直连']
    out += ['host-suffix, %s, direct' % d for d in LAN_DOMAINS]
    out += ['ip-cidr, %s, direct, no-resolve' % c for c in LAN_CIDRS]
    out += ['ip6-cidr, %s, direct, no-resolve' % c for c in LAN6_CIDRS]
    if inline:
        out += ['', '# 独立服务分流'] + lazy_services()
    out += ['', '# 国内域名及其他直连服务']
    out += [f'host-suffix, {h}, direct' for h, group in service_routes() if group == 'direct']
    out += ['', '# 国内 IP 直连，其余交给 proxy', 'geoip, cn, direct']
    return out


def lazy_setup():
    return ('[server_remote]\n# 请替换订阅地址并取消注释，已有订阅可沿用原标签\n'
            '# https://example.com/sub, tag=机场, enabled=true\n\n'
            '[policy]\n# Nodes 汇总全部节点；proxy 为 QX 内置兜底策略，各服务组可单独切换\n'
            + '\n'.join(lazy_policies()) + '\n\n')


def render_lazy_local_conf(today, total, rw_count, mitm_count):
    """生成 QX-Lazy-Global-Local.conf（分流/重写/MITM 三订阅海外分流版）。"""
    stats = (total, rw_count, mitm_count)
    general = (
        '[general]\n'
        'resource_parser_url = ' + RESOURCE_PARSER_URL + '\n'
        'network_check_url = http://www.apple.com/library/test/success.html\n'
        'server_check_url = http://cp.cloudflare.com/generate_204\n'
        'dns_exclusion_list = *.cmpassport.com, *.jegotrip.com.cn, *.icitymobile.mobi, id6.me, *.pingan.com.cn, *.cmbchina.com\n'
        'udp_drop_list = 443\n'
        'fallback_udp_policy = reject\n'
        'excluded_routes = 239.255.255.250/32\n'
        'icmp_auto_reply = true\n\n'
        '[dns]\n'
        'server=119.29.29.29\n'
        'server=180.184.1.1\n'
        'server=223.5.5.5\n'
        'server=/dl.google.com/119.29.29.29\n'
        'server=/dl.l.google.com/119.29.29.29\n'
        'server=/update.googleapis.com/119.29.29.29\n'
        'server=/*.dl.playstation.net/119.29.29.29\n'
        'circumvent-ipv4-answer = 127.0.0.1, 0.0.0.0, 61.160.148.90, 182.43.124.6, 124.236.16.201, 39.102.194.95, 106.74.25.198, 183.192.65.101, 36.135.17.248, 36.135.82.110, 39.105.1.17, 39.130.181.72, 39.130.181.73, 39.173.74.185, 47.92.198.202, 111.22.226.1, 111.28.0.32, 111.31.192.110, 111.44.246.131, 111.56.127.216, 111.63.132.170, 112.15.232.43, 112.17.14.211, 112.54.50.50, 117.156.25.11, 117.187.6.14, 117.187.10.42, 120.202.17.103, 120.204.204.201, 120.209.204.204, 120.222.19.204, 121.4.135.105, 183.203.36.19, 183.203.36.36, 183.207.72.18, 183.213.92.2, 183.220.145.129, 183.252.183.9, 211.137.54.227, 211.137.117.149, 211.137.133.69, 211.138.218.190, 211.139.25.61, 211.139.145.129, 218.201.25.129, 218.201.25.130, 218.203.122.98, 221.130.39.3, 221.180.160.221\n'
        'circumvent-ipv6-answer = ::\n\n'
    )
    tail = (
        '[filter_remote]\n'
        '# 1) 分流规则订阅（本仓库合并快照，已安全过滤与去重）\n'
        + SELF_RAW + '/QX-Splash-AdBlock.list, tag=QX综合去开屏, force-policy=reject, update-interval=86400, enabled=true\n\n'
        '[rewrite_remote]\n'
        '# 2) 重写规则订阅（本仓库合并快照）\n'
        + SELF_RAW + '/QX-Splash-Rewrite.conf, tag=QX开屏重写, update-interval=86400, enabled=true\n'
        '# 3) MITM 主机名订阅（自带占位重写行，QX 自动合并其中 hostname）\n'
        + SELF_RAW + '/QX-MITM-Hosts.conf, tag=QX开屏MITM主机, update-interval=86400, enabled=true\n\n'
        '[server_local]\n\n'
        '[filter_local]\n'
        + '\n'.join(routing_local_rules()) + '\n'
    )
    rw_mitm = (
        '[rewrite_local]\n\n'
        '[task_local]\n\n'
        '[http_backend]\n\n'
        '[mitm]\n'
        'skip_validating_cert = false\n'
    )
    return (
        '# ============================================================\n'
        '# NAME: QX-Lazy-Global-Local\n'
        '# DESC: Quantumult X 海外分流·三订阅懒人配置（分流 / 重写 / MITM 三条均指向本仓库合并快照，不订阅第三方上游，内置资源解析器；国内直连、境外走代理）\n'
        '# STATS: 订阅本仓库快照：分流规则 %d 条（全 REJECT）｜URL 重写 %d 条｜MITM 主机 %d 个\n'
        % stats +
        '# ROUTING: 局域网直连 → 独立服务分流 → 国内直连 → geoip, cn → final, proxy\n'
        '# USAGE: 填写 [server_remote] 后在策略组中选择节点。\n'
        '# NOTE: 分流 / 重写 / MITM 三条均只订阅本仓库快照（不订第三方上游）；机场节点需你自行填写，未填则代理不可用（去广告规则仍生效）。\n'
        '# UPDATED: %s (auto-sync)\n' % today +
        '# ============================================================\n\n'
        + general + lazy_setup()
        + tail +
        'final, proxy\n\n'
        + rw_mitm
    )



SR_RW_ACTIONS = ('reject', 'reject-200', 'reject-img', 'reject-dict', 'reject-array')


# Keep ad rules and service routing in the same ordered subscription.
def service_routes():
    by_label = {'Apple': 'Apple', 'Steam 下载': 'Games', 'Telegram': 'Telegram',
                'GitHub': 'Dev', 'AI 服务': 'AI', '流媒体 / 音乐': 'Media',
                '开发者 / 云服务': 'Dev'}
    overrides = {
        'AI': 'gemini.google.com aistudio.google.com generativelanguage.googleapis.com',
        'Media': 'youtube.com youtu.be ytimg.com googlevideo.com disneyplus.com disney-plus.net dssott.com',
        'Games': 'steamcommunity.com xbox.com xboxlive.com playstation.com playstation.net',
        'Downloads': 'steamcontent.com windowsupdate.com dl.google.com dl.l.google.com update.googleapis.com',
    }
    routes = {domain: policy for policy, names in overrides.items() for domain in names.split()}
    for groups, default in [(CN_DIRECT_GROUPS, 'direct'), (DIRECT_OVERSEAS_GROUPS, 'direct'),
                            (PROXY_DOMAIN_GROUPS, 'Overseas')]:
        for label, domains in groups:
            for domain in domains:
                routes.setdefault(domain, by_label.get(label, default))
    routes['cn'] = 'direct'
    return sorted(routes.items(), key=lambda pair: -pair[0].count('.'))


def advanced_profiles(list_txt):
    routes = service_routes()
    rules = [line for line in list_txt.splitlines() if line and not line.startswith('#')]
    blocked = {value.lower() for kind, value in parse_filter(list_txt) if kind == 'HOST-SUFFIX'}
    services = [f'host-suffix, {h}, {p}' for h, p in routes
                if not any(h == d or h.endswith('.' + d) for d in blocked)]
    rules += ['# Service routing'] + services
    files = {'QX-Service.list': '# QX-Service (Pro / Lite only)\n' + '\n'.join(rules) + '\n'}
    policies = ['available=Failover, resource-tag-regex=^Airport$',
                'static=Manual, resource-tag-regex=^Airport$',
                '# 可选测速，替换下行两个节点名后取消注释，并在需要的 static 组追加 Fastest',
                '# url-latency-benchmark=Fastest, NodeA, NodeB, check-interval=600, alive-checking=false, tolerance=50']
    for group in sorted({p for _, p in routes} - {'direct'} | {'Default'}):
        choices = 'Failover, Manual, proxy'
        if group in ('Games', 'Downloads', 'Apple'):
            choices = 'direct, ' + choices
        policies.append(f'static={group}, {choices}')
    lan = [line for line in routing_local_rules() if line.startswith(('ip-cidr,', 'ip6-cidr,'))]
    lan += [f'host-suffix, {d}, direct' for d in LAN_DOMAINS]
    for version in ('Pro', 'Lite'):
        lines = [f'# QX-{version} | 请在 server_remote 填写订阅并保持 tag=Airport',
                 '[general]', 'server_check_url = https://cp.cloudflare.com/generate_204',
                 'network_check_url = http://www.apple.com/library/test/success.html',
                 'fallback_udp_policy = reject',
                 'dns_exclusion_list = *.cmpassport.com, *.jegotrip.com.cn, *.icitymobile.mobi, id6.me, *.pingan.com.cn, *.cmbchina.com']
        if version == 'Pro':
            lines.append('udp_drop_list = 443')
        lines += ['', '[dns]', 'doh-server = https://dns.alidns.com/dns-query',
                  'doh-server = /*.cn/https://doh.pub/dns-query',
                  'server = /*.lan/system', 'server = /*.local/system', 'server = /*.home.arpa/system',
                  '', '[server_remote]', '# https://example.com/sub, tag=Airport, enabled=true',
                  '', '[policy]', *policies, '', '[filter_remote]',
                  SELF_RAW + '/QX-Service.list, tag=Services, update-interval=86400, enabled=true']
        if version == 'Pro':
            lines += ['', '[rewrite_remote]',
                      SELF_RAW + '/QX-Splash-Rewrite.conf, tag=Rewrite, update-interval=86400, enabled=true',
                      SELF_RAW + '/QX-MITM-Hosts.conf, tag=Hosts, update-interval=86400, enabled=true']
        lines += ['', '[server_local]', '', '[filter_local]', *lan, 'geoip, cn, direct', 'final, Default',
                  '', '[rewrite_local]', '', '[task_local]', '', '[http_backend]']
        if version == 'Pro':
            lines += ['', '[mitm]', 'skip_validating_cert = false']
        files[f'QX-{version}.conf'] = '\n'.join(lines) + '\n'
    return files


SR_SKIP_PROXY = (
    '127.0.0.1, 10.0.0.0/8, 100.64.0.0/10, 169.254.0.0/16, 172.16.0.0/12, '
    '192.168.0.0/16, 224.0.0.0/4, ::1/128, fc00::/7, fe80::/10, '
    'localhost, *.local, *.lan, *.home.arpa, *.localdomain'
)
SR_DNS_LINES = (
    'dns-server = https://dns.alidns.com/dns-query, https://doh.pub/dns-query',
    'fallback-dns-server = 223.5.5.5, 119.29.29.29, system',
)


def render_shadowrocket_files(sr_rules, rw_lines, sr_keep_hosts, today, list_txt):
    sr_mh = len(sr_keep_hosts)
    hosts_csv = ', '.join(sr_keep_hosts)
    general = ['[General]', 'bypass-system = true', 'skip-proxy = ' + SR_SKIP_PROXY, *SR_DNS_LINES]

    adblock_conf = '\n'.join([
        '# QX-Splash-AdBlock · Shadowrocket 完整配置',
        '# 导入：Shadowrocket → 配置文件 → 添加 → 从文件/URL 导入',
        '# 规则 %d 条 + URL 重写 %d 条 + MITM %d 个主机' % (len(sr_rules), len(rw_lines), sr_mh),
        '# 默认 FINAL,DIRECT（纯去广告、不接管代理）。',
        '# UPDATED: %s' % today,
        '',
        *general,
        '',
        '[Rule]',
        *sr_rules,
        'FINAL,DIRECT',
        '',
        '[URL Rewrite]',
        *rw_lines,
        '',
        '[MITM]',
        'hostname = ' + hosts_csv,
    ]) + '\n'

    module_txt = '\n'.join([
        '#!name=QX-Splash-AdBlock 去开屏模块',
        '#!desc=仅包含 Shadowrocket 原生 URL 重写（%d 条）与 MITM 主机名（%d 个，使用 %%APPEND%% 合并，不覆盖已有主机名）。' % (len(rw_lines), sr_mh),
        '#!system=ios',
        '',
        '[URL Rewrite]',
        *rw_lines,
        '',
        '[MITM]',
        'hostname = %APPEND% ' + hosts_csv,
    ]) + '\n'

    blocked = {value.lower() for kind, value in parse_filter(list_txt) if kind == 'HOST-SUFFIX'}
    sr_services = [
        'DOMAIN-SUFFIX,%s,%s' % (h, 'DIRECT' if p == 'direct' else p)
        for h, p in service_routes()
        if not any(h == d or h.endswith('.' + d) for d in blocked)
    ]
    sr_lan = (
        ['DOMAIN-SUFFIX,%s,DIRECT' % d for d in LAN_DOMAINS]
        + ['IP-CIDR,%s,DIRECT,no-resolve' % c for c in LAN_CIDRS]
        + ['IP-CIDR6,%s,DIRECT,no-resolve' % c for c in LAN6_CIDRS]
    )
    proxy_groups = [
        '[Proxy Group]',
        '# 导入后可在 Shadowrocket 节点列表中为 Proxy 及各服务组选择实际节点',
        'Proxy = select, DIRECT',
        'AI = select, Proxy, DIRECT',
        'Apple = select, DIRECT, Proxy',
        'Media = select, Proxy, DIRECT',
        'Telegram = select, Proxy, DIRECT',
        'Dev = select, Proxy, DIRECT',
        'Games = select, DIRECT, Proxy',
        'Downloads = select, DIRECT, Proxy',
        'Overseas = select, Proxy, DIRECT',
        '# 可选自动测速（将节点名加入分组后取消注释，并在上方策略组中追加 Fastest）',
        '# Fastest = url-test, url=http://www.gstatic.com/generate_204, interval=600, tolerance=50',
    ]
    rule_set_line = 'RULE-SET,' + SELF_RAW + '/shadowrocket/Shadowrocket-AdBlock.list,REJECT'
    routing_rules = [
        '[Rule]',
        rule_set_line,
        '# 独立服务分流（具体子域优先于父域）',
        *sr_services,
        '# 局域网直连',
        *sr_lan,
        'GEOIP,CN,DIRECT',
        'FINAL,Proxy',
    ]

    files = {
        'Shadowrocket-AdBlock.conf': adblock_conf,
        'Shadowrocket-AdBlock.module': module_txt,
    }
    for name, desc, with_rewrite in [
        ('Shadowrocket-Global.conf', '分组代理 + 去广告重写 + MITM（完整版）', True),
        ('Shadowrocket-Lite.conf', '分组代理 + 规则拦截（轻量版，无重写/MITM）', False),
    ]:
        lines = [
            '# Shadowrocket-%s | %s' % (name.split('-', 1)[1].split('.', 1)[0], desc),
            '# UPDATED: %s' % today,
            '',
            *general,
            '',
            *proxy_groups,
            '',
            *routing_rules,
        ]
        if with_rewrite:
            lines += ['', '[URL Rewrite]', *rw_lines, '', '[MITM]', 'hostname = ' + hosts_csv]
        files[name] = '\n'.join(lines) + '\n'
    return files


def emit(r):
    c = r['counts']; total = r['total']; today = r['today']
    changed = []

    # ---------- QX-Splash-AdBlock.list ----------
    hdr = [
        '# NAME: QX-Splash-AdBlock',
        '# AUTHOR: qx-splash-rules (aggregated; see NOTICE.md)',
        '# SOURCES:',
        '#   - hwind2021/QuantumultX-AdBlock-CN  Splash-Killer.list (开屏 SDK 域名)',
        '#   - hwind2021/QuantumultX-AdBlock-CN  BlockHttpDNS.list  (阻断 HTTPDNS 绕过)',
        '#   - ddgksf2013/ddgksf2013  StartUpAds.conf  墨鱼去开屏2.0',
        '#   - DivineEngine 神机规则  Advertising.list  (经 HengLiu2282/DivineEngine 镜像)',
        '#   - zqzess/rule_for_quantumultX  FanQieNovel.snippet  番茄小说去广告',
        '#   - TG-Twilight/AWAvenue-Ads-Rule  AWAvenue-Ads-Rule-QuantumultX.list  完整版（广告+隐私埋点+不受欢迎）',
        '# UPDATED: %s (auto-sync)' % today,
        '# POLICY: REJECT',
        '# HOST : %d' % c['HOST'],
        '# HOST-SUFFIX : %d' % c['HOST-SUFFIX'],
        '# HOST-KEYWORD : %d' % c['HOST-KEYWORD'],
        '# IP-CIDR : %d' % c['IP-CIDR'],
        '# IP6-CIDR : %d' % c['IP6-CIDR'],
        '# USER-AGENT : %d' % c['USER-AGENT'],
        '# TOTAL: %d' % total,
        '# DESC: 综合去广告规则：开屏广告 SDK + 墨鱼补充 + 阻断 HTTPDNS + 神机通用 + 番茄小说 + AWAvenue(完整版)。仅需分流规则，无需 MITM。',
        '',
    ]
    body = []
    for t in ['HOST', 'HOST-SUFFIX', 'HOST-KEYWORD', 'IP-CIDR', 'IP6-CIDR', 'USER-AGENT']:
        vals = r['buckets'][t]
        if not vals:
            continue
        body.append('# ---------- %s ----------' % t)
        for v in vals:
            body.append('%s,%s,REJECT' % (t, v))
        body.append('')
    list_txt = '\n'.join(hdr + body).rstrip('\n') + '\n'
    if write_if_changed(os.path.join(ROOT, 'QX-Splash-AdBlock.list'), list_txt):
        changed.append('QX-Splash-AdBlock.list')

    # ---------- 已停止生成：QX-Splash-AdBlock.conf ----------
    _stale = os.path.join(ROOT, 'QX-Splash-AdBlock.conf')
    if os.path.exists(_stale):
        os.remove(_stale)
        changed.append('QX-Splash-AdBlock.conf (removed)')

    # ---------- QX-MITM-Hosts.conf ----------
    mitm_txt = ('# NAME: QX 综合去开屏 MITM 主机名\n'
                '# DESC: 综合去开屏规则所需的 MITM 主机名清单（hwind + 墨鱼 + 神机 + 番茄 合并后按仅广告相关收敛，共 %d 个）\n' % r['MH'] +
                '# USAGE: 在 Quantumult X「设置 → 重写 → 添加资源」把本文件加为一条重写订阅即可；QX 会自动合并其中的 hostname 行，以后更新主机名无需重新导入整份配置\n'
                '# UPDATED: %s (auto-sync)\n' % today +
                '# 占位重写（永不命中，仅用于确保本资源被识别为重写资源）\n' +
                '^https?://qx-mitm-hosts\\.invalid/ url reject\n' +
                'hostname = ' + ', '.join(r['keep_hosts']) + '\n')
    if write_if_changed(os.path.join(ROOT, 'QX-MITM-Hosts.conf'), mitm_txt):
        changed.append('QX-MITM-Hosts.conf')

    # ---------- QX-Splash-Rewrite.conf ----------
    rw_hdr = [
        '# NAME: QX-Splash-Rewrite',
        '# AUTHOR: qx-splash-rules (aggregated; see NOTICE.md)',
        '# DESC: 开屏广告重写规则（可直接作为 Quantumult X 远程重写资源订阅；末尾 hostname 行会被自动合并）',
        '# UPDATED: %s (auto-sync)' % today,
    ]
    rw_body = []
    for label, lines in r['rw_blocks']:
        rw_body.append('')
        rw_body.append('# ---------- %s ----------' % label)
        rw_body.extend(lines)
    rwconf_txt = ('\n'.join(rw_hdr + rw_body).rstrip('\n') + '\n'
                  'hostname = ' + ', '.join(r['keep_hosts']) + '\n')
    if write_if_changed(os.path.join(ROOT, 'QX-Splash-Rewrite.conf'), rwconf_txt):
        changed.append('QX-Splash-Rewrite.conf')

    # ---------- QX-Lazy-Global-Local.conf（分流/重写/MITM 三订阅懒人配置） ----------
    local_global_txt = render_lazy_local_conf(today, total, r['rw_count'], r['MH'])
    if write_if_changed(os.path.join(ROOT, 'QX-Lazy-Global-Local.conf'), local_global_txt):
        changed.append('QX-Lazy-Global-Local.conf')

    for filename, data in advanced_profiles(list_txt).items():
        if write_if_changed(os.path.join(ROOT, filename), data):
            changed.append(filename)

    # Keep original upstream URLs. Service policies take precedence over broad RuleGo routes.
    filename = 'QX-Lazy-Services.list'
    if write_if_changed(os.path.join(ROOT, filename), '\n'.join(lazy_services()) + '\n'):
        changed.append(filename)
    gpath = os.path.join(ROOT, 'QX-Lazy-Global.conf')
    with open(gpath, encoding='utf-8') as f:
        original = f.read()
    header, sections = original.split('[server_remote]\n')
    remotes, rest = sections.split('[filter_remote]\n')[1].split('[filter_local]\n')
    lines = [line for line in remotes.splitlines() if '/QX-Lazy-Services.list,' not in line]
    first = next(i for i, line in enumerate(lines) if '/ConnersHua/RuleGo/' in line)
    lines.insert(first, LAZY_REMOTE)
    tail = rest.split('\nfinal, proxy\n')[1]
    text = (header + lazy_setup() + '[filter_remote]\n' + '\n'.join(lines) + '\n[filter_local]\n'
            + '\n'.join(routing_local_rules(inline=False)) + '\nfinal, proxy\n' + tail)
    if write_if_changed(gpath, text):
        changed.append('QX-Lazy-Global.conf')

    # ---------- Shadowrocket ----------
    conv = {'HOST': 'DOMAIN', 'HOST-SUFFIX': 'DOMAIN-SUFFIX', 'HOST-KEYWORD': 'DOMAIN-KEYWORD',
            'USER-AGENT': 'USER-AGENT', 'IP-CIDR': 'IP-CIDR', 'IP6-CIDR': 'IP-CIDR6'}
    sr_rules = []
    for t in ['HOST', 'HOST-SUFFIX', 'HOST-KEYWORD', 'USER-AGENT', 'IP-CIDR', 'IP6-CIDR']:
        for v in r['buckets'][t]:
            if t in ('IP-CIDR', 'IP6-CIDR'):
                sr_rules.append('%s,%s,REJECT,no-resolve' % (conv[t], v))
            else:
                sr_rules.append('%s,%s,REJECT' % (conv[t], v))
    # rewrite: 只保留 Shadowrocket 原生支持的 reject* 动作（白名单过滤），并转为原生 "<pattern> - <action>" 语法
    rw_lines = []
    sr_pats = []
    sr_skipped = 0
    for label, lines in r['rw_blocks']:
        for s in lines:
            parts = re.split(r'\s+url\s+', s, maxsplit=1)
            pat = parts[0].strip()
            act = parts[1].split()[0] if len(parts) > 1 and parts[1].split() else ''
            if act in SR_RW_ACTIONS:
                rw_lines.append('%s - %s' % (pat, act))
                sr_pats.append(pat)
            else:
                sr_skipped += 1
    # Shadowrocket 专用 MITM：仅保留对其实际保留的 6xx 条 HTTPS 重写生效的主机，避免为被剔除的 QX 专用脚本多解密 TLS
    sr_tokens = []
    for pat in sr_pats:
        if _needs_https(pat):
            sr_tokens.extend(_toks(pat))
    sr_keep_hosts = [h for h in r['keep_hosts'] if any(_covers(h, tk) for tk in sr_tokens)]
    sr_mh = len(sr_keep_hosts)
    hosts_csv = ', '.join(sr_keep_hosts)
    sob = os.path.join(ROOT, 'shadowrocket')
    os.makedirs(sob, exist_ok=True)

    list_txt = ('# QX-Splash-AdBlock · Shadowrocket 版\n'
                '# 由 QX 综合去开屏规则转换\n'
                '# 规则 %d 条（全 REJECT）｜URL 重写 %d 条｜MITM 主机 %d 个\n'
                '# UPDATED: %s · 详见 NOTICE.md / LICENSE\n\n' % (len(sr_rules), len(rw_lines), sr_mh, today) +
                '\n'.join(sr_rules) + '\n')
    if write_if_changed(os.path.join(sob, 'Shadowrocket-AdBlock.list'), list_txt):
        changed.append('shadowrocket/Shadowrocket-AdBlock.list')

    _stale2 = os.path.join(sob, 'Shadowrocket-Rewrite.conf')
    if os.path.exists(_stale2):
        os.remove(_stale2)
        changed.append('shadowrocket/Shadowrocket-Rewrite.conf (removed)')

    for filename, data in render_shadowrocket_files(sr_rules, rw_lines, sr_keep_hosts, today, list_txt).items():
        if write_if_changed(os.path.join(sob, filename), data):
            changed.append('shadowrocket/' + filename)

    update_readme(r, changed, sr_rule_count=len(sr_rules), sr_rw_count=len(rw_lines), sr_skipped=sr_skipped)
    update_shadowrocket_readme(r, changed, sr_rule_count=len(sr_rules), sr_rw_count=len(rw_lines), sr_skipped=sr_skipped, sr_mh=sr_mh)
    return dict(changed=changed, total=total, counts=c, rw=r['rw_count'], MH=r['MH'],
                sr_rw=len(rw_lines), sr_skipped=sr_skipped, sr_mh=sr_mh)


# ---------- README aggregates ----------
STATS_LINE_RE = re.compile(
    r'共去重分流规则 \*\*\d+\*\* 条（HOST \d+ / HOST-SUFFIX \d+ / HOST-KEYWORD \d+ / '
    r'IP-CIDR \d+ / IP6-CIDR \d+ / USER-AGENT \d+），URL 重写 \*\*\d+\*\* 条，MITM 主机 \*\*\d+\*\* 个。')


def _stats_line(r):
    c = r['counts']
    return ('共去重分流规则 **%d** 条（HOST %d / HOST-SUFFIX %d / HOST-KEYWORD %d / '
            'IP-CIDR %d / IP6-CIDR %d / USER-AGENT %d），URL 重写 **%d** 条，MITM 主机 **%d** 个。'
            % (r['total'], c['HOST'], c['HOST-SUFFIX'], c['HOST-KEYWORD'],
               c['IP-CIDR'], c['IP6-CIDR'], c['USER-AGENT'], r['rw_count'], r['MH']))


def update_readme(r, changed, sr_rule_count=0, sr_rw_count=0, sr_skipped=0):
    rp = os.path.join(ROOT, 'README.md')
    if not os.path.exists(rp):
        return
    with io.open(rp, 'r', encoding='utf-8-sig') as f:
        t = f.read()
    orig = t
    t2, n = STATS_LINE_RE.subn(_stats_line(r), t)
    if n:
        t = t2
    if t != orig:
        with io.open(rp, 'w', encoding='utf-8', newline='\n') as f:
            f.write(t)
        changed.append('README.md')


SR_STATS_RE = re.compile(r'规则 \*\*\d+\*\* 条｜URL 重写 \*\*\d+\*\* 条｜MITM 主机 \*\*\d+\*\* 个')


def update_shadowrocket_readme(r, changed, sr_rule_count=0, sr_rw_count=0, sr_skipped=0, sr_mh=0):
    rp = os.path.join(ROOT, 'shadowrocket', 'README.md')
    if not os.path.exists(rp):
        return
    with io.open(rp, 'r', encoding='utf-8-sig') as f:
        t = f.read()
    orig = t
    repl = '规则 **%d** 条｜URL 重写 **%d** 条｜MITM 主机 **%d** 个' % (sr_rule_count, sr_rw_count, sr_mh or r['MH'])
    t2, n = SR_STATS_RE.subn(repl, t)
    if n:
        t = t2
    # 纯规则集条数
    t = re.sub(r'纯规则集\*\*（\d+ 条', '纯规则集**（%d 条' % sr_rule_count, t)
    t = re.sub(r'（\d+ 条 `REJECT`）', '（%d 条 `REJECT`）' % sr_rule_count, t)
    t = re.sub(r'(\d+) 条 URL 重写需要 MITM', r'%d 条 URL 重写需要 MITM' % sr_rw_count, t)
    t = re.sub(r'已剔除 \*\*\d+\*\* 条', '已剔除 **%d** 条' % sr_skipped, t)
    t = re.sub(r'其余 \*\*\d+\*\* 条', '其余 **%d** 条' % sr_rw_count, t)
    t = re.sub(r'其余 \d+ 条', '其余 %d 条' % sr_rw_count, t)
    if t != orig:
        with io.open(rp, 'w', encoding='utf-8', newline='\n') as f:
            f.write(t)
        changed.append('shadowrocket/README.md')


if __name__ == '__main__':
    r = build()
    guard_release(r)
    out = emit(r)
    print('BUILD total=%d  rw=%d  MH=%d' % (out['total'], out['rw'], out['MH']))
    print('counts:', out['counts'])
    print('host_drop:', r['host_drop'])
    print('dead_rules_total:', sum(len(v) for v in r['dropped_rules'].values()),
          {k: len(v) for k, v in r['dropped_rules'].items()})
    print('dead_rewrites_by_filter_or_safety:', len(r['dead_by_filter']))
    print('dead_scripts_removed:', len(r['dead_rw']), sorted(set(r['dead_rw'])))
    print('dict_js_swapped:', r['dict_swapped'], 'offtopic_dropped:', r['offtopic_dropped'])
    print('bad_regex_dropped:', r['bad_regex_dropped'])
    print('js_mirror:', {k: (v if not isinstance(v, list) else len(v)) for k, v in r['mir'].items()})
    print('shadowrocket: rw=%d skipped_nonreject=%d MH=%d' % (out['sr_rw'], out['sr_skipped'], out['sr_mh']))
    print('changed:', out['changed'] if out['changed'] else '(none)')
