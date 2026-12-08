"""Standalone HTML rendering for dataset profiles.

The report reads like a lab result: a diagnosis line at the top, the dataset's
vital signs, the findings ordered by severity, and one row per column with a bar
for how much of it is missing. It is one self-contained file (no scripts, fonts or
images from elsewhere), prints cleanly, and follows the reader's light/dark setting.
"""

from html import escape

from dataset_doctor.models import DatasetProfile, Finding

SEVERITY_ORDER = {"error": 0, "warning": 1, "info": 2}
SEVERITY_LABEL = {"error": "Error", "warning": "Warning", "info": "Info"}


class HTMLRenderError(ValueError):
    """Raised when a dataset profile cannot be rendered as HTML."""


STYLE = """
    :root {
      color-scheme: light dark;
      --bg: #f3f5f7; --sheet: #ffffff; --ink: #121821; --muted: #5a6573; --rule: #dde2e8;
      --ok: #0f766e; --ok-soft: #dff3f0; --warn: #a15c07; --warn-soft: #fbefd9;
      --err: #b42318; --err-soft: #fde8e6; --info: #3f5f8a; --info-soft: #e7eef8;
      --bar: #c9d2dc;
      --mono: ui-monospace, "SFMono-Regular", "Cascadia Mono", Consolas, monospace;
      --sans: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
    }
    @media (prefers-color-scheme: dark) {
      :root {
        --bg: #0d1117; --sheet: #151b23; --ink: #e6edf3; --muted: #9aa6b2; --rule: #2b333d;
        --ok: #4fd1c0; --ok-soft: #10302d; --warn: #f0b456; --warn-soft: #33270f;
        --err: #ff7b72; --err-soft: #3a1714; --info: #8fb4e8; --info-soft: #17243a; --bar: #2f3843;
      }
    }
    * { box-sizing: border-box; }
    body { margin: 0; background: var(--bg); color: var(--ink); font: 15px/1.5 var(--sans); }
    main { max-width: 1040px; margin: 0 auto; padding: 32px 16px 56px; }
    .sheet { background: var(--sheet); border: 1px solid var(--rule); border-radius: 10px; padding: 28px clamp(16px, 4vw, 36px); }
    .masthead { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: flex-end; gap: 12px; border-bottom: 2px solid var(--ink); padding-bottom: 14px; }
    .kicker { font: 600 12px var(--mono); letter-spacing: .12em; text-transform: uppercase; color: var(--muted); margin: 0 0 4px; }
    h1 { font-size: clamp(26px, 4vw, 34px); line-height: 1.1; margin: 0; letter-spacing: -.01em; }
    h2 { font-size: 13px; font-family: var(--mono); letter-spacing: .1em; text-transform: uppercase; color: var(--muted); margin: 32px 0 12px; }
    .diagnosis { display: inline-flex; align-items: center; gap: 8px; font-weight: 700; padding: 6px 14px; border-radius: 999px; }
    .diagnosis::before { content: ""; width: 9px; height: 9px; border-radius: 50%; background: currentColor; }
    .diagnosis.healthy { color: var(--ok); background: var(--ok-soft); }
    .diagnosis.warning { color: var(--warn); background: var(--warn-soft); }
    .diagnosis.error { color: var(--err); background: var(--err-soft); }
    /* hairline rules drawn by the 1px gap, so the cells line up however they wrap */
    .vitals { display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); gap: 1px; margin: 0; background: var(--rule); border-bottom: 1px solid var(--rule); }
    .vital { padding: 16px; background: var(--sheet); }
    .vital dd { margin: 0; }
    .summary-label { display: block; font-size: 12px; color: var(--muted); text-transform: uppercase; letter-spacing: .06em; }
    .summary-value { display: block; font: 600 28px/1.2 var(--mono); margin-top: 2px; }
    .summary-value.flag { color: var(--warn); }
    .table-panel { overflow-x: auto; }
    table { border-collapse: collapse; width: 100%; min-width: 600px; font-size: 14px; }
    th { text-align: left; font-size: 12px; font-weight: 600; color: var(--muted); text-transform: uppercase; letter-spacing: .05em; padding: 8px 10px; border-bottom: 1px solid var(--ink); }
    td { padding: 10px; border-bottom: 1px solid var(--rule); vertical-align: middle; }
    tr:last-child td { border-bottom: 0; }
    td.name { font-weight: 600; word-break: break-word; }
    td.dtype { font-family: var(--mono); font-size: 13px; }
    .num { font-family: var(--mono); font-size: 13px; white-space: nowrap; }
    .missing { display: flex; align-items: center; gap: 10px; min-width: 200px; }
    .bar { flex: 1; height: 8px; border-radius: 4px; background: var(--bar); overflow: hidden; }
    .bar span { display: block; height: 100%; background-color: var(--err-soft); background-image: repeating-linear-gradient(135deg, var(--err) 0 3px, transparent 3px 6px); }
    .bar.none span { display: none; }
    .pill { display: inline-block; font-size: 12px; font-weight: 600; padding: 1px 8px; border-radius: 999px; }
    .pill.constant { color: var(--warn); background: var(--warn-soft); }
    .pill.varies { color: var(--muted); }
    .constant-note { color: var(--muted); font-size: 14px; margin: 10px 0 0; }
    .findings { display: grid; gap: 10px; }
    .finding { border: 1px solid var(--rule); border-left: 4px solid var(--info); border-radius: 8px; padding: 12px 14px; }
    .finding.warning { border-left-color: var(--warn); }
    .finding.error { border-left-color: var(--err); }
    .severity { display: flex; flex-wrap: wrap; align-items: baseline; gap: 8px; font-weight: 600; }
    .tag { font: 700 11px var(--mono); letter-spacing: .08em; padding: 2px 7px; border-radius: 4px; }
    .tag.info { color: var(--info); background: var(--info-soft); }
    .tag.warning { color: var(--warn); background: var(--warn-soft); }
    .tag.error { color: var(--err); background: var(--err-soft); }
    .finding-id { font-family: var(--mono); font-size: 13px; }
    .where { color: var(--muted); font-weight: 400; font-size: 14px; }
    .description { margin: 6px 0 0; }
    .evidence { color: var(--muted); font-family: var(--mono); font-size: 13px; margin-top: 6px; }
    .counts { color: var(--muted); font-size: 14px; margin: -4px 0 12px; }
    .empty-state { color: var(--muted); text-align: center; padding: 18px 0; margin: 0; }
    footer { color: var(--muted); font-size: 12px; margin-top: 28px; text-align: center; }
    @media print {
      body { background: #fff; }
      main { padding: 0; }
      .sheet { border: 0; padding: 0; }
      .finding, tr { break-inside: avoid; }
    }
"""


def render_html(profile: DatasetProfile) -> str:
    """Render a complete, standalone HTML document for a dataset profile."""
    try:
        column_rows = "\n".join(
            _column_row(
                statistics.name,
                statistics.dtype,
                statistics.missing_count,
                statistics.missing_percentage,
                statistics.is_constant,
            )
            for statistics in profile.columns
        )
        if not column_rows:
            column_rows = (
                '              <tr><td colspan="4" class="empty-state">No columns</td></tr>'
            )

        constant_columns = ", ".join(profile.constant_columns) or "None"
        duplicate_class = " flag" if profile.duplicate_row_count else ""
        findings_markup = _findings_markup(profile)

        return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Dataset Doctor Report</title>
  <style>{STYLE}  </style>
</head>
<body>
  <main>
    <article class="sheet">
      <header class="masthead">
        <div>
          <p class="kicker">Dataset Doctor &middot; data-quality report</p>
          <h1>Dataset Doctor Report</h1>
        </div>
        {_diagnosis(profile)}
      </header>

      <section aria-label="Dataset summary">
        <dl class="vitals">
          <div class="vital"><dt class="summary-label">Rows</dt><dd class="summary-value">{profile.row_count}</dd></div>
          <div class="vital"><dt class="summary-label">Columns</dt><dd class="summary-value">{profile.column_count}</dd></div>
          <div class="vital"><dt class="summary-label">Duplicate rows</dt><dd class="summary-value{duplicate_class}">{profile.duplicate_row_count}</dd></div>
          <div class="vital"><dt class="summary-label">Constant columns</dt><dd class="summary-value">{len(profile.constant_columns)}</dd></div>
        </dl>
      </section>

      <section aria-labelledby="findings-heading">
        <h2 id="findings-heading">Findings</h2>
{findings_markup}
      </section>

      <section aria-labelledby="columns-heading">
        <h2 id="columns-heading">Column statistics</h2>
        <div class="table-panel">
          <table>
            <thead>
              <tr>
                <th scope="col">Column</th>
                <th scope="col">Dtype</th>
                <th scope="col">Missing</th>
                <th scope="col">Constant</th>
              </tr>
            </thead>
            <tbody>
{column_rows}
            </tbody>
          </table>
        </div>
        <p class="constant-note"><strong>Constant columns:</strong> {escape(constant_columns)}</p>
      </section>
    </article>
    <footer>Generated by dataset-doctor. Counts are exact; percentages are rounded to two places.</footer>
  </main>
</body>
</html>"""
    except (TypeError, ValueError) as error:
        raise HTMLRenderError(
            "Dataset profile contains values that cannot be rendered as HTML."
        ) from error


def _plural(count: int, word: str) -> str:
    return f"{count} {word}{'' if count == 1 else 's'}"


def _diagnosis(profile: DatasetProfile) -> str:
    """One-line verdict from the findings that were already computed."""
    errors = sum(1 for f in profile.findings if f.severity == "error")
    warnings = sum(1 for f in profile.findings if f.severity == "warning")
    if errors:
        label = _plural(errors, "error") + (f", {_plural(warnings, 'warning')}" if warnings else "")
        return f'<span class="diagnosis error">{label}</span>'
    if warnings:
        return f'<span class="diagnosis warning">{_plural(warnings, "warning")}</span>'
    return '<span class="diagnosis healthy">No problems found</span>'


def _column_row(
    name: str,
    dtype: str,
    missing_count: int,
    missing_percentage: float,
    is_constant: bool,
) -> str:
    """Render one escaped column-statistics row with a missing-values bar."""
    share = max(0.0, min(100.0, float(missing_percentage)))
    bar_class = "bar none" if missing_count == 0 else "bar"
    constant = (
        '<span class="pill constant">Yes</span>'
        if is_constant
        else '<span class="pill varies">No</span>'
    )
    return (
        "              <tr>"
        f'<td class="name">{escape(name)}</td>'
        f'<td class="dtype">{escape(dtype)}</td>'
        f'<td><div class="missing"><span class="{bar_class}" role="img" '
        f'aria-label="{share:.2f}% missing"><span style="width: {share:.2f}%"></span></span>'
        f'<span class="num">{escape(str(missing_count))} &middot; {missing_percentage:.2f}%</span></div></td>'
        f"<td>{constant}</td>"
        "</tr>"
    )


def _findings_markup(profile: DatasetProfile) -> str:
    """Render the findings, most severe first, without recalculating them."""
    if not profile.findings:
        return '        <p class="empty-state">No findings</p>'

    for finding in profile.findings:
        if finding.severity not in SEVERITY_ORDER:
            raise HTMLRenderError(
                f"Unsupported finding severity: {finding.severity!r}"
            )
    ordered = sorted(
        enumerate(profile.findings),
        key=lambda pair: (SEVERITY_ORDER[pair[1].severity], pair[0]),
    )
    counts = ", ".join(
        _plural(sum(1 for f in profile.findings if f.severity == s), SEVERITY_LABEL[s].lower())
        for s in ("error", "warning", "info")
        if any(f.severity == s for f in profile.findings)
    )
    items = "\n".join(_finding_markup(finding) for _, finding in ordered)
    return f'        <p class="counts">{counts}</p>\n        <div class="findings">\n{items}\n        </div>'


def _finding_markup(finding: Finding) -> str:
    """Render one escaped finding."""
    location = (
        f' <span class="where">in column {escape(finding.column)}</span>'
        if finding.column is not None
        else ""
    )
    evidence = ""
    if finding.details:
        details = "; ".join(
            f"{escape(str(key))}={escape(str(value))}"
            for key, value in finding.details.items()
        )
        evidence = f'\n            <div class="evidence">Evidence: {details}</div>'

    return f"""          <article class="finding {finding.severity}">
            <div class="severity"><span class="tag {finding.severity}">{finding.severity.upper()}</span><span class="finding-id">{escape(finding.finding_id)}</span>{location}</div>
            <p class="description">{escape(finding.description)}</p>{evidence}
          </article>"""
