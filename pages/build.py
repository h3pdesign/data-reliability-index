"""Build the static demo site for GitHub Pages.

Usage: python pages/build.py OUTPUT_DIR

Renders one page per language from pages/locales/*.json, with sample-case results
produced by running the installed SDK (see cases.py). The MkDocs documentation is
built separately into OUTPUT_DIR/docs by the Pages workflow.
"""
from __future__ import annotations

import json
import shutil
import sys
from html import escape
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from cases import run_cases  # noqa: E402

SITE_URL = "https://h3pdesign.github.io/data-reliability-index/"
REPO_URL = "https://github.com/h3pdesign/data-reliability-index"
# Order of the language menu; "en" is served at the site root.
LANGUAGES = ["en", "de", "da", "fr", "es", "ja", "zh-Hans"]

COFFEE_URL = "https://buymeacoffee.com/h3pdesign"
SUPPORT_OPTIONS = [
    ("sponsors", "GitHub Sponsors", "https://github.com/sponsors/h3pdesign"),
    ("patreon", "Patreon", "https://www.patreon.com/h3p"),
    ("coffee", "Buy Me a Coffee", COFFEE_URL),
    ("paypal", "PayPal", "https://paypal.me/h3pdesign"),
]
CREATOR_LINKS = [
    ("h3p.me", "https://h3p.me", "creator_home"),
    ("h3pdesign.github.io", "https://h3pdesign.github.io/", "creator_all"),
    ("apps-h3p.com", "https://apps-h3p.com", "creator_apps"),
    (None, "https://github.com/h3pdesign", "creator_github"),
]

TRY_SNIPPET = """pip install data-reliability-index
dri scan records.jsonl --jsonl --source-id-field id \\
  --required-field temperature \\
  --references references.json --require-reference-checks \\
  --evidence evidence.json --fail-on-rejection"""


def load_locales() -> dict[str, dict[str, str]]:
    locales = {lang: json.loads((HERE / "locales" / f"{lang}.json").read_text(encoding="utf-8")) for lang in LANGUAGES}
    keys = set(locales["en"])
    for lang, strings in locales.items():
        missing, extra = keys - set(strings), set(strings) - keys
        if missing or extra:
            raise SystemExit(f"locale {lang}: missing {sorted(missing)}, unexpected {sorted(extra)}")
    return locales


def page_path(lang: str) -> str:
    return "" if lang == "en" else f"{lang}/"


def fmt_value(value: Any) -> str:
    return "null" if value is None else escape(str(value))


def render_rows(case: dict[str, Any], t: dict[str, str]) -> str:
    rows = []
    for row in case["rows"]:
        status = "accepted" if row["accepted"] else "rejected"
        reasons = "".join(f"<li><code>{escape(r)}</code></li>" for r in row["reasons"]) or f'<li class="muted">{escape(t["no_reasons"])}</li>'
        rows.append(
            f'<tr><th scope="row"><code>{escape(row["label"])}</code></th>'
            f'<td data-label="{escape(t["col_value"])}">{fmt_value(row["value"])}</td>'
            f'<td data-label="{escape(t["col_score"])}"><span class="score">{row["score"]}</span></td>'
            f'<td data-label="{escape(t["col_tier"])}"><span class="tier tier-{row["tier"]}">{row["tier"]}</span></td>'
            f'<td data-label="{escape(t["col_decision"])}"><span class="badge {status}">{escape(t[status])}</span></td>'
            f'<td data-label="{escape(t["col_reasons"])}"><ul class="reasons">{reasons}</ul></td></tr>'
        )
    head = "".join(f'<th scope="col">{escape(t[k])}</th>' for k in ("col_record", "col_value", "col_score", "col_tier", "col_decision", "col_reasons"))
    return f'<div class="table-wrap"><table><thead><tr>{head}</tr></thead><tbody>{"".join(rows)}</tbody></table></div>'


def render_report(report: dict[str, Any], t: dict[str, str]) -> str:
    reasons = "".join(f"<li><code>{escape(r)}</code></li>" for r in report["reasons"])
    return (
        '<dl class="report">'
        f'<div><dt>{escape(t["report_total"])}</dt><dd>{report["total"]}</dd></div>'
        f'<div><dt>{escape(t["report_accepted"])}</dt><dd>{report["accepted"]}</dd></div>'
        f'<div><dt>{escape(t["report_required"])}</dt><dd>{report["minimum_accepted"]}</dd></div>'
        f'<div class="wide"><dt>{escape(t["report_outcome"])}</dt><dd><span class="badge rejected">{escape(t["report_insufficient"])}</span><ul class="reasons">{reasons}</ul></dd></div>'
        f'<div class="wide"><dt>{escape(t["report_fingerprint"])}</dt><dd><code>{escape(report["requirement_fingerprint"])}…</code></dd></div>'
        "</dl>"
    )


def render_cases(results: dict[str, Any], t: dict[str, str]) -> str:
    out = []
    for number, case in enumerate(results["cases"], start=1):
        cid = case["id"]
        body = render_report(case["report"], t) if "report" in case else render_rows(case, t)
        out.append(
            f'<article class="case" id="case-{cid}"><header><span class="case-number">{number}</span>'
            f'<h3>{escape(t[f"case_{cid}_title"])}</h3></header>'
            f'<p>{escape(t[f"case_{cid}_body"])}</p>{body}'
            f'<p class="takeaway">{escape(t[f"case_{cid}_takeaway"])}</p></article>'
        )
    return "\n".join(out)


def render_page(lang: str, locales: dict[str, dict[str, str]], results: dict[str, Any]) -> str:
    t = locales[lang]
    root = "../" if lang != "en" else ""
    e = lambda key: escape(t[key])  # noqa: E731
    version, profile = results["sdk_version"], results["profile"]

    alternates = "\n".join(
        f'  <link rel="alternate" hreflang="{code}" href="{SITE_URL}{page_path(code)}">'
        for code in LANGUAGES
    ) + f'\n  <link rel="alternate" hreflang="x-default" href="{SITE_URL}">'
    current = ' aria-current="page"'
    language_options = "".join(
        f'<a href="{root}{page_path(code)}" lang="{code}"{current if code == lang else ""}>{escape(locales[code]["language_name"])}</a>'
        for code in LANGUAGES
    )
    support_cards = "".join(
        f'<a class="support-card {key}" href="{url}" rel="noopener">'
        f'<span class="support-kind">{e(f"support_{key}_kind")}</span><h3>{name}</h3>'
        f'<p>{e(f"support_{key}_body")}</p>'
        f'<span class="support-action"><span>{e(f"support_{key}_action")}</span><span aria-hidden="true">→</span></span></a>'
        for key, name, url in SUPPORT_OPTIONS
    )
    creator_links = "".join(
        f'<a class="creator-link" href="{url}" rel="noopener"><strong>{escape(name or t["creator_github_name"])}</strong><span>{e(label)}</span></a>'
        for name, url, label in CREATOR_LINKS
    )
    coffee_button = (
        f'<a class="coffee-button" href="{COFFEE_URL}" rel="noopener">'
        f'<span aria-hidden="true">☕</span><span>{e("support_coffee_action")}</span></a>'
    )
    steps = "".join(
        f'<li><span class="step">{n}</span><h3>{e(f"how_{n}_title")}</h3><p>{e(f"how_{n}_body")}</p></li>' for n in range(1, 5)
    )

    return f"""<!DOCTYPE html>
<html lang="{lang}">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{e("page_title")}</title>
  <meta name="description" content="{e("meta_description")}">
  <link rel="canonical" href="{SITE_URL}{page_path(lang)}">
{alternates}
  <meta property="og:title" content="{e("page_title")}">
  <meta property="og:description" content="{e("meta_description")}">
  <meta property="og:image" content="{SITE_URL}assets/core-features.webp">
  <link rel="icon" href="{root}assets/icon.png">
  <link rel="stylesheet" href="{root}assets/style.css">
</head>
<body>
  <a class="skip-link" href="#main">{e("skip_link")}</a>
  <header class="topbar">
    <a class="brand" href="{root}{page_path(lang)}"><img src="{root}assets/icon.png" alt="" width="32" height="32"><span>Data Reliability Index</span></a>
    <nav class="nav" aria-label="Main">
      <a href="#overview">{e("nav_overview")}</a>
      <a href="#cases">{e("nav_cases")}</a>
      <a href="#how">{e("nav_how")}</a>
      <a href="{root}docs/">{e("nav_docs")}</a>
      <a href="#support" class="nav-support">{e("nav_support")}</a>
    </nav>
    <details class="language-menu">
      <summary aria-label="{e("language_label")}">{e("language_name")}</summary>
      <div class="language-options">{language_options}</div>
    </details>
  </header>

  <main id="main">
    <section class="hero" id="overview">
      <p class="eyebrow">{e("hero_eyebrow")}</p>
      <h1>{e("hero_title")}</h1>
      <p class="lead">{e("hero_lead")}</p>
      <div class="actions">
        <a class="button primary" href="#cases">{e("hero_cta_cases")}</a>
        <a class="button" href="{REPO_URL}" rel="noopener">{e("hero_cta_github")}</a>
        {coffee_button}
      </div>
      <p class="install"><span>{e("hero_install_label")}</span><code>pip install data-reliability-index</code></p>
      <figure class="figure">
        <img src="{root}assets/core-features.webp" width="1672" height="941" alt="{e("figure_alt")}" loading="lazy">
        <figcaption>{e("figure_caption")}</figcaption>
      </figure>
    </section>

    <section class="section" id="cases" aria-labelledby="cases-title">
      <p class="eyebrow">{e("cases_eyebrow")}</p>
      <h2 id="cases-title">{e("cases_title")}</h2>
      <p class="intro">{escape(t["cases_intro"].format(version=version, profile=profile))}</p>
      {render_cases(results, t)}
    </section>

    <section class="section" id="how" aria-labelledby="how-title">
      <p class="eyebrow">{e("how_eyebrow")}</p>
      <h2 id="how-title">{e("how_title")}</h2>
      <ol class="steps">{steps}</ol>
      <div class="split">
        <div class="panel">
          <h3>{e("try_title")}</h3>
          <p>{e("try_body")}</p>
          <pre><code>{escape(TRY_SNIPPET)}</code></pre>
        </div>
        <div class="panel limits">
          <h3>{e("limits_title")}</h3>
          <p>{e("limits_body")}</p>
          <a href="{root}docs/goal/">{e("limits_link")} →</a>
        </div>
      </div>
    </section>

    <section class="support-section" id="support" aria-labelledby="support-title">
      <div class="support-header">
        <div>
          <p class="eyebrow">{e("support_eyebrow")}</p>
          <h2 id="support-title">{e("support_title")}</h2>
        </div>
        <div class="support-intro">
          <p>{e("support_intro_1")}</p>
          <p>{e("support_intro_2")}</p>
          {coffee_button}
        </div>
      </div>
      <div class="support-grid">{support_cards}</div>
      <div class="creator-links" aria-label="{e("support_links_label")}">{creator_links}</div>
    </section>
  </main>

  <footer class="footer">
    <p>
      <a href="{REPO_URL}" rel="noopener">GitHub</a> ·
      <a href="{root}docs/">{e("nav_docs")}</a> ·
      <a href="https://pypi.org/project/data-reliability-index/" rel="noopener">{e("footer_pypi")}</a> ·
      <a href="{REPO_URL}/blob/main/CHANGELOG.md" rel="noopener">{e("footer_changelog")}</a> ·
      <a href="#support">{e("nav_support")}</a> ·
      <a href="{REPO_URL}/blob/main/LICENSE" rel="noopener">{e("footer_license")}</a>
    </p>
    <p class="muted">{escape(t["footer_built"].format(version=version))}</p>
  </footer>
</body>
</html>
"""


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    out = Path(argv[1])
    locales = load_locales()
    results = run_cases()
    out.mkdir(parents=True, exist_ok=True)
    shutil.copytree(HERE / "assets", out / "assets", dirs_exist_ok=True)
    for lang in LANGUAGES:
        target = out / page_path(lang) / "index.html"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(render_page(lang, locales, results), encoding="utf-8")
    (out / "cases.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    (out / ".nojekyll").write_text("", encoding="utf-8")
    print(f"Built {len(LANGUAGES)} pages into {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
