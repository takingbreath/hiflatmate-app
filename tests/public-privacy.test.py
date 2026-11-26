"""Regression guard for public company details; run after the safe static build."""
import json
from pathlib import Path
import re
import unittest

SITE = Path(__file__).resolve().parents[1] / 'hfsite'
SCHEMA = re.compile(r'<script\b[^>]*type=[\"\']application/ld\+json[\"\'][^>]*>(.*?)</script>', re.S | re.I)
FORBIDDEN = {
    'personal founder name': re.compile(r'Akhilesh\s+Khajuria', re.I),
    'private telephone link': re.compile(r'(?:tel:\+?91|wa[.]me/91)[0-9]{10}', re.I),
    'private email domain': re.compile(r'[0-9a-z._%+-]+@manjulika[.]com', re.I),
}

def public_html():
    # Never follow symlinked source posts/photos or scan private server data.
    import os
    for root, dirs, files in os.walk(SITE, followlinks=False):
        dirs[:] = [d for d in dirs if d not in {'server', 'pub_p', 'content', '__pycache__', '.git'} and not (Path(root)/d).is_symlink()]
        for name in files:
            if name.endswith('.html') and name != 'PAGE-TEMPLATE.html' and not name.endswith('.tpl.html'):
                yield Path(root)/name

def nodes(value):
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from nodes(child)
    elif isinstance(value, list):
        for child in value:
            yield from nodes(child)

class PublicPrivacy(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pages = list(public_html())
        if not (SITE/'app/index.html').exists() or len(cls.pages) < 100:
            raise AssertionError('Build public pages before running the privacy scan')

    def test_public_pages_and_javascript_do_not_expose_owner_details(self):
        # /b/: app code and listing data split out of /app/index.html (26 Nov 2026)
        targets = self.pages + list((SITE/'assets').glob('*.js')) + list((SITE/'b').glob('*.js')) + list((SITE/'b').glob('*.json'))
        for path in targets:
            text = path.read_text()
            for label, pattern in FORBIDDEN.items():
                with self.subTest(path=str(path.relative_to(SITE)), detail=label):
                    self.assertIsNone(pattern.search(text))

    def test_company_footers_use_contact_link_without_street_address(self):
        count = 0
        for path in self.pages:
            for footer in re.findall(r'<(?:p|span)\b[^>]*class="co"[^>]*>(.*?)</(?:p|span)>', path.read_text(), re.S):
                count += 1
                with self.subTest(path=str(path.relative_to(SITE))):
                    self.assertIn('Peereve Technologies Private Limited', footer)
                    self.assertIn('href="/contact/"', footer)
                    self.assertNotRegex(footer, r'Gali 1|201301|tel:')
        self.assertGreater(count, 100)

    def test_structured_data_remains_valid_and_uses_company_authorship(self):
        articles = 0
        for path in self.pages:
            for raw in SCHEMA.findall(path.read_text()):
                try:
                    schema = json.loads(raw)
                except json.JSONDecodeError as exc:
                    self.fail(f'Invalid structured data in {path.relative_to(SITE)}: {exc}')
                for node in nodes(schema):
                    if node.get('@type') == 'Organization' and node.get('name') == 'HiFlatmate':
                        self.assertNotIn('founder', node)
                        self.assertNotIn('telephone', node)
                    if node.get('@type') == 'Article' and ('/guides/' in str(path) or '/questions/' in str(path)):
                        articles += 1
                        with self.subTest(path=str(path.relative_to(SITE))):
                            self.assertEqual(node['author']['@type'], 'Organization')
                            self.assertEqual(node['author']['name'], 'HiFlatmate')
        self.assertGreaterEqual(articles, 30)

    def test_contact_and_about_keep_honest_company_identity(self):
        contact = (SITE/'contact/index.html').read_text()
        self.assertIn('Corporate office: Gali 1, Sector 21, Noida, 201301, India', contact)
        self.assertIn('mailto:support@hiflatmate.com', contact)
        self.assertIn('Registered office: 176F, Sainik Colony, Jammu, 180011, India', contact)
        about = (SITE/'about/index.html').read_text()
        about_pages = [json.loads(raw) for raw in SCHEMA.findall(about) if json.loads(raw).get('@type') == 'AboutPage']
        self.assertEqual(len(about_pages), 1, 'Repeated patching must not duplicate AboutPage schema')
        self.assertEqual(about_pages[0]['mainEntity']['legalName'], 'Peereve Technologies Private Limited')
        self.assertEqual(about_pages[0]['mainEntity']['address']['postalCode'], '180011')
        self.assertEqual(about_pages[0]['mainEntity']['location']['address']['postalCode'], '201301')

if __name__ == '__main__':
    unittest.main(verbosity=2)
