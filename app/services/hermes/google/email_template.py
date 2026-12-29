"""
Next-Level Intelly Editorial HTML Email Renderer.

Renders ANY academic email (attendance summary, shortage warning, appreciation notice,
leave confirmation, general faculty announcement, or custom test mail) into an email-client
safe Warm Cream (#F7F3EB) + Deep Obsidian (#111113) + 4-Pastel Bento HTML layout matching
the Smart Attendance web application.
"""

from __future__ import annotations

import html
import re
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")
PORTAL_URL = "https://attendance.gowrav.tech/student"
FACULTY_PORTAL_URL = "https://attendance.gowrav.tech/faculty"
ICON_URL = "https://attendance.gowrav.tech/icons/icon-192.png"

_EXECUTIVE_OR_STAFF_EMAIL_RE = re.compile(
    r"\b(executive\s+eod|eod\s+summary|eod\s+digest|hod\s*&\s*eod|hod\s+digest|morning\s+co-?pilot|"
    r"faculty\s+briefing|daily\s+attendance\s+digest|consolidated\s+vtu|students\s+are\s+below\s+75%|"
    r"students\s+are\s+below\s+85%|shortage\s+alert\s+drafts|staged\s+as\s+approval-required\s+drafts)\b",
    re.I,
)


def is_executive_or_staff_email(
    subject: str,
    body: str,
    sender_name: str = "",
    portal_role: str | None = None,
) -> bool:
    """Returns True when an email is an HOD/Faculty/Admin operational digest rather than a student notice."""
    role_norm = (portal_role or "").strip().upper()
    if role_norm in {"FACULTY", "ADMIN", "HOD", "DEAN", "STAFF", "COORDINATOR"}:
        return True
    if role_norm == "STUDENT":
        return False
    combined = f"{subject or ''}\n{sender_name or ''}\n{body or ''}"
    return bool(_EXECUTIVE_OR_STAFF_EMAIL_RE.search(combined))


def _strip_tags(raw_html: str) -> str:
    text = re.sub(r"<style[^>]*>.*?</style>", " ", raw_html, flags=re.I | re.S)
    text = re.sub(r"<br\s*/?>", "\n", text, flags=re.I)
    text = re.sub(r"</(p|div|li|tr|h[1-6])>", "\n", text, flags=re.I)
    text = re.sub(r"<td[^>]*>", " | ", text, flags=re.I)
    text = re.sub(r"<[^>]+>", "", text)
    text = html.unescape(text)
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in text.splitlines()]
    return "\n".join(ln for ln in lines if ln)


def _split_headline(subject: str, body_text: str) -> tuple[str, str, str]:
    """Returns (prefix, italic_accent, category_pill) without hardcoding Attendance Reports."""
    subj_clean = re.sub(r"\s*[—–-]\s*4MN[0-9A-Z]+\s*$", "", (subject or "").strip(), flags=re.I).strip()
    lower = f"{subj_clean} {body_text[:250]}".lower()

    if "attendance" in lower and ("report" in lower or "summary" in lower or "absence" in lower):
        return "Attendance", "Report", "Attendance Update"
    if "commendation" in lower or "recognition" in lower or "appreciation" in lower:
        return "Academic", "Recognition", "Commendation"
    if "shortage" in lower or "condonation" in lower or "warning" in lower or "detention" in lower:
        return "Attendance", "Advisory", "VTU Advisory"
    if "leave" in lower or "excused" in lower or "dispute" in lower:
        return "Attendance", "Update", "Request Update"

    words = [w for w in subj_clean.split() if w]
    if len(words) >= 2:
        return " ".join(words[:-1]), words[-1], "Academic Notice"
    if len(words) == 1:
        return words[0], "Notice", "Campus Dispatch"
    return "Academic", "Notification", "Campus Dispatch"


def _extract_kpis(subject: str, plain_text: str) -> dict[str, Any] | None:
    """Extracts attendance KPIs only when actual attendance metrics exist in the message."""
    combined = f"{subject}\n{plain_text}"
    pct_match = re.search(
        r"(?:overall(?:\s+attendance)?[^0-9]{0,20}|attendance[^0-9]{0,20})(\d{1,3}(?:\.\d+)?)\s*%",
        combined,
        re.I,
    )
    if not pct_match:
        pct_match = re.search(r"\b(\d{1,3}(?:\.\d+)?)\s*%\s*(?:attendance|overall)", combined, re.I)

    ratio_match = re.search(
        r"(?:attended[^0-9]{0,16}|sessions[^0-9]{0,16})(\d{1,4})\s*(?:/|of|out of)\s*(\d{1,4})",
        combined,
        re.I,
    )
    if not pct_match and not ratio_match:
        return None

    pct_val = float(pct_match.group(1)) if pct_match else None
    attended = int(ratio_match.group(1)) if ratio_match else None
    conducted = int(ratio_match.group(2)) if ratio_match else None
    if pct_val is None and attended is not None and conducted and conducted > 0:
        pct_val = round((attended / conducted) * 100.0, 1)

    absences_match = re.search(r"(?:absences?|absent)[^0-9]{0,12}(\d{1,4})", combined, re.I)
    absences = (
        int(absences_match.group(1))
        if absences_match
        else (max(0, conducted - attended) if (attended is not None and conducted is not None) else None)
    )

    if pct_val is not None:
        if pct_val >= 85.0:
            vtu_band = "Eligible (>=85%)"
            vtu_bg = "#C3D28E"
            vtu_fg = "#212B10"
        elif pct_val >= 75.0:
            vtu_band = "Condonation (75-85%)"
            vtu_bg = "#F4B8DA"
            vtu_fg = "#3E172E"
        else:
            vtu_band = "Shortage (<75%)"
            vtu_bg = "#F4B8DA"
            vtu_fg = "#3E172E"
    else:
        vtu_band = "VTU Tracked"
        vtu_bg = "#C3D28E"
        vtu_fg = "#212B10"

    return {
        "pct": f"{pct_val:.1f}%" if pct_val is not None else "--",
        "sessions": f"{attended} / {conducted}" if (attended is not None and conducted is not None) else "--",
        "absences": absences,
        "vtu_band": vtu_band,
        "vtu_bg": vtu_bg,
        "vtu_fg": vtu_fg,
    }


def _pct_pill_style(cell_text: str) -> str:
    m = re.search(r"(\d{1,3}(?:\.\d+)?)\s*%", cell_text)
    if not m:
        return ""
    val = float(m.group(1))
    if val >= 85.0:
        bg, fg = "#C3D28E", "#212B10"
    elif val >= 78.0:
        bg, fg = "#F3D66B", "#2B2305"
    elif val >= 75.0:
        bg, fg = "#141416", "#FFFFFF"
    else:
        bg, fg = "#F4B8DA", "#3E172E"
    return (
        f'<span style="display:inline-block;padding:4px 10px;border-radius:999px;'
        f'background-color:{bg};color:{fg};font-weight:700;font-size:12px;'
        f'font-family:Arial,Helvetica,sans-serif;">{html.escape(cell_text)}</span>'
    )


def _format_inline_md(text: str) -> str:
    escaped = html.escape(text)
    escaped = re.sub(r"\*\*(.+?)\*\*", r'<strong style="color:#141416;">\1</strong>', escaped)
    escaped = re.sub(r"`(.+?)`", r'<code style="background:#F2ECE0;padding:1px 6px;border-radius:6px;font-size:12px;color:#141416;">\1</code>', escaped)
    return escaped


def _parse_html_tables(raw_html: str) -> list[list[list[str]]]:
    tables: list[list[list[str]]] = []
    for tbl in re.findall(r"<table[^>]*>(.*?)</table>", raw_html, flags=re.I | re.S):
        parsed_rows: list[list[str]] = []
        for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", tbl, flags=re.I | re.S):
            cells = re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", tr, flags=re.I | re.S)
            if cells:
                parsed_rows.append([_strip_tags(c) for c in cells])
        if parsed_rows:
            tables.append(parsed_rows)
    return tables


def _render_bento_table(rows: list[list[str]]) -> str:
    if not rows:
        return ""
    headers = rows[0]
    body_rows = rows[1:] if len(rows) > 1 else []
    th_cells = "".join(
        f'<th align="{"left" if idx == 0 else "right"}" '
        f'style="padding:10px 12px;font-size:11px;font-weight:700;letter-spacing:0.04em;'
        f'text-transform:uppercase;color:#6E685F;border-bottom:1px solid #EAE2D3;'
        f'font-family:Arial,Helvetica,sans-serif;">{html.escape(h)}</th>'
        for idx, h in enumerate(headers)
    )
    tr_html = []
    for r_idx, row in enumerate(body_rows):
        row_bg = "#FAF7F1" if r_idx % 2 == 0 else "#FFFFFF"
        tds = []
        for c_idx, cell in enumerate(row):
            align = "left" if c_idx == 0 else "right"
            pill = _pct_pill_style(cell)
            if pill:
                rendered = pill
            elif c_idx == 0:
                rendered = f'<strong style="color:#141416;font-size:13px;">{html.escape(cell)}</strong>'
            else:
                rendered = f'<span style="color:#463F34;font-size:13px;">{html.escape(cell)}</span>'
            tds.append(
                f'<td align="{align}" style="padding:10px 12px;border-bottom:1px solid #EAE2D3;'
                f'font-family:Arial,Helvetica,sans-serif;">{rendered}</td>'
            )
        tr_html.append(f'<tr style="background-color:{row_bg};">{"".join(tds)}</tr>')

    return (
        '<table role="presentation" width="100%" cellspacing="0" cellpadding="0" '
        'style="margin:18px 0;background-color:#F7F3EB;border:1px solid #EAE2D3;'
        'border-radius:16px;overflow:hidden;border-collapse:separate;">'
        f'<thead><tr>{th_cells}</tr></thead>'
        f'<tbody>{"".join(tr_html)}</tbody>'
        '</table>'
    )


def _render_body_sections(raw_body: str) -> str:
    """Converts either raw HTML fragments, Markdown, or plain text into Intelly card blocks."""
    body_str = (raw_body or "").strip()
    is_html = bool(re.search(r"<(html|body|div|table|h[1-6]|p|br|span|ul|ol|strong)\b", body_str, re.I))

    if is_html:
        extracted_tables = _parse_html_tables(body_str)
        without_tables = re.sub(r"<table[^>]*>.*?</table>", "\n[TABLE_SLOT]\n", body_str, flags=re.I | re.S)
        # Drop duplicate header banner or outer wrapper text if a draft contained one
        without_tables = re.sub(r"<h1[^>]*>.*?</h1>", "", without_tables, count=1, flags=re.I | re.S)
        plain_lines = _strip_tags(without_tables).splitlines()
        table_iter = iter(extracted_tables)
        blocks: list[str] = []
        for ln in plain_lines:
            if ln == "[TABLE_SLOT]":
                tbl = next(table_iter, None)
                if tbl:
                    blocks.append(_render_bento_table(tbl))
            elif re.match(r"^(dear\s+|warm\s+regards|regards,|mit\s+thandavapura)", ln, re.I):
                continue
            elif re.match(r"^(overall\s+attendance:|attended:|recorded\s+absences:|vtu\s+status:)", ln, re.I):
                continue
            elif len(ln) <= 45 and not ln.endswith(".") and ln.istitle():
                blocks.append(
                    f'<h3 style="margin:16px 0 6px 0;font-size:14px;font-weight:700;'
                    f'color:#141416;font-family:Arial,Helvetica,sans-serif;">{html.escape(ln)}</h3>'
                )
            else:
                blocks.append(
                    f'<p style="margin:0 0 12px 0;font-size:14px;line-height:1.62;'
                    f'color:#2D2A26;font-family:Arial,Helvetica,sans-serif;">{_format_inline_md(ln)}</p>'
                )
        for tbl in table_iter:
            blocks.append(_render_bento_table(tbl))
        if blocks:
            return "".join(blocks)

    # Markdown & plain text mode (preserves every custom message verbatim inside Intelly blocks)
    lines = body_str.splitlines()
    blocks = []
    list_items: list[str] = []
    md_table: list[list[str]] = []

    def flush_list() -> None:
        if not list_items:
            return
        items_html = "".join(
            f'<li style="margin:0 0 6px 0;color:#2D2A26;font-size:13.5px;line-height:1.55;">{_format_inline_md(it)}</li>'
            for it in list_items
        )
        blocks.append(
            '<div style="margin:14px 0;padding:14px 18px;background-color:#F7F3EB;'
            'border:1px solid #EAE2D3;border-radius:16px;">'
            f'<ul style="margin:0;padding-left:18px;font-family:Arial,Helvetica,sans-serif;">{items_html}</ul>'
            '</div>'
        )
        list_items.clear()

    def flush_md_table() -> None:
        if not md_table:
            return
        clean_rows = [r for r in md_table if not all(re.match(r"^:?-{2,}:?$", c) for c in r)]
        if clean_rows:
            blocks.append(_render_bento_table(clean_rows))
        md_table.clear()

    for raw_ln in lines:
        ln = raw_ln.strip()
        if not ln:
            flush_list()
            flush_md_table()
            continue
        if ln.startswith("|") and ln.endswith("|"):
            flush_list()
            cells = [c.strip() for c in ln.strip("|").split("|")]
            md_table.append(cells)
            continue
        flush_md_table()

        if re.match(r"^[-*•]\s+", ln):
            list_items.append(re.sub(r"^[-*•]\s+", "", ln))
            continue
        flush_list()

        if ln.startswith("#"):
            heading = ln.lstrip("#").strip()
            blocks.append(
                f'<h3 style="margin:16px 0 8px 0;font-size:15px;font-weight:700;'
                f'color:#141416;font-family:Arial,Helvetica,sans-serif;">{html.escape(heading)}</h3>'
            )
        else:
            blocks.append(
                f'<p style="margin:0 0 12px 0;font-size:14px;line-height:1.65;'
                f'color:#2D2A26;font-family:Arial,Helvetica,sans-serif;">{_format_inline_md(ln)}</p>'
            )

    flush_list()
    flush_md_table()
    return "".join(blocks) or f'<p style="margin:0;font-size:14px;color:#2D2A26;">{html.escape(body_str)}</p>'


def build_intelly_email_html(
    subject: str,
    body: str,
    student_name: str | None = None,
    student_usn: str | None = None,
    sender_name: str = "Prof. Sandhya R — Class Coordinator, CSE (AI & ML)",
    period_label: str | None = None,
    portal_role: str | None = None,
) -> tuple[str, str]:
    """
    Renders a universal, email-client-safe Intelly Warm Cream + Deep Obsidian HTML email
    and returns (plain_text_fallback, full_html_document).
    """
    plain_text = _strip_tags(body) if "<" in (body or "") else (body or "").strip()
    title_prefix, title_accent, category_pill = _split_headline(subject, plain_text)
    kpis = _extract_kpis(subject, plain_text)
    executive_mode = is_executive_or_staff_email(
        subject=subject,
        body=plain_text,
        sender_name=sender_name,
        portal_role=portal_role,
    )

    clean_usn = (student_usn or "").strip().upper()
    clean_name = (student_name or "").strip()
    if executive_mode:
        if clean_name and not clean_usn and not any(tok in clean_name.upper() for tok in ("UNKNOWN", "SYSTEM", "GOWRAV M")):
            greeting_html = f"Dear {html.escape(clean_name)},"
        else:
            greeting_html = "Dear HOD &amp; Faculty Coordinator,"
    elif clean_name and clean_usn and clean_usn not in ("UNKNOWN", "SYSTEM"):
        greeting_html = f"Dear {html.escape(clean_name)} <span style=\"color:#6E685F;font-weight:500;\">({html.escape(clean_usn)})</span>"
    elif clean_name:
        greeting_html = f"Dear {html.escape(clean_name)}"
    else:
        greeting_html = "Hello,"

    right_chip = period_label or datetime.now(IST).strftime("%d %b %Y")
    if not executive_mode and not period_label:
        period_match = re.search(
            r"(September\s+1[–\- ]+December\s+6,\s*2026|Sep\s+1\s*[–-]\s*Dec\s+6,\s*2026|1st IA|2nd IA|3rd IA)",
            plain_text,
            re.I,
        )
        if period_match:
            right_chip = period_match.group(1)

    cta_url = FACULTY_PORTAL_URL if executive_mode else PORTAL_URL
    cta_label = "Open Live Faculty Portal" if executive_mode else "Open Live Student Portal"

    kpi_html = ""
    if kpis:
        absences_note = f" &bull; {kpis['absences']} Absences" if kpis["absences"] is not None else ""
        kpi_html = f"""
        <tr>
          <td style="padding:4px 28px 18px 28px;">
            <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="border-collapse:separate;border-spacing:10px 0;margin:0 -10px;">
              <tr>
                <td width="33.33%" valign="top" style="background-color:#F3D66B;border:1px solid #E2C048;border-radius:16px;padding:14px 12px;text-align:center;">
                  <div style="font-size:24px;font-weight:800;color:#2B2305;line-height:1.1;font-family:Arial,Helvetica,sans-serif;">{html.escape(kpis['pct'])}</div>
                  <div style="margin-top:4px;font-size:11px;font-weight:600;color:#4C421C;font-family:Arial,Helvetica,sans-serif;">Overall Attendance</div>
                </td>
                <td width="33.33%" valign="top" style="background-color:#A7C7EA;border:1px solid #91B4DE;border-radius:16px;padding:14px 12px;text-align:center;">
                  <div style="font-size:20px;font-weight:800;color:#13263A;line-height:1.15;font-family:Arial,Helvetica,sans-serif;">{html.escape(kpis['sessions'])}</div>
                  <div style="margin-top:4px;font-size:11px;font-weight:600;color:#1E3A57;font-family:Arial,Helvetica,sans-serif;">Sessions{absences_note}</div>
                </td>
                <td width="33.33%" valign="top" style="background-color:{kpis['vtu_bg']};border:1px solid #EAE2D3;border-radius:16px;padding:14px 12px;text-align:center;">
                  <div style="font-size:11px;font-weight:700;text-transform:uppercase;letter-spacing:0.04em;color:{kpis['vtu_fg']};opacity:0.8;font-family:Arial,Helvetica,sans-serif;">VTU Band</div>
                  <div style="margin-top:4px;font-size:13px;font-weight:800;color:{kpis['vtu_fg']};line-height:1.25;font-family:Arial,Helvetica,sans-serif;">{html.escape(kpis['vtu_band'])}</div>
                </td>
              </tr>
            </table>
          </td>
        </tr>
        """

    body_sections_html = _render_body_sections(body)

    full_html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width,initial-scale=1.0" />
  <title>{html.escape(subject)}</title>
</head>
<body style="margin:0;padding:0;background-color:#F7F3EB;color:#141416;-webkit-font-smoothing:antialiased;">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background-color:#F7F3EB;padding:28px 14px;">
    <tr>
      <td align="center">
        <table role="presentation" width="600" cellspacing="0" cellpadding="0" style="max-width:600px;width:100%;background-color:#FFFFFF;border:1px solid #EAE2D3;border-radius:24px;overflow:hidden;box-shadow:0 16px 40px -18px rgba(20,20,22,0.16);">
          <!-- Top 4-Pastel Editorial Bar -->
          <tr>
            <td style="padding:0;">
              <table role="presentation" width="100%" cellspacing="0" cellpadding="0">
                <tr>
                  <td width="25%" height="5" style="background-color:#F3D66B;font-size:0;line-height:0;">&nbsp;</td>
                  <td width="25%" height="5" style="background-color:#F4B8DA;font-size:0;line-height:0;">&nbsp;</td>
                  <td width="25%" height="5" style="background-color:#C3D28E;font-size:0;line-height:0;">&nbsp;</td>
                  <td width="25%" height="5" style="background-color:#A7C7EA;font-size:0;line-height:0;">&nbsp;</td>
                </tr>
              </table>
            </td>
          </tr>

          <!-- Obsidian Hero Header -->
          <tr>
            <td style="background-color:#111113;padding:24px 28px 26px 28px;">
              <table role="presentation" width="100%" cellspacing="0" cellpadding="0">
                <tr>
                  <td valign="middle">
                    <table role="presentation" cellspacing="0" cellpadding="0">
                      <tr>
                        <td style="padding-right:10px;" valign="middle">
                          <img src="{ICON_URL}" width="26" height="26" alt="Smart Attendance" style="display:block;border-radius:7px;border:1px solid #2B2B30;" />
                        </td>
                        <td valign="middle" style="font-size:11px;font-weight:700;letter-spacing:0.08em;color:#EAE2D3;font-family:Arial,Helvetica,sans-serif;">
                          MITT &bull; CSE (AI &amp; ML) &bull; SEC 5A
                        </td>
                      </tr>
                    </table>
                  </td>
                  <td align="right" valign="middle">
                    <span style="display:inline-block;padding:5px 12px;border-radius:999px;background-color:#1F1F24;border:1px solid #2E2E36;color:#F2ECE0;font-size:11px;font-weight:600;font-family:Arial,Helvetica,sans-serif;">
                      {html.escape(category_pill)}
                    </span>
                  </td>
                </tr>
                <tr>
                  <td colspan="2" style="padding-top:16px;">
                    <table role="presentation" width="100%" cellspacing="0" cellpadding="0">
                      <tr>
                        <td valign="bottom">
                          <div style="font-size:29px;font-weight:800;line-height:1.12;letter-spacing:-0.02em;color:#FFFFFF;font-family:Arial,Helvetica,sans-serif;">
                            {html.escape(title_prefix)}
                          </div>
                          <div style="font-size:29px;font-weight:400;font-style:italic;line-height:1.15;color:#F3D66B;font-family:Georgia,'Times New Roman',serif;">
                            {html.escape(title_accent)}
                          </div>
                        </td>
                        <td width="88" align="right" valign="bottom">
                          <!-- Minimalist Pastel Geometric Emblem -->
                          <table role="presentation" cellspacing="3" cellpadding="0">
                            <tr>
                              <td width="24" height="24" style="background-color:#C3D28E;border-top-left-radius:20px;font-size:0;line-height:0;">&nbsp;</td>
                              <td width="24" height="24" style="background-color:#F3D66B;border-radius:4px;font-size:0;line-height:0;">&nbsp;</td>
                            </tr>
                            <tr>
                              <td width="24" height="24" style="background-color:#F3D66B;border-top-left-radius:20px;font-size:0;line-height:0;">&nbsp;</td>
                              <td width="24" height="24" style="background-color:#A7C7EA;border-top-left-radius:20px;font-size:0;line-height:0;">&nbsp;</td>
                            </tr>
                          </table>
                        </td>
                      </tr>
                    </table>
                  </td>
                </tr>
              </table>
            </td>
          </tr>

          <!-- Greeting & Period Row -->
          <tr>
            <td style="padding:22px 28px 14px 28px;">
              <table role="presentation" width="100%" cellspacing="0" cellpadding="0">
                <tr>
                  <td valign="middle" style="font-size:15px;font-weight:700;color:#141416;font-family:Arial,Helvetica,sans-serif;">
                    {greeting_html}
                  </td>
                  <td align="right" valign="middle">
                    <span style="display:inline-block;padding:4px 11px;border-radius:999px;background-color:#F2ECE0;border:1px solid #EAE2D3;color:#463F34;font-size:11px;font-weight:600;font-family:Arial,Helvetica,sans-serif;">
                      {html.escape(right_chip)}
                    </span>
                  </td>
                </tr>
              </table>
            </td>
          </tr>

          {kpi_html}

          <!-- Dynamic Message Body -->
          <tr>
            <td style="padding:4px 28px 18px 28px;">
              {body_sections_html}
            </td>
          </tr>

          <!-- Obsidian Portal CTA Button -->
          <tr>
            <td align="center" style="padding:6px 28px 22px 28px;">
              <a href="{cta_url}" target="_blank" rel="noopener noreferrer"
                 style="display:inline-block;padding:13px 26px;border-radius:999px;background-color:#111113;color:#FFFFFF;text-decoration:none;font-size:13px;font-weight:700;letter-spacing:0.01em;font-family:Arial,Helvetica,sans-serif;">
                {cta_label} <span style="color:#F3D66B;">&rarr;</span>
              </a>
            </td>
          </tr>

          <!-- Signature & Institutional Footer -->
          <tr>
            <td style="padding:14px 28px 18px 28px;border-top:1px solid #EAE2D3;text-align:center;">
              <div style="font-size:12.5px;font-weight:600;color:#141416;font-family:Arial,Helvetica,sans-serif;">
                {html.escape(sender_name)}
              </div>
            </td>
          </tr>
          <tr>
            <td style="background-color:#F2ECE0;padding:12px 20px;text-align:center;font-size:11.5px;font-weight:600;color:#6E685F;font-family:Arial,Helvetica,sans-serif;">
              Maharaja Institute of Technology Thandavapura &bull; Smart Attendance Operations
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""

    return plain_text, full_html
