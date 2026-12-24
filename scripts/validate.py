import re, sys, os
from pathlib import Path
import build

errs = []

# 1) 输出文件存在且非空
req_files = [
    'QX-Splash-AdBlock.list', 'QX-Splash-Rewrite.conf', 'QX-MITM-Hosts.conf',
    'QX-Lazy-Global-Local.conf',
    'shadowrocket/Shadowrocket-AdBlock.conf', 'shadowrocket/Shadowrocket-AdBlock.list',
    'shadowrocket/Shadowrocket-AdBlock.module', 'shadowrocket/Shadowrocket-Global.conf',
    'shadowrocket/Shadowrocket-Lite.conf',
]
for f in req_files:
    if not os.path.exists(f) or os.path.getsize(f) < 200:
        errs.append(f'{f} missing or too small')
if errs:
    print('\n'.join(errs)); sys.exit(1)

# 2) Shadowrocket: 禁 QX 专用动作、仅允许原生 "<pat> - <reject*>"、正则可编译
bad_qx_act = re.compile(r'(?:url|-)\s+(script-\S+|response-body|response-header|jsonjq-\S+|request-body)')
sr_rw_count = 0
sr_rule_count = 0
sr_mitm_hosts = []
sec = ''
for i, raw in enumerate(open('shadowrocket/Shadowrocket-AdBlock.conf', encoding='utf-8'), 1):
    s = raw.strip()
    if not s or s.startswith('#'):
        continue
    if s.startswith('[') and s.endswith(']'):
        sec = s
        continue
    if bad_qx_act.search(s):
        errs.append(f'Shadowrocket-AdBlock.conf:{i} QX-only action leaked: {s[:80]}')
    if s.startswith('IP6-CIDR,'):
        errs.append(f'Shadowrocket-AdBlock.conf:{i} must use IP-CIDR6 instead of IP6-CIDR: {s[:80]}')
    if sec == '[Rule]' and not s.startswith('FINAL,'):
        sr_rule_count += 1
    elif sec == '[URL Rewrite]':
        sr_rw_count += 1
        parts = s.rsplit(' - ', 1)
        if len(parts) != 2 or parts[1].strip() not in build.SR_RW_ACTIONS:
            errs.append(f'Shadowrocket-AdBlock.conf:{i} non-native rewrite syntax: {s[:80]}')
        else:
            try:
                re.compile(parts[0].strip())
            except re.error as e:
                errs.append(f'Shadowrocket-AdBlock.conf:{i} invalid regex: {e}')
    elif sec == '[MITM]' and s.lower().startswith('hostname'):
        sr_mitm_hosts = [h.strip() for h in s.split('=', 1)[1].split(',') if h.strip()]

# 2b) Shadowrocket 衍生文件一致性（IP-CIDR6、module、Global/Lite）
sr_list_lines = [l.strip() for l in open('shadowrocket/Shadowrocket-AdBlock.list', encoding='utf-8')
                 if l.strip() and not l.strip().startswith('#')]
if any(l.startswith('IP6-CIDR,') for l in sr_list_lines):
    errs.append('Shadowrocket-AdBlock.list must use IP-CIDR6 instead of IP6-CIDR')
if len(sr_list_lines) != sr_rule_count:
    errs.append(f'Shadowrocket list/conf rule count mismatch ({len(sr_list_lines)} vs {sr_rule_count})')

sr_mod = Path('shadowrocket/Shadowrocket-AdBlock.module').read_text(encoding='utf-8')
if not sr_mod.startswith('#!name=') or 'hostname = %APPEND% ' not in sr_mod:
    errs.append('Shadowrocket-AdBlock.module missing #!name or %APPEND% hostname')
if bad_qx_act.search(sr_mod):
    errs.append('Shadowrocket-AdBlock.module leaked QX-only action')

for sr_name, need_mitm in [('shadowrocket/Shadowrocket-Global.conf', True),
                           ('shadowrocket/Shadowrocket-Lite.conf', False)]:
    txt = Path(sr_name).read_text(encoding='utf-8')
    if 'IP6-CIDR,' in txt:
        errs.append(f'{sr_name} must use IP-CIDR6 instead of IP6-CIDR')
    if bad_qx_act.search(txt):
        errs.append(f'{sr_name} leaked QX-only action')
    if ('[MITM]' in txt) != need_mitm or ('[URL Rewrite]' in txt) != need_mitm:
        errs.append(f'{sr_name} MITM/Rewrite section mismatch')
    if 'RULE-SET,' + build.SELF_RAW + '/shadowrocket/Shadowrocket-AdBlock.list,REJECT' not in txt:
        errs.append(f'{sr_name} missing AdBlock RULE-SET')
    if 'FINAL,Proxy' not in txt:
        errs.append(f'{sr_name} missing FINAL,Proxy')
    groups = set(re.findall(r'^([A-Za-z]+)\s*=\s*select,', txt, re.M))
    if not ({'Proxy', *build.LAZY_GROUPS} <= groups):
        errs.append(f'{sr_name} missing service proxy groups: {sorted(({"Proxy", *build.LAZY_GROUPS}) - groups)}')

# 3) QX 重写: 正则合法、无坏字符类、无 offtopic 泄漏、JS 镜像完整无孤儿
badcls = re.compile(r'\[[^]]*\\[wdsWDS]-\.')
qx_rw_count = 0
used_js = set()
for i, raw in enumerate(open('QX-Splash-Rewrite.conf', encoding='utf-8'), 1):
    s = raw.strip()
    if ' url ' in s and not s.startswith('#') and not s.lower().startswith('hostname'):
        qx_rw_count += 1
        pat = re.split(r'\s+url\s+', s, maxsplit=1)[0].strip()
        if badcls.search(pat):
            errs.append(f'QX-Splash-Rewrite.conf:{i} bad char class: {pat[:60]}')
        try:
            re.compile(pat)
        except re.error as e:
            errs.append(f'QX-Splash-Rewrite.conf:{i} invalid regex: {e}: {pat[:60]}')
        s_norm = s.lower().replace('\\.', '.')
        for ot in build.OFFTOPIC_HOSTS:
            if ot in s_norm:
                errs.append(f'QX-Splash-Rewrite.conf:{i} offtopic leaked ({ot}): {s[:80]}')
        for m in re.finditer(r'scripts/js/([\w.\-]+\.js)', s):
            used_js.add(m.group(1))

js_dir = 'scripts/js'
disk_js = {f for f in os.listdir(js_dir) if f.endswith('.js')} if os.path.isdir(js_dir) else set()
missing_js = sorted(used_js - disk_js)
if missing_js:
    errs.append(f'missing scripts/js mirrors: {missing_js}')


# 4) MITM 主机合法性 & 零敏感域/零 offtopic
qx_mitm_hosts = []
for raw in open('QX-MITM-Hosts.conf', encoding='utf-8'):
    if raw.strip().lower().startswith('hostname'):
        qx_mitm_hosts = [h.strip() for h in raw.split('=', 1)[1].split(',') if h.strip()]
        break

# 4b) 三订阅懒人配置（QX-Lazy-Global-Local.conf）：
#     校验分流/重写/MITM 三条订阅均指向本仓库快照、内置已知资源解析器、无第三方上游与残留内联规则
expect_filter_subs = [build.SELF_RAW + '/QX-Splash-AdBlock.list']
expect_rw_subs = [
    build.SELF_RAW + '/QX-Splash-Rewrite.conf',
    build.SELF_RAW + '/QX-MITM-Hosts.conf',
]
ll_sub_counts = {}
for ll_file, ll_expect_tail in [('QX-Lazy-Global-Local.conf', 'final, proxy')]:
    ll_sec = ''
    ll_has_parser = False
    ll_filter_remotes = []
    ll_rw_remotes = []
    ll_filter_tail = ''
    for i, raw in enumerate(open(ll_file, encoding='utf-8'), 1):
        s = raw.strip()
        if not s or s.startswith('#'):
            continue
        if s.startswith('[') and s.endswith(']'):
            ll_sec = s.lower()
            continue
        if ll_sec == '[general]' and s.lower().startswith('resource_parser_url'):
            # 允许且仅允许内置的官方资源解析器，防止塞入任意远程 JS
            ll_has_parser = True
            if s.split('=', 1)[1].strip() != build.RESOURCE_PARSER_URL:
                errs.append(f'{ll_file}:{i} resource_parser_url must be the bundled parser ({build.RESOURCE_PARSER_URL}); got: {s[:120]}')
        elif ll_sec == '[filter_remote]':
            ll_filter_remotes.append(s.split(',', 1)[0].strip())
        elif ll_sec == '[rewrite_remote]':
            ll_rw_remotes.append(s.split(',', 1)[0].strip())
        elif ll_sec == '[filter_local]':
            ll_filter_tail = s.lower()
            if s.upper().endswith(',REJECT'):
                errs.append(f'{ll_file}:{i} unexpected inline REJECT rule in [filter_local]: {s[:80]}')
        elif ll_sec == '[rewrite_local]':
            errs.append(f'{ll_file}:{i} [rewrite_local] should be empty (use [rewrite_remote]): {s[:80]}')
        elif ll_sec == '[mitm]' and s.lower().startswith('hostname'):
            errs.append(f'{ll_file}:{i} [mitm] should not inline hostname (subscribed via QX-MITM-Hosts.conf)')

    if not ll_has_parser:
        errs.append(f'{ll_file} missing resource_parser_url in [general]')
    if ll_filter_remotes != expect_filter_subs:
        errs.append(f'{ll_file} [filter_remote] mismatch: got {ll_filter_remotes}, expected {expect_filter_subs}')
    if ll_rw_remotes != expect_rw_subs:
        errs.append(f'{ll_file} [rewrite_remote] mismatch: got {ll_rw_remotes}, expected {expect_rw_subs}')
    if ll_filter_tail != ll_expect_tail:
        errs.append(f'{ll_file} [filter_local] must end with "{ll_expect_tail}" (got: {ll_filter_tail})')
    ll_sub_counts[ll_file] = len(ll_filter_remotes) + len(ll_rw_remotes)

# 4c) Shared policies and the two delivery modes of the service rules.
def section(path, name):
    body = Path(path).read_text().split(f'[{name}]\n', 1)[1].split('\n[', 1)[0]
    return [line.strip() for line in body.splitlines() if line.strip() and not line.startswith('#')]


for path in ('QX-Lazy-Global-Local.conf', 'QX-Lazy-Global.conf'):
    inline = path.endswith('-Local.conf')
    expected = [s for s in build.routing_local_rules(inline) if s and not s.startswith('#')]
    if section(path, 'filter_local') != expected + ['final, proxy']:
        errs.append(f'{path} local routing mismatch')
    if section(path, 'policy') != build.lazy_policies():
        errs.append(f'{path} policy mismatch')
    if not inline:
        remotes = section(path, 'filter_remote')
        if remotes.count(build.LAZY_REMOTE) != 1:
            errs.append('Missing or duplicated service list')
        else:
            pos = remotes.index(build.LAZY_REMOTE)
            if (not pos or len(remotes[pos+1:]) != 4
                    or any('force-policy=reject' not in l for l in remotes[:pos])
                    or any('/ConnersHua/RuleGo/' not in l for l in remotes[pos+1:])):
                errs.append('Expected ad filters, service routes, then four RuleGo lists')

if Path('QX-Lazy-Services.list').read_text().splitlines() != build.lazy_services():
    errs.append('Stale lazy services list')
seen = {}
for rule in build.routing_local_rules():
    if not rule or rule.startswith('#'):
        continue
    parts = [x.strip() for x in rule.split(',')]
    kind = parts[0]
    if kind == 'host-suffix':
        if len(parts) != 3 or parts[2] not in ('direct', *build.LAZY_GROUPS):
            errs.append(f'routing rule malformed: {rule}')
            continue
        dom, pol = parts[1].lower(), parts[2]
        if dom in seen:
            errs.append(f'duplicate domain: {dom}')
        for parent, policy in seen.items():
            if policy != pol and dom.endswith('.' + parent):
                errs.append(f'{parent} shadows {dom}')
        seen[dom] = pol
    elif kind in ('ip-cidr', 'ip6-cidr'):
        if len(parts) != 4 or parts[3] != 'no-resolve' or parts[2] != 'direct':
            errs.append(f'routing cidr rule malformed: {rule}')
    elif rule != 'geoip, cn, direct':
        errs.append(f'unexpected rule: {rule}')

# 4d) 严格校验所有 QX 配置的 [policy] 语法（禁止重定义内置策略、禁止混用候选策略与 regex 筛选）
for qx_conf in ('QX-Lazy-Global.conf', 'QX-Lazy-Global-Local.conf', 'QX-Pro.conf', 'QX-Lite.conf'):
    pol_lines = section(qx_conf, 'policy')
    defined = set()
    parsed_pols = []
    for line in pol_lines:
        if '=' not in line:
            errs.append(f'{qx_conf} malformed policy line: {line}')
            continue
        kind, rhs = [x.strip() for x in line.split('=', 1)]
        items = [x.strip() for x in rhs.split(',') if x.strip()]
        if not items:
            errs.append(f'{qx_conf} empty policy: {line}')
            continue
        name, rest = items[0], items[1:]
        if name.lower() in ('proxy', 'direct', 'reject'):
            errs.append(f'{qx_conf} cannot redefine built-in policy: {name}')
        defined.add(name)
        has_regex = any(it.startswith(('server-tag-regex=', 'resource-tag-regex=')) for it in rest)
        positional = [it for it in rest if '=' not in it]
        if has_regex and positional:
            errs.append(f'{qx_conf} policy mixes candidates with tag-regex: {line}')
        parsed_pols.append((name, positional))
    for name, positional in parsed_pols:
        for cand in positional:
            if cand.lower() not in ('proxy', 'direct', 'reject') and cand not in defined:
                errs.append(f'{qx_conf} policy {name} references undefined candidate: {cand}')

for name, hosts in [('QX-MITM-Hosts.conf', qx_mitm_hosts), ('Shadowrocket [MITM]', sr_mitm_hosts)]:
    if not hosts:
        errs.append(f'{name} empty hostname list')
    for h in hosts:
        if not build._valid_hostname_token(h):
            errs.append(f'{name} invalid hostname token: {h}')
        reason = build.bad_host(h)
        if reason:
            errs.append(f'{name} sensitive/bad host ({reason}): {h}')
        if h.lower() in build.OFFTOPIC_HOSTS:
            errs.append(f'{name} offtopic host leaked: {h}')

for filename, expected in build.advanced_profiles(Path('QX-Splash-AdBlock.list').read_text()).items():
    if Path(filename).read_text() != expected:
        errs.append(f'{filename} out of sync')
for line in build.parse_rewrites(Path('QX-Splash-Rewrite.conf').read_text()):
    action = re.split(r'\s+url\s+', line, maxsplit=1)[1]
    if action.lower().startswith('script') and not re.fullmatch(
            r'script-response-body ' + re.escape(build.SELF_RAW) + r'/scripts/js/[\w-]+\.js', action):
        errs.append('Unapproved executable rewrite: ' + action[:100])

# 5) README 统计数字一致性
qx_filter_count = sum(
    1 for l in open('QX-Splash-AdBlock.list', encoding='utf-8')
    if l.strip() and not l.strip().startswith('#')
)
rd = open('README.md', encoding='utf-8').read()
expect_qx = f'共去重分流规则 **{qx_filter_count}** 条'
if expect_qx not in rd or f'URL 重写 **{qx_rw_count}** 条，MITM 主机 **{len(qx_mitm_hosts)}** 个' not in rd:
    errs.append('README.md stats out of sync with snapshots')
srd = open('shadowrocket/README.md', encoding='utf-8').read()
expect_sr = f'规则 **{sr_rule_count}** 条｜URL 重写 **{sr_rw_count}** 条｜MITM 主机 **{len(sr_mitm_hosts)}** 个'
if f'纯规则集**（{sr_rule_count} 条' not in srd:
    errs.append('Shadowrocket table count is stale')
if expect_sr not in srd:
    errs.append(f'shadowrocket/README.md stats out of sync (expected: {expect_sr})')

if errs:
    print('\n'.join(errs)); sys.exit(1)
print(f'validation OK (filter={qx_filter_count}, qx_rw={qx_rw_count}, qx_mh={len(qx_mitm_hosts)}, gl_subs={ll_sub_counts["QX-Lazy-Global-Local.conf"]}, sr_rw={sr_rw_count}, sr_mh={len(sr_mitm_hosts)}, js={len(used_js)})')
