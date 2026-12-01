# Önersene

## Önersene nedir

Bir semtte ne yapacağına karar veremediğinde Önersene, mekânları keşfetmene, aklındakileri kaydetmene ve arkadaşlarınla bir liste üzerinden karar vermene yardımcı olur. Bu yerel demo, İstanbul’da dört kategoriden 13 kurgusal işletmeyle çalışır.

## Özellikler

| Aşama | Özellik |
|---|---|
| 1 | Keşif, kategori ve metin filtreleri, harita, hesap açmadan kaydetme, favoriler ve kişisel notlar |
| 2 | Hesap, oturum, tarayıcı verilerini hesaba aktarma ve tercih düzenleme |
| 3 | Özel listeler, salt okunur paylaşım, notlar ve **Listemden öner** |
| 4 | Ziyaret kaydı, **Gittin mi?** kartı, değerlendirme ve mekân gizleme |
| 5 | Profil’de içgörüler, sebep unutma ve geçmişi sıfırlama |
| 6 | Ortak listeler, davetle üyelik ve oylama |
| 7 | Verileri indirme, yerel verileri temizleme ve hesabı silme |

## Kurulum ve çalıştırma

Python 3.9 veya üzeri gerekir. Python paketi ve ayrı bir veritabanı kurulumu gerekmez. Proje kökünden başlat:

- Windows: `py server.py`
- macOS veya Linux: `python3 server.py`

Tarayıcıda [http://127.0.0.1:5050](http://127.0.0.1:5050) adresini aç. Başka bir port için Windows PowerShell’de başlatmadan önce `$env:PORT = 5051` ayarla. macOS veya Linux’ta `PORT=5051 python3 server.py` kullan.

## Kullanım

1. Ana sayfada veya Kategoriler’de işletme adı, kategori ya da semt ara. Bir kartı seçerek haritada bul. Konum izni verilmezse İstanbul örnek görünümü kullanılır.
2. Mekânı kaydet, detaydan durumunu seç ve kişisel not ekle. **Sadece kaydettiklerim** anahtarından kayıtlarını süz.
3. Hesap oluştur veya giriş yap. Tarayıcıdaki veriler aktarılır. Aynı kaydın yeni tarihli sürümü korunur. Başarısız aktarım sonraki açılışta yeniden denenir. Profil’de bütçe, ortam ve beslenme tercihlerini düzenle.
4. Profil’den liste oluştur ve mekân detayından listeye öğe ekle. Bir hesap en fazla 50 liste, bir liste en fazla 200 öğe içerebilir. **Listemden öner** konum izni varsa en yakın uygun mekânı, aksi durumda en yüksek puanlı uygun mekânı önerir.
5. Listeyi **Bağlantıya sahip olanlar** seçeneğiyle salt okunur paylaş. Düzenleme ve oylama için ortaklığı açıp ayrı davet bağlantısını gönder. Bağlantıları yenilemek eskilerini geçersiz kılar. Ortaklık kapatılıp açıldığında üyelik geri gelir. Ayrılan veya çıkarılan üyenin o listedeki oyları silinir.
6. Bir mekâna yol tarifi aç veya detaydan değerlendir. Yol tarifinden sonra keşifte **Gittin mi?** kartı çıkabilir. Varsayılan gecikme 60 dakikadır. Geçici deneme sunucusunda `ONERSENE_FEEDBACK_DELAY_MINUTES=0` ile kartı hemen deneyebilirsin. Gizlenen mekânları Profil’den yeniden görünür yapabilirsin.
7. Profil’deki içgörüleri incele. **Bunu unut** bir sebebi değerlendirmelerden kaldırır. **Tüm geçmişi sıfırla** ziyaretleri, değerlendirmeleri ve kapatılan kartları siler. Bu özet keşif sıralamasını değiştirmez.
8. Profil’de **Gizlilik ve veriler** bölümünden JSON indir, yalnızca bu tarayıcıdaki verileri temizle veya şifrenle hesabını sil.

## Mimari

| Dosya | Görev |
|---|---|
| `index.html`, `style.css` | Sayfa kabuğu, açık ve koyu tema, duyarlı düzen |
| `discovery.js`, `discovery-map.js` | Rotalar, filtreler, keşif listesi ve MapLibre haritası |
| `saved-store.js` | Tarayıcı depolaması, oturum önbelleği, veri aktarımı |
| `account.js` | Giriş, kayıt, tanışma, Profil ve gizlilik |
| `lists.js`, `feedback.js` | Liste ve paylaşım arayüzleri, değerlendirme, geçmiş ve içgörüler |
| `server.py`, `data/demo.json` | Yerel HTTP sunucusu, statik dosyalar ve örnek işletme verileri |
| `account_api.py`, `auth.py` | API yönlendirmesi, hesap, oturum ve hız sınırı |
| `lists_api.py`, `feedback_api.py`, `privacy_api.py` | Listeler, değerlendirme ve kişisel veri işlemleri |
| `storage.py` | SQLite bağlantıları ve şema migrasyonları |

```text
Tarayıcı modülleri
  ├─ Hesapsız veriler → localStorage
  └─ HTTP → server.py
       ├─ Keşif → data/demo.json
       └─ account_api → lists_api / feedback_api / privacy_api
                         └─ storage.py → SQLite
```

## API

Durum değiştiren yeni uç noktalar `X-Onersene-Request: 1` başlığını ve gövde varsa `application/json` içerik türünü bekler. Örnek filtre: `/api/businesses?categoryId=2&q=kafe`. Arama yanıtı `items` ve `total` içerir.

| Yöntem | Yol | Oturum | Açıklama |
|---|---|---|---|
| GET | `/api/categories`, `/api/businesses`, `/api/businesses/{id}`, `/api/businesses/search` | Hayır | Örnek kategoriler, keşif, detay ve arama |
| GET | `/api/locations/…`, `/api/campaigns`, `/api/visits/frequent`, `/api/yeri/status` | Hayır | Mevcut demo yanıtları |
| POST | `/api/auth/register`, `/api/auth/login`, `/api/auth/logout` | Hayır | Hesap oluştur, oturum aç veya çerezi temizle |
| GET | `/api/auth/me` | Evet | Kendi hesabını oku |
| GET, PUT | `/api/me/preferences` | Evet | Tercihleri oku veya kaydet |
| GET | `/api/me/saved` | Evet | Kayıtlı mekânları oku |
| PUT, DELETE | `/api/me/saved/{businessId}` | Evet | Kayıt ekle, güncelle veya kaldır |
| POST | `/api/me/import` | Evet | Tarayıcı verilerini hesaba aktar |
| GET, POST | `/api/lists` | Evet | Listeleri getir veya liste oluştur |
| GET, PUT, DELETE | `/api/lists/{id}` | Evet | Liste ayrıntısı ve sahip işlemleri |
| POST | `/api/lists/{id}/items`, `/api/lists/{id}/share/rotate` | Evet | Öğe ekle veya paylaşım bağlantılarını yenile |
| PUT, DELETE | `/api/lists/{id}/items/{businessId}` | Evet | Yetkiye göre not, sıra veya kaldırma |
| GET | `/api/lists/{id}/suggest` | Evet | Liste içinden öneri |
| GET | `/api/shared/{token}` | Hayır | Salt okunur paylaşım veya davet önizlemesi |
| POST | `/api/shared/{editToken}/join` | Evet | Ortak listeye katıl |
| DELETE | `/api/lists/{id}/members/me`, `/api/lists/{id}/members/{userId}` | Evet | Ayrıl veya üye çıkar |
| POST, DELETE | `/api/lists/{id}/items/{businessId}/vote` | Evet | Oy ver veya oyunu geri al |
| POST | `/api/visits`, `/api/feedback` | Evet | Ziyaret veya değerlendirme kaydet |
| GET | `/api/me/visits`, `/api/me/feedback`, `/api/me/feedback-prompts` | Evet | Geçmişi veya uygun kartı getir |
| POST | `/api/me/feedback-prompts/{visitId}/dismiss` | Evet | Kartı kapat |
| DELETE | `/api/me/feedback/{id}`, `/api/me/feedback` | Evet | Tek değerlendirmeyi sil veya onayla geçmişi sıfırla |
| GET | `/api/me/hidden` | Evet | Gizlenen mekânları getir |
| PUT, DELETE | `/api/me/hidden/{businessId}` | Evet | Mekânı gizle veya yeniden göster |
| GET | `/api/me/insights` | Evet | İçgörüleri getir |
| DELETE | `/api/me/insights/reasons/{code}` | Evet | Sebebi unut |
| GET | `/api/me/export` | Evet | Kişisel verileri JSON olarak indir |
| DELETE | `/api/me` | Evet | Şifre doğrulamasıyla hesabı sil |

## Veritabanı

SQLite dosyası ihtiyaç duyulduğunda `var/onersene.db` konumunda oluşturulur. `ONERSENE_DB` farklı bir dosya seçer. Örneğin `ONERSENE_DB=/tmp/onersene-deneme.db PORT=5099 python3 server.py` ayrı bir demo veritabanı kullanır.

Migrasyon 1 hesap, oturum, kayıt ve tercih tablolarını kurar. Migrasyon 2 listeleri, 3 üyelikleri ve oyları, 4 ziyaretleri, değerlendirmeleri ve gizlemeyi ekler. Hesap verilerini sıfırlamak için sunucuyu durdur, gerekiyorsa veritabanını yedekle, ardından seçilen veritabanı dosyasını ve varsa yanındaki `-wal` ile `-shm` dosyalarını sil. İlk hesap isteğinde şema yeniden oluşturulur. Tarayıcı verileri Profil’den ayrıca temizlenir.

## Güvenlik ve gizlilik

Şifreler rastgele salt ile scrypt, bu işlev yoksa 600.000 yinelemeli PBKDF2-SHA256 kullanılarak özetlenir. Scrypt ile oluşturulan hesaplar için scrypt destekli bir Python gerekir. Oturum çerezi `HttpOnly` ve `SameSite=Lax` kullanır. Veritabanında token’ın SHA-256 özeti saklanır. HTTPS için `ONERSENE_SECURE_COOKIE=1` ayarlanabilir. Kayıt, hatalı giriş ve hesap silme doğrulaması hız sınırına tabidir. Kullanıcıya özel veriye yetkisiz erişim `404` döndürür.

Konum sunucuda saklanmaz veya erişim günlüğüne yazılmaz. Dışa aktarılan JSON; şifre özeti, oturum, paylaşım ve davet token’ları ile başka kişilerin kimliğini içermez. Hesap silindiğinde tüm oturumlar ve hesaba bağlı kayıtlar silinir. Başkalarının ortak listelerine eklenen mekânlar **Silinmiş kullanıcı** etiketiyle kalır. Yerel veri temizliği tema tercihini korur. [Gizlilik bilgilendirmesini aç](/privacy).

## Test

```text
py -B -m unittest discover -s tests -v
python3 -B -m unittest discover -s tests -v
```

| Test dosyası | Kapsam |
|---|---|
| `test_demo_api.py`, `test_demo_data.py` | Keşif, arama ve örnek veri tutarlılığı |
| `test_existing_contract.py` | Mevcut HTTP yanıtları, statik dosyalar ve SPA rotaları |
| `test_auth_api.py`, `test_saved_api.py` | Kimlik doğrulama, uyumluluk, kayıt, tercihler ve aktarım |
| `test_lists_api.py`, `test_collaborative_lists_api.py` | Listeler, paylaşım, öneri, üyelik ve oylar |
| `test_feedback_api.py`, `test_insights_api.py` | Ziyaret, değerlendirme, gizleme ve içgörüler |
| `test_privacy_api.py` | Dışa aktarma, hesap silme ve süresi dolmuş oturumlar |

## Sınırlar

Demo işletme verileri `data/demo.json` dosyasında kurgusaldır. MapLibre, OpenFreeMap ve Google Fonts için internet bağlantısı gerekir. Harita yüklenemediğinde liste, arama ve detay kullanılabilir.

E-posta doğrulama ve şifre sıfırlama yok. Kampanya, menü, işletme paneli ve AI sohbeti “Yakında” görünümünü gösterir. Arayüz Türkçedir. Gizlilik metni demo amaçlıdır ve hukuki inceleme gerektirir. Eski `app.js`, `i18n.js` ve SQL Server taslakları korunuyor. ASP.NET Core, SQL Server, Dapper, JWT ve Gemini bu demonun kurulumunda kullanılmıyor.

## Yol haritası

Gerçek işletme verileri, doğrulanmış hesaplar, işletme yönetimi, menü ve kampanyalar sonraki çalışmalar için değerlendirilebilir.
