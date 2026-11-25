"""Build the shortened report as editable DOCX and a six-page PDF, offline."""
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr
import json
import re
import zipfile
import xml.etree.ElementTree as ET

import matplotlib
matplotlib.use("Agg")
matplotlib.rcParams["pdf.fonttype"] = 42
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.font_manager import FontProperties, findfont
import numpy as np
from PIL import Image, ImageFont


ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "report.md"
PAGE_W, PAGE_H = 595.276, 841.89
MARGIN = 54
TEXT_W = PAGE_W - 2 * MARGIN
FIGURE_W = 430
W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
REL = "http://schemas.openxmlformats.org/package/2006/relationships"
FONT = findfont("Liberation Sans")
BOLD = findfont(FontProperties(family="Liberation Sans", weight="bold"))
ITALIC = findfont(FontProperties(family="Liberation Sans", style="italic"))
STYLES = {
    "Title": (20, 24, 0, 12, BOLD, "194D78"),
    "Subtitle": (12, 15, 0, 14, FONT, "526170"),
    "Meta": (11, 14, 0, 4, FONT, "202B35"),
    "Heading1": (14, 17, 9, 7, BOLD, "194D78"),
    "Heading2": (11.5, 14, 8, 5, BOLD, "147D80"),
    "Normal": (11, 14, 0, 7, FONT, "202B35"),
    "Bullet": (11, 14, 0, 4, FONT, "202B35"),
    "Caption": (9, 11, 0, 9, ITALIC, "526170"),
    "Reference": (9.5, 12, 0, 5, FONT, "202B35"),
}


def plain(text):
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    return text.replace("**", "").replace("`", "").strip("*")


def parse():
    blocks = SOURCE.read_text().split("<!-- page-break -->")
    assert len(blocks) == 6
    pages = []
    for index, block in enumerate(blocks):
        items = []
        for line in block.splitlines():
            line = line.strip()
            if not line:
                continue
            image = re.fullmatch(r"!\[([^\]]*)\]\(([^)]+)\)", line)
            if image:
                items.append(("Image", image[2], image[1]))
                continue
            if index == 0 and not items:
                kind = "Title"
                line = line.removeprefix("# ")
            elif line.startswith("### "):
                kind, line = "Subtitle", line[4:]
            elif line.startswith("## "):
                kind, line = "Heading2", line[3:]
            elif line.startswith("# "):
                kind, line = "Heading1", line[2:]
            elif line.startswith("**"):
                kind = "Meta"
            elif line.startswith("- "):
                kind, line = "Bullet", line[2:]
            elif line.startswith("*Figure "):
                kind, line = "Caption", line.strip("*")
            elif re.match(r"^\d+\. \[", line):
                kind = "Reference"
            else:
                kind = "Normal"
            items.append((kind, line, ""))
        pages.append(items)
    return pages


def wrapped(text, width, font, size):
    metrics = ImageFont.truetype(font, round(size * 4))
    lines, line = [], ""
    for word in text.split():
        trial = f"{line} {word}".strip()
        if line and metrics.getlength(trial) / 4 > width:
            lines.append(line)
            line = word
        else:
            line = trial
    if line:
        lines.append(line)
    return lines


def pdf(pages):
    path = ROOT / "RoboAI_XRF_Project_Report.pdf"
    positions = []
    with PdfPages(path, metadata={"Title": "RoboAI XRF Project Report",
                                 "Author": "Min Myat Ngwe and Akshat Gupta"}) as document:
        for number, items in enumerate(pages, start=1):
            figure = plt.figure(figsize=(PAGE_W / 72, PAGE_H / 72))
            ax = figure.add_axes([0, 0, 1, 1])
            ax.set(xlim=(0, PAGE_W), ylim=(PAGE_H, 0))
            ax.axis("off")
            y = MARGIN
            for kind, text, description in items:
                if kind == "Image":
                    with Image.open(ROOT / text) as picture:
                        height = FIGURE_W * picture.height / picture.width
                        x = (PAGE_W - FIGURE_W) / 2
                        ax.imshow(np.asarray(picture), extent=(x, x + FIGURE_W, y + height, y),
                                  aspect="auto")
                    y += height + 6
                    continue
                size, leading, before, after, font, color = STYLES[kind]
                y += before
                indent = 12 if kind == "Bullet" else 0
                content = plain(text)
                if kind == "Bullet":
                    ax.text(MARGIN, y, "•", va="top", fontsize=size, color="#" + color,
                            fontproperties=FontProperties(fname=font))
                lines = wrapped(content, TEXT_W - indent, font, size)
                for line in lines:
                    ax.text(MARGIN + indent, y, line, va="top", fontsize=size,
                            color="#" + color, fontproperties=FontProperties(fname=font))
                    y += leading
                y += after
            assert y < PAGE_H - MARGIN - 18, f"Page {number} overflowed: bottom={y:.1f}"
            positions.append(round(y, 1))
            ax.plot([MARGIN, PAGE_W - MARGIN], [PAGE_H - 43, PAGE_H - 43],
                    color="#D1DAE0", linewidth=0.6)
            for x, label, alignment in ((MARGIN, "RoboAI Academy | XRF simulation project", "left"),
                                        (PAGE_W - MARGIN, f"{number} / 6", "right")):
                ax.text(x, PAGE_H - 33, label, ha=alignment, va="top", fontsize=8,
                        color="#526170", fontproperties=FontProperties(fname=FONT))
            document.savefig(figure)
            plt.close(figure)
    return positions


def docx(pages):
    media, relationships = [], []

    def run(text, properties=""):
        return ("<w:r>" + ("<w:rPr>" + properties + "</w:rPr>" if properties else "")
                + '<w:t xml:space="preserve">' + escape(text) + "</w:t></w:r>")

    def inline(text):
        parts = []
        tokens = re.split(r"(\[[^\]]+\]\([^)]+\)|\*\*[^*]+\*\*|`[^`]+`)", text)
        for token in tokens:
            link = re.fullmatch(r"\[([^\]]+)\]\(([^)]+)\)", token)
            if link:
                rid = "rIdLink" + str(len(relationships) + 1)
                relationships.append((rid, R + "/hyperlink", link[2], True))
                parts.append(f'<w:hyperlink r:id="{rid}">' +
                             run(link[1], '<w:color w:val="194D78"/><w:u w:val="single"/>') +
                             "</w:hyperlink>")
            elif token.startswith("**") and token.endswith("**"):
                parts.append(run(token[2:-2], "<w:b/>"))
            elif token.startswith("`") and token.endswith("`"):
                parts.append(run(token[1:-1]))
            else:
                parts.append(run(token))
        return "".join(parts)

    body = []
    for page_index, items in enumerate(pages):
        for item_index, (kind, text, description) in enumerate(items):
            break_before = "<w:pageBreakBefore/>" if page_index and item_index == 0 else ""
            if kind == "Image":
                name = f"figure_{len(media) + 1}.png"
                rid = "rIdImage" + str(len(media) + 1)
                with Image.open(ROOT / text) as picture:
                    height = FIGURE_W * picture.height / picture.width
                cx, cy = round(FIGURE_W * 12700), round(height * 12700)
                media.append((name, ROOT / text))
                relationships.append((rid, R + "/image", "media/" + name, False))
                body.append(f'''<w:p><w:pPr><w:jc w:val="center"/><w:keepNext/><w:spacing w:after="120" w:line="240" w:lineRule="auto"/></w:pPr>
<w:r><w:drawing><wp:inline distT="0" distB="0" distL="0" distR="0"><wp:extent cx="{cx}" cy="{cy}"/>
<wp:docPr id="{len(media)}" name="{name}" descr={quoteattr(description)}/><a:graphic>
<a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture"><pic:pic><pic:nvPicPr>
<pic:cNvPr id="{len(media)}" name="{name}"/><pic:cNvPicPr/></pic:nvPicPr><pic:blipFill>
<a:blip r:embed="{rid}"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill><pic:spPr>
<a:xfrm><a:off x="0" y="0"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom>
</pic:spPr></pic:pic></a:graphicData></a:graphic></wp:inline></w:drawing></w:r></w:p>''')
                continue
            label = "• " + text if kind == "Bullet" else text
            body.append(f'<w:p><w:pPr><w:pStyle w:val="{kind}"/>{break_before}</w:pPr>' +
                        inline(label) + "</w:p>")
    namespaces = (f'xmlns:w="{W}" xmlns:r="{R}" '
                  'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" '
                  'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
                  'xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture"')
    document = f'''<w:document {namespaces}><w:body>{''.join(body)}<w:sectPr>
<w:footerReference w:type="default" r:id="rIdFooter"/><w:pgSz w:w="11906" w:h="16838"/>
<w:pgMar w:top="1080" w:right="1080" w:bottom="1080" w:left="1080" w:footer="400" w:header="400"/>
<w:pgNumType w:start="1"/></w:sectPr></w:body></w:document>'''
    style_parts = [f'<w:styles xmlns:w="{W}"><w:docDefaults><w:rPrDefault><w:rPr>'
                   '<w:rFonts w:ascii="Arial" w:hAnsi="Arial"/><w:lang w:val="en-GB"/>'
                   '</w:rPr></w:rPrDefault></w:docDefaults>']
    for name, (size, leading, before, after, font, color) in STYLES.items():
        keep = "<w:keepNext/><w:keepLines/>" if name in ("Title", "Subtitle", "Heading1", "Heading2") else ""
        outline = ('<w:outlineLvl w:val="0"/>' if name == "Heading1" else
                   '<w:outlineLvl w:val="1"/>' if name == "Heading2" else "")
        bold = "<w:b/>" if font == BOLD else ""
        italic = "<w:i/>" if font == ITALIC else ""
        style_parts.append(f'''<w:style w:type="paragraph" w:styleId="{name}"{(' w:default="1"' if name == 'Normal' else '')}>
<w:name w:val="{name}"/><w:pPr>{keep}{outline}<w:widowControl/>
<w:spacing w:before="{round(before * 20)}" w:after="{round(after * 20)}" w:line="{round(leading * 20)}" w:lineRule="exact"/>
</w:pPr><w:rPr><w:rFonts w:ascii="Arial" w:hAnsi="Arial"/>{bold}{italic}<w:color w:val="{color}"/>
<w:sz w:val="{round(size * 2)}"/></w:rPr></w:style>''')
    styles = "".join(style_parts) + "</w:styles>"
    footer = f'''<w:ftr xmlns:w="{W}"><w:p><w:pPr><w:jc w:val="center"/></w:pPr>
<w:r><w:rPr><w:sz w:val="16"/><w:color w:val="526170"/></w:rPr><w:t>RoboAI Academy | XRF simulation project     </w:t></w:r>
<w:fldSimple w:instr="PAGE"><w:r><w:t>1</w:t></w:r></w:fldSimple><w:r><w:t> / </w:t></w:r>
<w:fldSimple w:instr="NUMPAGES"><w:r><w:t>6</w:t></w:r></w:fldSimple></w:p></w:ftr>'''
    relationships.extend([("rIdStyles", R + "/styles", "styles.xml", False),
                          ("rIdFooter", R + "/footer", "footer1.xml", False)])
    rel_xml = f'<Relationships xmlns="{REL}">' + "".join(
        f'<Relationship Id="{rid}" Type="{kind}" Target={quoteattr(target)}' +
        (' TargetMode="External"' if external else '') + '/>'
        for rid, kind, target, external in relationships) + '</Relationships>'
    defaults = [('rels', 'application/vnd.openxmlformats-package.relationships+xml'),
                ('xml', 'application/xml'), ('png', 'image/png')]
    overrides = [('document.xml', 'document.main'), ('styles.xml', 'styles'), ('footer1.xml', 'footer')]
    types = '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">' + ''.join(
        f'<Default Extension="{extension}" ContentType="{content}"/>' for extension, content in defaults)
    types += ''.join(f'<Override PartName="/word/{name}" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.{content}+xml"/>'
                     for name, content in overrides)
    types += '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>'
    types += '<Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/></Types>'
    core = '''<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>Development and Validation of the RoboAI XRF Simulation Workflow</dc:title><dc:creator>Min Myat Ngwe and Akshat Gupta</dc:creator></cp:coreProperties>'''
    app = '''<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties"><Application>RoboAI Report Builder</Application><Pages>6</Pages></Properties>'''
    package = f'''<Relationships xmlns="{REL}"><Relationship Id="rId1" Type="{R}/officeDocument" Target="word/document.xml"/><Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/><Relationship Id="rId3" Type="{R}/extended-properties" Target="docProps/app.xml"/></Relationships>'''
    files = {'[Content_Types].xml': types, '_rels/.rels': package, 'word/document.xml': document,
             'word/styles.xml': styles, 'word/footer1.xml': footer,
             'word/_rels/document.xml.rels': rel_xml, 'docProps/core.xml': core, 'docProps/app.xml': app}
    target = ROOT / "RoboAI_XRF_Project_Report.docx"
    with zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED) as archive:
        for name, content in files.items():
            ET.fromstring(content)
            archive.writestr(name, '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>' + content)
        for name, path in media:
            archive.write(path, "word/media/" + name)
    with zipfile.ZipFile(target) as archive:
        assert archive.testzip() is None
        tree = ET.fromstring(archive.read('word/document.xml'))
        assert len(list(tree.iter('{' + W + '}pageBreakBefore'))) == 5
        assert len(media) == 3
        text = ' '.join(node.text or '' for node in tree.iter('{' + W + '}t'))
        assert 'This report was prepared from the repository' not in text
        assert text.count('Development and Validation of the RoboAI XRF Simulation Workflow') == 1
        for name in ('Min Myat Ngwe', 'Akshat Gupta', 'Toni Aaltonen', 'Kimmo Viitala'):
            assert name in text


if __name__ == '__main__':
    pages = parse()
    bottoms = pdf(pages)
    docx(pages)
    print(json.dumps({'pages': len(pages), 'words': len(SOURCE.read_text().split()),
                      'page_content_bottom_points': bottoms, 'maximum_content_bottom': PAGE_H - MARGIN - 18,
                      'figures': 3, 'outputs': ['RoboAI_XRF_Project_Report.docx', 'RoboAI_XRF_Project_Report.pdf']}))
