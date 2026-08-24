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

# --- 5/7: KRİTİK ADIM — bu adım bilinçli olarak ayrı bir "sonra elle kur"
# talimatı DEĞİL, install_fastsurfer.sh'nin İÇİNDE: aksi halde venv bir
# nedenle (ör. bozulma, disk sorunu, yeni makineye taşıma) sıfırdan yeniden
# oluşturulduğunda hd-bet/quickshear/flask/openpyxl/weasyprint sessizce
# kaybolur ve app.py'nin defacing (yüz kaldırma) adımı, fark edilmeden
# çalışmaz hale gelir — bu daha önce tam olarak bu şekilde yaşandı.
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
