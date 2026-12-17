SET XACT_ABORT ON;

BEGIN TRANSACTION;

INSERT INTO dbo.Categories (Id, Name, MapIcon, Image)
SELECT seed.Id, seed.Name, seed.MapIcon, seed.Image
FROM (VALUES
    (1, N'Restoran', N'restaurant', N'https://images.unsplash.com/photo-1555396273-367ea4eb4db5?auto=format&fit=crop&w=500&q=80'),
    (2, N'Kafe', N'coffee', N'https://images.unsplash.com/photo-1501339847302-ac426a4a7cbb?auto=format&fit=crop&w=500&q=80'),
    (7, N'Market', N'cart', N'https://images.unsplash.com/photo-1604719312566-8912e9227c6a?auto=format&fit=crop&w=500&q=80'),
    (8, N'Eczane', N'medical', N'https://images.unsplash.com/photo-1587854692152-cbe660dbde88?auto=format&fit=crop&w=500&q=80')
) AS seed (Id, Name, MapIcon, Image)
WHERE NOT EXISTS (
    SELECT 1
    FROM dbo.Categories AS existing WITH (UPDLOCK, HOLDLOCK)
    WHERE existing.Id = seed.Id
);

INSERT INTO dbo.Businesses (Id, CategoryId, Name, Latitude, Longitude, Address, Rating, Description)
SELECT seed.Id, seed.CategoryId, seed.Name, seed.Latitude, seed.Longitude, seed.Address, seed.Rating, seed.Description
FROM (VALUES
    (1, 2, N'Mavi Kafe', 41.0422, 29.0073, N'Beşiktaş, İstanbul', 4.8, N'Sakin bir çalışma ortamı ve kahve'),
    (2, 1, N'Lezzet Meydanı', 41.0351, 28.9842, N'Beyoğlu, İstanbul', 4.6, N'Günlük menü ve yöresel lezzetler'),
    (3, 7, N'Şehir Market', 41.0265, 29.0195, N'Üsküdar, İstanbul', 4.3, N'Temel ihtiyaçlar için yakın market'),
    (4, 2, N'Köşe Kitap Kafe', 41.0487, 28.9941, N'Harbiye, İstanbul', 4.7, N'Kitap okumak ve çalışmak için sessiz köşe'),
    (5, 2, N'Sahil Kafe', 41.038, 28.993, N'Kabataş, İstanbul', 4.5, N'Deniz manzarası eşliğinde kahve ve tatlı'),
    (6, 1, N'Ada Restoran', 41.0425, 28.9985, N'Beşiktaş, İstanbul', 4.4, N'Ev yemekleri ve öğle menüsü'),
    (7, 1, N'Karaköy Sofrası', 41.0242, 28.977, N'Karaköy, İstanbul', 4.7, N'Paylaşımlık tabaklar ve yöresel lezzetler'),
    (8, 1, N'Boğaz Lokantası', 41.052, 29.021, N'Ortaköy, İstanbul', 4.2, N'Akşam yemeği için sakin bir durak'),
    (9, 7, N'Mahalle Marketi', 41.0473, 28.9866, N'Harbiye, İstanbul', 4.4, N'Günlük alışveriş için mahalle marketi'),
    (10, 7, N'Kıyı Market', 41.034, 28.991, N'Kabataş, İstanbul', 4.1, N'Hızlı alışveriş ve temel ürünler'),
    (11, 8, N'Merkez Eczanesi', 41.045, 28.998, N'Beşiktaş, İstanbul', 4.6, N'Sağlık ürünleri ve reçeteli ilaçlar'),
    (12, 8, N'Çınar Eczanesi', 41.0368, 28.973, N'Beyoğlu, İstanbul', 4.5, N'Mahalle eczanesi ve sağlık danışmanlığı'),
    (13, 8, N'Sahil Eczanesi', 41.0225, 29.025, N'Üsküdar, İstanbul', 4.3, N'Temel eczane ve sağlık ürünleri')
) AS seed (Id, CategoryId, Name, Latitude, Longitude, Address, Rating, Description)
WHERE NOT EXISTS (
    SELECT 1
    FROM dbo.Businesses AS existing WITH (UPDLOCK, HOLDLOCK)
    WHERE existing.Id = seed.Id
);

COMMIT TRANSACTION;
