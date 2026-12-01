# Önersene

Önersene'nin ilk geliştirme aşaması, İstanbul'daki **örnek verilerle** çalışan bir mekân keşif demosudur. Arayüz HTML, CSS ve JavaScript; yerel API ise Python standart kütüphanesiyle çalışır. Ek paket veya veritabanı kurulumu gerekmez.

## Çalıştırma

Python 3 ile proje kökünde:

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
- Keşif ekranında sadece kaydedilenleri gösterme, Profil'de kaydedilenleri duruma göre inceleme ve işletme detayından yol tarifi açma. Kayıtlar bu tarayıcıda saklanır.

4 kategorideki 13 kurgusal örnek işletme [data/demo.json](data/demo.json) dosyasındadır. API, bu dosyayı [server.py](server.py) aracılığıyla sunar. Filtre örneği: `/api/businesses?categoryId=2&q=kafe`. Arama API'si `/api/businesses/search?q=kafe` yolunda `items` ve `total` alanlarını döndürür.

## Sınırlar

Bu sürümde gerçek hesap, işletme yönetimi, menü, kampanya oluşturma veya yapay zekâ sohbeti yoktur. Bu sayfalar “Yakında” açıklaması gösterir. Eski [app.js](app.js) ve [i18n.js](i18n.js) sonraki aşamalar için korunur; ilk aşama yalnızca [discovery.js](discovery.js) dosyasını yükler. Türkçe dışında çeviri sunulmaz.

Harita için MapLibre ve OpenFreeMap, yazı tipi için Google Fonts kullanılır; bunlar internet bağlantısı gerektirir. Harita yüklenemediğinde arama ve detay akışı çalışmaya devam eder. İşletme verileri kalıcı değildir. Demo API'si desteklenmeyen işlemleri başarılıymış gibi göstermez.

## Test

```powershell
py -m unittest discover -s tests -v
```

## Gelecek aşamalar

Gerçek backend, veritabanı, üyelik, işletme paneli, menü yönetimi ve AI sohbeti daha sonra geliştirilebilir. Önceki ürün planındaki ASP.NET Core/.NET 8, SQL Server, Dapper, JWT ve Gemini bu repoda mevcut değildir; bu demo için kurulum gereksinimi değildir.
