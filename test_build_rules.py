import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import build_rules


JOHNSHALL = '''# build time: UTC 2026-11-27 23:02:46
[General]
ipv6 = false
[Rule]
DOMAIN,cdn.example.net,pRoXy # upstream note
DOMAIN-SUFFIX,ad.example.cn,REJECT
DOMAIN-SUFFIX,AD.EXAMPLE.CN,Reject
DOMAIN-KEYWORD,aws,PROXY
IP-CIDR,2001:b28:f23d::/48,PROXY
IP-CIDR,101.227.14.80/29,REJECT
GEOIP,CN,DIRECT
FINAL,PROXY
[MITM]
enable = true
'''


def china_list(*rules):
    rows = ''.join(f'      - {json.dumps(rule)}\n' for rule in rules)
    return f'lists:\n  - name: "geolocation-cn"\n    length: {len(rules)}\n    rules:\n{rows}'


class RuleBuilderTests(unittest.TestCase):
    def test_upstream_keeps_exact_matches_and_moves_only_proxy_cidrs(self):
        domains, networks, _, skipped = build_rules.johnshall_rules(JOHNSHALL)
        self.assertEqual(list(domains['PROXY']), [('DOMAIN', 'cdn.example.net', 'PROXY')])
        self.assertEqual(list(domains['REJECT']), [('DOMAIN-SUFFIX', 'ad.example.cn', 'REJECT')])
        self.assertEqual(list(networks), [('IP-CIDR6', '2001:b28:f23d::/48', 'PROXY', 'no-resolve')])
        self.assertEqual(skipped['non-proxy CIDR'], 1)
        self.assertEqual(skipped['Amazon/AWS override'], 1)

    def test_china_list_excludes_ad_attributes_regex_and_entire_tlds(self):
        source = china_list('domain:example.cn', 'full:service.example.net:@cn',
                            'domain:stats.example.net:@ads,@telemetry', 'full:ad.example.net:@ads',
                            'regexp:.*', 'domain:alibaba')
        self.assertEqual(list(build_rules.china_rules(source)), [
            ('DOMAIN-SUFFIX', 'example.cn', 'DIRECT'), ('DOMAIN', 'service.example.net', 'DIRECT'),
        ])
        with self.assertRaisesRegex(ValueError, 'truncated'):
            build_rules.china_rules(source.replace('length: 6', 'length: 7'))

    def test_render_keeps_domain_order_and_https_update_url(self):
        source = china_list('domain:example.cn')
        template = (build_rules.ROOT / 'profile.conf.in').read_text(encoding='utf-8')
        update_url = 'https://raw.githubusercontent.com/owner/repo/main/shadowrocket-ios.conf'
        profile, _, _, _ = build_rules.render(JOHNSHALL, source, template, update_url)
        rules = list(build_rules.config_rules(profile))
        self.assertEqual(build_rules.domain_policy(rules, 'ad.example.cn'), 'REJECT')
        self.assertEqual(build_rules.domain_policy(rules, 'service.example.cn'), 'DIRECT')
        self.assertEqual(build_rules.domain_policy(rules, 'unlisted.example'), 'PROXY')
        self.assertLess(rules.index(('DOMAIN', 'cdn.example.net', 'PROXY')),
                        rules.index(('IP-CIDR6', '2001:b28:f23d::/48', 'PROXY', 'no-resolve')))
        self.assertIn(f'\nupdate-url = {update_url}\n', profile)
        with self.assertRaisesRegex(ValueError, 'HTTPS URL'):
            build_rules.update_url_setting('https://example.com/file.conf\nipv6=false')

    def test_rokid_suffixes_and_specific_log_host_override_upstream(self):
        johnshall = JOHNSHALL.replace('[Rule]\n', '[Rule]\n'
                                     'DOMAIN-SUFFIX,rokid.com,PROXY\n'
                                     'DOMAIN-SUFFIX,rokidcdn.com,REJECT\n'
                                     'DOMAIN-SUFFIX,log.aliyuncs.com,PROXY\n')
        template = (build_rules.ROOT / 'profile.conf.in').read_text(encoding='utf-8')
        profile, _, _, _ = build_rules.render(johnshall, china_list('domain:example.cn'), template, None)
        rules = list(build_rules.config_rules(profile))
        cases = {
            'datagather.rokid.com': 'DIRECT', 'forum-ugc-api.rokid.com': 'DIRECT',
            'rcs.rokid.com': 'DIRECT', 's.rokid.com': 'DIRECT', 'basecloud.rokidcdn.com': 'DIRECT',
            'proj-xtrace-a72d43a22446a29db31885a78e82f2c6-cn-hangzhou.'
            'cn-hangzhou.log.aliyuncs.com': 'DIRECT',
            'rokid.com': 'DIRECT', 'rokidcdn.com': 'DIRECT',
            'new.rokid.com': 'DIRECT', 'new.rokidcdn.com': 'DIRECT',
            'notrokid.com': 'PROXY', 'another.cn-hangzhou.log.aliyuncs.com': 'PROXY',
        }
        for host, policy in cases.items():
            with self.subTest(host=host):
                self.assertEqual(build_rules.domain_policy(rules, host), policy)

    def test_direct_exceptions_only_override_the_two_exact_hosts(self):
        source = JOHNSHALL.replace('[Rule]\n', '[Rule]\n'
                                   'DOMAIN-SUFFIX,oss-accelerate.aliyuncs.com,REJECT\n'
                                   'DOMAIN-SUFFIX,stevensunny.fun,PROXY\n')
        template = (build_rules.ROOT / 'profile.conf.in').read_text(encoding='utf-8')
        profile, *_ = build_rules.render(source, china_list('domain:example.cn'), template, None)
        rules = list(build_rules.config_rules(profile))
        for host, expected in {
            'alibaba-cn-pvg-00001.oss-accelerate.aliyuncs.com': 'DIRECT',
            'gpt.stevensunny.fun': 'DIRECT',
            'other.oss-accelerate.aliyuncs.com': 'REJECT',
            'other.stevensunny.fun': 'PROXY',
            'sub.gpt.stevensunny.fun': 'PROXY',
        }.items():
            with self.subTest(host=host):
                self.assertEqual(build_rules.domain_policy(rules, host), expected)

    def test_validation_refuses_early_ips_missing_no_resolve_and_abrupt_changes(self):
        counts = build_rules.MINIMUM_COUNTS
        for profile, error in [
            ('[Rule]\nIP-CIDR,192.168.0.0/16,DIRECT\nFINAL,PROXY\n', 'Unsafe address rule'),
            ('[Rule]\nIP-CIDR,192.168.0.0/16,DIRECT,no-resolve\n'
             'DOMAIN,example.com,DIRECT\nFINAL,PROXY\n', 'misplaced rule'),
        ]:
            with self.subTest(error=error), self.assertRaisesRegex(ValueError, error):
                build_rules.validate(profile, counts, '')
        previous = build_rules.COUNTS_LINE + json.dumps({key: value * 2 for key, value in counts.items()})
        with self.assertRaisesRegex(ValueError, 'changed unusually'):
            build_rules.validate('[Rule]\nFINAL,PROXY\n', counts, previous)

    def test_failed_build_preserves_the_previous_publication(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            output = root / 'shadowrocket-ios.conf'
            johnshall = root / 'johnshall.conf'
            china = root / 'china.yml'
            output.write_text('last known good\n', encoding='utf-8')
            johnshall.write_text(JOHNSHALL, encoding='utf-8')
            china.write_text(china_list('domain:example.cn'), encoding='utf-8')
            args = ['build_rules.py', '--output', str(output), '--johnshall', str(johnshall),
                    '--china', str(china)]
            with patch('sys.argv', args), patch('sys.stderr'), self.assertRaises(SystemExit) as failure:
                build_rules.main()
            self.assertEqual(failure.exception.code, 1)
            self.assertEqual(output.read_text(encoding='utf-8'), 'last known good\n')


if __name__ == '__main__':
    unittest.main()
