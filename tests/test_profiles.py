"""Check generated files independently from the renderer. No device or VPN needed."""
import ipaddress
import re
import unittest
from pathlib import Path

SERVICES = 'AI Apple Media Games Downloads Dev Telegram Overseas'.split()
REGIONS = {'HongKong': '香港 HK01', 'Japan': 'JP02', 'Singapore': 'sg-03', 'USA': '美国 US4'}


def sections(path):
    result = {}
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith(('#', ';')):
            continue
        if line.startswith('['):
            if line in result:
                raise AssertionError(f'duplicate section {line} in {path}')
            result[line] = []
            current = result[line]
        else:
            current.append(line)
    return result


class ProfileTests(unittest.TestCase):
    def check_selectors(self, lines, sr):
        groups = {}
        for line in lines:
            left, right = line.split('=', 1)
            first, *rest = map(str.strip, right.split(','))
            name, kind = (left.strip(), first) if sr else (first, left.strip())
            self.assertNotIn(name, groups)
            groups[name] = (kind, rest)
        for service in SERVICES:
            selector = service + 'Nodes'
            self.assertIn(selector, groups[service][1])
            self.assertTrue(any('regex' in item for item in groups[selector][1]))
            self.assertTrue({'Fastest', 'Failover', *REGIONS} <= set(groups[service][1]))
        for name, example in REGIONS.items():
            pattern = next(s.split('=', 1)[1] for s in groups[name][1]
                           if s.startswith(('server-tag-regex=', 'policy-regex-filter=')))
            self.assertRegex(example, pattern)
            self.assertNotRegex('Australia Russia', pattern)
        self.assertEqual(groups['Fastest'][0], 'url-test' if sr else 'url-latency-benchmark')
        self.assertEqual(groups['Failover'][0], 'fallback' if sr else 'available')
        def visit(name, parents):
            if name.lower() in ('direct', 'proxy', 'reject'):
                return
            self.assertNotIn(name, parents)
            self.assertIn(name, groups)
            for candidate in groups[name][1]:
                if '=' not in candidate:
                    visit(candidate, parents | {name})
        for name in groups:
            visit(name, set())
        return set(groups)

    def test_qx_import_structure(self):
        order = '[general] [dns] [policy] [server_remote] [filter_remote] [rewrite_remote] [server_local] [filter_local] [rewrite_local] [task_local] [http_backend] [mitm]'.split()
        for name in ('Lazy-Global', 'Lazy-Global-Local', 'Pro', 'Lite'):
            with self.subTest(profile=name):
                data = sections(Path(f'QX-{name}.conf'))
                self.assertEqual(list(data), [s for s in order if s in data])
                groups = self.check_selectors(data['[policy]'], False)
                for line in data['[filter_local]']:
                    fields = [s.strip() for s in line.split(',')]
                    self.assertIn(fields[-1], groups | {'direct', 'proxy'})
                    if fields[0] in ('ip-cidr', 'ip6-cidr'):
                        self.assertEqual(len(fields), 3)
                        self.assertEqual(ipaddress.ip_network(fields[1]).version,
                                         6 if fields[0] == 'ip6-cidr' else 4)

    def test_shadowrocket_gateway(self):
        for name in ('Lite', 'Global'):
            sr = sections(Path(f'shadowrocket/Shadowrocket-{name}.conf'))
            groups = self.check_selectors(sr['[Proxy Group]'], True)
            self.assertNotIn('Proxy', groups)
            self.assertIn('Gateway = select,PROXY,', '\n'.join(sr['[Proxy Group]']))
            self.assertEqual(sr['[Rule]'][-1], 'FINAL,Gateway')
            self.assertTrue(sr['[Rule]'][0].startswith('RULE-SET,'))
            for line in sr['[Rule]']:
                if line.startswith('IP-'):
                    self.assertEqual(line.split(',')[-1], 'no-resolve')
                    ipaddress.ip_network(line.split(',')[1])

    def test_scope_and_pinning(self):
        text = Path('QX-Splash-Rewrite.conf').read_text()
        for line in text.splitlines():
            if ' url ' in line and not line.startswith('#'):
                self.assertTrue(line.startswith('^http'), line)
                if ' url script' in line:
                    self.assertRegex(line, r'/[0-9a-f]{40}/scripts/js/[\w-]+\.js$')
        hosts = text.split('hostname = ')[-1].strip().split(', ')
        self.assertFalse(any(h.endswith('.*') for h in hosts))
        if 'api-release\\.wuta-cam' in text:
            self.assertIn('api-release.wuta-cam.com', hosts)
        for path in Path('shadowrocket').glob('Shadowrocket-*'):
            if path.suffix in ('.conf', '.module'):
                for line in sections(path).get('[URL Rewrite]', []):
                    self.assertTrue(line.startswith('^http'), line)
