import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCAN = os.path.join(HERE, '..', 'skills', 'human-web-copy', 'scripts', 'scan.py')
FIXTURES = os.path.join(HERE, 'fixtures')


def run(*args):
    return subprocess.run([sys.executable, '-B', SCAN] + list(args),
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding='utf-8')


def scan(name):
    out = run(os.path.join(FIXTURES, name), '--json')
    return json.loads(out.stdout)[0]


def scan_text(text, ext='.html'):
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, 'page' + ext)
        with open(path, 'w', encoding='utf-8') as f:
            f.write(text)
        return json.loads(run(path, '--json').stdout)[0]


class ScanTests(unittest.TestCase):
    def types(self, result):
        return {h['type'] for h in result['hits']}

    def test_generic_page_is_flagged(self):
        found = self.types(scan('generic.html'))
        for kind in ('placeholder', 'AI or placeholder link', 'drafting note in comment',
                     'negative parallelism', 'tacked-on -ing clause', 'bold-label bullets'):
            self.assertIn(kind, found)

    def test_specific_page_is_clean(self):
        self.assertEqual(scan('specific.html')['hits'], [])

    def test_unfinished_and_repeated_text(self):
        found = self.types(scan('unfinished.md'))
        self.assertIn('unfinished page notice', found)
        self.assertIn('same text repeated', found)

    def test_jsx_text_is_read_but_class_names_are_not(self):
        result = scan('component.jsx')
        text = ' '.join(h['text'] for h in result['hits'])
        self.assertIn('It\'s not a website', text)
        self.assertNotIn('justify-between', text)

    def test_code_is_ignored(self):
        r = scan_text('<p>We fix roofs.</p><script>x="delve pivotal testament"</script>'
                      '<?php echo "robust"; ?><style>.robust{}</style>', '.php')
        self.assertEqual(r['hits'], [])

    def test_line_numbers(self):
        r = scan_text('<p>\n\n  Our flawless service.\n</p>')
        self.assertEqual(r['hits'][0]['line'], 3)

    def test_compare_reports_changed_facts(self):
        with tempfile.TemporaryDirectory() as d:
            a, b = os.path.join(d, 'a.txt'), os.path.join(d, 'b.txt')
            with open(a, 'w') as f:
                f.write('Plans start at $499 for 5 pages.')
            with open(b, 'w') as f:
                f.write('Plans start at $599 for 5 pages.')
            out = run('--compare', a, b).stdout
        self.assertIn('lost: $499', out)
        self.assertIn('added: $599', out)

    def test_missing_file_fails(self):
        self.assertEqual(run('no-such-file.html').returncode, 1)


if __name__ == '__main__':
    unittest.main()
