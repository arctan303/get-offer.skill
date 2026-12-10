"""Pure-Python parameterized Chinese single-column DOCX resume builder.

Zero mandatory third-party dependencies (runs on Python 3.10+ standard library).
Generates a clean, editable Microsoft Word / WPS / LibreOffice compatible .docx
from reviewed Markdown markers (`<!-- resume-header:start/end -->` and
`<!-- resume-body:start/end -->`) and a JSON theme configuration.
"""
from __future__ import annotations

import argparse
import io
import json
import math
import re
import struct
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from xml.sax.saxutils import escape as xml_escape
import xml.etree.ElementTree as ET

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
WP_NS = "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"
A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"
PIC_NS = "http://schemas.openxmlformats.org/drawingml/2006/picture"
PR_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
XML_SPACE = "{http://www.w3.org/XML/1998/namespace}space"

ET.register_namespace("w", W_NS)
ET.register_namespace("r", R_NS)
ET.register_namespace("wp", WP_NS)
ET.register_namespace("a", A_NS)
ET.register_namespace("pic", PIC_NS)


def wq(tag: str) -> str:
    return f"{{{W_NS}}}{tag}"


def sub(parent: ET.Element, tag: str, **attrs: str | int) -> ET.Element:
    el = ET.SubElement(parent, wq(tag))
    for k, v in attrs.items():
        el.set(wq(k), str(v))
    return el


def extract_segment(source: str, name: str) -> str:
    start_tag = f"<!-- resume-{name}:start -->"
    end_tag = f"<!-- resume-{name}:end -->"
    if start_tag not in source or end_tag not in source:
        raise ValueError(f"Missing required Markdown segment markers: {start_tag} ... {end_tag}")
    return source.split(start_tag, 1)[1].split(end_tag, 1)[0].strip()


def parse_header_lines(raw_header: str) -> tuple[dict[str, str], list[tuple[str, str]]]:
    mapping: dict[str, str] = {}
    ordered: list[tuple[str, str]] = []
    for line in raw_header.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        sep = "：" if "：" in line else (":" if ":" in line else None)
        if not sep:
            raise ValueError(f"Header line must use '字段：值' format: {line}")
        k, v = line.split(sep, 1)
        key, val = k.strip(), v.strip()
        mapping[key] = val
        ordered.append((key, val))
    if "姓名" not in mapping:
        raise ValueError("Header segment must contain '姓名：...'")
    return mapping, ordered


def read_image_dimensions(data: bytes) -> tuple[int, int, str]:
    """Return (width_px, height_px, ext) for PNG or JPEG using pure stdlib."""
    if data.startswith(b"\x89PNG\r\n\x1a\n") and len(data) >= 24:
        width, height = struct.unpack(">II", data[16:24])
        return width, height, "png"
    if data.startswith(b"\xff\xd8"):
        idx = 2
        size = len(data)
        while idx < size - 9:
            if data[idx] != 0xFF:
                idx += 1
                continue
            marker = data[idx + 1]
            idx += 2
            if marker in (0xD8, 0xD9) or (0xD0 <= marker <= 0xD7):
                continue
            seg_len = struct.unpack(">H", data[idx:idx + 2])[0]
            if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                height, width = struct.unpack(">HH", data[idx + 3:idx + 7])
                return width, height, "jpeg"
            idx += seg_len
    raise ValueError("Unsupported photo format; please use a standard PNG or JPG/JPEG image.")


def prepare_photo_bytes(photo_path: Path) -> tuple[bytes, int, int, str]:
    raw = photo_path.read_bytes()
    # Optional compression via Pillow when available and file is large (>250 KB)
    if len(raw) > 250 * 1024:
        try:
            from PIL import Image  # type: ignore

            with Image.open(io.BytesIO(raw)) as img:
                rgb = img.convert("RGB")
                rgb.thumbnail((480, 640))
                buf = io.BytesIO()
                rgb.save(buf, format="JPEG", quality=88, optimize=True)
                raw = buf.getvalue()
        except Exception:
            pass
    w_px, h_px, fmt = read_image_dimensions(raw)
    return raw, w_px, h_px, fmt


def fit_photo_emu(w_px: int, h_px: int, max_w_emu: int, max_h_emu: int) -> tuple[int, int]:
    if w_px <= 0 or h_px <= 0:
        return max_w_emu, max_h_emu
    scale = min(max_w_emu / w_px, max_h_emu / h_px)
    return max(1, round(w_px * scale)), max(1, round(h_px * scale))


def add_run(
    parent: ET.Element,
    text: str,
    size_pt: float,
    *,
    bold: bool = False,
    color: str = "111111",
    font: dict[str, str] | None = None,
    underline: str | None = None,
) -> ET.Element:
    font = font or {"latin": "Arial", "eastAsia": "微软雅黑"}
    r = sub(parent, "r")
    rpr = sub(r, "rPr")
    sub(
        rpr,
        "rFonts",
        ascii=font["latin"],
        hAnsi=font["latin"],
        cs=font["latin"],
        eastAsia=font["eastAsia"],
    )
    if bold:
        sub(rpr, "b")
        sub(rpr, "bCs")
    if color:
        sub(rpr, "color", val=color)
    half_pt = round(size_pt * 2)
    sub(rpr, "sz", val=half_pt)
    sub(rpr, "szCs", val=half_pt)
    if underline is not None:
        sub(rpr, "u", val=underline)
    sub(rpr, "lang", val="en-US", eastAsia="zh-CN")
    t = sub(r, "t")
    t.set(XML_SPACE, "preserve")
    t.text = text
    return r


TOKEN_RE = re.compile(r"(\*\*.*?\*\*|\[[^\]]+\]\(https?://[^)]+\))")
LINK_RE = re.compile(r"^\[([^\]]+)\]\((https?://[^)]+)\)$")


def add_inline_markdown(
    p: ET.Element,
    text: str,
    size_pt: float,
    *,
    color: str = "111111",
    font: dict[str, str] | None = None,
    link_resolver=None,
    link_bold: bool = False,
    link_color: str | None = None,
) -> None:
    for token in TOKEN_RE.split(text):
        if not token:
            continue
        m = LINK_RE.match(token)
        if m:
            if link_resolver is None:
                raise ValueError(f"Hyperlink requires resolver: {token}")
            rid = link_resolver(m.group(2))
            hl = sub(p, "hyperlink")
            hl.set(f"{{{R_NS}}}id", rid)
            hl.set(wq("history"), "1")
            add_run(
                hl,
                m.group(1),
                size_pt,
                bold=link_bold,
                color=link_color or color,
                font=font,
                underline="none",
            )
        elif token.startswith("**") and token.endswith("**") and len(token) >= 4:
            add_run(p, token[2:-2], size_pt, bold=True, color=color, font=font)
        else:
            add_run(p, token, size_pt, bold=False, color=color, font=font)


def build_photo_drawing(rid: str, cx: int, cy: int) -> ET.Element:
    r = ET.Element(wq("r"))
    drawing = ET.SubElement(r, wq("drawing"))
    inline = ET.SubElement(
        drawing,
        f"{{{WP_NS}}}inline",
        distT="0",
        distB="0",
        distL="0",
        distR="0",
    )
    ET.SubElement(inline, f"{{{WP_NS}}}extent", cx=str(cx), cy=str(cy))
    ET.SubElement(inline, f"{{{WP_NS}}}effectExtent", l="0", t="0", r="0", b="0")
    ET.SubElement(inline, f"{{{WP_NS}}}docPr", id="1", name="ResumePhoto")
    c_nv = ET.SubElement(inline, f"{{{WP_NS}}}cNvGraphicFramePr")
    ET.SubElement(c_nv, f"{{{A_NS}}}graphicFrameLocks", noChangeAspect="1")
    graphic = ET.SubElement(inline, f"{{{A_NS}}}graphic")
    gdata = ET.SubElement(graphic, f"{{{A_NS}}}graphicData", uri=PIC_NS)
    pic = ET.SubElement(gdata, f"{{{PIC_NS}}}pic")
    nv_pic = ET.SubElement(pic, f"{{{PIC_NS}}}nvPicPr")
    ET.SubElement(nv_pic, f"{{{PIC_NS}}}cNvPr", id="1", name="photo")
    ET.SubElement(nv_pic, f"{{{PIC_NS}}}cNvPicPr")
    blip_fill = ET.SubElement(pic, f"{{{PIC_NS}}}blipFill")
    blip = ET.SubElement(blip_fill, f"{{{A_NS}}}blip")
    blip.set(f"{{{R_NS}}}embed", rid)
    stretch = ET.SubElement(blip_fill, f"{{{A_NS}}}stretch")
    ET.SubElement(stretch, f"{{{A_NS}}}fillRect")
    sp_pr = ET.SubElement(pic, f"{{{PIC_NS}}}spPr")
    xfrm = ET.SubElement(sp_pr, f"{{{A_NS}}}xfrm")
    ET.SubElement(xfrm, f"{{{A_NS}}}off", x="0", y="0")
    ET.SubElement(xfrm, f"{{{A_NS}}}ext", cx=str(cx), cy=str(cy))
    prst = ET.SubElement(sp_pr, f"{{{A_NS}}}prstGeom", prst="rect")
    ET.SubElement(prst, f"{{{A_NS}}}avLst")
    return r


def set_nil_table_borders(tbl_pr: ET.Element) -> None:
    borders = sub(tbl_pr, "tblBorders")
    for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
        sub(borders, side, val="nil")


def set_cell_margins(tc_pr: ET.Element, top: int, left: int, bottom: int, right: int) -> None:
    mar = sub(tc_pr, "tcMar")
    sub(mar, "top", w=top, type="dxa")
    sub(mar, "left", w=left, type="dxa")
    sub(mar, "bottom", w=bottom, type="dxa")
    sub(mar, "right", w=right, type="dxa")


def make_body_paragraph(
    role: str,
    text: str,
    theme: dict,
    link_resolver,
) -> ET.Element:
    p = ET.Element(wq("p"))
    ppr = sub(p, "pPr")
    spec = theme["roles"][role]
    fonts = theme["fonts"]

    # Strict ECMA-376 CT_PPrBase sequence:
    # pStyle -> keepNext -> keepLines -> numPr -> pBdr -> tabs -> spacing -> ind -> contextualSpacing -> jc
    if role == "bullet":
        sub(ppr, "pStyle", val="ListBullet")

    if role in {"section", "entry"}:
        sub(ppr, "keepNext")
    sub(ppr, "keepLines")

    if role == "bullet":
        num_pr = sub(ppr, "numPr")
        sub(num_pr, "ilvl", val="0")
        sub(num_pr, "numId", val="1")

    if role == "section" and spec.get("bottom_border_sz"):
        pbdr = sub(ppr, "pBdr")
        sub(
            pbdr,
            "bottom",
            val="single",
            sz=spec["bottom_border_sz"],
            space="2",
            color=spec.get("bottom_border_color", "111111"),
        )

    if role == "skill" and " || " in text:
        tabs = sub(ppr, "tabs")
        for pos in theme.get("skill_tab_stops", [2700, 5400, 8100]):
            sub(tabs, "tab", val="left", pos=pos)

    sub(
        ppr,
        "spacing",
        before=spec.get("before", 0),
        after=spec.get("after", 0),
        line=spec.get("line", 240),
        lineRule="auto",
    )

    if role == "bullet":
        sub(
            ppr,
            "ind",
            left=spec.get("indent_left_dxa", 230),
            hanging=spec.get("indent_hanging_dxa", 158),
        )

    sub(ppr, "contextualSpacing", val="0")

    color = spec.get("color", "111111")
    if role == "section":
        add_run(p, text, spec["size"], bold=spec.get("bold", True), color=color, font=fonts["section"])
    elif role == "entry":
        if " | " in text:
            title, meta = text.split(" | ", 1)
        else:
            title, meta = text, ""
        add_run(p, title.strip(), spec["size"], bold=spec.get("bold", True), color=color, font=fonts["entry"])
        if meta.strip():
            meta_color = spec.get("meta_color", "666666")
            add_inline_markdown(
                p,
                "  |  " + meta.strip(),
                spec.get("meta_size", 9.5),
                color=meta_color,
                font=fonts["meta"],
                link_resolver=link_resolver,
                link_bold=True,
                link_color=meta_color,
            )
    elif role == "skill" and " || " in text:
        for idx, group in enumerate(text.split(" || ")):
            if idx > 0:
                r_tab = sub(p, "r")
                sub(r_tab, "tab")
            add_inline_markdown(
                p,
                group.strip(),
                spec["size"],
                color=color,
                font=fonts["skill"],
                link_resolver=link_resolver,
            )
    else:
        font_key = "bullet" if role == "bullet" else "skill"
        add_inline_markdown(
            p,
            text,
            spec["size"],
            color=color,
            font=fonts[font_key],
            link_resolver=link_resolver,
        )
    return p


def xml_bytes(elem: ET.Element) -> bytes:
    return ET.tostring(elem, encoding="utf-8", xml_declaration=True)


def build_styles_xml(theme: dict) -> bytes:
    base_font = theme["fonts"]["bullet"]
    root = ET.Element(wq("styles"))
    doc_defaults = sub(root, "docDefaults")
    rpr_def = sub(sub(doc_defaults, "rPrDefault"), "rPr")
    sub(
        rpr_def,
        "rFonts",
        ascii=base_font["latin"],
        hAnsi=base_font["latin"],
        cs=base_font["latin"],
        eastAsia=base_font["eastAsia"],
    )
    sub(rpr_def, "sz", val="22")
    sub(rpr_def, "szCs", val="22")
    sub(rpr_def, "lang", val="en-US", eastAsia="zh-CN")

    normal = sub(root, "style", type="paragraph", default="1", styleId="Normal")
    sub(normal, "name", val="Normal")
    sub(normal, "qFormat")

    bullet_style = sub(root, "style", type="paragraph", styleId="ListBullet")
    sub(bullet_style, "name", val="List Bullet")
    sub(bullet_style, "basedOn", val="Normal")
    b_ppr = sub(bullet_style, "pPr")
    b_num = sub(b_ppr, "numPr")
    sub(b_num, "numId", val="1")
    sub(b_ppr, "contextualSpacing", val="0")
    return xml_bytes(root)


def build_numbering_xml(theme: dict) -> bytes:
    b_spec = theme["roles"]["bullet"]
    left = b_spec.get("indent_left_dxa", 230)
    hanging = b_spec.get("indent_hanging_dxa", 158)
    root = ET.Element(wq("numbering"))
    abs_num = sub(root, "abstractNum", abstractNumId="0")
    sub(abs_num, "multiLevelType", val="singleLevel")
    lvl = sub(abs_num, "lvl", ilvl="0")
    sub(lvl, "start", val="1")
    sub(lvl, "numFmt", val="bullet")
    sub(lvl, "lvlText", val="•")
    sub(lvl, "lvlJc", val="left")
    ppr = sub(lvl, "pPr")
    sub(ppr, "ind", left=left, hanging=hanging)
    rpr = sub(lvl, "rPr")
    sub(rpr, "rFonts", ascii="Arial", hAnsi="Arial", eastAsia="微软雅黑", hint="default")
    num = sub(root, "num", numId="1")
    sub(num, "abstractNumId", val="0")
    return xml_bytes(root)


def build_font_table_xml(theme: dict) -> bytes:
    root = ET.Element(wq("fonts"))
    seen: set[str] = set()
    for f in theme["fonts"].values():
        for name in (f["latin"], f["eastAsia"]):
            if name not in seen:
                seen.add(name)
                sub(root, "font", name=name)
    return xml_bytes(root)


def build_settings_xml() -> bytes:
    root = ET.Element(wq("settings"))
    sub(root, "defaultTabStop", val="720")
    sub(root, "characterSpacingControl", val="doNotCompress")
    compat = sub(root, "compat")
    sub(compat, "useFELayout")
    sub(compat, "compatSetting", name="compatibilityMode", uri="http://schemas.microsoft.com/office/word", val="15")
    return xml_bytes(root)


def build_core_props_xml(author: str, title: str, subject: str) -> bytes:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    xml_str = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<cp:coreProperties '
        'xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/" '
        'xmlns:dcterms="http://purl.org/dc/terms/" '
        'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
        f"<dc:title>{xml_escape(title)}</dc:title>"
        f"<dc:subject>{xml_escape(subject)}</dc:subject>"
        f"<dc:creator>{xml_escape(author)}</dc:creator>"
        f"<cp:lastModifiedBy>{xml_escape(author)}</cp:lastModifiedBy>"
        "<cp:revision>1</cp:revision>"
        f'<dcterms:created xsi:type="dcterms:W3CDTF">{now}</dcterms:created>'
        f'<dcterms:modified xsi:type="dcterms:W3CDTF">{now}</dcterms:modified>'
        "</cp:coreProperties>"
    )
    return xml_str.encode("utf-8")


def build_app_props_xml() -> bytes:
    xml_str = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties">'
        "<Application>get-offer.skill</Application>"
        "</Properties>"
    )
    return xml_str.encode("utf-8")


def build_relationships_xml(entries: list[tuple[str, str, str, str | None]]) -> bytes:
    parts = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n',
        f'<Relationships xmlns="{PR_NS}">',
    ]
    for rid, rtype, target, tmode in entries:
        mode_attr = f' TargetMode="{xml_escape(tmode)}"' if tmode else ""
        parts.append(
            f'<Relationship Id="{xml_escape(rid)}" Type="{xml_escape(rtype)}" '
            f'Target="{xml_escape(target)}"{mode_attr}/>'
        )
    parts.append("</Relationships>")
    return "".join(parts).encode("utf-8")


def build_content_types_xml(photo_fmt: str | None) -> bytes:
    parts = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n',
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">',
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>',
        '<Default Extension="xml" ContentType="application/xml"/>',
    ]
    if photo_fmt == "png":
        parts.append('<Default Extension="png" ContentType="image/png"/>')
    elif photo_fmt:
        parts.append('<Default Extension="jpg" ContentType="image/jpeg"/>')

    overrides = [
        ("/word/document.xml", "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"),
        ("/word/styles.xml", "application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"),
        ("/word/numbering.xml", "application/vnd.openxmlformats-officedocument.wordprocessingml.numbering+xml"),
        ("/word/settings.xml", "application/vnd.openxmlformats-officedocument.wordprocessingml.settings+xml"),
        ("/word/fontTable.xml", "application/vnd.openxmlformats-officedocument.wordprocessingml.fontTable+xml"),
        ("/docProps/core.xml", "application/vnd.openxmlformats-package.core-properties+xml"),
        ("/docProps/app.xml", "application/vnd.openxmlformats-officedocument.extended-properties+xml"),
    ]
    for part_name, ctype in overrides:
        parts.append(f'<Override PartName="{part_name}" ContentType="{ctype}"/>')
    parts.append("</Types>")
    return "".join(parts).encode("utf-8")


def estimate_visual_lines(header_rows: int, body_lines: list[tuple[str, str]], has_photo: bool) -> int:
    """Rough deterministic line-budget estimator for single-page A4 warning."""
    lines = max(4 if has_photo else 2, 1 + header_rows)
    for role, val in body_lines:
        plain = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", val).replace("**", "")
        if role == "section":
            lines += 2
        elif role == "entry":
            lines += 1
        else:
            # ~46 CJK chars per single-column A4 11pt line
            lines += max(1, math.ceil(len(plain) / 45))
    return lines


def build_resume_docx(
    content_path: Path,
    theme_path: Path,
    output_path: Path,
    *,
    photo_override: Path | None = None,
    mode: str = "compact",
) -> dict:
    theme = json.loads(theme_path.read_text(encoding="utf-8"))
    raw_md = content_path.read_text(encoding="utf-8")
    header_map, header_ordered = parse_header_lines(extract_segment(raw_md, "header"))
    raw_body = extract_segment(raw_md, "body")

    # Resolve optional photo (CLI override > header '照片' key)
    photo_path: Path | None = photo_override
    if photo_path is None and header_map.get("照片"):
        candidate = Path(header_map["照片"])
        if not candidate.is_absolute():
            candidate = (content_path.parent / candidate).resolve()
        photo_path = candidate

    doc_rel_entries: list[tuple[str, str, str, str | None]] = [
        ("rIdStyles", f"{R_NS}/styles", "styles.xml", None),
        ("rIdNumbering", f"{R_NS}/numbering", "numbering.xml", None),
        ("rIdSettings", f"{R_NS}/settings", "settings.xml", None),
        ("rIdFontTable", f"{R_NS}/fontTable", "fontTable.xml", None),
    ]

    hyperlinks: dict[str, str] = {}

    def resolve_link(url: str) -> str:
        for rid, existing_url in hyperlinks.items():
            if existing_url == url:
                return rid
        rid = f"rIdLink{len(hyperlinks) + 1}"
        hyperlinks[rid] = url
        doc_rel_entries.append((rid, f"{R_NS}/hyperlink", url, "External"))
        return rid

    photo_media: tuple[str, bytes, str] | None = None
    photo_emu: tuple[int, int] | None = None
    h_cfg = theme["header"]
    if photo_path is not None:
        if not photo_path.exists():
            raise FileNotFoundError(f"Configured resume photo not found: {photo_path}")
        img_bytes, w_px, h_px, img_fmt = prepare_photo_bytes(photo_path)
        ext = "png" if img_fmt == "png" else "jpg"
        media_name = f"media/photo.{ext}"
        photo_media = (media_name, img_bytes, img_fmt)
        photo_emu = fit_photo_emu(
            w_px,
            h_px,
            h_cfg.get("photo_max_width_emu", 868680),
            h_cfg.get("photo_max_height_emu", 1158240),
        )
        doc_rel_entries.append(("rIdPhoto", f"{R_NS}/image", media_name, None))

    doc_root = ET.Element(wq("document"))
    body = sub(doc_root, "body")

    page_cfg = theme["page"]
    content_width = page_cfg["width_dxa"] - page_cfg["margin_left_dxa"] - page_cfg["margin_right_dxa"]
    photo_cell_w = h_cfg["photo_cell_width_dxa"] if photo_media else 0
    left_cell_w = content_width - photo_cell_w

    # 1. Header outer table (1 row, 1 or 2 cells)
    outer_tbl = sub(body, "tbl")
    outer_pr = sub(outer_tbl, "tblPr")
    sub(outer_pr, "tblW", w=content_width, type="dxa")
    set_nil_table_borders(outer_pr)
    sub(outer_pr, "tblLayout", type="fixed")
    outer_grid = sub(outer_tbl, "tblGrid")
    sub(outer_grid, "gridCol", w=left_cell_w)
    if photo_media:
        sub(outer_grid, "gridCol", w=photo_cell_w)

    outer_tr = sub(outer_tbl, "tr")
    left_tc = sub(outer_tr, "tc")
    left_tc_pr = sub(left_tc, "tcPr")
    sub(left_tc_pr, "tcW", w=left_cell_w, type="dxa")
    set_cell_margins(left_tc_pr, 0, 0, 0, 90 if photo_media else 0)

    # Title paragraph: Name + Identity
    fonts = theme["fonts"]
    p_title = sub(left_tc, "p")
    p_title_pr = sub(p_title, "pPr")
    sub(p_title_pr, "spacing", before=0, after=36, line=240, lineRule="auto")
    add_run(
        p_title,
        header_map["姓名"],
        h_cfg.get("name_size_pt", 22.0),
        bold=h_cfg.get("name_bold", False),
        color=h_cfg.get("value_color", "111111"),
        font=fonts["title"],
    )
    if header_map.get("身份"):
        add_run(
            p_title,
            "  " + header_map["身份"],
            h_cfg.get("identity_size_pt", 10.5),
            bold=h_cfg.get("identity_bold", False),
            color=h_cfg.get("value_color", "111111"),
            font=fonts["title"],
        )

    skip_keys = {"姓名", "身份", "照片", "网申教育栏"}
    full_width_keys = set(h_cfg.get("full_width_keys", ["教育"]))
    grid_attrs = [(k, v) for k, v in header_ordered if k not in skip_keys and k not in full_width_keys]
    full_attrs = [(k, v) for k, v in header_ordered if k in full_width_keys]

    attr_cols = max(1, int(h_cfg.get("attribute_columns", 2)))
    if grid_attrs:
        inner_w = left_cell_w - (90 if photo_media else 0)
        col_w = inner_w // attr_cols
        inner_tbl = sub(left_tc, "tbl")
        inner_pr = sub(inner_tbl, "tblPr")
        sub(inner_pr, "tblW", w=col_w * attr_cols, type="dxa")
        set_nil_table_borders(inner_pr)
        sub(inner_pr, "tblLayout", type="fixed")
        inner_grid = sub(inner_tbl, "tblGrid")
        for _ in range(attr_cols):
            sub(inner_grid, "gridCol", w=col_w)

        for row_start in range(0, len(grid_attrs), attr_cols):
            row_slice = grid_attrs[row_start:row_start + attr_cols]
            tr = sub(inner_tbl, "tr")
            for col_idx in range(attr_cols):
                tc = sub(tr, "tc")
                tc_pr = sub(tc, "tcPr")
                sub(tc_pr, "tcW", w=col_w, type="dxa")
                set_cell_margins(tc_pr, 16, 0, 16, 48)
                p_attr = sub(tc, "p")
                p_attr_pr = sub(p_attr, "pPr")
                sub(p_attr_pr, "spacing", before=0, after=0, line=220, lineRule="auto")
                if col_idx < len(row_slice):
                    k, v = row_slice[col_idx]
                    add_run(
                        p_attr,
                        f"{k}：",
                        h_cfg.get("attr_size_pt", 10.0),
                        bold=False,
                        color=h_cfg.get("label_color", "666666"),
                        font=fonts["header_label"],
                    )
                    add_inline_markdown(
                        p_attr,
                        v,
                        h_cfg.get("attr_size_pt", 10.0),
                        color=h_cfg.get("value_color", "111111"),
                        font=fonts["header"],
                        link_resolver=resolve_link,
                    )

    # Note: OpenXML requires a table cell to end with a w:p if its last child is a nested w:tbl
    if full_attrs:
        for k, v in full_attrs:
            p_fw = sub(left_tc, "p")
            p_fw_pr = sub(p_fw, "pPr")
            sub(p_fw_pr, "spacing", before=20, after=0, line=220, lineRule="auto")
            add_run(
                p_fw,
                f"{k}：",
                h_cfg.get("full_width_size_pt", 9.5),
                bold=False,
                color=h_cfg.get("label_color", "666666"),
                font=fonts["header_label"],
            )
            add_inline_markdown(
                p_fw,
                v,
                h_cfg.get("full_width_size_pt", 9.5),
                color=h_cfg.get("value_color", "111111"),
                font=fonts["header"],
                link_resolver=resolve_link,
            )
    elif grid_attrs:
        p_end_tc = sub(left_tc, "p")
        p_end_pr = sub(p_end_tc, "pPr")
        sub(p_end_pr, "spacing", before=0, after=0, line=20, lineRule="exact")

    if photo_media and photo_emu:
        right_tc = sub(outer_tr, "tc")
        right_tc_pr = sub(right_tc, "tcPr")
        sub(right_tc_pr, "tcW", w=photo_cell_w, type="dxa")
        set_cell_margins(right_tc_pr, 0, 0, 0, 0)
        sub(right_tc_pr, "vAlign", val="center")
        p_photo = sub(right_tc, "p")
        p_photo_pr = sub(p_photo, "pPr")
        # spacing MUST precede jc in ECMA-376 CT_PPrBase
        sub(p_photo_pr, "spacing", before=0, after=0)
        sub(p_photo_pr, "jc", val="right")
        p_photo.append(build_photo_drawing("rIdPhoto", photo_emu[0], photo_emu[1]))

    # 2. Header bottom divider
    p_div = sub(body, "p")
    p_div_pr = sub(p_div, "pPr")
    div_bdr = sub(p_div_pr, "pBdr")
    sub(
        div_bdr,
        "bottom",
        val="single",
        sz=h_cfg.get("divider_border_sz", 9),
        space="2",
        color=h_cfg.get("divider_color", "111111"),
    )
    sub(p_div_pr, "spacing", before=0, after=h_cfg.get("divider_after_dxa", 48), line=40, lineRule="exact")

    # 3. Parse body lines & optional ATS-friendly education section injection
    parsed_body: list[tuple[str, str]] = []
    has_edu_section = "## 教育经历" in raw_body or "## 教育背景" in raw_body
    if mode == "ats" and not has_edu_section:
        ats_edu = header_map.get("网申教育栏")
        if not ats_edu and header_map.get("学校"):
            ats_edu = f"{header_map['学校']} | {header_map.get('身份', '')}".strip(" |")
        if ats_edu:
            parsed_body.append(("section", "教育经历"))
            parsed_body.append(("entry", ats_edu))
            if header_map.get("排名"):
                parsed_body.append(("bullet", f"**学业成绩：**{header_map['排名']}"))

    for raw_line in raw_body.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("### "):
            parsed_body.append(("entry", line[4:].strip()))
        elif line.startswith("## "):
            parsed_body.append(("section", line[3:].strip()))
        elif line.startswith("- "):
            parsed_body.append(("bullet", line[2:].strip()))
        else:
            parsed_body.append(("skill", line))

    for role, val in parsed_body:
        body.append(make_body_paragraph(role, val, theme, resolve_link))

    # 4. Page section properties
    sect_pr = sub(body, "sectPr")
    sub(sect_pr, "pgSz", w=page_cfg["width_dxa"], h=page_cfg["height_dxa"])
    sub(
        sect_pr,
        "pgMar",
        top=page_cfg["margin_top_dxa"],
        right=page_cfg["margin_right_dxa"],
        bottom=page_cfg["margin_bottom_dxa"],
        left=page_cfg["margin_left_dxa"],
        header="288",
        footer="288",
        gutter="0",
    )

    # 5. Package OpenXML .docx archive
    pkg_rel_entries: list[tuple[str, str, str, str | None]] = [
        ("rIdDoc", f"{R_NS}/officeDocument", "word/document.xml", None),
        ("rIdCore", "http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties", "docProps/core.xml", None),
        ("rIdApp", f"{R_NS}/extended-properties", "docProps/app.xml", None),
    ]

    doc_title = f"{header_map['姓名']} 个人简历".strip()
    doc_subject = header_map.get("身份", "个人简历")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output_path, "w", zipfile.ZIP_DEFLATED) as zout:
        zout.writestr("[Content_Types].xml", build_content_types_xml(photo_media[2] if photo_media else None))
        zout.writestr("_rels/.rels", build_relationships_xml(pkg_rel_entries))
        zout.writestr("docProps/core.xml", build_core_props_xml(header_map["姓名"], doc_title, doc_subject))
        zout.writestr("docProps/app.xml", build_app_props_xml())
        zout.writestr("word/document.xml", xml_bytes(doc_root))
        zout.writestr("word/_rels/document.xml.rels", build_relationships_xml(doc_rel_entries))
        zout.writestr("word/styles.xml", build_styles_xml(theme))
        zout.writestr("word/numbering.xml", build_numbering_xml(theme))
        zout.writestr("word/fontTable.xml", build_font_table_xml(theme))
        zout.writestr("word/settings.xml", build_settings_xml())
        if photo_media:
            zout.writestr(f"word/{photo_media[0]}", photo_media[1])

    header_rows = math.ceil(len(grid_attrs) / attr_cols) if grid_attrs else 0
    est_lines = estimate_visual_lines(header_rows, parsed_body, bool(photo_media))
    density_hint = "ok"
    if est_lines > 46:
        density_hint = "likely_overflow_1_page"
    elif est_lines < 26:
        density_hint = "sparse_underfilled_1_page"

    return {
        "output": str(output_path),
        "theme": theme.get("name", str(theme_path.name)),
        "mode": mode,
        "has_photo": bool(photo_media),
        "hyperlink_count": len(hyperlinks),
        "section_count": sum(1 for r, _ in parsed_body if r == "section"),
        "estimated_visual_lines": est_lines,
        "one_page_density_hint": density_hint,
    }


def main() -> int:
    repo_root = Path(__file__).resolve().parent.parent
    default_theme = repo_root / "templates" / "themes" / "default-zh-single.json"

    parser = argparse.ArgumentParser(description="Build editable single-column Chinese resume DOCX from Markdown.")
    parser.add_argument("--content", type=Path, required=True, help="Markdown file with resume-header/body markers.")
    parser.add_argument("--output", type=Path, required=True, help="Output .docx file path.")
    parser.add_argument("--theme", type=Path, default=default_theme, help="Theme JSON configuration path.")
    parser.add_argument("--photo", type=Path, default=None, help="Optional ID photo path override (PNG/JPG).")
    parser.add_argument(
        "--mode",
        choices=["compact", "ats"],
        default="compact",
        help="'compact' keeps header concise; 'ats' ensures a standalone 教育经历 section for web portals.",
    )
    args = parser.parse_args()
    result = build_resume_docx(
        args.content,
        args.theme,
        args.output,
        photo_override=args.photo,
        mode=args.mode,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
