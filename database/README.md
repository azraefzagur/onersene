# SQL Server kategori ve işletme verisi

Bu betikler, [demo verisindeki](../data/demo.json) kategorileri ve işletmeleri SQL Server'a yükler. Geliştirme için boş bir veritabanı oluştur ve çalıştırma yetkisi olan bir hesapla o veritabanına bağlan.

## Uygulama sırası

1. `01_schema.sql` dosyasını boş geliştirme veritabanında bir kez çalıştır. Betik tabloları, anahtarları, veri kısıtlarını ve kategori indeksini oluşturur.
2. `02_seed.sql` dosyasını aynı veritabanında çalıştır. Betik tek bir transaction içinde önce kategorileri, sonra işletmeleri ekler.

Bir sorgu editöründen dosyaları sırayla açıp çalıştırabilirsin. Klasör içinden ODBC tabanlı `sqlcmd` ile Windows tümleşik kimlik doğrulama örneği:

```sh
sqlcmd -S sunucu -d OnerseneDev -E -f 65001 -b -i 01_schema.sql
sqlcmd -S sunucu -d OnerseneDev -E -f 65001 -b -i 02_seed.sql
```

`sunucu` ve `OnerseneDev` değerlerini kendi geliştirme ortamına göre değiştir. SQL kimlik doğrulaması kullanıyorsan `-E` yerine `-U kullanıcı` kullan. `-f 65001` betikleri UTF-8 olarak okur. `-b` ile hatalı komut başarısız çıkış kodu döndürür. Şema komutu hata verirse seed'e geçmeden önce hatayı gider.

## Veri eşlemesi ve yeniden çalıştırma

- Kategoriler `1, 2, 7, 8`, işletmeler `1–13` ID'leriyle eklenir. ID'ler kaynak veriden atanır.
- İşletmenin `categoryName` alanı sorguda `Categories.Name` üzerinden elde edilir. Puan aralığı 0–5, koordinatlar derece cinsindendir.
- Seed mevcut ID'leri atlar ve yalnızca eksik satırları ekler. Tekrar çalıştırma satırları çoğaltmaz. Var olan satırın alanları yerelde düzenlendiyse bu düzenlemeler korunur. Silinen bir seed kaydı yeniden eklenir.

## Doğrulama

Boş veritabanına uyguladıktan sonra aşağıdaki sorguları çalıştır. Kategoriler sırasıyla 4, 3, 3 ve 3 işletme içermeli. İkinci sorgu 1'den 13'e kadar her ID için bir satır döndürmeli. Sonuçlardaki kategori adlarını ve Türkçe metinleri kaynak veriden karşılaştır. `02_seed.sql` dosyasını tekrar çalıştırıp aynı sonuçları aldığını doğrula.

```sql
SELECT c.Id, c.Name, COUNT(b.Id) AS BusinessCount
FROM dbo.Categories AS c
LEFT JOIN dbo.Businesses AS b ON b.CategoryId = c.Id
GROUP BY c.Id, c.Name
ORDER BY c.Id;

SELECT b.Id, b.CategoryId, c.Name AS CategoryName, b.Name,
       b.Latitude, b.Longitude, b.Address, b.Rating, b.Description
FROM dbo.Businesses AS b
INNER JOIN dbo.Categories AS c ON c.Id = b.CategoryId
ORDER BY b.Id;
```

Yabancı anahtarı sınamak için aşağıdaki işlemi açık transaction bulunmayan bir sorgu oturumunda çalıştır. SQL Server, mevcut olmayan kategoriye atamayı reddederse başarı mesajı gösterilir. Sorgu yaptığı değişikliği geri alır.

```sql
BEGIN TRY
    BEGIN TRANSACTION;
    UPDATE dbo.Businesses SET CategoryId = -1 WHERE Id = 1;
    ROLLBACK TRANSACTION;
    THROW 50000, N'Yabancı anahtar kontrolü başarısız.', 1;
END TRY
BEGIN CATCH
    IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
    IF ERROR_NUMBER() <> 547 THROW;
    PRINT N'Geçersiz kategori ataması reddedildi.';
END CATCH;
```
