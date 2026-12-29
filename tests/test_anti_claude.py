# SPDX-License-Identifier: MIT
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from anti_claude import (
    DEFAULT_IP_ENDPOINT,
    HTML_INJECT_END,
    HTML_INJECT_START,
    build_script_tag,
    inject_into_html,
    install_site_guard,
)

ROOT = Path(__file__).resolve().parents[1]


class AntiClaudeInjectionTests(unittest.TestCase):
    def test_inject_after_charset_in_explicit_and_omitted_head(self):
        explicit = '<!doctype html><html><head><meta charset="utf-8"><script src="/app.js"></script></head><body>Hi</body></html>'
        out = inject_into_html(explicit)
        self.assertIn('<meta charset="utf-8">\n<!-- anti-claude:start -->', out)
        self.assertLess(out.index(HTML_INJECT_START), out.index('<script src="/app.js">'))
        self.assertEqual(inject_into_html(out), out)

        # Matches cybernova-docs licenses/index.html (omitted <head> tag)
        omitted = '<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>Licensing</title><style>body{}</style><main>ok</main></html>'
        out2 = inject_into_html(omitted)
        self.assertNotIn("</head>", out2)
        self.assertIn('<meta charset="utf-8">\n<!-- anti-claude:start -->', out2)
        self.assertLess(out2.index(HTML_INJECT_START), out2.index("<title>Licensing</title>"))
        self.assertEqual(inject_into_html(out2), out2)

    def test_body_head_rawtext_and_template_literal_markers_do_not_break_injection(self):
        doc = (
            '<!doctype html><html><head><meta charset="utf-8">'
            '<script>const a = "<!-- anti-claude:start -->";</script>'
            '<style>/* <!-- anti-claude:start --> */</style>'
            '<template><!-- anti-claude:start --></head><script>x="</template>"</script></template>'
            '</head><body><script>const s = "<!-- anti-claude:start -->x<!-- anti-claude:end -->";</script></body></html>'
        )
        out = inject_into_html(doc)
        self.assertGreater(out.index(HTML_INJECT_START), out.index('<meta charset="utf-8">'))
        self.assertLess(out.index(HTML_INJECT_START), out.index('<script>const a ='))
        self.assertIn('const s = "<!-- anti-claude:start -->x<!-- anti-claude:end -->";', out)
        self.assertEqual(inject_into_html(out), out)

    def test_markers_after_link_or_omitted_head_link_replace_in_place_and_reject_duplicates(self):
        after_link = (
            '<!doctype html><html><head><meta charset="utf-8"><link rel="stylesheet" href="/app.css">'
            '<!-- anti-claude:start --><script src="/old.js" data-anti-claude="1"></script><!-- anti-claude:end -->'
            '</head><body>Hi</body></html>'
        )
        out = inject_into_html(after_link, src="/new.js")
        self.assertNotIn("/old.js", out)
        self.assertIn('src="/new.js"', out)
        self.assertEqual(out.count(HTML_INJECT_START), 1)

        omitted_link = (
            '<!doctype html><html><link rel="stylesheet" href="/app.css">'
            '<!-- anti-claude:start --><script src="/old.js"></script><!-- anti-claude:end --><body>Hi</body></html>'
        )
        out2 = inject_into_html(omitted_link, src="/new.js")
        self.assertNotIn("/old.js", out2)
        self.assertIn('src="/new.js"', out2)
        self.assertEqual(out2.count(HTML_INJECT_START), 1)

        # Duplicate and unbalanced markers after <link> inside <head> must raise
        with self.assertRaises(ValueError):
            inject_into_html(
                f'<!doctype html><html><head><meta charset="utf-8">{HTML_INJECT_START}<script src="/a.js"></script>{HTML_INJECT_END}'
                f'<link rel="icon">{HTML_INJECT_START}<script src="/b.js"></script>{HTML_INJECT_END}</head></html>'
            )
        with self.assertRaises(ValueError):
            inject_into_html(
                f'<!doctype html><html><head><meta charset="utf-8"><link rel="icon">{HTML_INJECT_START}</head></html>'
            )

        # Linear-time performance on repeated unclosed <template> and nested foreign tags
        t0 = time.monotonic()
        inject_into_html('<!doctype html><html><head><meta charset="utf-8"><template>' + '<template>' * 10000)
        inject_into_html('<!doctype html><html><head><meta charset="utf-8"><template><svg>' + '<g>' * 4000 + '</x>' * 4000)
        self.assertLess(time.monotonic() - t0, 0.5)

    def test_script_double_escaped_unicode_long_s_svg_foreign_and_base_href(self):
        # Issue 1: HTML5 <script> double-escaped state (must not exit early at inner </script>)
        double_escaped = (
            '<!doctype html><html><head><meta charset="utf-8"><script><!--\n'
            '/* <script></script> </head> */\n'
            '--></script><!-- anti-claude:start --><script src="/old.js"></script><!-- anti-claude:end --></head><body>Hi</body></html>'
        )
        out1 = inject_into_html(double_escaped, src="/new.js")
        self.assertNotIn("/old.js", out1)
        self.assertIn('src="/new.js"', out1)
        self.assertEqual(out1.count(HTML_INJECT_START), 1)

        # Issue 2: Python re.ASCII prevents U+017F long-s </ſcript> bypass
        long_s = (
            '<!doctype html><html><head><meta charset="utf-8"><script>const s = "</\u017fcript>'
            '<!-- anti-claude:start -->";</script></head><body>Hi</body></html>'
        )
        out2 = inject_into_html(long_s)
        self.assertGreater(out2.index('src="/anti-claude.js"'), out2.index('<meta charset="utf-8">'))
        self.assertLess(out2.index('src="/anti-claude.js"'), out2.index('<script>const s ='))
        self.assertIn('</\u017fcript><!-- anti-claude:start -->', out2)

        # Also verify </ſtyle> does not exit <style> early
        long_s_style = (
            '<!doctype html><html><head><meta charset="utf-8"><style>/* </\u017ftyle>'
            '<!-- anti-claude:start --><script src="/decoy.js"></script><!-- anti-claude:end -->'
            '*/</style></head><body>Hi</body></html>'
        )
        out2b = inject_into_html(long_s_style)
        self.assertLess(out2b.index('src="/anti-claude.js"'), out2b.index('<style>/*'))
        self.assertIn('src="/decoy.js"', out2b)

        # Issue 4: <base href> must never precede injected /anti-claude.js
        base_href = (
            '<!doctype html><html><head><meta charset="utf-8"><base href="https://other.example/">'
            '<meta name="anti-claude-client-ip" content="160.79.104.1"></head><body>Hi</body></html>'
        )
        out5 = inject_into_html(base_href)
        self.assertGreater(out5.index('src="/anti-claude.js"'), out5.index('<meta charset="utf-8">'))
        self.assertLess(out5.index('src="/anti-claude.js"'), out5.index("<base "))

        # <head> scanner stops at <template> so NO arbitrary <template> SVG/MathML/CDATA/AAA payload can neutralize guard
        template_payloads = [
            '<!doctype html><html><head><meta charset="utf-8"><template><svg><foreignObject><![CDATA[ > </template><!-- anti-claude:start --><script src="/decoy.js"></script><!-- anti-claude:end --> ]]></foreignObject></svg></template></head><body>Hi</body></html>',
            '<!doctype html><html><head><meta charset="utf-8"><template><div><svg></div><script>const s = "</template><!-- anti-claude:start --><script src="/decoy.js"></script><!-- anti-claude:end -->";</script></template></head><body>Hi</body></html>',
            '<!doctype html><html><head><meta charset="utf-8"><template><math><annotation-xml encoding="text&#47html"><script>const s = "</template><!-- anti-claude:start --><script src="/decoy.js"></script><!-- anti-claude:end -->";</script></annotation-xml></math></template></head><body>Hi</body></html>',
            '<!doctype html><html><head><meta charset="utf-8"><template><svg><foreignObject><body><![CDATA[ > </template><!-- anti-claude:start --><script src="/decoy.js"></script><!-- anti-claude:end --> ]]></foreignObject></svg></template></head><body>Hi</body></html>',
            '<!doctype html><html><head><meta charset="utf-8"><template><svg><foreignObject><p><xmp></xmp><![CDATA[ > </template><!-- anti-claude:start --><script src="/decoy.js"></script><!-- anti-claude:end --> ]]></foreignObject></svg></template></head><body>Hi</body></html>',
        ]
        for idx, sample in enumerate(template_payloads):
            with self.subTest(template_payload=idx):
                out = inject_into_html(sample)
                self.assertGreater(out.index('src="/anti-claude.js"'), out.index('<meta charset="utf-8">'))
                self.assertLess(out.index('src="/anti-claude.js"'), out.index("<template>"))
                self.assertIn('src="/decoy.js"', out)
                self.assertEqual(inject_into_html(out), out)

        # Omitted <head> starting with <template> injects before <template> without emitting </head>
        omitted_tpl = '<!doctype html><html><template><p>Hi</p></template><body>Ok</body></html>'
        out_omitted = inject_into_html(omitted_tpl)
        self.assertNotIn("</head>", out_omitted)
        self.assertLess(out_omitted.index('src="/anti-claude.js"'), out_omitted.index("<template>"))
        self.assertEqual(inject_into_html(out_omitted), out_omitted)

        # ASCII-only lowercasing: U+212A Kelvin Sign <linK> is NOT <link> and closes <head>
        kelvin_head = (
            '<!doctype html><html><head><meta charset="utf-8"><lin\u212A>'
            '<!-- anti-claude:start --><script src="/decoy.js"></script><!-- anti-claude:end --></head><body>Hi</body></html>'
        )
        out_kelvin = inject_into_html(kelvin_head)
        self.assertGreater(out_kelvin.index('src="/anti-claude.js"'), out_kelvin.index('<meta charset="utf-8">'))
        self.assertLess(out_kelvin.index('src="/anti-claude.js"'), out_kelvin.index('<lin\u212A>'))
        self.assertIn('src="/decoy.js"', out_kelvin)

        # HTML5 attribute entity decoding: numeric ref without ';' works; &hyphen; is U+2010; huge decimal ref does not DoS int()
        meta_entities = (
            '<!doctype html><html><head><meta charset="utf-8">'
            '<meta name="anti&#45claude-client-ip" content="1.1.1.1">'
            f'<meta name="anti&#{"9" * 5000};" content="x">'
            '<meta name="anti&hyphen;claude-client-asn" content="399358"></head><body>Hi</body></html>'
        )
        out_meta = inject_into_html(meta_entities)
        self.assertGreater(out_meta.index('src="/anti-claude.js"'), out_meta.index('content="1.1.1.1">'))
        self.assertLess(out_meta.index('src="/anti-claude.js"'), out_meta.index('anti&hyphen;claude-client-asn'))

        # Empty marker pair without <script> throws as corrupted
        with self.assertRaises(ValueError):
            inject_into_html(f"<!doctype html><html><head>{HTML_INJECT_START}{HTML_INJECT_END}</head></html>")

    def test_comments_rcdata_custom_tags_and_corrupted_head_markers(self):
        tricky = '<!doctype html><!-- <head> --><html><head><title>1 < 2 <script></title><meta charset="utf-8"><app_root>x</app_root><meta name="anti-claude-client-ip" content="1.1.1.1"></head></html>'
        out = inject_into_html(tricky)
        self.assertGreater(out.index(HTML_INJECT_START), out.index('<meta charset="utf-8">'))
        self.assertLess(out.index(HTML_INJECT_START), out.index("<app_root>"))

        with self.assertRaises(ValueError):
            inject_into_html(f"<!doctype html><html><head>{HTML_INJECT_END}</head></html>")
        with self.assertRaises(ValueError):
            inject_into_html(f"<!doctype html><html><head>{HTML_INJECT_START}</head></html>")

    def test_build_script_tag_rejects_malformed_urls_ports_unicode_ws_and_oversized(self):
        for bad_src in (
            "//evil.example/a.js",
            "/\\evil.example/a.js",
            "/a.js\n",
            "https://cbnv.me/a.js",
            "/a b.js",
            "/a\u00a0b.js",
            "/a\u0085b.js",
            "/" + "a" * 512,
        ):
            with self.subTest(bad_src=bad_src), self.assertRaises(ValueError):
                build_script_tag(src=bad_src)
        for bad_ep in (
            "http://anti-claude-probe.cbnv.top/check",
            "https://",
            "https://user:pass@anti-claude-probe.cbnv.top/check",
            "https://anti-claude-probe.cbnv.top/\\check",
            "https://anti-claude-probe.cbnv.top/check\x00",
            "https://anti-claude-probe.cbnv.top:99999/check",
            "https://anti-claude-probe.cbnv.top:abc/check",
            "https://anti-claude-probe.cbnv.top:0/check",
            "https://anti-claude-probe.cbnv.top/check\u00a0",
            "https://anti-claude-probe.cbnv.top/check\u0085",
            "https://anti-claude-probe.cbnv.top/" + "a" * 500,
            "https://evil<x>.example/check",
            "https://evil%2fexample/check",
            "https://evil^example/check",
            "https://evil|example/check",
            "https://[fe80::1%25eth0]/check",
            "https://anti-claude-probe.cbnv.top\ufeff/check",
            "https://anti-claude-probe.cbnv.top\u200b/check",
            "https://anti-claude-probe.cbnv.top:/check",
            "https://anti-claude-probe.cbnv.top:+443/check",
            "https://999.999.999.999/check",
            "https://1.2.3.4.5/check",
            "https://1.2.3.09/check",
            "https://foo.123/check",
            "https://foo.0x/check",
            "https://foo.0x1/check",
            "https://0x100000000/check",
            "https://2130706433/check",
            "https://0177.0.0.1/check",
            "https://127.1/check",
            "https://0x/check",
        ):
            with self.subTest(bad_ep=bad_ep), self.assertRaises(ValueError):
                build_script_tag(ip_endpoint=bad_ep)

    def test_install_site_guard_atomic_validation_empty_asset_and_case_collision(self):
        asset = ROOT / "scripts/assets/anti-claude.min.js"
        self.assertTrue(asset.is_file())
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)

            # 0-byte asset rejected
            empty_asset = base / "empty.js"
            empty_asset.write_bytes(b"")
            site_empty = base / "site-empty"
            site_empty.mkdir()
            (site_empty / "index.html").write_text("<html><head></head></html>", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "empty"):
                install_site_guard(site_empty, empty_asset)
            self.assertFalse((site_empty / "anti-claude.js").exists())

            # Case-variant collision (ANTI-CLAUDE.JS) rejected without touching disk
            site_case = base / "site-case"
            site_case.mkdir()
            (site_case / "ANTI-CLAUDE.JS").write_text("x", encoding="utf-8")
            (site_case / "index.html").write_text("<html><head></head></html>", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "collision"):
                install_site_guard(site_case, asset)
            self.assertFalse((site_case / "anti-claude.js").exists())

            # Atomic failure on corrupted second HTML leaves first HTML and anti-claude.js untouched
            site_atomic = base / "site-atomic"
            site_atomic.mkdir()
            orig_a = '<!doctype html><html><head><meta charset="utf-8"></head><body>A</body></html>'
            (site_atomic / "a.html").write_text(orig_a, encoding="utf-8")
            (site_atomic / "b.html").write_text(f"<html><head>{HTML_INJECT_START}</head></html>", encoding="utf-8")
            with self.assertRaises(ValueError):
                install_site_guard(site_atomic, asset)
            self.assertFalse((site_atomic / "anti-claude.js").exists())
            self.assertEqual((site_atomic / "a.html").read_text(encoding="utf-8"), orig_a)

            # Atomic failure on 0 HTML files leaves no anti-claude.js
            site_nohtml = base / "site-nohtml"
            site_nohtml.mkdir()
            (site_nohtml / "robots.txt").write_text("ok", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "no HTML"):
                install_site_guard(site_nohtml, asset)
            self.assertFalse((site_nohtml / "anti-claude.js").exists())

            # Success path with uppercase .HTML and dir.html/ directory
            site = base / "site-ok"
            (site / "en").mkdir(parents=True)
            (site / "proj/dir.html").mkdir(parents=True)
            (site / "index.html").write_text('<!doctype html><html><head><meta charset="utf-8"></head><body>root</body></html>', encoding="utf-8")
            (site / "en/index.html").write_text('<!doctype html><html><head><meta charset="utf-8"></head><body>en</body></html>', encoding="utf-8")
            (site / "proj/Page.HTML").write_text('<!doctype html><html><head><meta charset="utf-8"></head><body>upper</body></html>', encoding="utf-8")
            (site / "proj/dir.html/index.html").write_text('<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>Dir</title></html>', encoding="utf-8")
            count = install_site_guard(site, asset)
            self.assertEqual(count, 4)
            self.assertEqual((site / "anti-claude.js").read_bytes(), asset.read_bytes())
            for rel in ("index.html", "en/index.html", "proj/Page.HTML", "proj/dir.html/index.html"):
                text = (site / rel).read_text(encoding="utf-8")
                self.assertIn('src="/anti-claude.js"', text)
                self.assertIn(f'data-ip-endpoint="{DEFAULT_IP_ENDPOINT}"', text)


if __name__ == "__main__":
    unittest.main()
