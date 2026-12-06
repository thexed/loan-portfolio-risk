"""Build a loan portfolio dashboard with Python's standard library and SQLite."""

import argparse
import csv
import gzip
import io
import random
import sqlite3
from collections import Counter
from decimal import Decimal, InvalidOperation
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent
GRADES = "ABCDEFG"
TERMS = (36, 60)
RESOLVED = {"Fully Paid", "Charged Off"}


def demo_loans():
    rng = random.Random(42)
    for _ in range(6000):
        grade = rng.choices(GRADES, weights=(23, 27, 22, 14, 8, 4, 2))[0]
        term = rng.choices(TERMS, weights=(75, 25))[0]
        risk = 0.04 + GRADES.index(grade) * 0.045 + (0.065 if term == 60 else 0)
        amount = rng.randrange(20, 320 if term == 36 else 401) * 100
        if rng.random() < (0.13 if term == 36 else 0.24):
            status = "Current"
        else:
            status = "Charged Off" if rng.random() < risk else "Fully Paid"
        yield grade, term, amount, status


def csv_loans(path, audit):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        fields = set(reader.fieldnames or ())
        amount_column = "loan_amnt" if "loan_amnt" in fields else "loan_amount"
        term_column = "term" if "term" in fields else "term_months"
        required = {"grade", "loan_status", amount_column, term_column}
        if missing := required - fields:
            raise ValueError(f"Missing CSV columns: {', '.join(sorted(missing))}")
        for row in reader:
            grade = (row["grade"] or "").strip().upper()
            term = (row[term_column] or "").strip().removesuffix(" months")
            status = (row["loan_status"] or "").strip()
            try:
                amount = Decimal((row[amount_column] or "").strip())
                valid_amount = (
                    amount.is_finite() and 0 < amount <= 1_000_000
                    and amount == amount.to_integral_value()
                )
            except InvalidOperation:
                valid_amount = False
            if grade not in tuple(GRADES) or term not in {"36", "60"} or not status or not valid_amount:
                audit["invalid_rows"] += 1
                continue
            yield grade, int(term), int(amount), status


def analyze(loans, audit):
    def checked_rows():
        for loan in loans:
            audit["valid_rows"] += 1
            if loan[-1] in RESOLVED:
                audit["resolved_rows"] += 1
                audit["resolved_amount"] += loan[2]
                audit["charge_off_count"] += loan[-1] == "Charged Off"
            yield loan

    with sqlite3.connect(":memory:") as db:
        db.row_factory = sqlite3.Row
        db.execute("""
            CREATE TABLE loans (
                grade TEXT NOT NULL,
                term_months INTEGER NOT NULL CHECK(term_months IN (36, 60)),
                loan_amount INTEGER NOT NULL CHECK(loan_amount > 0),
                loan_status TEXT NOT NULL
            )
        """)
        db.executemany("INSERT INTO loans VALUES (?, ?, ?, ?)", checked_rows())
        result = db.execute((ROOT / "analysis.sql").read_text(encoding="utf-8"))
        rows = [dict(row) for row in result]

    if not rows:
        raise ValueError("The input contains no eligible Fully Paid or Charged Off loans.")
    for key, audit_key in (
        ("loan_count", "resolved_rows"),
        ("originated_usd", "resolved_amount"),
        ("charge_off_count", "charge_off_count"),
    ):
        if sum(row[key] for row in rows) != audit[audit_key]:
            raise RuntimeError(f"Reconciliation failed for {key}.")
    if abs(sum(row["amount_share"] for row in rows) - 1) > 1e-10:
        raise RuntimeError("Amount shares do not reconcile to 100%.")
    return rows


def percent(value):
    return f"{value:.1%}"


def money(value):
    return f"${value:,.0f}"


def render(rows, audit, source):
    resolved = audit["resolved_rows"]
    amount = audit["resolved_amount"]
    rate = audit["charge_off_count"] / resolved
    maximum = max(row["charge_off_rate"] for row in rows) or 1
    body = []
    for row in rows:
        segment_rate = row["charge_off_rate"]
        width = 100 * segment_rate / maximum
        term = row["term_months"]
        count = row["loan_count"]
        marker = ' <span class="small">Small sample</span>' if count < 50 else ""
        body.append(
            f'<tr data-term="{term}"><th scope="row">{row["grade"]}</th>'
            f'<td>{term} mo</td><td>{count:,}{marker}</td><td>{row["charge_off_count"]:,}</td>'
            f'<td><span class="bar" aria-hidden="true" style="--width:{width:.2f}%"></span>'
            f'<strong>{percent(segment_rate)}</strong></td>'
            f'<td>{money(row["originated_usd"])}</td><td>{percent(row["amount_share"])}</td></tr>'
        )
    ranked = sorted(
        (row for row in rows if row["loan_count"] >= 50),
        key=lambda row: row["charge_off_rate"], reverse=True,
    )
    largest = max(rows, key=lambda row: row["originated_usd"])
    high = ranked[0] if ranked else None
    high_text = (
        f'Grade {high["grade"]}, {high["term_months"]} months had the highest charge-off '
        f'rate among segments with at least 50 loans ({percent(high["charge_off_rate"])}, '
        f'{high["loan_count"]:,} loans).'
        if high else "Every segment has fewer than 50 resolved loans."
    )
    concentration = (
        f'Grade {largest["grade"]}, {largest["term_months"]} months held the largest share '
        f'of originated dollars ({percent(largest["amount_share"])}).'
    )
    cards = [
        ("Resolved loans", f"{resolved:,}"),
        ("Originated amount", money(amount)),
        ("Charge-off rate", percent(rate)),
    ]
    path = ROOT / "dashboard.template.html"
    html = path.read_text(encoding="utf-8")
    values = {
        "SOURCE": escape(source),
        "CARDS": "".join(f'<article><span>{label}</span><strong>{value}</strong></article>' for label, value in cards),
        "ROWS": "\n".join(body),
        "HIGH": high_text,
        "CONCENTRATION": concentration,
        "EXCLUDED": f'{audit["valid_rows"] - resolved:,} valid unresolved rows and {audit["invalid_rows"]:,} invalid rows excluded.',
    }
    for name, value in values.items():
        html = html.replace(f"@@{name}@@", value)
    summary = "\n".join([
        f"Source: {source}",
        f"Resolved: {resolved:,} of {audit['valid_rows']:,} valid loan rows.",
        f"Charged off: {audit['charge_off_count']:,} ({percent(rate)}).",
        f"Originated amount in resolved cohort: {money(amount)}.",
        high_text,
        concentration,
        values["EXCLUDED"],
    ])
    return html, summary


def chart_svg(rows):
    lookup = {(row["grade"], row["term_months"]): row["charge_off_rate"] for row in rows}
    scale = 500
    items = []
    for index, grade in enumerate(GRADES):
        top = 112 + index * 45
        items.append(f'<text x="38" y="{top + 17}" class="grade">{grade}</text>')
        for offset, term, color in ((0, 36, "#117c71"), (19, 60, "#5064a1")):
            rate = lookup.get((grade, term))
            y = top + offset
            if rate is None:
                items.append(f'<text x="76" y="{y + 12}">No loans</text>')
                continue
            width = scale * rate
            items.append(f'<rect x="76" y="{y}" width="{width:.2f}" height="14" rx="4" fill="{color}"/>')
            items.append(f'<text x="{84 + width:.2f}" y="{y + 12}">{percent(rate)}</text>')
    return """<svg xmlns="http://www.w3.org/2000/svg" width="650" height="452" viewBox="0 0 650 452" role="img" aria-labelledby="title">
<title id="title">Charge-off rates by credit grade and term</title>
<style>text{font:13px system-ui,sans-serif;fill:#183131}.grade{font-weight:700}.title{font-size:25px;font-weight:700}</style>
<rect width="650" height="452" rx="18" fill="#edf2f2"/>
<text x="32" y="44" class="title">Charge-off rate by grade and term</text>
<rect x="32" y="66" width="16" height="14" rx="3" fill="#117c71"/><text x="56" y="78">36 months</text>
<rect x="148" y="66" width="16" height="14" rx="3" fill="#5064a1"/><text x="172" y="78">60 months</text>
""" + "\n".join(items) + "\n</svg>\n"



def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, help="Optional loan-level CSV or CSV.GZ")
    parser.add_argument("--out", type=Path, default=ROOT / "output")
    args = parser.parse_args()
    audit = Counter()
    loans = csv_loans(args.input, audit) if args.input else demo_loans()
    source = f"User-supplied CSV ({args.input.name})" if args.input else "Synthetic demo data"
    rows = analyze(loans, audit)
    dashboard, summary = render(rows, audit, source)
    csv_buffer = io.StringIO(newline="")
    writer = csv.DictWriter(csv_buffer, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "segments.csv").write_bytes(csv_buffer.getvalue().encode("utf-8"))
    (args.out / "dashboard.html").write_text(dashboard, encoding="utf-8")
    (args.out / "summary.txt").write_text(summary + "\n", encoding="utf-8")
    (args.out / "charge-off-rates.svg").write_text(chart_svg(rows), encoding="utf-8")
    print(summary)


if __name__ == "__main__":
    main()
