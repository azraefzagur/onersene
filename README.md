# Önersene

Önersene, yakındaki işletmeleri ve kampanyalarını haritada gösteren, kullanıcının isteğine göre 3 mekân öneren bir web uygulamasıdır. İşletmeler kendi hesaplarıyla giriş yapıp bilgilerini, kampanyalarını ve menülerini yönetir.

Arayüz HTML, CSS ve JavaScript ile yazılmıştır. Sunucu Python standart kütüphanesiyle çalışır ve verileri SQLite'ta tutar. AI önerileri için isteğe bağlı olarak `anthropic` paketi kullanılır.

## Çalıştırma

Python 3.10 veya üzeri gerekir. Proje kökünde:

```powershell
py server.py
```

Tarayıcıda [http://localhost:5050](http://localhost:5050) adresini açın. Veritabanı ilk çalıştırmada `data/onersene.db` olarak oluşturulur ve [data/demo.json](data/demo.json) içindeki 13 örnek işletme, kampanya ve menü kayıtları yüklenir.

### Ortam değişkenleri

| Değişken | Varsayılan | Açıklama |
|---|---|---|
| `PORT` | `5050` | Sunucu portu |
| `HOST` | `127.0.0.1` | Dinlenecek adres |
| `ONERSENE_DB` | `data/onersene.db` | SQLite dosyası |
| `GOOGLE_CLIENT_ID` | (boş) | Google ile giriş için OAuth istemci kimliği. Boşsa Google düğmesi gösterilmez. |
| `COOKIE_SECURE` | (boş) | HTTPS arkasında `1` yapın; oturum çerezi yalnızca HTTPS üzerinden gönderilir. |
| `AI_REQUESTS_PER_HOUR` | `30` | Kullanıcı (veya IP) başına saatlik öneri sınırı |
| `ONERSENE_AI` | (boş) | `off` yapılırsa Claude çağrılmaz, öneriler yalnızca kurallarla üretilir. |
| `LOG_LEVEL` | `INFO` | Günlük seviyesi |

PowerShell'de örnek: `$env:GOOGLE_CLIENT_ID = "....apps.googleusercontent.com"; py server.py`

### Google ile giriş

1. [Google Cloud Console](https://console.cloud.google.com/apis/credentials) → Kimlik bilgileri → **OAuth istemci kimliği** → uygulama türü **Web uygulaması**.
2. **Yetkili JavaScript kaynakları** alanına `http://localhost` ve `http://localhost:5050` ekleyin (yayında kendi `https://` alan adınızı).
3. Oluşan istemci kimliğini `GOOGLE_CLIENT_ID` olarak ayarlayın.

Tarayıcı Google'dan bir kimlik jetonu alır. Sunucu bu jetonun imzasını, süresini, uygulamaya ait olup olmadığını ve e-postanın doğrulandığını Google üzerinden kontrol eder. Aynı e-postayla daha önce açılmış bir hesap varsa Google hesabı ona bağlanır. İlk girişte giriş ekranında seçilen hesap türü (Kullanıcı / İşletme) kullanılır.

### AI önerileri (Claude)

```powershell
py -m pip install -r requirements.txt
ant auth login        # veya: $env:ANTHROPIC_API_KEY = "..."
py server.py
```

Paket kurulu değilse ya da kimlik bilgisi yoksa öneri sohbeti yine çalışır; o durumda öneriler kurallarla seçilir ve hazır gerekçelerle gösterilir.

## Özellikler

**Ziyaretçi ve kullanıcı**
- Haritada işletmeler; aktif kampanyası olanlar turuncu ve **%** işaretli. "Yalnızca kampanyası olanlar" filtresi.
- Arama, kategori filtresi, konum gösterme.
- İşletme detayı: adres, çalışma saatleri, telefon, fiziki şartlar, aktif kampanyalar ve menü.
- Kampanyalar sayfası: yayındaki tüm kampanyalar.
- **Öneri al** sohbeti: kullanıcı ne aradığını yazar (ör. "kampanyalı bir market", "laptopla çalışabileceğim sessiz kafe"), 3 öneri alır.
- E-posta/şifre veya Google ile kayıt ve giriş; profil, şifre belirleme ve değiştirme.

**İşletme**
- İşletme hesabıyla giriş (e-posta veya Google).
- İşletme bilgileri: ad, kategori, açıklama, adres, telefon, çalışma saatleri, fiziki şartlar (Wi-Fi, priz, sessiz ortam, açık alan, otopark, engelli erişimi vb.) ve haritaya tıklayarak konum seçme.
- Kampanya ekleme, düzenleme, durdurma ve silme; başlangıç/bitiş tarihi. Yayındaki kampanyalar hemen haritada ve öneri sohbetinde görünür.
- Menü bölümleri ve ürünleri: ekleme, düzenleme, silme.

Bir işletme hesabına bir işletme bağlanır. İşletme sahibi yalnızca kendi kayıtlarını görebilir ve değiştirebilir.

## Öneri nasıl seçiliyor

1. **Kategori:** Mesajdan kategori çıkarılır ("market", "bakkal", "süt" → Market; "kahve", "kafe" → Kafe; "yemek" → Restoran; "ilaç" → Eczane). Kategori bulunursa yalnızca o kategorideki işletmeler aday olur.
2. **Fiziki şartlar:** Mesajdaki istekler ("sessiz", "priz", "bahçe", "otopark", "çocuk"…) işletmenin işaretlediği özelliklerle eşleştirilir.
3. **Sıralama:** yakınlık (paylaşılan konuma, konum yoksa İstanbul merkezine göre), aktif kampanya (mesajda "indirim/kampanya" geçiyorsa daha ağır basar), fiziki şart uyumu ve puan.
4. **Claude:** En iyi 8 aday Claude'a (`claude-opus-5-5`) gönderilir. Claude bunlardan 3'ünü seçip gerekçelerini yazar. Yanıt bir JSON şemasına bağlıdır ve sunucu, aday listesinde olmayan bir işletmeyi kabul etmez. Claude yanıt veremezse kural sıralaması kullanılır. Bir isteği Claude güvenlik nedeniyle reddederse sunucu tarafındaki yedek model devreye girer (`server-side-fallback`).

Mesaj en fazla 500 karakter olabilir. Anahtarlar yalnızca sunucuda tutulur; tarayıcıya gönderilmez.

## API özeti

| Yöntem | Yol | Açıklama |
|---|---|---|
| GET | `/api/config` | Google istemci kimliği ve AI durumu |
| GET | `/api/categories`, `/api/amenities` | Kategoriler, fiziki şart listesi |
| GET | `/api/businesses?categoryId=&q=&withCampaign=1` | İşletmeler |
| GET | `/api/businesses/search?q=&page=&pageSize=` | Sayfalı arama (`items`, `total`) |
| GET | `/api/businesses/{id}` | Detay + aktif kampanyalar + menü |
| GET | `/api/campaigns` | Aktif kampanyalar |
| POST | `/api/auth/register`, `/api/auth/login`, `/api/auth/google`, `/api/auth/logout` | Üyelik |
| GET / PUT | `/api/auth/me`, `/api/auth/profile`, `/api/auth/password` | Oturum ve profil |
| GET / POST / PUT | `/api/my/business` | İşletme sahibinin işletmesi |
| GET / POST, PUT / DELETE | `/api/my/campaigns`, `/api/my/campaigns/{id}` | Kampanyalar |
| GET / POST, PUT / DELETE | `/api/my/menu`, `/api/my/menu/{id}` | Menü |
| POST | `/api/ai/recommend` | `{message, latitude?, longitude?}` → 3 öneri |

Yazma istekleri `Content-Type: application/json` olmalıdır. Başka bir siteden gelen (`Origin` başlığı farklı olan) yazma istekleri reddedilir. Oturum `HttpOnly`, `SameSite=Lax` çerezde tutulur ve şifreler PBKDF2-SHA256 ile saklanır.

## Test

```powershell
py -m unittest discover -s tests -v
```

Testler geçici bir veritabanıyla gerçek sunucuyu başlatır. Kapsadıkları: arama ve filtreler; kayıt, giriş, çıkış ve Google girişi; işletme oluşturma → kampanya ve menü ekleme → ziyaretçi listesinde, detayda ve kampanyalarda görünme; başka işletmenin kaydına erişememe; yetkisiz erişim; hatalı veri; öneri kuralları ve Claude yanıtının doğrulanması. Testler ağa çıkmaz; Google ve Claude yerine sahte nesneler kullanılır.

## Yayına alırken

- Sunucuyu bir HTTPS ters vekil sunucusunun (Caddy, nginx) arkasında çalıştırın, `COOKIE_SECURE=1` ayarlayın ve Google kaynaklarına alan adınızı ekleyin. Vekil sunucu `Host` başlığını olduğu gibi iletmelidir.
- `data/onersene.db` dosyasını düzenli yedekleyin (ör. `sqlite3 data/onersene.db ".backup yedek.db"`).
- Harita için MapLibre ve OpenFreeMap, yazı tipi için Google Fonts, giriş için Google Identity Services kullanılır; bunlara erişim gerekir.

## Sınırlar

- İşletme görseli yükleme ve yorum/puan verme henüz yok; örnek işletmelerin puanları sabittir.
- Konum araması (adresten koordinat bulma) yok; işletme konumu haritadan seçilir.
- [app.js](app.js) ve [i18n.js](i18n.js) eski prototipten kalmıştır. Uygulama bunları yüklemez ve sunucu bu dosyaları sunmaz.
