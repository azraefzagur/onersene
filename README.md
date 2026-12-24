# Önersene

## Yerelde EVREN / DeepSeek kullanımı

`py -3.12 -m pip install -r requirements.txt` ile bağımlılıkları kur. Proje kökündeki `.env` dosyasına aşağıdaki ayarları ekle:

```dotenv
AI_PROVIDER=evren
EVREN_API_KEY=buraya_kendi_anahtarin
EVREN_BASE_URL=https://evren-llmapi.ssyz.org.tr/v1
EVREN_MODEL=deepseek-v4.1-flash
ONERSENE_AI=on
```

`py -3.12 server.py` yerel `.env` dosyasını otomatik okur; mevcut ortam değişkenleri önceliklidir. Ayar değiştirince sunucuyu yeniden başlat. `.env` Git tarafından dışlanır ve web sunucusu üzerinden sunulmaz. Üretimde aynı değişkenleri sunucu ortamında tanımla. Gemini'ye dönmek için `AI_PROVIDER=gemini` ve `GEMINI_API_KEY` kullan; dış AI çağrılarını kapatmak için `ONERSENE_AI=off` ayarla.

EVREN bağlantısı sohbet, katalog seçimi ve bütçe planı için JSON yanıtlarını kullanır. Model erişimi ve kredi/kota koşulları EVREN hesabına bağlıdır.

## Önersene nedir

Bir semtte ne yapacağına karar veremediğinde Önersene, mekânları keşfetmene, aklındakileri kaydetmene ve sana uygun öneriler almana yardımcı olur. Bu yerel demo, Ankara’da Ankara Bilim Üniversitesi (Maltepe Kampüsü) çevresinde yedi kategoriden 55 kurgusal işletmeyle çalışır.

## Özellikler

| Aşama | Özellik |
|---|---|
| 1 | Keşif, kategori ve metin filtreleri, harita, hesap açmadan kaydetme, favoriler ve kişisel notlar |
| 2 | Hesap, oturum, tarayıcı verilerini hesaba aktarma ve tercih düzenleme |
| 3 | Özel listeler, paylaşım ve **Listemden öner** (arayüzden kaldırıldı; API duruyor) |
| 4 | Ziyaret kaydı, **Gittin mi?** kartı, değerlendirme ve mekân gizleme |
| 5 | Profil’de içgörüler, sebep unutma ve geçmişi sıfırlama |
| 6 | Ortak listeler, davetle üyelik ve oylama (arayüzden kaldırıldı; API duruyor) |
| 7 | Verileri indirme, yerel verileri temizleme ve hesabı silme |
| 8 | İşletme hesapları, işletme paneli, kampanyalar, menüler, Google ile giriş ve AI öneri asistanı |
| 9 | Profilde kayıtlı mekânlar, geçerli kampanyalar ve işletme panelinde kaydeden kişi sayısı |

## Kurulum ve çalıştırma

Python 3.11 veya üzeri gerekir. Ayrı bir veritabanı kurulumu gerekmez; bağımlılıkları (Flask ve Google Gen AI) kurmak için proje kökünde şu komutu çalıştır:

```sh
pip install -r requirements.txt
```

Ardından sunucuyu başlat:

- Windows: `py server.py`
- macOS veya Linux: `python3 server.py`

Tarayıcıda [http://127.0.0.1:5050](http://127.0.0.1:5050) adresini aç. Başka bir port için Windows PowerShell’de başlatmadan önce `$env:PORT = 5051` ayarla. macOS veya Linux’ta `PORT=5051 python3 server.py` kullan. Üretim ortamında geliştirme sunucusu yerine `waitress` (Windows uyumlu) veya `gunicorn server:app` gibi bir WSGI sunucusu kullanılmalıdır.

## Kaydedilenler (#18)

Keşif listesindeki yer imi, işletme detayındaki veya öneri kartındaki **Kaydet** düğmesi mekânı **Gitmek istediklerim** listesine ekler. Oturum açmadıysan girişten sonra aynı sayfaya dönüp tekrar Kaydet’e bas. Kampanyalar sayfasında veya işletme detayında kampanyayı ayrıca kaydedebilirsin.

Profil → Kaydedilenler bölümünde tüm mekânlarını ve geçerli kampanyalarını görebilir, kayıtları kaldırabilirsin. Süresi geçen veya yayından kaldırılan kampanyalar listede gizlenir. İşletme panelindeki sayı mekânı kaydeden tekil hesapları kapsar.

SQLite geçişi 6 ilk bağlantıda otomatik uygulanır. Örnek kampanyaların negatif kimlikleri demo dizisindeki sıraya bağlıdır. Bu sırayı koruyup yeni örnekleri sona ekle. İşletmenin sildiği kampanyanın kayıtları temizlenir. Hesap dışa aktarımına kayıtlı kampanya kimlikleri ve tarihleri dahildir.

Test için `python3 -B -m unittest discover -s tests -p test_saved_campaigns.py -v` çalıştır. Tarayıcıda iki farklı hesapla aynı kampanyayı açıp kayıtların bağımsız olduğunu, kaldırma ve sayfa yenileme sonrasındaki durumu kontrol et.

## Kullanım

1. **Kategoriler** sayfasında işletme adı, kategori ya da semt ara; kaydettiklerin, kampanyası olanlar, olanaklar (Wi-Fi, otopark vb.) ve en düşük puana göre süz, puana veya ada göre sırala. Filtreler adres çubuğunda saklanır, bağlantıyla paylaşılabilir. Bu sayfada harita yoktur; bir karta tıklayınca işletme detayı açılır, detaydaki **Haritada gör** işletmeyi ana sayfadaki haritada seçer.
2. Mekânı kaydet, detaydan durumunu seç ve kişisel not ekle. **Kaydettiklerim** anahtarından kayıtlarını süz.
3. Hesap oluştur veya giriş yap. Tarayıcıdaki veriler aktarılır. Aynı kaydın yeni tarihli sürümü korunur. Başarısız aktarım sonraki açılışta yeniden denenir. Profil’de bütçe, ortam ve beslenme tercihlerini düzenle.
4. Bir mekâna yol tarifi aç veya detaydan değerlendir. Yol tarifinden sonra keşifte **Gittin mi?** kartı çıkabilir. Varsayılan gecikme 60 dakikadır. Geçici deneme sunucusunda `ONERSENE_FEEDBACK_DELAY_MINUTES=0` ile kartı hemen deneyebilirsin. Gizlenen mekânları Profil’den yeniden görünür yapabilirsin.
5. Profil’deki içgörüleri incele. **Bunu unut** bir sebebi değerlendirmelerden kaldırır. **Tüm geçmişi sıfırla** ziyaretleri, değerlendirmeleri ve kapatılan kartları siler. Bu özet keşif sıralamasını değiştirmez.
6. Profil’de **Gizlilik ve veriler** bölümünden JSON indir, yalnızca bu tarayıcıdaki verileri temizle veya şifrenle hesabını sil.
7. Giriş ekranında **İşletme** seçeneğiyle işletme hesabı aç. İşletme hesapları haritayı görmez, **Özet** paneline gider. İşletme bilgilerini, fiziki şartları ve haritadaki konumu kaydet. Ardından kampanya ve menü ekle. Özet sayfası son 7 günün görüntülenme ve öneri sayılarını, yayındaki kampanyaları ve profil doluluğunu gösterir.
8. Kullanıcılar kampanyalı işletmeleri haritada turuncu işaretle görür, **Kampanyası olanlar** ile süzer ve **Kampanyalar** sayfasında listeler. Ana sayfadaki öneri asistanına ihtiyacını yaz. Asistan istenen kategoride, yakınlığa, aktif kampanyalara ve fiziki şartlara bakarak 3 işletme önerir; öneriler yandaki haritada numaralı işaretlerle öne çıkar. Ana sayfa açılınca tarayıcı konum izni ister; izin verilirse harita senin konumundan başlar ve konumun mavi noktayla gösterilir, **Konumuma dön** haritayı oraya geri getirir. İzin verilmezse harita Ankara Bilim Üniversitesi çevresinde açılır. Eski `/ai-chat` adresi ana sayfaya yönlenir.

### Google ile giriş ve Gemini

#### Google ile giriş (macOS / Linux)

1. Google Auth Platform’da uygulamayı yapılandır. Test hesaplarını Audience → Test users bölümüne ekle.
2. Clients → Create client → Web application seç. Authorized JavaScript origins alanına `http://localhost` ve `http://localhost:5050` adreslerini ayrı satırlarda ekle. Açılır pencere akışı için yönlendirme adresi gerekmez.
3. Proje dizininde aşağıdaki örnek değeri kendi Client ID değerinle değiştir. Client Secret veya JSON dosyasını projeye ekleme.

```sh
export GOOGLE_CLIENT_ID="YOUR_CLIENT_ID.apps.googleusercontent.com"
python3 server.py
```

4. [Önersene](http://localhost:5050) adresini aç. Kimlik tanımlı değilse düğme gizlenir. Terminali yeniden açarsan değişkeni tekrar tanımla.

**Tarayıcıda kontrol**

- Kullanıcı ve İşletme sekmelerinden iki ayrı yeni hesapla giriş yap. İşletme için Özet panelini kontrol et. Sayfayı yenilediğinde aynı hesap açık kalmalı.
- Google girişinde ilk kayıt için 201, sonraki giriş için 200 beklenir. Girişten sonra çağrılan `/api/me/saved`, `/api/me/hidden` ve `/api/auth/me` istekleri 200 dönmeli. Oturum açmadan önceki 401 normaldir.
- E-posta ve şifreyle açılmış ayrı bir test hesabında bir mekân kaydet. Çıkış yapıp aynı adresle diğer sekmeden Google girişini dene. Kayıtlı mekân ve hesap türü korunmalı.
- Düğmeyi iki temada kontrol et. İptal ve geçersiz istemci kimliği denemelerinde gösterilen mesajı kaydet. Ardından doğru kimlikle yeniden başlat.

**Otomatik kontrol** — `python3 -B -m unittest discover -s tests -p test_google_session.py -v` komutu geçici veritabanında çalışır. Google yanıtı taklit edilir. JSON içeren bir çerezin oturum çerezinden önce veya sonra gelmesini sınar. Gerçek Google girişi ayrıca denenmelidir.

#### Gemini

Mac üzerinde proje klasöründe `bash baslat-mac.sh` çalıştır. Anahtarı [Google AI Studio](https://aistudio.google.com/apikey) üzerinden al. İstendiğinde terminale yapıştır. Yazarken görünmez ve betik anahtarı dosyaya kaydetmez. Boş bırakırsan yerel mod açılır. http://127.0.0.1:5050 adresine git.

Diğer ortamlarda sunucunun gizli ortam değişkenlerine `GEMINI_API_KEY` ekleyip yeniden başlat. Render'da Environment bölümünü kullan. Varsayılan model `gemini-3.8-flash`. Erişimin olan bir Flash modelini `GEMINI_MODEL` ile seçebilirsin. Anahtarı tarayıcı koduna veya Git'e ekleme. `ONERSENE_AI=off` ile dış çağrıları kapatabilirsin.

Sohbet ve arama aynı kutuda çalışır. "Bugün yoruldum" ile başlayıp sohbet edebilir, "Şimdi sessiz bir kafe bul" ile aramaya geçebilirsin. Sohbet mesajları haritadaki yerleri değiştirmez. Yeni sohbet düğmesi geçmişi ve işaretleri temizler. Bağlam, sayfa açıkken bellekte tutulan son altı mesaj çiftidir. Yerel modda sohbet sınırlı kalıplarla çalışır.

Sohbet tek Gemini çağrısı kullanır. Her arama en fazla iki Gemini çağrısı yapar. İlk çağrı mesajı ve son altı konuşma turundaki soruları, yanıtları ve önerilen işletme adlarını yorumlar. Sunucu katalogdaki adres, özellik, ürün ve saat verilerini filtreler. İkinci çağrı uygun adaylar arasından en fazla üç yer seçer. Bu aşamada işletme bilgileri, mesafe, son öneriler, kullanıcı tercihleri ve eşleşme gerekçeleri Google'a iletilebilir. Ham GPS koordinatları ayrı bir alan olarak gönderilmez. Ücret veya kota kullanımı oluşabilir. `AI_REQUESTS_PER_HOUR` uygulama isteği sınırını belirler (varsayılan 30).

“Gemini” model seçimini, “Gemini analizi · Yerel filtreler” yalnızca ilk aşamanın kullanıldığını, “Yerel kurallar kullanıldı” çevrimdışı sıralamayı gösterir. Bağlantı veya model erişimi sorunu olduğunda sunucu günlüğüne bak. `aiEnabled` yapılandırmayı gösterir, canlı erişimi doğrulamaz. Yerel mod sınırlı Türkçe kalıplarını tanır. Adres ve menü verisi eksikse sonuç çıkmayabilir. Nöbetçi eczane verisi yoktur.

Test komutu `python -m unittest discover -s tests`. Gerçek API ile isteğe bağlı deneme için aynı terminalde ortam anahtarı tanımlıyken `python scripts/verify_gemini_ai.py --require-ai` çalıştır. Bu deneme en fazla 20 API çağrısı yapabilir.

## Mimari

| Dosya | Görev |
|---|---|
| `index.html`, `style.css` | Sayfa kabuğu, açık ve koyu tema, duyarlı düzen |
| `ui.css`, `icons.js` | Ortak renk değişkenleri ve bileşen stilleri; tek simge ailesi (satır içi SVG). Yeni simge eklerken metin karakteri veya emoji yerine `icons.js` kullanılır |
| `discovery.js`, `discovery-map.js` | Rotalar, filtreler, keşif listesi ve MapLibre haritası |
| `saved-store.js` | Tarayıcı depolaması, oturum önbelleği, veri aktarımı |
| `account.js` | Giriş, kayıt, tanışma, Profil ve gizlilik |
| `feedback.js` | Değerlendirme, geçmiş ve içgörüler |
| `server.py`, `data/demo.json` | Flask uygulama fabrikası (`create_app`), ortak hata/CSRF katmanı, statik dosya/SPA sunumu ve örnek işletme verileri |
| `account_api.py`, `auth.py` | Hesap, oturum, kayıtlı mekânlar ve tercihler Blueprint'i; şifre özeti ve hız sınırı |
| `business_api.py` | İşletme paneli, kampanyalar, menü, fotoğraf yükleme ve AI öneri Blueprint'i |
| `feedback_api.py`, `privacy_api.py` | Ziyaret, değerlendirme, gizleme, içgörüler ve kişisel veri Blueprint'leri |
| `storage.py` | SQLite bağlantıları ve şema migrasyonları |

```text
Tarayıcı modülleri
  ├─ Hesapsız veriler → localStorage
  └─ HTTP → server.py (Flask ve Google Gen AI)
       ├─ Keşif & statik/SPA → data/demo.json, index.html
       └─ Blueprint'ler → account_api / business_api / feedback_api / privacy_api
                            └─ storage.py → SQLite
```

## API

Durum değiştiren yeni uç noktalar `X-Onersene-Request: 1` başlığını ve gövde varsa `application/json` içerik türünü bekler. Örnek filtre: `/api/businesses?categoryId=2&q=kafe`. Arama yanıtı `items` ve `total` içerir.

| Yöntem | Yol | Oturum | Açıklama |
|---|---|---|---|
| GET | `/api/categories`, `/api/businesses`, `/api/businesses/{id}`, `/api/businesses/search` | Hayır | Örnek kategoriler, keşif, detay ve arama |
| GET | `/api/locations/…`, `/api/campaigns`, `/api/visits/frequent`, `/api/yeri/status` | Hayır | Mevcut demo yanıtları |
| POST | `/api/auth/register`, `/api/auth/login`, `/api/auth/logout` | Hayır | Hesap oluştur, oturum aç veya çerezi temizle |
| POST | `/api/auth/forgot-password`, `/api/auth/reset-password` | Hayır | Tek kullanımlık, 1 saatlik e-posta bağlantısıyla şifre sıfırlama |
| GET | `/api/auth/me` | Evet | Kendi hesabını oku |
| GET, PUT | `/api/me/preferences` | Evet | Tercihleri oku veya kaydet |
| GET | `/api/me/saved-campaigns` | Evet | Oturum sahibinin geçerli kampanyaları |
| PUT, DELETE | `/api/me/saved-campaigns/{id}` | Evet | Kampanya kaydet veya kaldır (gövdesiz) |
| GET | `/api/me/saved` | Evet | Kayıtlı mekânları oku |
| PUT, DELETE | `/api/me/saved/{businessId}` | Evet | Kayıt ekle, güncelle veya kaldır |
| POST | `/api/me/import` | Evet | Tarayıcı verilerini hesaba aktar |
| POST | `/api/visits`, `/api/feedback` | Evet | Ziyaret veya değerlendirme kaydet |
| GET | `/api/me/visits`, `/api/me/feedback`, `/api/me/feedback-prompts` | Evet | Geçmişi veya uygun kartı getir |
| POST | `/api/me/feedback-prompts/{visitId}/dismiss` | Evet | Kartı kapat |
| DELETE | `/api/me/feedback/{id}`, `/api/me/feedback` | Evet | Tek değerlendirmeyi sil veya onayla geçmişi sıfırla |
| GET | `/api/me/hidden` | Evet | Gizlenen mekânları getir |
| PUT, DELETE | `/api/me/hidden/{businessId}` | Evet | Mekânı gizle veya yeniden göster |
| GET | `/api/me/insights` | Evet | İçgörüleri getir |
| DELETE | `/api/me/insights/reasons/{code}` | Evet | Sebebi unut |
| GET | `/api/me/export` | Evet | Kişisel verileri JSON olarak indir |
| PATCH, PUT | `/api/me/profile` | Evet | Görünen adı (`displayName`) güncelle |
| PUT | `/api/me/password` | Evet | Şifre değiştir veya şifresiz Google hesabına şifre tanımla (diğer oturumları kapatır) |
| DELETE | `/api/me` | Evet | Şifre doğrulamasıyla (veya şifresiz Google hesaplarında e-posta onayıyla) hesabı sil |
| POST | `/api/auth/google` | Hayır | Google kimlik belirteciyle giriş veya kayıt (`role`: `user` ya da `business`) |
| GET | `/api/config`, `/api/amenities`, `/api/campaigns` | Hayır | Google istemci kimliği, fiziki şartlar ve aktif kampanyalar |
| GET | `/api/businesses/{id}/extras` | Hayır | Fiziki şartlar, çalışma saatleri, kampanyalar ve menü |
| GET | `/api/businesses/{id}/reviews` | Hayır | İşletmenin ortalama puanı ve kullanıcı yorumları |
| POST | `/api/businesses/{id}/reviews` | Evet | İşletmeye 1–5 puan ve isteğe bağlı yorum ekle veya güncelle |
| PUT, DELETE | `/api/businesses/{id}/reviews/me` | Evet | Kullanıcının kendi değerlendirmesini ekle, güncelle veya sil |
| POST | `/api/ai/recommend` | Hayır | `message`, isteğe bağlı konum ve kısaltılmış konuşma geçmişiyle (`history`, en fazla 6 tur, yalnızca tarayıcı belleğinde tutulur) 3 öneri |
| GET | `/api/my/dashboard` | İşletme | Özet sayfası verileri |
| GET, POST, PUT | `/api/my/business` | İşletme | İşletme bilgilerini oku, oluştur veya güncelle |
| GET | `/api/my/geocode?q=...` | İşletme | Adresten harita koordinatı öner (sunucu üzerinden Nominatim) |
| GET, POST | `/api/my/campaigns`, `/api/my/menu` | İşletme | Kampanyaları veya menüyü listele, ekle |
| PUT, DELETE | `/api/my/campaigns/{id}`, `/api/my/menu/{id}` | İşletme | Kaydı güncelle veya sil |
| GET, POST | `/api/my/photos` | İşletme | İşletme fotoğraflarını listele veya JPEG/PNG/WebP (en fazla 2 MB, en fazla 5 adet) yükle |
| PUT, DELETE | `/api/my/photos/{id}` | İşletme | Fotoğrafı kapak yap veya sil |
| GET | `/uploads/{filename}` | Hayır | Yüklenmiş işletme fotoğrafını getir |

`/api/auth/register` isteğe bağlı `role` alanı alır. Hesap yanıtlarında `role` alanı bulunur.

## Veritabanı

SQLite dosyası ihtiyaç duyulduğunda `var/onersene.db` konumunda oluşturulur. `ONERSENE_DB` farklı bir dosya seçer. Örneğin `ONERSENE_DB=/tmp/onersene-deneme.db PORT=5099 python3 server.py` ayrı bir demo veritabanı kullanır.

### Yedekleme ve geri yükleme

SQLite'ın çevrimiçi yedekleme API'si (`backup.py`) ile WAL kipindeyken bile tutarlı ve bütünlüğü (`PRAGMA integrity_check`) doğrulanmış yedek alınabilir:

```sh
# Yedek al (isteğe bağlı: sunucu dışı klasör veya bulut mount yolu)
python3 backup.py backup --remote-dir /mnt/backups/onersene --keep-days 14

# Mevcut yedekleri listele veya doğrula
python3 backup.py list
python3 backup.py verify var/backups/onersene-20261218T030000Z.db

# Geri yükle (önce sunucuyu durdur; işlem öncesi otomatik emniyet yedeği alınır)
python3 backup.py restore var/backups/onersene-20261218T030000Z.db
```

Günlük otomatik yedekleme için Linux sunucularda cron (`0 3 * * * cd /srv/onersene && ONERSENE_BACKUP_REMOTE_DIR=/mnt/backups python3 backup.py backup`), Windows'ta Görev Zamanlayıcı kullanılabilir. Şema değişiklikleri `storage.py` içindeki sürümlü `MIGRATIONS` tablosuyla ileriye dönük ve tek seferlik işlem (transaction) olarak uygulanır.

Migrasyon 1 hesap, oturum, kayıt ve tercih tablolarını kurar. Migrasyon 2 listeleri, 3 üyelikleri ve oyları, 4 ziyaretleri, değerlendirmeleri ve gizlemeyi ekler. Migrasyon 5 hesap türünü ve Google bağlantısını (`user_accounts`), işletme sahiplerinin işletmelerini, kampanyalarını, menülerini ve günlük sayaçlarını ekler. Migrasyon 6 kayıtlı kampanyaları, Migrasyon 7 işletme fotoğraflarını (`business_photos`), Migrasyon 8 kullanıcı puan ve yorumlarını (`business_reviews`), Migrasyon 9 kampanya hatırlatmalarını, Migrasyon 10 kupon kullanım tablolarını (`campaign_redemptions`), Migrasyon 11 tek kullanımlık şifre sıfırlama jetonlarını (`password_reset_tokens`), Migrasyon 12 yönetici rolü (`admin`), hesap askıya alma (`user_accounts.suspended_at`), içerik kaldırma (`removed_at`) ve denetim kaydını (`admin_actions`), Migrasyon 13 işletme doğrulama durumlarını (`status`, `status_note`, `submitted_at`, `reviewed_at`, `reviewed_by`), Migrasyon 14 ise kampanya görselleri (`image_filename`) ile kampanya bazlı istatistikleri (`campaign_stats`) ekler; değerlendirmeler 500 karakter uzunluk ve saatlik hız sınırına (`REVIEW_WRITES_PER_HOUR`, varsayılan 20) tabidir. Şifre sıfırlama e-postaları için SMTP ayarları `ONERSENE_SMTP_HOST`, `ONERSENE_SMTP_PORT` (varsayılan 587), `ONERSENE_SMTP_USER`, `ONERSENE_SMTP_PASSWORD`, `ONERSENE_SMTP_FROM`, `ONERSENE_SMTP_TLS` ve `ONERSENE_BASE_URL` ortam değişkenlerinden okunur. İşletme fotoğrafları tahmin edilemez dosya adlarıyla yerel `var/uploads` klasöründe (`ONERSENE_UPLOAD_DIR` ile değiştirilebilir) saklanır; ek paket gerektirmemek için sunucu tarafında yeniden boyutlandırma yerine katı tür (JPEG/PNG/WebP sihirli bayt kontrolü) ve 2 MB boyut sınırı uygulanır. Sahiplerin işletmeleri 1000’den başlayan kimlikler alır; örnek işletmeler, kampanyaları ve menüleri `data/demo.json` dosyasından gelir. Hesap verilerini sıfırlamak için sunucuyu durdur, gerekiyorsa veritabanını yedekle, ardından seçilen veritabanı dosyasını ve varsa yanındaki `-wal` ile `-shm` dosyalarını sil. İlk hesap isteğinde şema yeniden oluşturulur. Tarayıcı verileri Profil’den ayrıca temizlenir.

## Yönetici paneli ve işletme doğrulama

Kayıtlı bir hesaba yönetici yetkisi vermek için:

```sh
python3 server.py --make-admin yonetici@ornek.com
```

Yönetici rolüne sahip kullanıcılar profil yan menüsünden veya doğrudan `/admin` adresinden yönetici paneline erişebilir. Panelde:
- **Özet:** Toplam kullanıcı, askıdaki hesap, işletme ve onay bekleyen başvuru sayıları.
- **Başvurular:** İşletme sahiplerinin `/panel` üzerinden doğrulama için gönderdiği (`POST /api/my/business/submit`) taslak/reddedilmiş işletmeleri onaylama veya gerekçeli reddetme; onaylı işletmeler keşif kartlarında ve detayda **Doğrulanmış işletme** rozeti alır.
- **İşletmeler, Kampanyalar, Kullanıcılar:** Anlık arama filtresi, erişilebilir gerekçe modalıyla yayından kaldırma/geri alma ve hesap askıya alma.
- **İşlem kaydı:** Tüm yönetici işlemlerinin tarihçe ve gerekçe denetim kaydı (`admin_actions`); filtrelenen kayıtlar formül enjeksiyonuna karşı korumalı UTF-8 **CSV İndir** düğmesiyle dışa aktarılabilir.
- **Sistem & Yedek:** `GET /api/admin/system` ile veritabanı boyutu, şema sürümü, yüklenen dosya sayısı ve yedek durumu izlenir; `POST /api/admin/backup` ile bütünlüğü doğrulanmış çevrimiçi SQLite yedeği alınır.

## Yapay zekâ bütçe planlamasında kampanya indirimleri (#150)

- **`budget_discounts.py`:** Yüzde (`%20`, `15%`) ve sabit tutar (`50 TL`, `₺75,50`) indirimlerini `Decimal` hassasiyetiyle ayrıştırır; `1+1`, ücretsiz, süresi dolmuş, gelecek tarihli, pasif, tükenmiş veya kaldırılmış kampanyaları otomatik dışlar.
- **Tekil ve çifte indirim korumalı hesaplama:** Her sipariş veya durak için birikmeyen (non-stackable) en yüksek avantajlı tek kampanya uygulanır; aynı kampanya kimliğinin tekrar kullanılması engellenir.
- **Tükenen ürünlerin dışlanması:** `catalog_ai.py` ve `onersene_trip.py`, `isAvailable: false` işaretli ürünleri bütçe planından ve menü önerisinden çıkarır.
- **Şeffaf arayüz:** Sohbet ve plan kartlarında liste fiyatı, uygulanan kampanya indirimi, indirimli toplam ve kalan bütçe ayrı ayrı gösterilir; işletme paneli kampanya formu girilen etiketin AI bütçe hesabına uyumluluğunu canlı önizler.
- **Görsel desteği:** İşletme panelinde menü ürünleri ve kampanyalar için görsel yükleme/önizleme desteklenir.
- **Keşif kolaylıkları:** `/categories` sayfasındaki **Şansımı dene** düğmesi görünür (öncelikle açık) işletmeler arasından rastgele seçim yapar; `/` kısayolu arama veya asistan girişine odaklanır.

## Güvenlik ve gizlilik

Şifreler rastgele salt ile scrypt, bu işlev yoksa 600.000 yinelemeli PBKDF2-SHA256 kullanılarak özetlenir. Scrypt ile oluşturulan hesaplar için scrypt destekli bir Python gerekir. Oturum çerezi `HttpOnly` ve `SameSite=Lax` kullanır. Veritabanında token’ın SHA-256 özeti saklanır. HTTPS için `ONERSENE_SECURE_COOKIE=1` ayarlanabilir. Kayıt, hatalı giriş ve hesap silme doğrulaması hız sınırına tabidir. Kullanıcıya özel veriye yetkisiz erişim `404` döndürür.

Tüm HTTP yanıtlarına `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin` ve `Permissions-Policy` başlıkları; HTML yanıtlarına ek olarak `Content-Security-Policy` başlığı eklenir. Üretim `Dockerfile` dosyası konteyneri `root` olmayan `appuser` kullanıcısıyla çalıştırır ve `/api/health` uç noktası üzerinden `HEALTHCHECK` tanımlar. Uygulama temel PWA desteği için `/favicon.svg` (`/favicon.ico`) ve `/manifest.json` dosyalarını sunar.

Konum sunucuda saklanmaz veya erişim günlüğüne yazılmaz. Dışa aktarılan JSON; şifre özeti, oturum, paylaşım ve davet token’ları ile başka kişilerin kimliğini içermez. Hesap silindiğinde tüm oturumlar ve hesaba bağlı kayıtlar silinir. Başkalarının ortak listelerine eklenen mekânlar **Silinmiş kullanıcı** etiketiyle kalır. Yerel veri temizliği tema tercihini korur. [Gizlilik bilgilendirmesini aç](/privacy).

## Test

```text
# Birim ve entegrasyon testleri
py -B -m unittest discover -s tests -v
python3 -B -m unittest discover -s tests -v

# Tarayıcı uçtan uca (Playwright E2E) testleri
python3 -B -m unittest discover -s tests/e2e -v
```

| Test dosyası | Kapsam |
|---|---|
| `test_demo_api.py`, `test_demo_data.py` | Keşif, arama ve örnek veri tutarlılığı |
| `test_existing_contract.py`, `test_security_headers.py`, `test_pwa_assets.py` | HTTP sözleşmesi, güvenlik başlıkları, Docker sertleştirmesi, favicon ve PWA manifest |
| `test_auth_api.py`, `test_saved_api.py` | Kimlik doğrulama, uyumluluk, kayıt, tercihler ve aktarım |
| `test_feedback_api.py`, `test_insights_api.py` | Ziyaret, değerlendirme, gizleme ve içgörüler |
| `test_privacy_api.py` | Dışa aktarma, hesap silme ve süresi dolmuş oturumlar |
| `test_business_api.py`, `test_business_verification.py`, `test_verification_ui.py` | İşletme hesapları, doğrulama akışı, kampanya/menü yönetimi, görseller ve AI önerileri |
| `test_admin_api.py`, `test_admin_ui.py` | Yönetici paneli, moderasyon, askıya alma ve işlem kaydı |
| `tests/e2e/test_e2e_flows.py` | Chromium üzerinde ana sayfa, filtreler, profil, işletme paneli, yönetici paneli ve mobil taşma kontrolü |

## Sınırlar

Demo işletme verileri `data/demo.json` dosyasında kurgusaldır. MapLibre, OpenFreeMap ve Google Fonts için internet bağlantısı gerekir. Harita yüklenemediğinde liste, arama ve detay kullanılabilir.

**Adres-konum arama (Geocoding):** İşletme panelindeki "Haritada bul" özelliği sunucu üzerinden ücretsiz OpenStreetMap **Nominatim** servisini (`geocoder.py`) kullanır. Nominatim kullanım koşulları gereği sunucu istekleri `User-Agent` başlığıyla (`ONERSENE_GEOCODE_USER_AGENT` ile özelleştirilebilir), saniyede en fazla 1 istek sınırı, kullanıcı başına saatlik 30 istek sınırı (`GEOCODE_REQUESTS_PER_HOUR`) ve bellek içi önbellekle gönderilir. Harici servis anahtarı gerektirmez ve varsa sunucuda kalır (`ONERSENE_GEOCODE_URL`). Servis yanıt vermezse veya adres bulunamazsa mevcut haritaya tıklayarak/işaretçi sürükleyerek konum seçme akışı kesintisiz çalışmaya devam eder.

**Puanı olmayan yeni işletmeler:** Panelden yeni eklenen ve henüz puanı (`rating: null`) olmayan işletmelere uygulamanın her yerinde tek kural uygulanır:
- **Puan filtresi:** "En düşük puan" seçiliyken "Yeni işletmeleri de göster" seçeneği varsayılan olarak açıktır (`includeNew=0` ile kapatılabilir), böylece yeni işletmeler haksız yere gizlenmez.
- **Puana göre sıralama:** Puanlı işletmeler yüksekten düşüğe listelenir; puanı olmayan yeni işletmeler onların altında ayrı bir **"Yeni işletmeler (henüz puanlanmamış)"** grubunda gösterilir.
- **Öneri asistanı:** Kural tabanlı sıralamada tek sabit nötr değer (`recommend.UNRATED_NEUTRAL_RATING = 3.5`) kullanılır; Gemini'ye ise `puan: null` ve `yeniIsletme: true` bilgisi açıkça iletilir.

E-posta doğrulama yok. Yalnızca Google ile açılan şifresiz hesaplar Profil → Hesap ve gizlilik bölümünden e-posta onayıyla silinebilir veya hesaba sonradan şifre tanımlanabilir. Arayüz Türkçedir. Gizlilik metni demo amaçlıdır ve hukuki inceleme gerektirir. ASP.NET Core, SQL Server, Dapper ve JWT bu demonun kurulumunda kullanılmıyor.

## Yol haritası

Gerçek işletme verileri, doğrulanmış hesaplar ve işletme fotoğrafları sonraki çalışmalar için değerlendirilebilir.

## Kampanya hatırlatmaları

Profil → Tercihler içindeki Kampanya hatırlatmaları varsayılan olarak açıktır.
Türkiye saatine göre son üç günde bildirim bandı görünür. Kapatılan uyarı ertesi gün tekrar gösterilebilir.
Süresi geçen veya durdurulan kampanyanın bildirimi görüntülendiğinde işaretlenir.
GET /api/me/campaign-reminders oturum sahibinin tercih ve bildirimlerini döndürür.
PUT aynı adreste `{"enabled":false}` veya `{"dismiss":[1]}` kabul eder.
Tercihler ve kapatmalar SQLite içinde kullanıcıya bağlıdır. Böylece farklı cihazlarda aynı seçim geçerlidir.
Bu sürüm yalnızca uygulama içinde çalışır. Tarayıcı izni veya e-posta gerektirmez.

### Kasada kupon kullanımı

İşletme panelinden bir kampanya yayınlayın. Örnek verilerde kasiyer hesabı olmadığı için
kupon işlemleri yalnızca işletmelerin oluşturduğu kampanyalarda görünür.
İkinci bir tarayıcı oturumunda müşteri hesabıyla kampanyada **Kullan** seçin.
Kod 15 dakika geçerlidir. Tekrar açınca aynı geçerli kod gösterilir.

Panel → Özet → **Kupon doğrula** ekranında kodu yazın veya desteklenen HTTPS/localhost
tarayıcılarında QR okutun. Müşteri kendi ekranında onayladıktan sonra işletme
**Kullanıldı olarak işaretle** ile işlemi tamamlar. Ekran görüntüsü tek başına yeterli olmaz.
Kodlar sunucuya yalnızca uygulamanın kendi API'si üzerinden iletilir.
Kullanım URL'leri kod içerdiğinden erişim günlüklerini paylaşmadan önce maskeleyin.

Görüntülenme, kampanya kartının kullanım düğmesinin ekrana gelme sayısıdır.
Kayıt sayısı mevcut kayıtları gösterir. Kod ve kullanım sayaçları ayrı tutulur.
Son hak kod alındığında ayrılmaz, kullanım anında kesinleşir. Kişi başı sınır
varsayılan olarak 1'dir. Toplam sınır boş bırakılabilir. Doğrulama ve kullanım
işlemleri ayrı ayrı işletme hesabı başına dakikada 20 denemeyle sınırlıdır.
QR üretimi için qrcode-generator 1.4.4 (MIT) yerel olarak sunulur.
