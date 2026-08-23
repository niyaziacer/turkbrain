# türkbrain — Kullanım Şartları ve Gizlilik Metni

*Taslak sürüm 0.2 — 22 Ağustos 2026*

> **Önemli:** Bu belge bir taslaktır, Claude (yapay zekâ) tarafından hazırlanmıştır ve resmi bir hukuki görüş yerine geçmez. Belge, gerçek hasta verisiyle kullanıma açılmadan önce bir avukat / KVKK danışmanı tarafından incelenmek üzere hazırlanmıştır. Köşeli parantez içindeki `[...]` ifadeler, hukuki inceleme veya operatörün kararıyla netleştirilmesi gereken açık noktaları işaret eder.

Bu metin iki amaca hizmet eder: (1) turkbrain'in mevcut teknik ve işlevsel tasarımını, hukuki danışmana somut bir inceleme konusu olarak sunmak; (2) sistemi kullanacak hekimlere, verilerinin nasıl işlendiğini ve kendilerinden ne beklendiğini açıkça anlatmak.

## 1. Sistemin Tanımı ve Amacı

türkbrain, FastSurfer tabanlı, otomatik beyin MR hacim analizi sağlayan, hâlen prototip aşamasında olan bir araçtır. Sistem, yüklenen T1 ağırlıklı MR görüntüsü üzerinde FastSurfer'ın `--seg_only` modunu kullanarak yapısal beyin hacimlerini hesaplar ve bunları bir rapor (HTML / PDF / Excel / ZIP) hâlinde sunar.

türkbrain bir klinik tanı aracı DEĞİLDİR. Ürettiği hiçbir çıktı, tek başına tanı veya tedavi kararı için kullanılamaz; yalnızca araştırma ve karar-destek amaçlıdır.

türkbrain şu an ticari bir ürün değildir; ücretsiz, kâr amacı gütmeyen bir prototiptir. Bu belge kapsamındaki taahhütler bu duruma göre yazılmıştır.

## 2. Kimler Kullanabilir

Sistem, ilgili sağlık verisi üzerinde meşru bir işleme dayanağına (örn. tedavi ilişkisi veya ayrıca alınmış açık rıza) sahip olduğunu beyan eden hekimler / araştırmacılar tarafından kullanılmak üzere tasarlanmıştır. Sistem, hastaların kendi görüntülerini doğrudan yüklemesi için tasarlanmamıştır.

Her yükleme öncesinde, yükleyen kullanıcı Madde 6'da sayılan hususları beyan ve kabul eder.

## 3. Toplanan ve Toplanmayan Veriler

türkbrain; hasta adı, T.C. kimlik numarası, doğum tarihi veya benzeri doğrudan kimlik bilgisini TALEP ETMEZ ve HİÇBİR AŞAMADA SİSTEME KAYDETMEZ. Sistem yalnızca aşağıdakileri işler:

- Yüklenen T1 MR görüntüsünün kendisi — yalnızca işlem süresince, geçici olarak;
- Hesap sahibi kullanıcıya (hekime) ait e-posta adresi ve opsiyonel ad / kurum bilgisi;
- İşe ait teknik meta veriler: iş kimliği, yükleme/başlama/bitiş zamanı, durum, ve rıza beyanının verildiği zaman damgası.

türkbrain, sistemden geçen görüntüdeki hastanın kimliğini bilmemektedir ve öğrenmeye çalışmayacaktır (bkz. Madde 7).

## 4. Veri İşleme Akışı

a) Görüntü yüklenir ve işlem sırasına alınır (tek GPU nedeniyle sıralı işlenir);

b) İşlem başlamadan önce görüntü otomatik olarak yüzü kaldırılmış (defaced) hâle getirilir (HD-BET + Quickshear). Bu adım başarısız olursa işlem güvenlik gereği tamamen durdurulur — yüzü açık görüntüyle asla devam edilmez (fail-closed tasarım);

c) Yüzü kaldırılmış görüntü FastSurfer (`--seg_only`) ile segmente edilir;

d) Sonuçlardan bir hacim raporu (HTML / PDF / Excel / ZIP) üretilir;

e) Orijinal ve yüzü kaldırılmış görüntü, işlem tamamlanır tamamlanmaz sunucudan kalıcı olarak silinir — hiçbir aşamada arşivlenmez;

f) Üretilen rapor / çıktı dosyaları en fazla 7 (yedi) gün sunucuda tutulur; bu süre dolduğunda otomatik ve geri döndürülemez şekilde silinir. Silme sonrasında veritabanında yalnızca işlemin var olduğuna dair meta veri (iş kimliği, tarihler, durum) kalır — dosya adı dâhil hiçbir tanımlayıcı bilgi saklanmaz.

## 5. Hukuki Dayanak (KVKK) — İnceleme Gerektiren Bölüm

*Bu bölüm, hukuki danışmanın en çok odaklanması gereken kısımdır; aşağıdaki nitelendirmeler bir öneri/varsayım olarak yazılmıştır, kesin değildir.*

Sistem, işlenen sağlık verisini 6698 sayılı KVKK'nın 6. maddesi kapsamında "özel nitelikli kişisel veri" olarak ele alır.

Öngörülen model: Yükleyen hekimin, kendi hastasıyla olan tedavi ilişkisi kapsamındaki istisnai işleme yetkisine (KVKK m.6/3) veya ayrıca alınmış açık rızaya dayandığı varsayılır. Bu dayanağın somut olarak var olup olmadığını doğrulamak, sistemin teknik kapasitesi dışındadır; bu konudaki sorumluluk, beyan eden yükleyici kullanıcıya aittir (bkz. Madde 6).

**[AÇIK NOKTA]** türkbrain'in bu ilişkideki rolünün — veri işleyen mi, ayrı bir veri sorumlusu mu, yoksa yalnızca bir araç sağlayıcısı mı — net şekilde nitelendirilmesi gerekmektedir. Bu taslakta "veri işleyen"e yakın bir konum öngörülmüştür; kesin nitelendirme hukuki incelemeyle teyit edilmelidir.

**[AÇIK NOKTA]** Sistem şu an bireysel bir operatör tarafından yürütülmektedir, kurumsal bir hukuki şemsiye (üniversite, hastane, etik kurul) altında değildir. Bunun VERBİS kaydı muafiyeti (KVKK Kurulu kararı 2025/1572) ve genel sorumluluk açısından sonuçları hukuki danışmanla değerlendirilmelidir.

## 6. Yükleyen Kullanıcının Taahhütleri

Sistemi kullanan her kullanıcı, her yükleme öncesinde aşağıdakileri beyan ve kabul eder:

a) Yüklediği görüntüyü yalnızca araştırma / karar-destek amacıyla yüklediğini;

b) İlgili hasta için gerekli açık rızayı veya hukuki dayanağı (tedavi ilişkisi istisnası dâhil) kendi sorumluluğunda, önceden almış olduğunu;

c) Sistemin prototip aşamasında olduğunu ve çıktılarının tek başına klinik karar için kullanılamayacağını anladığını;

d) Yükleyeceği görüntünün, üzerinde yükleme yetkisi bulunmayan üçüncü bir kişiye/kuruma ait bir veri olmadığını.

## 7. Operatörün Taahhütleri

türkbrain'i işleten taraf olarak:

a) Sistemden geçen görüntülerdeki hastaları kimliklendirme girişiminde bulunmayacağımızı; bu amaçla somut teknik önlemler (otomatik yüz kaldırma, fail-closed tasarım) uyguladığımızı;

b) Verileri, bu belgede açıkça belirtilenler dışında hiçbir üçüncü kişi veya kurumla paylaşmayacağımızı;

c) Madde 4'te belirtilen saklama sürelerine uyacağımızı ve bunu otomatik, insan müdahalesi gerektirmeyen bir teknik mekanizmayla uyguladığımızı;

d) Sistemi, mevcut prototip aşamasında ticari amaçla kullanmayacağımızı

taahhüt ederiz.

## 8. Güvenlik — Mevcut Durum ve Bilinen Sınırlamalar

Şeffaflık gereği, sistemin şu anki (prototip) aşamasındaki bilinen sınırlamaları açıkça belirtilir:

- Sistem şu an HTTPS/TLS şifrelemesi olmadan çalışmaktadır;
- Kullanılan sunucu (Flask geliştirme sunucusu), üretim ortamı için üreticisi tarafından önerilmeyen bir sunucudur;
- Hesap e-posta adresleri doğrulanmamaktadır — sistem yalnızca "aynı e-postayla giren aynı kişidir" varsayımına dayanır, gerçek kimlik doğrulaması yapılmamaktadır.

Bu sınırlamalar giderilmeden sistemin, kurum dışı ve çok sayıda kullanıcıya, gerçek hasta verisiyle açılması önerilmez.

## 9. Sorumluluğun Sınırlandırılması ve Garanti Reddi

*MRICloud (braingps.mricloud.org/terms) gibi benzer akademik araçların kullandığı standart "olduğu gibi sunulur" ifadesinden esinlenilmiştir; aşağıdaki paragraf bu yaklaşımı, Madde 4 ve Madde 7'deki veri koruma taahhütlerini ZAYIFLATMAYACAK şekilde daraltarak uygular.*

türkbrain "olduğu gibi" (as is) sunulmaktadır; sistemin kesintisiz çalışacağına, hatasız olacağına veya belirli bir amaca uygunluğuna dair açık ya da zımni hiçbir garanti verilmemektedir.

Sistemin ürettiği hacim ölçümleri ve raporlar, otomatik bir yazılım işleminin (FastSurfer segmentasyonu) çıktısıdır; görüntü kalitesi, hareket artefaktları, segmentasyon hataları veya yazılım kusurları nedeniyle hatalı olabilir. Sonuçların doğruluğunun teyidi ve yorumlanması, kullanıcının (hekimin) kendi mesleki sorumluluğundadır (bkz. Madde 1 ve Madde 6-c).

Yazılımın kullanımından doğabilecek dolaylı, arızi veya sonuç niteliğindeki zararlardan (iş kaybı, yanlış klinik yorum, veri kaybı dâhil) türkbrain'i işleten taraf sorumlu tutulamaz.

Bu madde, Madde 4 ve Madde 7'de belirtilen veri koruma taahhütlerini (defacing, saklama süresi sınırı, kimliklendirmeme) HİÇBİR ŞEKİLDE ortadan kaldırmaz veya sınırlamaz — bu taahhütler bu maddeden bağımsız olarak, ayrıca geçerliliğini korur. Bir garanti reddi, kanundan doğan veri koruma yükümlülüklerinin yerine geçemez; bu ayrımın hukuki incelemede teyit edilmesi önerilir.

## 10. İlgili Kişi (Hasta) Hakları

*Bu, hukuki incelemede özellikle netleştirilmesi gereken açık bir noktadır.*

Sistem hasta kimliğini bilmediği için, KVKK kapsamındaki "ilgili kişi" haklarının (bilgi talep etme, silme talep etme, itiraz vb.) doğrudan türkbrain'e yöneltilmesi mümkün değildir. Bu haklar, hastanın kendi hekimi / tedavi kurumu (veri sorumlusu) üzerinden kullanılmalıdır. Bu modelin KVKK açısından yeterliliği, hukuki incelemeyle teyit edilmelidir.

Hesap sahibi kullanıcılar (hekimler), kendi hesap bilgilerinin silinmesini `acerniyazi@gmail.com` üzerinden talep edebilir.

## 11. Değişiklikler

Bu belge, sistemin gelişimine ve hukuki danışmanlık sürecinin sonuçlarına göre güncellenebilir. Güncel sürüm her zaman `[yayın konumu — eklenecek]` adresinde bulunur.

## 12. İletişim

Prof. Dr. Niyazi Acer (emekli öğretim üyesi) — e-posta: `acerniyazi@gmail.com`

---

*Sürüm geçmişi*

*v0.1, 22 Ağustos 2026: İlk taslak, hukuki incelemeye sunulmak üzere hazırlandı.*

*v0.2, 22 Ağustos 2026: Madde 9 (Sorumluluğun Sınırlandırılması ve Garanti Reddi) eklendi — MRICloud'un kullanım şartlarından esinlenilmiştir, veri koruma taahhütlerini sınırlamayacak şekilde daraltılmıştır.*

*v0.3, 22 Ağustos 2026: Madde 12 (İletişim) doldu — geliştirici bilgisi (Prof. Dr. Niyazi Acer, emekli öğretim üyesi) eklendi; e-posta adresi hâlâ eklenecek.*

*v0.4, 23 Ağustos 2026: E-posta adresi (acerniyazi@gmail.com) Madde 10 ve Madde 12'ye eklendi.*
