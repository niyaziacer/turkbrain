#!/usr/bin/env bash
# türkbrain - FastSurfer native kurulum script'i (WSL Ubuntu 24.04, RTX 4060, FreeSurfer 7.4.1 mevcut)
set -e

TURKBRAIN_DIR="$HOME/turkbrain"
FASTSURFER_DIR="$TURKBRAIN_DIR/FastSurfer"

echo "=== 1/6: Sistem paketleri ==="
sudo apt-get update
sudo apt-get install -y --no-install-recommends wget git ca-certificates file

echo "=== 2/6: uv kurulumu (FastSurfer'ın önerdiği paket yöneticisi) ==="
if ! command -v uv >/dev/null 2>&1; then
  wget -qO- https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.local/bin:$PATH"
fi
uv --version

echo "=== 3/6: FastSurfer'ı klonla (stable branch) ==="
mkdir -p "$TURKBRAIN_DIR"
if [ ! -d "$FASTSURFER_DIR" ]; then
  git clone --branch stable https://github.com/Deep-MI/FastSurfer.git "$FASTSURFER_DIR"
else
  echo "FastSurfer zaten klonlanmış, atlanıyor: $FASTSURFER_DIR"
fi
cd "$FASTSURFER_DIR"

echo "=== 4/6: Python sanal ortamı (python3.12) ==="
uv venv --python python3.12
uv pip install --python .venv/bin/python -r requirements.txt

echo "=== 5/6: Ortam değişkenleri (SIRA ÖNEMLİ: önce FreeSurfer, sonra venv aktivasyonu) ==="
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

echo "=== 6/6: GPU / kurulum doğrulama ==="
python3 -c "
import torch
print('PyTorch surumu:', torch.__version__)
print('CUDA kullanilabilir mi:', torch.cuda.is_available())
if torch.cuda.is_available():
    print('GPU:', torch.cuda.get_device_name(0))
"

echo ""
echo "=== Kurulum tamamlandi ==="
echo "Bir sonraki adimda test icin ornek bir T1 MR (.nii.gz veya .mgz) lazim."
echo "FreeSurfer ornek verisi varsa: ls \$FREESURFER_HOME/subjects/"
echo ""
echo "Test komutu (ornek):"
echo "  cd $FASTSURFER_DIR"
echo "  source .venv/bin/activate"
echo "  ./run_fastsurfer.sh --t1 <girdi.nii.gz> --sid test01 --sd $TURKBRAIN_DIR/output --fs_license \$HOME/license.txt --py python3.12"
