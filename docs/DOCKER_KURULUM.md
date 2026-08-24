# türkbrain — Docker ile Kurulum (opsiyonel)

Bu rehber, türkbrain'i **Docker ile** çalıştırmak isteyen teknik meslektaşlar
içindir. **Var olan WSL/native kurulumun (bkz. `RUNBOOK.md`) yerine geçmez —
buna alternatif, opsiyonel bir yol.** Docker'ın avantajı: FastSurfer/
FreeSurfer/HD-BET kurulumunun WSL ortam sıralaması gibi kırılgan adımlarını
(`RUNBOOK.md`'deki "Kritik tuzak" notuna bakın) tek bir `docker compose up`
komutuna indirger. Dezavantajı: Docker Desktop + GPU passthrough'un kendi
kurulum adımları var, ve bu rehber henüz gerçek bir GPU üzerinde uçtan uca
test edilmedi (bkz. en alttaki "Bilinen durum" notu).

## 0. Gereksinimler

- Windows 10/11, WSL2 etkin
- NVIDIA GPU + güncel sürücü (test edilen referans donanım: RTX 4060 Laptop,
  8GB VRAM — WSL native kurulumla doğrulanmış, Docker ile henüz değil)
- [Docker Desktop](https://www.docker.com/products/docker-desktop/),
  kurulum sırasında **"Use WSL 2 based engine"** seçeneği işaretli olmalı
- Geçerli bir FreeSurfer lisans dosyası (`license.txt`)

## 1. Docker Desktop'ta GPU desteğini doğrula

Docker Desktop kurulduktan sonra, Ayarlar → Resources → WSL Integration'da
kullandığın WSL dağıtımının (ör. Ubuntu-24.04) işaretli olduğundan emin ol.
Sonra bir WSL terminalinde (Docker Desktop açıkken):

```bash
docker run --rm --gpus all nvidia/cuda:12.2.0-base-ubuntu22.04 nvidia-smi
```

Bu komut GPU'nu (ör. "RTX 4060 Laptop GPU") listeleyen bir tablo basmalı.
Basmıyorsa Docker ile devam etmeden önce bu adımı çöz — muhtemelen NVIDIA
sürücüsü güncel değil ya da Docker Desktop'ın WSL2 entegrasyonu kapalı.

## 2. Dosyaları yerleştir

Repodaki şu dosyaların hepsi **aynı klasörde** olmalı (repo kökü zaten bu
şekilde düzenli):

```
turkbrain/
├── Dockerfile
├── docker-compose.yml
├── .dockerignore
├── app.py                 (ortam değişkeni destekli sürüm)
├── export_utils.py
├── generate_report.py
└── license.txt            (FreeSurfer lisansın — SEN eklemelisin, repoda yok)
```

`license.txt` repoda **kasıtlı olarak yok** (kişisel/kuruma özel, asla
paylaşılmaz — bkz. `.gitignore`). Kendi FreeSurfer lisans dosyanı bu klasöre
kopyala, ya da `docker-compose.yml`'i değiştirmeden farklı bir yerde
tutmak istersen:

```bash
export TURKBRAIN_LICENSE_PATH=/mnt/c/Users/LENOVO/freesurfer/license.txt
```

şeklinde ortam değişkeniyle yolunu belirt (her `docker compose` komutundan
önce, aynı terminalde).

## 3. Derle ve çalıştır

```bash
cd ~/turkbrain   # Dockerfile'ın olduğu klasör
docker compose build
docker compose up -d
```

İlk `build` uzun sürebilir (temel imaj ~5GB + hd-bet/nnunetv2 kurulumu).
Bittiğinde:

```bash
docker compose logs -f
```

ile `türkbrain prototip: http://localhost:5000 adresinde çalışıyor` satırını
görmelisin. Tarayıcıda `http://localhost:5000` — upload formu açılmalı.

Durdurmak için:

```bash
docker compose down
```

(`down`, kalıcı veri volume'ünü SİLMEZ — bir sonraki `up`'ta işlerin durur.
Volume'ü de silmek istersen: `docker compose down -v`, ama bu TÜM iş
geçmişini kalıcı olarak yok eder.)

## 4. Kalıcı veri nerede?

Tüm upload/çıktı/iş kuyruğu veritabanı `turkbrain_data` adlı bir Docker
volume'ünde tutulur (konteynerin `/data` klasörü). Gerçek diskteki yerini
görmek için:

```bash
docker volume inspect turkbrain_docker-build_turkbrain_data
```

(volume adı, klasör adına göre değişebilir — `docker volume ls` ile tam
adını bul.)

## 5. Bilinen durum / dikkat

- **Bu rehber henüz gerçek bir GPU üzerinde uçtan uca (build → upload →
  FastSurfer çıktısı) test edilmedi.** HD-BET ve nnunetv2'nin, base imajın
  önceden kurulu CUDA'ya uygun torch sürümünü bozmadan kurulacağı pip
  bağımlılık analiziyle değerlendirildi (bkz. Dockerfile yorumları) ama bu
  garantili değil — ilk gerçek `docker compose build && docker compose up`
  denemesi muhtemelen en az bir tur hata ayıklama gerektirecek, tıpkı bu
  projedeki diğer yeni kurulum adımlarında olduğu gibi (HD-BET v2 maske
  dosya adı, WSL ortam sıralaması vb.).
- GPU passthrough Windows/WSL2 + Docker Desktop üzerinden çalışıyor ama
  FastSurfer'ın kendi resmi dokümantasyonu bu kombinasyonu ayrıntılı ele
  almıyor — adım 1'deki `nvidia-smi` testi geçmezse Docker ile devam etme.
- Bu, **mevcut WSL native kurulumun yerine geçmez** — o kurulum çalışıyor
  ve `RUNBOOK.md`'de belgeli. Docker sadece isteyen teknik meslektaşlar
  için ikinci bir seçenek.
