#!/usr/bin/env python3
"""
türkbrain — yerel prototip web servisi.

Akış: kullanıcı tarayıcıdan bir T1 (.nii veya .nii.gz) yükler -> dosya
diske kaydedilir, SQLite'a bir iş (job) kaydı düşülür -> arka planda tek
bir worker thread'i kuyruktaki işleri SIRAYLA (tek GPU olduğu için paralel
değil) FastSurfer --seg_only ile işler -> bitince generate_report.py ile
HTML rapor üretir -> kullanıcı durum sayfasından indirir.

Bu bir PROTOTİPTİR: HTTPS, gerçek e-posta doğrulama/bildirimi gibi bazı
üretim gereksinimleri henüz yok. E-posta + şifreli hesap sistemi VAR
(bkz. /register, /login) — ama e-posta adresi doğrulanmıyor (SMTP
kurulmadı), yani şu an "birinin gerçekten o e-postanın sahibi olduğu"
garanti edilmiyor, sadece "aynı e-postayla tekrar giren aynı kişi"
varsayımı sağlanıyor.

Otomatik veri silme VAR (bkz. RETENTION_DAYS, purge_expired_jobs):
girdi MR dosyası (ve yüzü kesilmiş kopyası) işlem biter bitmez hemen
silinir; üretilen çıktılar (rapor/stats) ise en fazla RETENTION_DAYS gün
sunucuda kalır, sonra arka planda saatte bir çalışan retention_loop
tarafından diskten silinir ve DB satırı sadece meta veriye indirgenir
(orijinal dosya adı da silinir — hasta adı içerebiliyor, ör. gerçek bir
DICOM klasöründe dosya adlarının hasta adını taşıdığını gördük).

Amaç, uçtan uca akışı senin makinende (tarayıcından, örn.
http://localhost:5000) test edebilmen.

Çalıştırma:
    source ~/turkbrain/activate_turkbrain.sh
    pip install flask
    python3 app.py
"""

import io
import os
import secrets
import shutil
import sqlite3
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path
from queue import Queue

from functools import wraps

from flask import (
    Flask, request, redirect, url_for, send_file, abort,
    render_template_string, session,
)
from werkzeug.security import generate_password_hash, check_password_hash

sys.path.insert(0, str(Path(__file__).parent))
from export_utils import build_xlsx_bytes, build_pdf_bytes, build_zip_bytes  # noqa: E402

# ---------------------------------------------------------------------------
# Yapılandırma (kendi ortamına göre gerekirse değiştir)
#
# Tüm yollar ortam değişkeni ile EZİLEBİLİR (Docker imajı bunları
# docker-compose.yml üzerinden ayarlıyor); hiçbiri ayarlanmazsa varsayılan
# değerler, bugüne kadarki WSL/native kurulumun sabit-kodlanmış davranışıyla
# BİREBİR aynıdır — yani mevcut kurulumlar hiçbir değişiklik yapmadan
# çalışmaya devam eder.
# ---------------------------------------------------------------------------
BASE_DIR = Path(os.environ.get("TURKBRAIN_BASE_DIR", str(Path.home() / "turkbrain")))
FASTSURFER_DIR = Path(os.environ.get("TURKBRAIN_FASTSURFER_DIR", str(BASE_DIR / "FastSurfer")))
UPLOAD_DIR = BASE_DIR / "webapp_uploads"
OUTPUT_DIR = BASE_DIR / "webapp_output"
DB_PATH = BASE_DIR / "webapp_jobs.sqlite3"
SECRET_KEY_PATH = BASE_DIR / "flask_secret.key"
FS_LICENSE = Path(os.environ.get("TURKBRAIN_FS_LICENSE", str(Path.home() / "freesurfer" / "license.txt")))
FREESURFER_HOME_DIR = os.environ.get("TURKBRAIN_FREESURFER_HOME", str(Path.home() / "freesurfer"))
FASTSURFER_PY_BIN = os.environ.get("TURKBRAIN_PYTHON_BIN", "python3.12")
GENERATE_REPORT = Path(__file__).parent / "generate_report.py"
MAX_UPLOAD_MB = 500
ALLOWED_EXT = {".nii", ".gz"}
RETENTION_DAYS = 7  # iş bittikten (finished_at) kaç gün sonra çıktılar silinsin

UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def _load_or_create_secret_key():
    """Flask oturum çerezlerini imzalamak için kalıcı bir anahtar — dosyada
    yoksa üretir. Sunucu her yeniden başladığında AYNI anahtar kullanılmazsa
    herkesin oturumu (ve dolayısıyla 'kendi işlerim' listesi) sıfırlanır."""
    if SECRET_KEY_PATH.exists():
        return SECRET_KEY_PATH.read_bytes()
    key = secrets.token_bytes(32)
    SECRET_KEY_PATH.write_bytes(key)
    SECRET_KEY_PATH.chmod(0o600)
    return key


app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD_MB * 1024 * 1024
app.secret_key = _load_or_create_secret_key()

job_queue = Queue()


def get_client_id():
    """Bu tarayıcı oturumuna ait rastgele, tahmin edilemez bir kimlik —
    'Son işler' listesinde SADECE bu kimlikle yüklenen işleri göstermek için
    kullanılıyor, başka hiçbir amaçla (kişisel veri değil, isimsiz bir kimlik)."""
    if "client_id" not in session:
        session["client_id"] = secrets.token_hex(16)
        session.permanent = True
    return session["client_id"]

# ---------------------------------------------------------------------------
# Veritabanı (basit SQLite tabanlı iş kuyruğu)
# ---------------------------------------------------------------------------

def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS jobs (
                id TEXT PRIMARY KEY,
                original_filename TEXT,
                status TEXT DEFAULT 'queued',   -- queued | running | done | error
                created_at REAL,
                started_at REAL,
                finished_at REAL,
                error_message TEXT
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id TEXT PRIMARY KEY,
                email TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                name TEXT,
                institution TEXT,
                created_at REAL
            )
        """)
        # Eski (client_id'siz) bir veritabanı üzerinden çalışıyorsak kolonu
        # sonradan ekle — var olan satırları bozmadan. Eski satırların
        # client_id'si NULL kalır, yani kimsenin "Son işler" listesinde
        # görünmezler (bilinmeyen sahip = kimseye gösterme, güvenli varsayım).
        try:
            conn.execute("ALTER TABLE jobs ADD COLUMN client_id TEXT")
        except sqlite3.OperationalError:
            pass  # kolon zaten var
        # Hesap sistemi öncesi işler için de aynı mantık: user_id NULL kalır,
        # bu işler artık hiçbir hesaba bağlı olmadığı için kimseye gösterilmez.
        try:
            conn.execute("ALTER TABLE jobs ADD COLUMN user_id TEXT")
        except sqlite3.OperationalError:
            pass  # kolon zaten var
        # Rıza kaydı: checkbox zaten upload formunda zorunlu (HTML required +
        # sunucu tarafı kontrol), ama bunu SADECE UI'da bırakmak yerine DB'ye
        # de yazıyoruz — KVKK md. 6 kapsamında ispat yükü veri sorumlusuna
        # ait olduğu için "kullanıcı X, Y tarihinde bu beyanı onayladı" kaydı
        # tutmak gerekiyor (kendisi hasta verisi değil, yükleyen doktorun
        # beyanının zaman damgası).
        try:
            conn.execute("ALTER TABLE jobs ADD COLUMN consent_given INTEGER DEFAULT 0")
        except sqlite3.OperationalError:
            pass
        try:
            conn.execute("ALTER TABLE jobs ADD COLUMN consent_at REAL")
        except sqlite3.OperationalError:
            pass
        # Otomatik veri silme: çıktılar silindiğinde bu alan doldurulur.
        try:
            conn.execute("ALTER TABLE jobs ADD COLUMN deleted_at REAL")
        except sqlite3.OperationalError:
            pass


def create_job(job_id, original_filename, client_id, user_id, consent_given=False):
    now = time.time()
    with db() as conn:
        conn.execute(
            "INSERT INTO jobs (id, original_filename, status, created_at, client_id, "
            "user_id, consent_given, consent_at) "
            "VALUES (?, ?, 'queued', ?, ?, ?, ?, ?)",
            (job_id, original_filename, now, client_id, user_id,
             1 if consent_given else 0, now if consent_given else None),
        )


def update_job(job_id, **fields):
    sets = ", ".join(f"{k} = ?" for k in fields)
    with db() as conn:
        conn.execute(f"UPDATE jobs SET {sets} WHERE id = ?", (*fields.values(), job_id))


def get_job(job_id):
    with db() as conn:
        row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        return dict(row) if row else None


def queue_position(job_id):
    """Kuyrukta kaçıncı sırada olduğunu döndürür (0 = şu an işleniyor/sırada ilk)."""
    with db() as conn:
        rows = conn.execute(
            "SELECT id FROM jobs WHERE status = 'queued' ORDER BY created_at ASC"
        ).fetchall()
    ids = [r["id"] for r in rows]
    return ids.index(job_id) if job_id in ids else -1


# ---------------------------------------------------------------------------
# Hesap sistemi (e-posta + şifre)
# ---------------------------------------------------------------------------

def create_user(email, password, name, institution):
    user_id = str(uuid.uuid4())
    with db() as conn:
        conn.execute(
            "INSERT INTO users (id, email, password_hash, name, institution, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (user_id, email.strip().lower(), generate_password_hash(password),
             name.strip() or None, institution.strip() or None, time.time()),
        )
    return user_id


def get_user_by_email(email):
    with db() as conn:
        row = conn.execute(
            "SELECT * FROM users WHERE email = ?", (email.strip().lower(),)
        ).fetchone()
        return dict(row) if row else None


def get_user_by_id(user_id):
    if not user_id:
        return None
    with db() as conn:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        return dict(row) if row else None


def current_user():
    return get_user_by_id(session.get("user_id"))


def login_required(view):
    """Girişi zorunlu kılan decorator. Giriş yoksa /login'e, nereden
    geldiğini unutmadan (next parametresiyle) yönlendirir."""
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("user_id"):
            return redirect(url_for("login", next=request.path))
        return view(*args, **kwargs)
    return wrapped


# ---------------------------------------------------------------------------
# Yüz kaldırma (defacing) — FastSurfer'a girmeden ÖNCE çalışır.
# HD-BET (Apache 2.0, saf PyTorch) + Quickshear (BSD-3) — ikisi de FSL/
# FreeSurfer'a bağımlı DEĞİL (pydeface/mridefacer gibi araçların aksine,
# onlar FSL'in kendi kısıtlayıcı — ticari kullanıma kapalı — lisansını
# arka planda devreye sokuyor). Amaç: ham T1 görüntüsü yüz-tanıma
# yazılımlarıyla hastayı teşhis edilebilir hale getirebiliyor (yayınlanmış
# literatürde defalarca gösterildi), sadece isim vermemek yeterli değil.
# ---------------------------------------------------------------------------

def deface_t1(input_path, work_dir):
    """input_path'teki T1'i yüzü kesilmiş bir kopyaya dönüştürür ve o
    kopyanın yolunu döndürür. Herhangi bir adım başarısız olursa exception
    fırlatır — sessizce orijinal (yüzü açık) görüntüye dönmüyoruz, bu
    savunmanın bütün amacını boşa çıkarır."""
    work_dir.mkdir(parents=True, exist_ok=True)
    brain_path = work_dir / "hdbet_brain.nii.gz"
    # HD-BET 2.x (nnU-Net v2 tabanlı, pip'ten kurulan güncel sürüm) çıktı
    # maskesini <çıktı_adı_uzantısız>_bet.nii.gz olarak adlandırıyor VE
    # --save_bet_mask verilmezse işi bitince kendi siliyor (bkz. HD_BET/
    # hd_bet_prediction.py: "if not keep_brain_mask: [os.remove(i) ...]").
    # İkisini de kaynak koddan doğruladık — eski sürümün "_mask.nii.gz"
    # adlandırması artık geçerli değil.
    mask_path = work_dir / "hdbet_brain_bet.nii.gz"
    defaced_path = work_dir / "defaced_t1.nii.gz"

    hdbet_proc = subprocess.run(
        ["hd-bet", "-i", str(input_path), "-o", str(brain_path), "--save_bet_mask"],
        capture_output=True, text=True, timeout=300,
    )
    if hdbet_proc.returncode != 0 or not mask_path.exists():
        raise RuntimeError(f"HD-BET başarısız (kod {hdbet_proc.returncode}): {hdbet_proc.stderr[-500:]}")

    quickshear_proc = subprocess.run(
        ["quickshear", str(input_path), str(mask_path), str(defaced_path)],
        capture_output=True, text=True, timeout=60,
    )
    if quickshear_proc.returncode != 0 or not defaced_path.exists():
        raise RuntimeError(f"Quickshear başarısız (kod {quickshear_proc.returncode}): {quickshear_proc.stderr[-500:]}")

    # Ara ürünler (maskesiz beyin, maske) artık gerekmiyor — sadece
    # defaced_path'i FastSurfer'a vereceğiz.
    brain_path.unlink(missing_ok=True)
    mask_path.unlink(missing_ok=True)
    return defaced_path


# ---------------------------------------------------------------------------
# Arka plan işçisi (worker) — GPU tek olduğu için TEK THREAD, sıralı işler
# ---------------------------------------------------------------------------

def run_fastsurfer_job(job_id, input_path):
    sid = f"job_{job_id[:8]}"
    update_job(job_id, status="running", started_at=time.time())
    deface_work_dir = UPLOAD_DIR / f"{job_id}_deface"
    defaced_path = None
    try:
        try:
            defaced_path = deface_t1(input_path, deface_work_dir)
        except Exception as e:  # noqa: BLE001
            update_job(job_id, status="error",
                       error_message=f"Yüz kaldırma (defacing) adımı başarısız oldu, işlem güvenlik gereği durduruldu: {e}",
                       finished_at=time.time())
            return

        cmd = [
            str(FASTSURFER_DIR / "run_fastsurfer.sh"),
            "--t1", str(defaced_path),
            "--sid", sid,
            "--sd", str(OUTPUT_DIR),
            "--fs_license", str(FS_LICENSE),
            "--py", FASTSURFER_PY_BIN,
            "--seg_only",
            "--vox_size", "1",  # ÖNEMLİ: kuyruk süresini öngörülebilir tutmak için
                                  # her zaman 1mm'e standardize ediyoruz (native
                                  # yüksek çözünürlük 30x daha uzun sürebiliyor).
        ]
        env = os.environ.copy()
        env["FASTSURFER_HOME"] = str(FASTSURFER_DIR)
        env["FREESURFER_HOME"] = FREESURFER_HOME_DIR

        proc = subprocess.run(
            cmd, cwd=str(FASTSURFER_DIR), env=env,
            capture_output=True, text=True, timeout=1800,  # 30 dk güvenlik sınırı
        )
        log_path = OUTPUT_DIR / sid / "fastsurfer_stdout.log"
        log_path.parent.mkdir(parents=True, exist_ok=True)
        log_path.write_text(proc.stdout + "\n---STDERR---\n" + proc.stderr)

        if proc.returncode != 0:
            update_job(job_id, status="error", error_message=f"FastSurfer çıkış kodu {proc.returncode}", finished_at=time.time())
            return

        stats_dir = OUTPUT_DIR / sid / "stats"
        report_path = OUTPUT_DIR / sid / "report.html"
        result = subprocess.run(
            [sys.executable, str(GENERATE_REPORT), str(stats_dir), str(report_path), "--sid", sid],
            capture_output=True, text=True,
        )
        if result.returncode != 0 or not report_path.exists():
            update_job(job_id, status="error", error_message=f"Rapor üretilemedi: {result.stderr[-500:]}", finished_at=time.time())
            return

        update_job(job_id, status="done", finished_at=time.time())
    except subprocess.TimeoutExpired:
        update_job(job_id, status="error", error_message="Zaman aşımı (30 dk)", finished_at=time.time())
    except Exception as e:  # noqa: BLE001
        update_job(job_id, status="error", error_message=str(e), finished_at=time.time())
    finally:
        # Kişisel sağlık verisi: işlenen girdi dosyasını (hem orijinal hem
        # yüzü kesilmiş kopyasını) sunucuda tutmuyoruz.
        try:
            input_path.unlink(missing_ok=True)
            if defaced_path is not None:
                defaced_path.unlink(missing_ok=True)
            if deface_work_dir.exists() and not any(deface_work_dir.iterdir()):
                deface_work_dir.rmdir()
        except Exception:
            pass


def worker_loop():
    while True:
        job_id, input_path = job_queue.get()
        run_fastsurfer_job(job_id, input_path)
        job_queue.task_done()


# ---------------------------------------------------------------------------
# Otomatik veri silme (KVKK — saklama süresinin sınırlılığı ilkesi)
#
# Girdi MR dosyaları (orijinal + yüzü kesilmiş kopya) zaten run_fastsurfer_job
# bitince HEMEN siliniyor (bkz. finally bloğu). Burada silinen, işlem
# TAMAMLANDIKTAN SONRA doktorun indirebilmesi için sunucuda tutulan ÇIKTI
# dosyaları (report.html, stats/, fastsurfer_stdout.log). RETENTION_DAYS gün
# sonra bunlar diskten silinir ve DB satırı yalnızca meta veriye indirgenir:
# job_id, kullanıcı, tarihler, durum — hiçbir hasta verisi kalmaz. Orijinal
# dosya adı da bilinçli olarak siliniyor, çünkü gerçek kullanımda dosya adı
# hastanın adını taşıyabiliyor (ör. DICOM klasörlerinde gördüğümüz gibi).
# ---------------------------------------------------------------------------

def purge_expired_jobs():
    cutoff = time.time() - (RETENTION_DAYS * 86400)
    with db() as conn:
        rows = conn.execute(
            "SELECT id FROM jobs WHERE deleted_at IS NULL "
            "AND status IN ('done', 'error') AND finished_at IS NOT NULL "
            "AND finished_at < ?",
            (cutoff,),
        ).fetchall()
        expired_ids = [r["id"] for r in rows]

    for job_id in expired_ids:
        sid = f"job_{job_id[:8]}"
        job_dir = OUTPUT_DIR / sid
        try:
            if job_dir.exists():
                shutil.rmtree(job_dir)
        except Exception as e:  # noqa: BLE001
            print(f"[purge] {job_id}: çıktı klasörü silinemedi, bu turda atlanıyor: {e}")
            continue  # DB'yi güncelleme — bir sonraki turda tekrar denenecek

        with db() as conn:
            conn.execute(
                "UPDATE jobs SET status='deleted', original_filename=?, "
                "error_message=NULL, deleted_at=? WHERE id=?",
                ("[silindi — saklama süresi doldu]", time.time(), job_id),
            )
        print(f"[purge] {job_id}: saklama süresi ({RETENTION_DAYS} gün) doldu, çıktılar silindi.")


def retention_loop():
    # Süreç ilk açıldığında da bir kere kontrol et (sunucu günlerce kapalı
    # kalmış olabilir, o sürede dolan işler ilk fırsatta temizlensin).
    while True:
        try:
            purge_expired_jobs()
        except Exception as e:  # noqa: BLE001
            print(f"[purge] beklenmeyen hata: {e}")
        time.sleep(3600)  # saatlik kontrol yeterli; saniye hassasiyeti gerekmiyor


# ---------------------------------------------------------------------------
# Web arayüzü
# ---------------------------------------------------------------------------

NAVBAR = """
<div style="display:flex; justify-content:space-between; align-items:center; max-width:640px; margin:0 auto 20px; padding:0 20px; font-size:13px; color:#666;">
  <span>türkbrain</span>
  <span>{{ user.email }} · <a href="/logout" style="color:#666;">çıkış yap</a></span>
</div>
"""

AUTH_STYLE = """
  body { font-family: system-ui, sans-serif; max-width: 420px; margin: 80px auto; padding: 0 20px; color: #0b0b0b; }
  h1 { font-size: 20px; }
  .card { background: #fcfcfb; border: 1px solid rgba(11,11,11,.1); border-radius: 12px; padding: 24px; }
  input[type=email], input[type=password], input[type=text] {
    width: 100%; box-sizing: border-box; padding: 9px 10px; margin: 6px 0 14px;
    border: 1px solid rgba(11,11,11,.2); border-radius: 8px; font-size: 14px;
  }
  label { font-size: 13px; color: #444; }
  button { background: #2a78d6; color: white; border: none; border-radius: 8px; padding: 10px 20px; font-size: 14px; cursor: pointer; width: 100%; }
  .error { background: #fbdada; color: #a11; border-radius: 8px; padding: 10px 14px; font-size: 13px; margin-bottom: 16px; }
  .switch { font-size: 13px; text-align: center; margin-top: 16px; color: #666; }
"""

LOGIN_PAGE = """
<!DOCTYPE html><html lang="tr"><head><meta charset="UTF-8">
<title>türkbrain — Giriş</title>
<style>""" + AUTH_STYLE + """</style></head>
<body>
  <h1>türkbrain'e giriş yap</h1>
  <div class="card">
    {% if error %}<div class="error">{{ error }}</div>{% endif %}
    <form method="POST">
      <label>E-posta</label>
      <input type="email" name="email" required autofocus>
      <label>Şifre</label>
      <input type="password" name="password" required>
      <button type="submit">Giriş yap</button>
    </form>
  </div>
  <p class="switch">Hesabın yok mu? <a href="/register">Kayıt ol</a></p>
</body></html>
"""

REGISTER_PAGE = """
<!DOCTYPE html><html lang="tr"><head><meta charset="UTF-8">
<title>türkbrain — Kayıt Ol</title>
<style>""" + AUTH_STYLE + """</style></head>
<body>
  <h1>türkbrain'de hesap oluştur</h1>
  <div class="card">
    {% if error %}<div class="error">{{ error }}</div>{% endif %}
    <form method="POST">
      <label>E-posta</label>
      <input type="email" name="email" required value="{{ email or '' }}">
      <label>Şifre (en az 8 karakter)</label>
      <input type="password" name="password" required minlength="8">
      <label>Ad Soyad (opsiyonel)</label>
      <input type="text" name="name" value="{{ name or '' }}">
      <label>Kurum (opsiyonel)</label>
      <input type="text" name="institution" value="{{ institution or '' }}">
      <button type="submit">Kayıt ol</button>
    </form>
  </div>
  <p class="switch">Zaten hesabın var mı? <a href="/login">Giriş yap</a></p>
</body></html>
"""

UPLOAD_PAGE = """
<!DOCTYPE html><html lang="tr"><head><meta charset="UTF-8">
<title>türkbrain — beyin MR volümetri (prototip)</title>
<style>
  body { font-family: system-ui, sans-serif; max-width: 640px; margin: 40px auto; padding: 0 20px; color: #0b0b0b; }
  h1 { font-size: 22px; }
  .card { background: #fcfcfb; border: 1px solid rgba(11,11,11,.1); border-radius: 12px; padding: 24px; }
  .disclaimer { background: #fff8ea; border: 1px solid #f0d99a; border-radius: 10px; padding: 12px 16px; font-size: 13px; color: #5c4a12; margin-bottom: 20px; }
  input[type=file] { margin: 16px 0; }
  button { background: #2a78d6; color: white; border: none; border-radius: 8px; padding: 10px 20px; font-size: 14px; cursor: pointer; }
  button:disabled { background: #ccc; }
  label.consent { font-size: 13px; display: flex; gap: 8px; align-items: start; margin: 16px 0; }
</style></head>
<body>
  """ + NAVBAR + """
  <h1>türkbrain — Beyin MR Volümetri (Prototip)</h1>
  <div class="disclaimer"><strong>Uyarı:</strong> Bu bir test/prototip sistemdir, halka açık üretim
  ortamı değildir. Yalnızca araştırma amaçlıdır, klinik tanı için kullanılamaz.
  Yüklenen MR görüntüsü (yüzü kesilmiş kopyası dahil) işlem bitince sunucudan
  hemen silinir. Üretilen rapor ve çıktı dosyaları ise en fazla
  {{ retention_days }} gün sunucuda tutulur; bu sürenin sonunda otomatik
  olarak silinir — raporunu/PDF'ini bu süre içinde indirmen gerekir.</div>
  <div class="card">
    <form method="POST" action="/upload" enctype="multipart/form-data">
      <p>T1 ağırlıklı MR görüntüsü yükle (.nii veya .nii.gz):</p>
      <input type="file" name="t1file" accept=".nii,.nii.gz" required>
      <label class="consent">
        <input type="checkbox" name="consent" required>
        Bu görüntüyü yalnızca araştırma amaçlı yüklediğimi; bu hasta için
        gerekli açık rızayı veya hukuki dayanağı (tedavi ilişkim
        kapsamındaki istisna dahil) kendi sorumluluğumda önceden almış
        olduğumu; ve sistemin prototip aşamasında olduğunu anladığımı beyan
        ve onaylıyorum.
      </label>
      <button type="submit">Yükle ve İşle</button>
    </form>
  </div>
  {% if recent %}
  <h3 style="margin-top:32px;">Son işler</h3>
  <ul>
    {% for j in recent %}
      <li><a href="/status/{{ j.id }}">{{ j.original_filename }}</a> — {{ j.status }}</li>
    {% endfor %}
  </ul>
  {% endif %}
</body></html>
"""

STATUS_PAGE = """
<!DOCTYPE html><html lang="tr"><head><meta charset="UTF-8">
<meta http-equiv="refresh" content="{{ refresh }}">
<title>türkbrain — İş Durumu</title>
<style>
  body { font-family: system-ui, sans-serif; max-width: 640px; margin: 60px auto; padding: 0 20px; }
  .badge { display: inline-block; padding: 4px 10px; border-radius: 6px; font-size: 12px; font-weight: 600; }
  .queued { background: #fff2cf; color: #8a5a00; }
  .running { background: #cde2fb; color: #184f95; }
  .done { background: #d6f0d6; color: #006300; }
  .error { background: #fbdada; color: #a11; }
  .deleted { background: #e6e6e2; color: #555; }
  .button-row { display: flex; flex-wrap: wrap; gap: 10px; margin-top: 16px; }
  a.button { display: inline-block; background: #2a78d6; color: white; padding: 10px 18px; border-radius: 8px; text-decoration: none; font-size: 14px; }
  a.button.secondary { background: #fcfcfb; color: #2a78d6; border: 1px solid #2a78d6; }
</style></head>
<body>
  """ + NAVBAR + """
  <h1>İş Durumu</h1>
  <p>Dosya: <strong>{{ job.original_filename }}</strong></p>
  <p>Durum: <span class="badge {{ job.status }}">{{ job.status }}</span></p>
  {% if job.status == 'queued' %}<p>Kuyrukta sıra: {{ position + 1 }}</p>{% endif %}
  {% if job.status == 'error' %}<p style="color:#a11;">Hata: {{ job.error_message }}</p>{% endif %}
  {% if job.status == 'deleted' %}
    <p style="color:#555; font-size:13px;">Bu işin çıktı dosyaları, saklama süresi
    ({{ retention_days }} gün) dolduğu için sunucudan otomatik olarak silindi.
    Rapor/PDF/Excel'e tekrar ihtiyacın olursa görüntüyü yeniden yüklemen gerekir.</p>
  {% endif %}
  {% if job.status == 'done' %}
    <div class="button-row">
      <a class="button" href="/report/{{ job.id }}">Raporu Görüntüle</a>
      <a class="button secondary" href="/export/pdf/{{ job.id }}">PDF indir</a>
      <a class="button secondary" href="/export/xlsx/{{ job.id }}">Excel indir</a>
      <a class="button secondary" href="/export/zip/{{ job.id }}">Tüm sonuçları indir (ZIP)</a>
    </div>
  {% elif job.status in ['queued', 'running'] %}
    <p style="color:#898781; font-size:13px;">Sayfa {{ refresh }} saniyede bir otomatik yenilenir.</p>
  {% endif %}
</body></html>
"""


def _owned_job_or_404(job_id):
    """İşi getirir ve şu anki kullanıcıya ait olduğunu doğrular. Ait değilse
    (ya da hesap sistemi öncesinden kalma, sahipsiz bir işse) 404 döner —
    var/yok bilgisini bile sızdırmamak için 403 yerine bilerek 404 kullanıyoruz."""
    job = get_job(job_id)
    if not job or job.get("user_id") != session.get("user_id"):
        abort(404)
    return job


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "GET":
        return render_template_string(REGISTER_PAGE, error=None)

    email = (request.form.get("email") or "").strip()
    password = request.form.get("password") or ""
    name = request.form.get("name") or ""
    institution = request.form.get("institution") or ""

    if "@" not in email or "." not in email.split("@")[-1]:
        return render_template_string(REGISTER_PAGE, error="Geçerli bir e-posta adresi gir.",
                                       email=email, name=name, institution=institution)
    if len(password) < 8:
        return render_template_string(REGISTER_PAGE, error="Şifre en az 8 karakter olmalı.",
                                       email=email, name=name, institution=institution)
    if get_user_by_email(email):
        return render_template_string(REGISTER_PAGE, error="Bu e-posta ile zaten bir hesap var.",
                                       email=email, name=name, institution=institution)

    user_id = create_user(email, password, name, institution)
    session["user_id"] = user_id
    session.permanent = True
    return redirect(url_for("index"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        return render_template_string(LOGIN_PAGE, error=None)

    email = (request.form.get("email") or "").strip()
    password = request.form.get("password") or ""
    user = get_user_by_email(email)
    if not user or not check_password_hash(user["password_hash"], password):
        return render_template_string(LOGIN_PAGE, error="E-posta veya şifre hatalı.")

    session["user_id"] = user["id"]
    session.permanent = True
    next_url = request.args.get("next")
    # Açık yönlendirme (open redirect) riskine karşı: next parametresi
    # sadece kendi sitemiz içinde bir yola izin verir, dış URL'e değil.
    if next_url and next_url.startswith("/"):
        return redirect(next_url)
    return redirect(url_for("index"))


@app.route("/logout")
def logout():
    session.pop("user_id", None)
    return redirect(url_for("login"))


@app.route("/")
@login_required
def index():
    client_id = get_client_id()
    user = current_user()
    with db() as conn:
        # Artık hesaba bağlı işler — farklı tarayıcı/cihazdan girsen bile
        # kendi işlerini görürsün (eskiden client_id cookie'sine bağlıydı).
        recent = conn.execute(
            "SELECT * FROM jobs WHERE user_id = ? ORDER BY created_at DESC LIMIT 10",
            (user["id"],),
        ).fetchall()
    return render_template_string(
        UPLOAD_PAGE, recent=[dict(r) for r in recent], user=user, retention_days=RETENTION_DAYS
    )


@app.route("/upload", methods=["POST"])
@login_required
def upload():
    client_id = get_client_id()
    user = current_user()
    f = request.files.get("t1file")
    if not f or f.filename == "":
        abort(400, "Dosya seçilmedi")
    if not request.form.get("consent"):
        abort(400, "Onay kutusu işaretlenmedi")

    filename = f.filename
    if not (filename.endswith(".nii.gz") or filename.endswith(".nii")):
        abort(400, "Yalnızca .nii veya .nii.gz kabul edilir")

    job_id = str(uuid.uuid4())
    ext = ".nii.gz" if filename.endswith(".nii.gz") else ".nii"
    dest = UPLOAD_DIR / f"{job_id}{ext}"
    f.save(dest)

    create_job(job_id, filename, client_id, user["id"], consent_given=True)
    job_queue.put((job_id, dest))

    return redirect(url_for("status", job_id=job_id))


@app.route("/status/<job_id>")
@login_required
def status(job_id):
    job = _owned_job_or_404(job_id)
    pos = queue_position(job_id) if job["status"] == "queued" else 0
    refresh = 5 if job["status"] in ("queued", "running") else 3600
    return render_template_string(
        STATUS_PAGE, job=job, position=pos, refresh=refresh, user=current_user(),
        retention_days=RETENTION_DAYS,
    )


@app.route("/report/<job_id>")
@login_required
def report(job_id):
    job = _owned_job_or_404(job_id)
    if job["status"] != "done":
        abort(404)
    sid = f"job_{job_id[:8]}"
    report_path = OUTPUT_DIR / sid / "report.html"
    if not report_path.exists():
        abort(404)
    return send_file(report_path)


@app.route("/export/xlsx/<job_id>")
@login_required
def export_xlsx(job_id):
    job = _owned_job_or_404(job_id)
    if job["status"] != "done":
        abort(404)
    sid = f"job_{job_id[:8]}"
    stats_dir = OUTPUT_DIR / sid / "stats"
    data = build_xlsx_bytes(stats_dir, sid)
    return send_file(
        io.BytesIO(data),
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        as_attachment=True,
        download_name=f"{sid}_volumetry.xlsx",
    )


@app.route("/export/pdf/<job_id>")
@login_required
def export_pdf(job_id):
    job = _owned_job_or_404(job_id)
    if job["status"] != "done":
        abort(404)
    sid = f"job_{job_id[:8]}"
    report_html = OUTPUT_DIR / sid / "report.html"
    if not report_html.exists():
        abort(404)
    data = build_pdf_bytes(report_html)
    return send_file(
        io.BytesIO(data),
        mimetype="application/pdf",
        as_attachment=True,
        download_name=f"{sid}_report.pdf",
    )


@app.route("/export/zip/<job_id>")
@login_required
def export_zip(job_id):
    job = _owned_job_or_404(job_id)
    if job["status"] != "done":
        abort(404)
    sid = f"job_{job_id[:8]}"
    job_dir = OUTPUT_DIR / sid
    data = build_zip_bytes(job_dir, sid)
    return send_file(
        io.BytesIO(data),
        mimetype="application/zip",
        as_attachment=True,
        download_name=f"{sid}_turkbrain_export.zip",
    )


if __name__ == "__main__":
    init_db()
    t = threading.Thread(target=worker_loop, daemon=True)
    t.start()
    t_retention = threading.Thread(target=retention_loop, daemon=True)
    t_retention.start()
    print(f"türkbrain prototip: http://localhost:5000 adresinde çalışıyor "
          f"(otomatik veri silme: {RETENTION_DAYS} gün)")
    # threaded=True: Flask'ın kendi istek karşılama kısmı aynı anda birden
    # fazla bağlantıyı işleyebilsin diye (biri sayfa yüklerken/dosya
    # yüklerken başkası bekletilmesin). FastSurfer işleme sırası bundan
    # etkilenmez — o hâlâ tek worker thread'inde, GPU tek olduğu için
    # kasıtlı olarak sıralı (job_queue).
    app.run(host="0.0.0.0", port=5000, debug=False, threaded=True)
