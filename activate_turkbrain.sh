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
