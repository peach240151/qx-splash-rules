import contextlib
import io
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, 'scripts')
import build


class ReleaseTests(unittest.TestCase):
    def test_moyu_outage(self):
        with patch.object(build, 'LOCAL', ''), patch.object(build.time, 'sleep'), \
                patch.object(build.urllib.request, 'urlopen', side_effect=OSError('offline')):
            with self.assertRaisesRegex(RuntimeError, 'moyu'):
                build.fetch('moyu')

    def test_bad_response(self):
        with patch.object(build, 'SOURCES', {'moyu': ()}):
            for body in ('', '<html>error', 'x url reject\n' * 500):
                with self.assertRaisesRegex(ValueError, 'moyu'):
                    build.check_sources({'moyu': body})

    def test_large_loss(self):
        r = dict(buckets={'HOST': [], 'HOST-SUFFIX': []}, rw_blocks=[], keep_hosts=[],
                 source_counts={}, dropped_rules={})
        with patch.dict(os.environ, GITHUB_STEP_SUMMARY=''), contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(ValueError, '15%'):
                build.guard_release(r)

    def test_unreviewed_script(self):
        def mirror(url):
            return build.mirror_scripts([('fixture', ['^https://example.org url script-response-body ' + url])])
        url = build.GH + '/ddgksf2013/Scripts/master/sample.js'
        with tempfile.TemporaryDirectory() as tmp, patch.object(build, 'JS_DIR', tmp), \
                patch.object(build, 'SYNC_JS', False):
            with self.assertRaisesRegex(ValueError, 'Missing'):
                mirror(url)
            file = Path(tmp, 'sample.js')
            file.write_text('// reviewed')
            with self.assertRaisesRegex(ValueError, 'Unapproved'):
                mirror('https://example.org/sample.js')
            self.assertIn(build.JS_RAW + '/scripts/js/sample.js', mirror(url)[0][0][1][0])
            self.assertEqual(file.read_text(), '// reviewed')

    def test_allowlist(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(build, 'ROOT', tmp):
            allow = Path(tmp, 'allowlist.txt')
            allow.write_text('Ad.example.org # exact')
            rules = {'HOST': ['ad.example.org', 'keep.example.org'], 'HOST-SUFFIX': ['blocked.org'],
                     'HOST-KEYWORD': []}
            build.apply_allowlist(rules)
            self.assertEqual(rules['HOST'], ['keep.example.org'])
            allow.write_text('one.blocked.org')
            with self.assertRaisesRegex(ValueError, 'broader'):
                build.apply_allowlist(rules)

    def test_sensitive(self):
        for host in ('login.example.com', 'sso.example.org', 'api.bank.example', '*.com.cn', '*.cn'):
            self.assertTrue(build.bad_host(host))

    def test_service_routing(self):
        text = Path('QX-Service.list').read_text()
        policies = set()
        suffixes = {}
        for line in text.splitlines():
            if line.startswith('#'):
                continue
            kind, domain, policy = map(str.strip, line.split(','))
            policies.add(policy.lower())
            if kind.lower() == 'host-suffix':
                self.assertNotIn(domain, suffixes)
                suffixes[domain] = policy
        for domain, expected in [('gemini.google.com', 'AI'), ('www.youtube.com', 'Media'),
                                 ('cdn.steamcontent.com', 'Downloads'), ('api.github.com', 'Dev'),
                                 ('t.me', 'Telegram'), ('www.qq.com', 'direct'), ('api.openai.com', 'AI'),
                                 ('www.apple.com', 'Apple'), ('xbox.com', 'Games')]:
            actual = next((p for h, p in suffixes.items() if domain == h or domain.endswith('.' + h)), None)
            self.assertEqual(actual, expected, domain)
        ads = [s for s in Path('QX-Splash-AdBlock.list').read_text().splitlines()
               if s and not s.startswith('#')]
        self.assertEqual(text.splitlines()[1:1+len(ads)], ads)
        for version in ('Pro', 'Lite'):
            profile = Path(f'QX-{version}.conf').read_text()
            groups = set(re.findall(r'^(?:available|static)=([^,]+)', profile.lower(), re.M))
            self.assertTrue((policies | {'default', 'failover', 'manual'}) <= groups | {'direct', 'reject'})
            self.assertNotIn('force-policy', profile)
            self.assertEqual('[mitm]' in profile, version == 'Pro')
            self.assertEqual('[rewrite_remote]' in profile, version == 'Pro')

    def test_lazy_services(self):
        expected = {'AI', 'Apple', 'Media', 'Telegram', 'Dev', 'Games', 'Downloads', 'Overseas'}
        rules = [s.split(', ') for s in Path('QX-Lazy-Services.list').read_text().splitlines()]
        self.assertEqual({p for _, _, p in rules}, expected)
        for name in ('QX-Lazy-Global.conf', 'QX-Lazy-Global-Local.conf'):
            text = Path(name).read_text()
            groups = re.findall(r'^static=([^,]+),', text, re.M)
            self.assertTrue(expected | {'Nodes'} <= set(groups))
            self.assertEqual(len(groups), len(set(groups)))
            self.assertIn('geoip, cn, direct\nfinal, proxy', text)
            if name == 'QX-Lazy-Global.conf':
                self.assertEqual(text.count('force-policy=Overseas'), 2)
                self.assertLess(text.index('QX-Lazy-Services.list'), text.index('/ConnersHua/'))
            else:
                self.assertIn(Path('QX-Lazy-Services.list').read_text(), text)
        for domain, expected in [('gemini.google.com', 'AI'), ('dl.google.com', 'Downloads'),
                                 ('www.google.com', 'Overseas'), ('youtube.com', 'Media'),
                                 ('github.com', 'Dev'), ('t.me', 'Telegram'),
                                 ('icloud.com', 'Apple'), ('steamcommunity.com', 'Games')]:
            policy = next(p for _, h, p in rules if domain == h or domain.endswith('.' + h))
            self.assertEqual(policy, expected, domain)

    def test_shadowrocket_outputs(self):
        sr_list = Path('shadowrocket/Shadowrocket-AdBlock.list').read_text(encoding='utf-8')
        self.assertNotIn('IP6-CIDR,', sr_list)
        self.assertIn('IP-CIDR6,', sr_list)
        mod = Path('shadowrocket/Shadowrocket-AdBlock.module').read_text(encoding='utf-8')
        self.assertTrue(mod.startswith('#!name='))
        self.assertIn('hostname = %APPEND% ', mod)
        for name, with_mitm in [('Shadowrocket-Global.conf', True), ('Shadowrocket-Lite.conf', False)]:
            text = Path('shadowrocket', name).read_text(encoding='utf-8')
            self.assertNotIn('IP6-CIDR,', text)
            self.assertIn('IP-CIDR6,', text)
            self.assertIn('dns-server = https://', text)
            self.assertEqual('[MITM]' in text, with_mitm)
            self.assertEqual('[URL Rewrite]' in text, with_mitm)
            rules = [l.split(',') for l in text.splitlines() if l.startswith('DOMAIN-SUFFIX,')]
            for domain, expected in [('gemini.google.com', 'AI'), ('dl.google.com', 'Downloads'),
                                     ('www.google.com', 'Overseas'), ('youtube.com', 'Media'),
                                     ('github.com', 'Dev'), ('t.me', 'Telegram'),
                                     ('icloud.com', 'Apple'), ('steamcommunity.com', 'Games')]:
                policy = next(p for _, h, p in rules if domain == h or domain.endswith('.' + h))
                self.assertEqual(policy, expected, f'{name}:{domain}')

    def test_qx_policy_syntax(self):
        for name in ('QX-Lazy-Global.conf', 'QX-Lazy-Global-Local.conf', 'QX-Pro.conf', 'QX-Lite.conf'):
            text = Path(name).read_text(encoding='utf-8')
            body = text.split('[policy]\n', 1)[1].split('\n[', 1)[0]
            lines = [l.strip() for l in body.splitlines() if l.strip() and not l.startswith('#')]
            self.assertTrue(lines, name)
            for line in lines:
                _, rhs = line.split('=', 1)
                items = [x.strip() for x in rhs.split(',') if x.strip()]
                self.assertNotIn(items[0].lower(), ('proxy', 'direct', 'reject'), f'{name}: {line}')
                has_regex = any(it.startswith(('server-tag-regex=', 'resource-tag-regex=')) for it in items[1:])
                positional = [it for it in items[1:] if '=' not in it]
                self.assertFalse(has_regex and positional, f'{name} mixes regex and candidates: {line}')
