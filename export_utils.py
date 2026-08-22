#!/usr/bin/env python3
"""
türkbrain — export yardımcıları: Excel (.xlsx), PDF ve ZIP paketi üretimi.

Bu dosya generate_report.py'daki parse fonksiyonlarını (parse_stats_file,
pair_rows, asymmetry_pct) yeniden kullanır, aynı gruplama/eşleme mantığı
Excel çıktısında da geçerli olsun diye.

Bağımlılıklar (bir kere kurulması yeterli):
    pip install openpyxl weasyprint
    # weasyprint sistem kütüphaneleri ister (Ubuntu/WSL):
    sudo apt install -y libpango-1.0-0 libpangocairo-1.0-0 libgdk-pixbuf2.0-0 \
        libffi-dev shared-mime-info

nibabel FastSurfer'ın kendi bağımlılığı olduğu için venv'de zaten kurulu olmalı.
"""

import io
import zipfile
import tempfile
from pathlib import Path

from generate_report import parse_stats_file, pair_rows, asymmetry_pct

# aseg'in kaba tüm-serebellum tahminini subkortikal tablodan hariç tutuyoruz
# (generate_report.py ile aynı mantık — CerebNet'in ayrı bölümü var).
CEREBELLUM_ASEG_NAMES = {
    "Left-Cerebellum-White-Matter", "Right-Cerebellum-White-Matter",
    "Left-Cerebellum-Cortex", "Right-Cerebellum-Cortex",
}


def build_xlsx_bytes(stats_dir: Path, sid: str) -> bytes:
    """aseg+DKT / cerebellum / hypothalamus stats dosyalarından bir Excel
    workbook üretir (her yapı grubu ayrı sayfa, ilk sayfa özet ölçümler)."""
    from openpyxl import Workbook
    from openpyxl.styles import Font

    stats_dir = Path(stats_dir)
    wb = Workbook()
    wb.remove(wb.active)

    def add_sheet(name, paired, unit_label="mL", scale=1000.0, decimals=3):
        ws = wb.create_sheet(name[:31])
        ws.append(["Structure", f"Left ({unit_label})", f"Right ({unit_label})",
                    f"Total ({unit_label})", "Asymmetry %"])
        for cell in ws[1]:
            cell.font = Font(bold=True)
        for base, sides in sorted(paired.items()):
            l, r, mid = sides.get("L"), sides.get("R"), sides.get("mid")
            label = base.replace("-", " ").replace("_", " ")
            if l is not None or r is not None:
                asym = asymmetry_pct(l, r)
                ws.append([
                    label,
                    round(l / scale, decimals) if l is not None else None,
                    round(r / scale, decimals) if r is not None else None,
                    round(((l or 0) + (r or 0)) / scale, decimals),
                    round(asym, 2) if asym is not None else None,
                ])
            elif mid is not None:
                ws.append([label, None, None, round(mid / scale, decimals), None])
        widths = (32, 14, 14, 14, 14)
        for col, width in zip("ABCDE", widths):
            ws.column_dimensions[col].width = width
        return ws

    aseg_file = stats_dir / "aseg+DKT.VINN.withCC.stats"
    measures, rows = parse_stats_file(aseg_file)

    ws0 = wb.create_sheet("Summary", 0)
    ws0.append(["Measure", "Value (mL)"])
    for cell in ws0[1]:
        cell.font = Font(bold=True)
    for key, label in [
        ("BrainSeg", "Total Brain Segmentation Volume"),
        ("BrainSegNotVent", "Brain Volume (excl. ventricles)"),
        ("SupraTentorial", "Supratentorial Volume"),
        ("CerebralWhiteMatter", "Total Cerebral White Matter"),
        ("SubCortGray", "Subcortical Grey Matter"),
        ("Mask", "Intracranial Mask Volume"),
    ]:
        m = measures.get(key)
        if m:
            ws0.append([label, round(m["value"] / 1000.0, 3)])
    ws0.column_dimensions["A"].width = 34
    ws0.column_dimensions["B"].width = 16

    subcort_rows = [
        r for r in rows
        if not r["name"].startswith("ctx-") and not r["name"].startswith("CC_")
        and r["name"] not in CEREBELLUM_ASEG_NAMES
    ]
    cortex_rows = [r for r in rows if r["name"].startswith("ctx-")]
    cc_rows = [r for r in rows if r["name"].startswith("CC_")]

    add_sheet("Subcortical", pair_rows(subcort_rows))
    add_sheet("Cortical_DKT", pair_rows(cortex_rows))
    add_sheet("Corpus_Callosum", pair_rows(cc_rows))

    cereb_file = stats_dir / "cerebellum.CerebNet.stats"
    if cereb_file.exists():
        _, cereb_rows = parse_stats_file(cereb_file)
        add_sheet("Cerebellum", pair_rows(cereb_rows))

    hypo_file = stats_dir / "hypothalamus.HypVINN.stats"
    if hypo_file.exists():
        _, hypo_rows = parse_stats_file(hypo_file)
        add_sheet("Hypothalamus", pair_rows(hypo_rows), unit_label="mm3", scale=1.0, decimals=1)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def build_pdf_bytes(html_path: Path) -> bytes:
    """Var olan HTML raporu birebir PDF'e çevirir (weasyprint)."""
    from weasyprint import HTML
    return HTML(filename=str(html_path)).write_pdf()


# ---------------------------------------------------------------------------
# Etiket (label) karşılığı — volBrain'in README.pdf'indeki "Label correspondence"
# tablosuna karşılık gelir. Etiket numaraları .stats dosyasındaki SegId
# sütunundan geliyor — bu, ilgili .nii.gz dosyasındaki voksel değerleriyle
# BİREBİR aynı, çünkü FastSurfer segmentasyonu zaten o SegId'lerle üretiyor.
# ---------------------------------------------------------------------------

SEGMENTATION_FILES = [
    # (stats dosyası, zip içindeki .nii.gz adı, başlık)
    ("aseg+DKT.VINN.withCC.stats", "{sid}_aseg+DKT_segmentation.nii.gz",
     "Subcortical + Cortical (DKT atlas) segmentation"),
    ("cerebellum.CerebNet.stats", "{sid}_cerebellum_CerebNet.nii.gz",
     "Cerebellum lobule segmentation (CerebNet)"),
    ("hypothalamus.HypVINN.stats", "{sid}_hypothalamus_HypVINN.nii.gz",
     "Hypothalamus subunit segmentation (HypVINN)"),
]


def _label_color(i, n):
    """i / n indeksine göre görsel olarak ayırt edilebilir, sabit (deterministik)
    bir RGB renk üretir — resmi FreeSurfer renk paletiyle aynı olması gerekmiyor,
    sadece ITK-SNAP'te etiketleri birbirinden ayırt edebilmek yeterli."""
    import colorsys
    hue = (i * 0.61803398875) % 1.0  # altın oran ile dağıt, komşu etiketler karışmasın
    r, g, b = colorsys.hsv_to_rgb(hue, 0.65, 0.92)
    return int(r * 255), int(g * 255), int(b * 255)


def build_itksnap_label_file(stats_path: Path) -> str:
    """ITK-SNAP'in 'Segmentation > Import Label Descriptions' ile doğrudan
    yükleyebileceği etiket açıklama dosyası üretir — yüklenince 'Label 1,
    Label 2...' yerine gerçek yapı adlarını ve renkleri gösterir."""
    _, rows = parse_stats_file(stats_path)
    rows = sorted(rows, key=lambda r: r["segid"])
    lines = [
        "################################################",
        "# ITK-SnAP Label Description File",
        "# türkbrain tarafından FastSurfer stats dosyasından üretildi",
        "################################################",
        '    0     0    0    0        0  0  0    "Clear Label"',
    ]
    for i, r in enumerate(rows):
        rC, gC, bC = _label_color(i, len(rows))
        name = r["name"].replace('"', "'")
        lines.append(f'{r["segid"]:>6d}{rC:>6d}{gC:>6d}{bC:>6d}{1:>6d}{1:>3d}{1:>3d}    "{name}"')
    return "\n".join(lines) + "\n"


def build_readme_text(stats_dir: Path, sid: str) -> str:
    """volBrain'in README.pdf'indeki 'File description' + 'Label correspondence'
    tablolarının düz-metin karşılığı — ITK-SNAP/3D Slicer'da etiketleri
    okuyabilmek için hangi sayının hangi yapı olduğunu gösterir."""
    stats_dir = Path(stats_dir)
    lines = [
        f"türkbrain export — {sid}",
        "=" * 60,
        "",
        "File description",
        "-" * 60,
        f"{'File':<42}Description",
        f"{sid}_T1_conformed.nii.gz".ljust(42) + "Conformed T1 image (1mm isotropic)",
        f"{sid}_aseg+DKT_segmentation.nii.gz".ljust(42) + "Subcortical + cortical (DKT) segmentation",
        f"{sid}_cerebellum_CerebNet.nii.gz".ljust(42) + "Cerebellum lobule segmentation",
        f"{sid}_hypothalamus_HypVINN.nii.gz".ljust(42) + "Hypothalamus subunit segmentation",
        "report.html / report.pdf".ljust(42) + "Volumetry report",
        "report.xlsx".ljust(42) + "Structure-by-structure volumes (Excel)",
        "stats/*.stats".ljust(42) + "Raw FastSurfer stats files",
        "*_labels.txt".ljust(42) + "ITK-SNAP label description files",
        "",
        "*_labels.txt dosyalarini ITK-SNAP'te yuklemek icin:",
        '  Segmentation menu -> "Import Label Descriptions..." -> ilgili _labels.txt dosyasini sec.',
        "  Bundan sonra Label Editor'de 'Label 1, Label 2...' yerine gercek yapi adlarini gorursun.",
        "",
        "Research use only — not for clinical diagnosis.",
        "",
        "Label correspondence",
        "-" * 60,
    ]
    for stats_name, nii_tmpl, title in SEGMENTATION_FILES:
        stats_path = stats_dir / stats_name
        if not stats_path.exists():
            continue
        _, rows = parse_stats_file(stats_path)
        rows = sorted(rows, key=lambda r: r["segid"])
        lines.append("")
        lines.append(f"{title}  ({nii_tmpl.format(sid=sid)})")
        lines.append(f"{'Label':<8}Name")
        for r in rows:
            lines.append(f"{r['segid']:<8}{r['name']}")
    return "\n".join(lines) + "\n"


def build_zip_bytes(job_output_dir: Path, sid: str) -> bytes:
    """T1 (konformlanmış), ana segmentasyonlar, stats dosyaları, HTML/PDF/Excel
    raporlarını tek bir ZIP'te paketler. Ham FastSurfer ara dosyalarının
    TAMAMINI değil, sadece işe yarayan çıktıları içerir."""
    job_output_dir = Path(job_output_dir)
    mri_dir = job_output_dir / "mri"
    stats_dir = job_output_dir / "stats"
    report_html = job_output_dir / "report.html"

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        # 1) FreeSurfer .mgz -> yaygın uyumlu .nii.gz
        mgz_to_nii = {
            "orig.mgz": f"{sid}_T1_conformed.nii.gz",
            "aparc.DKTatlas+aseg.deep.withCC.mgz": f"{sid}_aseg+DKT_segmentation.nii.gz",
        }
        for src_name, out_name in mgz_to_nii.items():
            src = mri_dir / src_name
            if not src.exists():
                continue
            import nibabel as nib
            img = nib.load(str(src))
            with tempfile.NamedTemporaryFile(suffix=".nii.gz") as tmp:
                nib.save(img, tmp.name)
                zf.write(tmp.name, out_name)

        # 2) zaten NIfTI olan çıktılar, olduğu gibi
        already_nii = {
            "cerebellum.CerebNet.nii.gz": f"{sid}_cerebellum_CerebNet.nii.gz",
            "hypothalamus.HypVINN.nii.gz": f"{sid}_hypothalamus_HypVINN.nii.gz",
        }
        for src_name, out_name in already_nii.items():
            src = mri_dir / src_name
            if src.exists():
                zf.write(src, out_name)

        # 3) ham stats dosyaları (sembolik linkler hariç)
        if stats_dir.exists():
            for stats_file in sorted(stats_dir.glob("*.stats")):
                if stats_file.is_symlink():
                    continue
                zf.write(stats_file, f"stats/{stats_file.name}")

        # 4) HTML rapor
        if report_html.exists():
            zf.write(report_html, "report.html")

        # 5) PDF rapor (üretilemezse sessizce atla)
        try:
            zf.writestr("report.pdf", build_pdf_bytes(report_html))
        except Exception:
            pass

        # 6) Excel export (üretilemezse sessizce atla)
        try:
            zf.writestr("report.xlsx", build_xlsx_bytes(stats_dir, sid))
        except Exception:
            pass

        # 7) ITK-SNAP etiket açıklama dosyaları (her segmentasyon için ayrı) —
        # ITK-SNAP'te "Segmentation > Import Label Descriptions" ile yüklenince
        # "Label 1, Label 2..." yerine gerçek yapı adlarını gösterir.
        short_names = {
            "aseg+DKT.VINN.withCC.stats": "aseg+DKT",
            "cerebellum.CerebNet.stats": "cerebellum",
            "hypothalamus.HypVINN.stats": "hypothalamus",
        }
        if stats_dir.exists():
            for stats_name, short in short_names.items():
                stats_path = stats_dir / stats_name
                if not stats_path.exists():
                    continue
                try:
                    zf.writestr(f"{sid}_{short}_labels.txt", build_itksnap_label_file(stats_path))
                except Exception:
                    pass

        # 8) readme (dosya açıklamaları + etiket/isim karşılık tablosu,
        # volBrain'in README.pdf'indeki "Label correspondence" tablosuna karşılık gelir)
        try:
            zf.writestr("README.txt", build_readme_text(stats_dir, sid))
        except Exception:
            zf.writestr("README.txt", f"türkbrain export — {sid}\nResearch use only.\n")

    return buf.getvalue()
