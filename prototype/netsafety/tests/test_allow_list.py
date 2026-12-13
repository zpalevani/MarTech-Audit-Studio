import unittest

from allow_list import AllowList

ALLOW = AllowList(
    confirmed_hosts=frozenset({"site.test"}),
    listed_paths=frozenset({("vendor.test", "/lib.js")}),
)


class AllowListTests(unittest.TestCase):
    def test_allowed(self):
        for method, url in (
            ("GET", "https://site.test/any/path?x=1"),
            ("HEAD", "http://SITE.test/"),
            ("GET", "https://vendor.test/lib.js?id=ABC"),
        ):
            with self.subTest(method=method, url=url):
                self.assertTrue(ALLOW.decide(method, url)[0])

    def test_blocked(self):
        for method, url in (
            ("POST", "https://site.test/"),
            ("OPTIONS", "https://site.test/"),
            ("PUT", "https://site.test/"),
            ("HEAD", "https://vendor.test/lib.js"),
            ("POST", "https://vendor.test/lib.js"),
            ("GET", "https://vendor.test/collect"),
            ("GET", "https://vendor.test/lib.js/../collect"),
            ("GET", "https://vendor.test/lib.js/"),
            ("GET", "https://sub.site.test/"),
            ("GET", "https://site.test.evil.test/"),
            ("GET", "https://site.test./"),
            ("GET", "https://site.test@evil.test/"),
            ("GET", "ws://site.test/"),
        ):
            with self.subTest(method=method, url=url):
                self.assertFalse(ALLOW.decide(method, url)[0])


if __name__ == "__main__":
    unittest.main()
