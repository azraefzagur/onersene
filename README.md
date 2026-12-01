# Önersene

Önersene'nin ilk geliştirme aşaması, İstanbul'daki **örnek verilerle** çalışan bir mekân keşif demosudur. Arayüz HTML, CSS ve JavaScript; yerel API ise Python standart kütüphanesiyle çalışır. Ek paket veya veritabanı kurulumu gerekmez.

## Çalıştırma

Python 3.9 veya üzeriyle proje kökünde:

```powershell
py server.py
```

Tarayıcıda [http://127.0.0.1:5050](http://127.0.0.1:5050) adresini açın. Başka port için sunucuyu başlatmadan önce PowerShell'de `$env:PORT = 5051` ayarlayın. macOS/Linux'ta `python3 server.py` kullanabilirsiniz.

## Bu aşamada çalışanlar

- Ana sayfada ve Kategoriler sayfasında işletme listesi ve harita.
- Kategori ve metin aramasını birlikte kullanma, filtreleri temizleme.
- Listeden işletme seçince ilgili harita işaretçisini vurgulama.
- İşletme detayı, boş sonuç ve hata durumları.
- Açık/koyu tema ve şeffaf Önersene logoları.
- Konum izni verilmezse İstanbul örnek görünümü; harita yüklenmezse kullanılabilir işletme listesi.
- Hesap açmadan mekânları gitmek istiyorum, gittim veya favorim olarak kaydetme ve kişisel not ekleme.
- Keşif ekranında sadece kaydedilenleri gösterme, Profil'de kaydedilenleri duruma göre inceleme ve işletme detayından yol tarifi açma.
- Hesap oluşturma, giriş, çıkış, tarayıcı kayıtlarını hesaba aktarma ve tercihleri düzenleme.

4 kategorideki 13 kurgusal örnek işletme [data/demo.json](data/demo.json) dosyasındadır. API, bu dosyayı [server.py](server.py) aracılığıyla sunar. Filtre örneği: `/api/businesses?categoryId=2&q=kafe`. Arama API'si `/api/businesses/search?q=kafe` yolunda `items` ve `total` alanlarını döndürür.

## Sınırlar

İşletme yönetimi, menü, kampanya oluşturma ve yapay zekâ sohbeti sayfaları “Yakında” açıklaması gösterir. Eski [app.js](app.js) ve [i18n.js](i18n.js) sonraki aşamalar için korunur. Türkçe dışında çeviri sunulmaz.

Harita için MapLibre ve OpenFreeMap, yazı tipi için Google Fonts kullanılır; bunlar internet bağlantısı gerektirir. Harita yüklenemediğinde arama ve detay akışı çalışmaya devam eder. Örnek işletme verileri `data/demo.json` dosyasından okunur. Demo API'si desteklenmeyen işlemleri başarılıymış gibi göstermez.

## Hesap ve kişisel kayıtlar

Oturum açmadan kaydedilen mekânlar tarayıcıda saklanır. Giriş veya kayıt sırasında yerel kayıtlar hesaba aktarılır. Aynı mekân için tarihi daha yeni olan kayıt saklanır. Aktarım başarısız olursa tarayıcıdaki veriler korunur ve bir sonraki açılışta tekrar denenir. Çıkışta hesaptaki veriler sunucuda kalır. Bütçe, ortam ve beslenme tercihleri Profil'de güncellenebilir.

## Listeler ve paylaşım

Profil'deki **Listelerim** bölümünden listelerini oluşturabilir, yeniden adlandırabilir ve silebilirsin. Mekân detayından bir listeye mekân ekleyebilir, liste sayfasında not yazabilir ve sıralamayı değiştirebilirsin. Liste başına en fazla 200 mekân, hesap başına en fazla 50 liste eklenebilir.

Listeler varsayılan olarak gizlidir. **Bağlantıya sahip olanlar** seçildiğinde paylaşım bağlantısını bilen herkes listeyi salt okunur olarak açabilir. Bağlantıyı yenilemek önceki bağlantıyı geçersiz kılar. **Listemden öner** konum izni verilirse en yakın uygun mekânı, aksi durumda en yüksek puanlı uygun mekânı önerir. Konum saklanmaz.

## Ortak listeler ve oylama

Liste sahibi **Arkadaşlarınla birlikte düzenle** seçeneğini açıp davet bağlantısını paylaşabilir. Daveti kabul eden editör mekân ekleyebilir, kendi eklediği mekânın notunu düzenleyebilir veya o mekânı kaldırabilir. Sahip gizliliği ve üyeleri yönetir. Ortaklık kapatıldığında üyelerin erişimi durur, yeniden açıldığında geri gelir.

Sahip ve editörler mekânlara oy verebilir. Liste, oy sayısına göre; eşitlikte listenin belirlenmiş sırasına göre gösterilir. Davet bağlantısı da **Bağlantıyı yenile** işlemiyle değişir.

## Ziyaret, değerlendirme ve gizleme

**Yol tarifi al** bağlantısı bir ziyaret kaydı oluşturur. Keşifte uygun ziyaretlerden sonra **Gittin mi?** kartı gösterilebilir. Mekân detayında da değerlendirme yapabilirsin. Profil'deki **Geçmiş** ziyaretleri ve değerlendirmeleri gösterir. Keşifte gizlediğin mekânları Profil'den veya keşifteki gizli mekân geçişinden yeniden açabilirsin.

Hesapsız geçmiş ve gizleme tercihleri tarayıcıda saklanır, hesap açıldığında veya giriş yapıldığında aktarılır. Kartın varsayılan gecikmesi 60 dakikadır. Demo sunucusunda `ONERSENE_FEEDBACK_DELAY_MINUTES` ile farklı bir gecikme denenebilir.

## Önersene seni nasıl tanıyor?

Profil'de, mekân başına en son değerlendirmen, favori kategorilerin ve seçtiğin tercihler özetlenir. Bir değerlendirme sebebi en az iki farklı mekânda görüldüğünde özete girer. **Bunu unut** sebebi geçmişteki değerlendirmelerden kaldırır. **Tüm geçmişi sıfırla** ziyaretleri, değerlendirmeleri ve kapatılan kartların kayıtlarını siler. Kaydedilen mekânlar, listeler, tercihler ve gizleme kayıtları kalır. Bu özet keşif sıralamasını değiştirmez.

## SQLite veritabanı

Hesap özelliği Python 3.9 ve üzerinde paket kurmadan çalışır. macOS ve Linux'ta `python3 server.py` ile başlatabilirsiniz.

Veritabanı, ihtiyaç duyulduğunda `var/onersene.db` yolunda oluşturulur. `ONERSENE_DB` ile farklı bir dosya seçilebilir. Örneğin macOS/Linux'ta `ONERSENE_DB=/tmp/onersene-deneme.db PORT=5099 python3 server.py` ayrı bir demo veritabanı kullanır. Şema sürümü numaralı migrasyonlarla otomatik yönetilir.

## Güvenlik

Şifreler rastgele salt ile özetlenir. `hashlib.scrypt` varsa scrypt, yoksa 600.000 yinelemeli PBKDF2-SHA256 kullanılır. Daha önce scrypt ile oluşturulan bir hesaba giriş için scrypt desteği olan bir Python gerekir. Oturum çerezi `HttpOnly` ve `SameSite=Lax` özelliklerini taşır, veritabanında ise token'ın SHA-256 özeti tutulur. HTTPS altında çerez için `ONERSENE_SECURE_COOKIE=1` ayarlanabilir. Durum değiştiren hesap istekleri `X-Onersene-Request: 1` başlığını gerektirir. Kayıt ve başarısız giriş denemeleri hız sınırlamasına tabidir.

## Test

```powershell
py -m unittest discover -s tests -v
```

## Gelecek aşamalar

Gerçek backend, veritabanı, üyelik, işletme paneli, menü yönetimi ve AI sohbeti daha sonra geliştirilebilir. Önceki ürün planındaki ASP.NET Core/.NET 8, SQL Server, Dapper, JWT ve Gemini bu repoda mevcut değildir; bu demo için kurulum gereksinimi değildir.
