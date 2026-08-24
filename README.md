# türkbrain

FastSurfer tabanlı, tamamen yerel/offline çalışan bir T1 MR beyin volümetri
analiz ve raporlama web servisi **prototipi**. Kullanıcı tarayıcıdan bir T1
(`.nii` / `.nii.gz`) yükler; arka planda tek bir worker thread'i işleri
sırayla FastSurfer `--seg_only` ile işler, bitince HTML rapor + PDF/Excel/ZIP
çıktıları üretilir.

> **Durum: prototip.** Kimlik doğrulama, HTTPS, üretim WSGI sunucusu ve
> KVKK/etik onay süreci henüz tamamlanmadı. Şu an sadece `localhost` üzerinden
> erişilebiliyor — gerçek hasta verisiyle üretim kullanımı için bkz. aşağıdaki
> "Bilinen eksikler" bölümü.

## Nasıl çalışır

```
tarayıcı upload → SQLite'a job kaydı (rıza kaydıyla birlikte) → worker thread (FIFO, tek GPU)
  → HD-BET + Quickshear (yüz kaldırma, fail-closed) → FastSurfer --seg_only
  → generate_report.py (HTML rapor)
  → export_utils.py (PDF / Excel / ZIP / ITK-SNAP etiket dosyası)
  → durum sayfası 5 sn'de bir kendini yeniler, bitince indirme linkleri
  → çıktılar en fazla 7 gün sonra otomatik silinir (bkz. docs/KULLANIM_SARTLARI.md)
```

## Örnek çıktı

Aşağıdaki görseller **gerçek bir hastaya değil**, [MNI152 standart beyin
şablonuna](https://github.com/Washington-University/HCPpipelines/blob/master/global/templates/MNI152_T1_1mm.nii.gz)
(152 kişinin taramasının ortalamasından oluşan, tek bir bireye ait olmayan
referans görüntü) ait bir test çalıştırmasından alınmıştır. Repoda hiçbir
gerçek hasta verisi/çıktısı bulunmaz — bkz. aşağıdaki "Neden repoda hasta
verisi yok" bölümü.

| aseg+DKT (kortikal + subkortikal) | Cerebellum (CerebNet) | Hipotalamus (HypVINN) |
|---|---|---|
| ![aseg+DKT segmentasyonu](docs/screenshots/segmentasyon_ornegi_aseg_dkt.png) | ![Cerebellum segmentasyonu](docs/screenshots/segmentasyon_ornegi_cerebellum.png) | ![Hipotalamus segmentasyonu](docs/screenshots/segmentasyon_ornegi_hipotalamus.png) |

## Dosyalar

| Dosya | Görev |
|---|---|
| `app.py` | Flask sunucusu, upload, iş kuyruğu, durum sayfası, rıza kaydı, otomatik silme |
| `export_utils.py` | PDF / Excel / ZIP / ITK-SNAP etiket dosyası üretimi |
| `generate_report.py` | HTML volümetri raporu üretimi (CLI olarak tek başına da çalışır) |
| `install_fastsurfer.sh` | FastSurfer + `uv` sanal ortamının sıfırdan kurulumu |
| `activate_turkbrain.sh` | Her yeni terminalde ortamı (FreeSurfer + venv) doğru sırayla aktive eder |
| `RUNBOOK.md` | Doğrulanmış, adım adım felaket-kurtarma / yeniden kurulum notları |
| `docs/KULLANIM_SARTLARI.md` | Kullanım Şartları ve Gizlilik Metni taslağı — hukuki incelemeye sunulmak üzere hazırlandı |
| `Dockerfile`, `docker-compose.yml`, `.dockerignore` | Opsiyonel Docker kurulumu — bkz. `docs/DOCKER_KURULUM.md` |
| `docs/DOCKER_KURULUM.md` | Docker ile kurulum rehberi (native WSL kurulumuna alternatif, opsiyonel) |

## Gereksinimler

- WSL2 üzerinde Ubuntu 24.04, NVIDIA GPU passthrough (test edilen: RTX 4060 Laptop, 8GB VRAM)
- FreeSurfer 7.4.1 (`~/freesurfer`) + geçerli lisans dosyası (`~/freesurfer/license.txt`)
- Python 3.12, [`uv`](https://astral.sh/uv) paket yöneticisi
- FastSurfer (`stable` branch, `install_fastsurfer.sh` ile otomatik klonlanır)
- HD-BET + Quickshear (`pip install hd-bet quickshear`) — yüz kaldırma (defacing) için

## Kurulum

Detaylı, doğrulanmış adımlar için **`RUNBOOK.md`**'ye bakın. Özetle:

```bash
mkdir -p ~/turkbrain
# app.py, export_utils.py, generate_report.py, activate_turkbrain.sh,
# install_fastsurfer.sh dosyalarını ~/turkbrain içine koy
chmod +x ~/turkbrain/install_fastsurfer.sh
bash ~/turkbrain/install_fastsurfer.sh

source ~/turkbrain/activate_turkbrain.sh
pip install flask openpyxl weasyprint hd-bet quickshear
python3 ~/turkbrain/app.py
```

`http://localhost:5000` adresinde upload formu açılır.

### Alternatif: Docker ile kurulum (opsiyonel)

WSL/Linux/GPU sürücüleriyle uğraşmak istemeyen teknik meslektaşlar için
Docker tabanlı bir kurulum yolu da var — resmi FastSurfer imajının üzerine
kurulu, `docker compose up` ile ayağa kalkıyor. Native kurulumun **yerine
geçmiyor**, ona alternatif ikinci bir seçenek. Ayrıntılar ve bilinen
sınırlamalar için bkz. **`docs/DOCKER_KURULUM.md`**.

## Bilinen eksikler / yapılmayanlar

- Dışarıdan erişim (tünel / bulut mimarisi) henüz kurulmadı — sadece localhost
- HTTPS + domain yok
- Flask development server üretime uygun değil
- Hesap e-posta adresleri doğrulanmıyor
- KVKK / etik onay / kurumsal bağlantı henüz netleşmedi — `docs/KULLANIM_SARTLARI.md`
  taslağı bir avukat/KVKK danışmanı tarafından incelenmeden gerçek hasta
  verisiyle üretim kullanımına açılmamalı

## Neden repoda hasta verisi / çıktı dosyası yok

`.gitignore`, tüm hasta verisi üretilen klasörleri (`data/`, `output/`,
`webapp_uploads/`, `webapp_output/`), iş kuyruğu veritabanını ve üretilen
raporları bilinçli olarak dışlıyor — bunlar gerçek MR analiz çıktıları
içerebilir ve KVKK kapsamında repoya girmemeli. `docs/screenshots/`
altındaki örnek görseller ise (yukarıda açıklandığı gibi) gerçek bir hastaya
değil, herkese açık MNI152 şablonuna aittir.

---

**Geliştiren:** Prof. Dr. Niyazi Acer (emekli öğretim üyesi)
