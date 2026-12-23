import unittest

from src.guard import rules


class NetworkTests(unittest.TestCase):
    def test_warp_only_allows_the_loopback_proxy(self):
        text = "\n".join(rules(1234, "nameserver 8.8.8.8", warp=True))
        self.assertNotIn("8.8.8.8", text)
        self.assertNotIn("dport 53", text)
        self.assertIn("meta skuid 1234 jump browser", text)
        self.assertIn('oifname "lo" ip daddr 127.0.0.1 tcp dport 40000 return\n    reject', text)
        self.assertEqual(text.count("return"), 1)

    def test_only_browser_uid_and_configured_dns(self):
        text = "\n".join(rules(1234, """
          # nameserver 10.0.0.99
          nameserver 127.0.0.53
          nameserver fe80::1%enp0s3
          nameserver not-an-ip
        """))
        self.assertNotIn("flush ruleset", text)
        self.assertNotIn("10.0.0.99", text)
        self.assertNotIn("not-an-ip", text)
        self.assertIn("ip6 daddr fe80::1 meta l4proto { tcp, udp } th dport 53 return", text)
        browser, output = text.split("chain output {")
        self.assertIn("chain browser {", browser)
        self.assertIn("meta skuid 1234 jump browser", output)
        self.assertNotIn("reject", output)
        self.assertLess(text.index("127.0.0.53"), text.index('oifname "lo" reject'))
        for network in ("169.254.0.0/16", "10.0.0.0/8", "192.168.0.0/16", "fc00::/7"):
            self.assertIn(network, text)
