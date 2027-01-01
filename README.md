# Copy Audit

A Claude plugin that finds generic, AI-sounding website copy and helps you fix it. Give Claude a URL, a page file, a project folder or pasted text. It lists the problem lines, asks for the facts that are missing, and rewrites the copy after you approve.

## What it catches

- **Unfinished pages:** placeholders, chatbot replies, drafting notes, "awaiting approved copy"
- **Trust problems:** reviews that name another company, repeated testimonials, contact details that don't match
- **Generic claims:** "innovative approach", "what matters most", "tailored solutions"
- **Claims nobody can prove:** "unbreachable", "flawless", "zero downtime"
- **AI sentence patterns:** "not just X, but Y", groups of three, endings such as "ensuring..."

## Install

In Claude Code:

```
/plugin marketplace add development-aftab/ai-content-detection
/plugin install copy-audit@development-aftab
```

## Use

Ask in plain words:

> Audit the copy on https://example.com and show me the report first.

Or run the skill directly:

```
/copy-audit:human-web-copy https://example.com
```

Claude reports first. It doesn't edit your files until you approve the changes.

## Use the scanner by itself

It needs Python 3.8 or later and no packages. Run it from the repository root:

```bash
python3 skills/human-web-copy/scripts/scan.py index.html
python3 skills/human-web-copy/scripts/scan.py ./my-site --json
python3 skills/human-web-copy/scripts/scan.py --compare old.html new.html
```

On Windows, use `python` if `python3` isn't found.

It reads HTML, PHP, Markdown, plain text, JSX, TSX, Vue, Svelte, Astro, Liquid, Twig, Nunjucks and Handlebars files. `--compare` lists the numbers, emails and links that changed between two versions.

## Limits

- It does not guarantee a pass on any AI detector. Detectors disagree with each other and also flag human writing.
- The scanner counts patterns. The count is not the probability that text was written by AI.
- It finds English patterns only.
- It never invents facts, reviews or statistics. If a fact is missing, it asks you.
- It is for website and business copy, not for coursework or for hiding AI use from someone you must tell.

## Privacy

The plugin has no server, hooks, analytics or credentials. The scanner reads the files you name and opens a web page only when you pass it a URL. It stores nothing and sends your text nowhere. Claude itself processes the copy you give it, under your own Claude account.

## Tests

```bash
python3 -m unittest discover -s tests
```

## Credits and license

The pattern list is adapted from [Wikipedia:Signs of AI writing](https://en.wikipedia.org/wiki/Wikipedia:Signs_of_AI_writing) by Wikipedia contributors. `skills/human-web-copy/references/signs.md` is shared under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Everything else is under the [MIT License](LICENSE).

This is an independent project by Development Aftab. It is not affiliated with Anthropic or Wikipedia.
