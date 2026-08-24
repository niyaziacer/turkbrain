# türkbrain — Kurulum Runbook'u

Bu doküman, DESKTOP-FRAJM2R makinesinde (WSL2 Ubuntu-24.04, NVIDIA RTX 4060 Laptop GPU,
8GB VRAM) türkbrain'i sıfırdan (Ubuntu kurulu olduktan sonra) ayağa kaldırmak için
adım adım, gerçekten çalıştığı doğrulanmış komutları içerir. Amaç: laptop bozulur,
format atılır ya da başka bir makineye taşınmak istenirse buradan aynen tekrar
kurulabilsin.

**Not:** Bu bir "felaket kurtarma" notu — kendi makinene özel (WSL'e özgü ortam
sıralama tuzağı dahil). Başka birine/kuruma genel bir Ubuntu rehberi lazım olursa
ayrıca yazılması gerekir.

---

## 0. Ön koşullar (bu oturumda kurulmadı — kurulum başlamadan önce zaten mevcuttu)

Aşağıdakiler bu runbook'un kapsamı DIŞINDA — WSL2 + Ubuntu-24.04 kurulumundan önce
zaten yapılmış olmalı:

- WSL2 üzerinde Ubuntu-24.04, NVIDIA GPU passthrough çalışır durumda
  (doğrulama: `nvidia-smi` → RTX 4060 Laptop GPU görünmeli)
- FreeSurfer 7.4.1 kurulu, `~/freesurfer` altında
  (doğrulama: `ls ~/freesurfer/SetUpFreeSurfer.sh`)
- FreeSurfer lisans dosyası: `~/freesurfer/license.txt`
  (**dikkat:** `~/license.txt` DEĞİL — bu, kurulumun ilk gününde yaşanan bir hataydı)
- FSL ve ANTs kurulu (türkbrain'in kendisi bunları doğrudan çağırmıyor ama
  FreeSurfer ortamı bunları bekleyebilir)
- `conda` (base ortam) — sistem python'u için, opsiyonel

---

## 1. FastSurfer kurulumu

`~/turkbrain/install_fastsurfer.sh` — bu script'i çalıştırmadan önce
`mkdir -p ~/turkbrain` ve dosyayı oraya koy, sonra:

```bash
chmod +x ~/turkbrain/install_fastsurfer.sh
bash ~/turkbrain/install_fastsurfer.sh
```

Script içeriği (tam, doğrulanmış — **v2: hd-bet/quickshear/flask/openpyxl/
weasyprint artık script'in KENDİ İÇİNDE, 5/7. adımda.** Önceki sürümde bu
paketler script'in dışında, elle çalıştırılan ayrı bir komuttu (bkz. eski
"4. Python bağımlılıkları" bölümü); bu, venv bir nedenle sıfırdan yeniden
oluşturulduğunda sessizce kaybolmalarına yol açıyordu — yüz kaldırma
(defacing) adımı fark edilmeden çalışmaz hale gelebiliyordu. Artık
`install_fastsurfer.sh`'yi tek başına çalıştırmak yeterli, ayrıca hiçbir
manuel paket kurulumu gerekmiyor):

```bash
#!/usr/bin/env bash
# türkbrain - FastSurfer native kurulum script'i (WSL Ubuntu 24.04, RTX 4060, FreeSurfer 7.4.1 mevcut)
set -e

TURKBRAIN_DIR="$HOME/turkbrain"
FASTSURFER_DIR="$TURKBRAIN_DIR/FastSurfer"

echo "=== 1/7: Sistem paketleri ==="
sudo apt-get update
sudo apt-get install -y --no-install-recommends wget git ca-certificates file \
    libpango-1.0-0 libpangocairo-1.0-0 libgdk-pixbuf2.0-0 libffi-dev shared-mime-info

echo "=== 2/7: uv kurulumu (FastSurfer'ın önerdiği paket yöneticisi) ==="
if ! command -v uv >/dev/null 2>&1; then
  wget -qO- https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.local/bin:$PATH"
fi
uv --version

echo "=== 3/7: FastSurfer'ı klonla (stable branch) ==="
mkdir -p "$TURKBRAIN_DIR"
if [ ! -d "$FASTSURFER_DIR" ]; then
  git clone --branch stable https://github.com/Deep-MI/FastSurfer.git "$FASTSURFER_DIR"
else
  echo "FastSurfer zaten klonlanmış, atlanıyor: $FASTSURFER_DIR"
fi
cd "$FASTSURFER_DIR"

echo "=== 4/7: Python sanal ortamı (python3.12) ==="
uv venv --python python3.12
uv pip install --python .venv/bin/python -r requirements.txt

echo "=== 5/7: türkbrain uygulama bağımlılıkları (hd-bet, quickshear, flask, openpyxl, weasyprint) ==="
uv pip install --python .venv/bin/python hd-bet quickshear flask openpyxl weasyprint

echo "=== 6/7: Ortam değişkenleri (SIRA ÖNEMLİ: önce FreeSurfer, sonra venv aktivasyonu) ==="
export FASTSURFER_HOME="$FASTSURFER_DIR"
export FREESURFER_HOME="$HOME/freesurfer"
if [ -f "$FREESURFER_HOME/SetUpFreeSurfer.sh" ]; then
  source "$FREESURFER_HOME/SetUpFreeSurfer.sh"
else
  echo "UYARI: $FREESURFER_HOME/SetUpFreeSurfer.sh bulunamadı, FREESURFER_HOME'u kontrol et."
fi
# venv'i FreeSurfer kurulumundan SONRA aktive ediyoruz ki venv/bin PATH'te önde kalsın
# (aksi halde FreeSurfer'ın kendi python'u venv'inkini gölgeliyor)
source .venv/bin/activate
export PYTHONPATH="${PYTHONPATH}:$PWD"

echo "=== 7/7: GPU / kurulum doğrulama ==="
python3 -c "
import torch
print('PyTorch surumu:', torch.__version__)
print('CUDA kullanilabilir mi:', torch.cuda.is_available())
if torch.cuda.is_available():
    print('GPU:', torch.cuda.get_device_name(0))
"
python3 -c "import hd_bet; print('hd-bet: kurulu')" 2>/dev/null || echo "UYARI: hd-bet import edilemedi, 5/7 adımını kontrol et."
command -v quickshear >/dev/null 2>&1 && echo "quickshear: kurulu (PATH'te bulundu)" || echo "UYARI: quickshear PATH'te bulunamadı, 5/7 adımını kontrol et."

echo ""
echo "=== Kurulum tamamlandi ==="
echo "Bir sonraki adimda test icin ornek bir T1 MR (.nii.gz veya .mgz) lazim."
echo "FreeSurfer ornek verisi varsa: ls \$FREESURFER_HOME/subjects/"
echo ""
echo "Test komutu (ornek):"
echo "  cd $FASTSURFER_DIR"
echo "  source .venv/bin/activate"
echo "  ./run_fastsurfer.sh --t1 <girdi.nii.gz> --sid test01 --sd $TURKBRAIN_DIR/output --fs_license \$HOME/license.txt --py python3.12"
```

**Kritik tuzak:** FreeSurfer ortamı venv'den ÖNCE source edilmeli. Tersi
sırada yaparsan (`source .venv/bin/activate` → sonra `source SetUpFreeSurfer.sh`),
FreeSurfer'ın kendi PATH prepend'i venv'in `python3`'ünü gölgeler ve
`ModuleNotFoundError: No module named 'torch'` gibi hatalar alırsın — script
zaten yukarıdaki doğru sırayla yazıldı, elle çalıştırırken de bu sırayı koru.

Kurulum ~15-20 dakika sürer (çoğu zaman `uv pip install` ile PyTorch/CUDA
paketlerinin indirilmesinde geçer).

---

## 2. Ortam aktivasyonu (her yeni terminalde bir kez)

`~/turkbrain/activate_turkbrain.sh` — tam içerik (doğrulanmış, şu an çalışan sürüm):

```bash
#!/usr/bin/env bash
# türkbrain / FastSurfer ortamını aktive etmek için:
#   source activate_turkbrain.sh
# (her yeni terminalde bir kere çalıştırman yeterli)
export FASTSURFER_HOME="$HOME/turkbrain/FastSurfer"
export FREESURFER_HOME="$HOME/freesurfer"
if [ ! -f "$FREESURFER_HOME/SetUpFreeSurfer.sh" ]; then
  echo "HATA: FreeSurfer bulunamadı: $FREESURFER_HOME"
  return 1 2>/dev/null || exit 1
fi
source "$FREESURFER_HOME/SetUpFreeSurfer.sh"
if [ ! -f "$FASTSURFER_HOME/.venv/bin/activate" ]; then
  echo "HATA: FastSurfer sanal ortamı bulunamadı: $FASTSURFER_HOME/.venv"
  return 1 2>/dev/null || exit 1
fi
source "$FASTSURFER_HOME/.venv/bin/activate"
export PYTHONPATH="${PYTHONPATH}:$FASTSURFER_HOME"
echo "türkbrain ortamı aktif. FASTSURFER_HOME=$FASTSURFER_HOME"
python3 -c "import torch; print('CUDA:', torch.cuda.is_available())"
```

Kullanım — her yeni terminalde:

```bash
source ~/turkbrain/activate_turkbrain.sh
```

Prompt'un başında `(FastSurfer)` görmen ve `CUDA: True` çıktısı almazsan bir
şey yanlış — devam etme, önce onu düzelt.

---

## 3. türkbrain web servisi dosyaları

Uygulama üç Python dosyasından oluşuyor: `app.py` (Flask sunucusu, iş kuyruğu),
`export_utils.py` (PDF/Excel/ZIP/ITK-SNAP etiket dosyası üretimi),
`generate_report.py` (HTML volümetri raporu üretimi, CLI olarak da tek başına
çalışabilir).

**Bu üç dosyanın güncel hali senin Windows tarafında zaten yedekli duruyor:**
`C:\Users\LENOVO\turkbrain\{app.py, export_utils.py, generate_report.py}`
(WSL'in sanal diskinden bağımsız, gerçek NTFS diskinde). Felaket kurtarma
sırasında oradan kopyalaman yeterli, yeniden yazmana gerek yok:

```bash
mkdir -p ~/turkbrain
cp /mnt/c/Users/LENOVO/turkbrain/{app.py,export_utils.py,generate_report.py,activate_turkbrain.sh,install_fastsurfer.sh} ~/turkbrain/
```

Klasör yapısı (çalışma zamanında otomatik oluşuyor):

```
~/turkbrain/
├── FastSurfer/                  (1. adımda klonlandı)
├── app.py
├── export_utils.py
├── generate_report.py
├── activate_turkbrain.sh
├── install_fastsurfer.sh
├── webapp_uploads/              (otomatik oluşur — geçici yükleme klasörü)
├── webapp_output/                (otomatik oluşur — her iş için job_<id> alt klasörü)
└── webapp_jobs.sqlite3           (otomatik oluşur — iş kuyruğu veritabanı)
```

---

## 4. Python bağımlılıkları

**Artık burada elle yapılacak bir şey yok** — flask, openpyxl, weasyprint,
hd-bet, quickshear ve weasyprint'in sistem kütüphaneleri (libpango vb.)
`install_fastsurfer.sh`'nin 1/7 ve 5/7. adımlarına taşındı (bkz. yukarıdaki
bölüm 1), böylece venv sıfırdan kurulduğunda bu paketler bir daha sessizce
kaybolmuyor. Kontrol etmek istersen:

```bash
source ~/turkbrain/activate_turkbrain.sh
python3 -c "import flask, openpyxl, weasyprint, hd_bet; print('hepsi kurulu')"
command -v quickshear
```

(`nibabel` FastSurfer'ın kendi bağımlılığı olduğu için venv'de zaten var —
kontrol: `python3 -c "import nibabel; print(nibabel.__version__)"`)

---

## 5. Çalıştırma ve test

```bash
source ~/turkbrain/activate_turkbrain.sh
cd ~/turkbrain
python3 app.py
```

Şunu görmelisin:
```
türkbrain prototip: http://localhost:5000 adresinde çalışıyor
 * Running on http://127.0.0.1:5000
```

Tarayıcıda `http://localhost:5000` — upload formunu görmelisin. Bir T1
(`.nii` ya da `.nii.gz`) yükleyip durum sayfasının 5 saniyede bir kendini
yenilediğini, ~3 dakika sonra "done" olduğunu, rapor + PDF + Excel + ZIP
indirme butonlarının çalıştığını doğrula.

**Önemli:** Bu Flask'ın *development server*'ı — terminali kapatırsan ya da
Ctrl+C basarsan sunucu durur. Uzun süre açık tutmak istiyorsan arka planda
çalıştır:

```bash
nohup python3 app.py > ~/turkbrain/flask.log 2>&1 &
```

(kapatmak için: `pkill -f "python3 app.py"`)

---

## 6. Bilinen tuzaklar / sorun giderme

- **`ModuleNotFoundError: No module named 'flask'` ya da `'torch'`** —
  `activate_turkbrain.sh` source edilmemiş, ya da FreeSurfer/venv sırası ters.
  `(FastSurfer)` prefix'i prompt'ta yoksa ortam aktif değildir.
- **`activate_turkbrain.sh: No such file or directory`** — dosya
  `~/turkbrain/` içine kopyalanmamış, hâlâ `/mnt/c/Users/LENOVO/turkbrain/`
  içinde. `cp /mnt/c/Users/LENOVO/turkbrain/activate_turkbrain.sh ~/turkbrain/`
- **`FreeSurfer license file could not be found`** — lisans dosyasının doğru
  yeri `~/freesurfer/license.txt`, `~/license.txt` DEĞİL.
- **İş "running" durumunda takılı kalmış gibi görünüyor** — önce
  `sqlite3 ~/turkbrain/webapp_jobs.sqlite3 "SELECT id,status,started_at,finished_at,error_message FROM jobs ORDER BY created_at DESC LIMIT 3;"`
  ile veritabanındaki gerçek duruma bak. Bizim yaşadığımız iki vakada da iş
  aslında ~3 dakikada bitmişti, sorun tarayıcı sekmesinin otomatik
  yenilenmeyi bir noktada durdurmasıydı — panik yapmadan önce veritabanını
  kontrol et.
- **Sunucuya tarayıcıdan bağlanamıyorum (`Connection refused`)** — Flask
  süreci kapanmış (`ps aux | grep "app.py"` boşsa). Terminali kapattıysan ya
  da Ctrl+C bastıysan yeniden `python3 app.py` çalıştırman gerekir.
- **7T / yüksek çözünürlüklü görüntüler çok uzun sürüyor** — `app.py` bilinçli
  olarak `--vox_size 1` zorluyor (native çözünürlükte 30 kata kadar uzayabiliyor).
  Bu bir tasarım tercihi — hız/öngörülebilirlik için hafif hassasiyet kaybı.
- **Cerebellum hacmi raporda iki farklı sayı gösteriyor** — aseg'in kaba
  tüm-serebellum tahmini bilinçli olarak gizlendi, sadece CerebNet'in
  lobül-bazlı tahmini gösteriliyor (`generate_report.py` içindeki
  `CEREBELLUM_ASEG_NAMES` seti).
- **Yükleme "Yüz kaldırma (defacing) adımı başarısız oldu" hatasıyla
  duruyor, HD-BET/quickshear bulunamıyor** — muhtemelen venv
  `install_fastsurfer.sh`'nin eski (v1) sürümüyle kurulmuş ya da elle
  sıfırdan yeniden oluşturulmuş; bu paketler artık script'in 5/7. adımında,
  ayrıca kurmak gerekmiyor. Kontrol: `python3 -c "import hd_bet"` ve
  `command -v quickshear` — ikisi de hata verirse `install_fastsurfer.sh`'yi
  (güncel sürümünü) tekrar çalıştır.

---

## 7. Şu ana kadar YAPILMAYAN (henüz üretim/kamuya açık değil)

- **Dışarıdan erişim** — şu an sadece `localhost`'tan erişilebiliyor.
  Tünel (Cloudflare Tunnel) ya da hibrit bulut-VM/worker mimarisi konuşuldu
  ama henüz kurulmadı.
- **HTTPS + domain**
- **Production WSGI sunucusu** — Flask'ın kendi geliştirme sunucusu üretime
  uygun değil (kendi uyarısı da bunu söylüyor).
- **KVKK / etik onay / kurumsal bağlantı** — gerçek kullanıcılardan gerçek MR
  verisi almadan önce netleştirilmesi gereken bir konu; taslak metin
  `docs/KULLANIM_SARTLARI.md`'de hazır, bir avukat/KVKK danışmanına
  gönderildi, cevap bekleniyor.

Ayrıca opsiyonel bir **Docker ile kurulum** yolu eklendi (native WSL
kurulumunun yerine değil, ona ek — bkz. `docs/DOCKER_KURULUM.md`); henüz
gerçek bir GPU üzerinde uçtan uca test edilmedi.

---

*Bu doküman 2026-08-23 itibarıyla doğrulanmış komutları içerir (v2:
`install_fastsurfer.sh`'ye hd-bet/quickshear/flask/openpyxl/weasyprint
kalıcı olarak eklendi; ayrıca opsiyonel Docker kurulumu — bkz.
`docs/DOCKER_KURULUM.md`). app.py, export_utils.py, generate_report.py
dosyalarının TAM içeriği için `C:\Users\LENOVO\turkbrain\` klasörüne bak —
bu runbook'ta tekrar yapıştırılmadı ki iki kopya birbirinden sapmasın;
güncel dosyalar her zaman o klasörde.*
