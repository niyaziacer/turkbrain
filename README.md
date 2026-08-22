# türkbrain

FastSurfer tabanlı, tamamen yerel/offline çalışan bir T1 MR beyin volümetri
analiz ve raporlama web servisi **prototipi**. Kullanıcı tarayıcıdan bir T1
(`.nii` / `.nii.gz`) yükler; arka planda tek bir worker thread'i işleri
sırayla FastSurfer `--seg_only` ile işler, bitince HTML rapor + PDF/Excel/ZIP
çıktıları üretilir.

> **Durum: prototip.** Kimlik doğrulama, HTTPS, üretim WSGI sunucusu, otomatik
> veri silme politikasının yazılı hale getirilmesi ve KVKK/etik onay süreci
> henüz tamamlanmadı. Şu an sadece `localhost` üzerinden erişilebiliyor —
> gerçek hasta verisiyle üretim kullanımı için bkz. aşağıdaki "Bilinen
> eksikler" bölümü.

## Nasıl çalışır

```
tarayıcı upload → SQLite'a job kaydı → worker thread (FIFO, tek GPU)
  → FastSurfer --seg_only → generate_report.py (HTML rapor)
  → export_utils.py (PDF / Excel / ZIP / ITK-SNAP etiket dosyası)
  → durum sayfası 5 sn'de bir kendini yeniler, bitince indirme linkleri
```

## Dosyalar

| Dosya | Görev |
|---|---|
| `app.py` | Flask sunucusu, upload, iş kuyruğu, durum sayfası |
| `export_utils.py` | PDF / Excel / ZIP / ITK-SNAP etiket dosyası üretimi |
| `generate_report.py` | HTML volümetri raporu üretimi (CLI olarak tek başına da çalışır) |
| `install_fastsurfer.sh` | FastSurfer + `uv` sanal ortamının sıfırdan kurulumu |
| `activate_turkbrain.sh` | Her yeni terminalde ortamı (FreeSurfer + venv) doğru sırayla aktive eder |
| `RUNBOOK.md` | Doğrulanmış, adım adım felaket-kurtarma / yeniden kurulum notları |

## Gereksinimler

- WSL2 üzerinde Ubuntu 24.04, NVIDIA GPU passthrough (test edilen: RTX 4060 Laptop, 8GB VRAM)
- FreeSurfer 7.4.1 (`~/freesurfer`) + geçerli lisans dosyası (`~/freesurfer/license.txt`)
- Python 3.12, [`uv`](https://astral.sh/uv) paket yöneticisi
- FastSurfer (`stable` branch, `install_fastsurfer.sh` ile otomatik klonlanır)

## Kurulum

Detaylı, doğrulanmış adımlar için **`RUNBOOK.md`**'ye bakın. Özetle:

```bash
mkdir -p ~/turkbrain
# app.py, export_utils.py, generate_report.py, activate_turkbrain.sh,
# install_fastsurfer.sh dosyalarını ~/turkbrain içine koy
chmod +x ~/turkbrain/install_fastsurfer.sh
bash ~/turkbrain/install_fastsurfer.sh

source ~/turkbrain/activate_turkbrain.sh
pip install flask openpyxl weasyprint
python3 ~/turkbrain/app.py
```

`http://localhost:5000` adresinde upload formu açılır.

## Bilinen eksikler / yapılmayanlar

- Dışarıdan erişim (tünel / bulut mimarisi) henüz kurulmadı — sadece localhost
- HTTPS + domain yok
- Flask development server üretime uygun değil
- KVKK / etik onay / kurumsal bağlantı netleşmedi — gerçek hasta verisiyle
  kullanmadan önce çözülmesi gereken bir konu
- Otomatik veri silme politikası kodda var (iş bitince girdi dosyası silinir)
  ama bu henüz bir KVKK metnine dökülmedi

## Neden repoda hasta verisi / çıktı dosyası yok

`.gitignore`, tüm `*_stats/` klasörlerini, üretilen raporları
(`report_*.html`), yükleme/çıktı klasörlerini ve iş kuyruğu veritabanını
bilinçli olarak dışlıyor — bunlar gerçek MR analiz çıktıları içerebilir ve
KVKK kapsamında repoya girmemeli.
