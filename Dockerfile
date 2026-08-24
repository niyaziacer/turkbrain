# ---------------------------------------------------------------------------
# türkbrain — Docker imajı
#
# Resmi FastSurfer imajının (deepmi/fastsurfer:gpu-latest) üzerine HD-BET,
# Quickshear ve türkbrain Flask uygulamasını ekler. FastSurfer/FreeSurfer'ı
# sıfırdan derlemiyoruz — Deep-MI'nin kendi yayınladığı, FreeSurfer 7.4.1 +
# Python 3.12 sanal ortamı (/venv) içeren imajı temel alıyoruz.
#
# ÖNEMLİ — bu imaja ASLA girmemesi gerekenler:
#   - FreeSurfer lisans dosyası  -> çalışma zamanında salt-okunur volume
#     olarak mount edilir (bkz. docker-compose.yml), imaja COPY edilmez.
#   - Hasta verisi / iş çıktıları -> hepsi /data altında, kalıcı bir volume
#     olarak mount edilir; imajın kendisi hiçbir hasta verisi taşımaz.
# ---------------------------------------------------------------------------
FROM deepmi/fastsurfer:gpu-latest

# Base imaj varsayılan olarak "nonroot" kullanıcısına geçmiş durumda.
# weasyprint'in PDF üretimi için gereken sistem kütüphanelerini kurmak
# (apt-get) root gerektiriyor.
USER root

RUN apt-get update && apt-get install -y --no-install-recommends \
      libpango-1.0-0 libpangocairo-1.0-0 libgdk-pixbuf2.0-0 \
      libffi-dev shared-mime-info \
    && rm -rf /var/lib/apt/lists/*

# hd-bet (yüz kaldırma), quickshear (yüz kaldırma) ve Flask uygulamasının
# bağımlılıkları — base imajın KENDİ sanal ortamına (/venv, PATH'te zaten
# önde) kuruluyor. FastSurfer'ın önceden kurulu, CUDA'ya uygun torch
# sürümünü BOZMAMAK için üst sınır sabitlemiyoruz; hd-bet ve nnunetv2
# (hd-bet'in bağımlılığı) "torch>=..." şeklinde geniş bir alt sınır
# bildiriyor, pip'in kendi çözücüsü halihazırda kurulu, uyumlu sürümü
# yeniden kurmadan kabul etmeli — ANCAK bu gerçek bir GPU üzerinde
# build+run edilmeden %100 doğrulanamaz (bkz. docs/DOCKER_KURULUM.md).
RUN pip install --no-cache-dir \
      hd-bet \
      quickshear \
      flask \
      openpyxl \
      weasyprint

# türkbrain uygulama kodu
WORKDIR /app
COPY app.py export_utils.py generate_report.py /app/

# Kalıcı veri (upload/çıktı/iş kuyruğu veritabanı/oturum anahtarı) — bkz.
# docker-compose.yml'deki "turkbrain_data" volume'ü. Bu klasör kalıcı
# olarak mount EDİLMEZSE konteyner silindiğinde tüm iş geçmişi kaybolur.
RUN mkdir -p /data && chown -R nonroot:nonroot /data /app

# Bu varsayılanlar base imajın kendi ENV'leriyle (FASTSURFER_HOME=/fastsurfer,
# FREESURFER_HOME=/opt/freesurfer) zaten örtüşüyor — app.py'nin normalde
# Path.home()/"turkbrain" gibi WSL'e özgü varsayılanlarını burada ortam
# değişkenleriyle eziyoruz. FreeSurfer lisans dosyası çalışma zamanında
# /fs_license/license.txt olarak mount edilecek (bkz. docker-compose.yml).
ENV TURKBRAIN_BASE_DIR=/data \
    TURKBRAIN_FASTSURFER_DIR=/fastsurfer \
    TURKBRAIN_FREESURFER_HOME=/opt/freesurfer \
    TURKBRAIN_FS_LICENSE=/fs_license/license.txt \
    TURKBRAIN_PYTHON_BIN=python3.12

USER nonroot

# Base imajın kendi ENTRYPOINT'i (run_fastsurfer.sh'yi doğrudan çalıştırır)
# yerine türkbrain Flask uygulamasını başlatıyoruz — FastSurfer, app.py
# içinden subprocess olarak zaten çağrılıyor.
ENTRYPOINT []
CMD ["python3", "/app/app.py"]

EXPOSE 5000
