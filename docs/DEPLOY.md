# Önersene — Yayına Alma Rehberi (#34)

## 1. Kalıcı Disk ve Barındırma
Uygulama SQLite (`ONERSENE_DB`) ve yüklenen işletme fotoğrafları (`ONERSENE_UPLOAD_DIR`) için kalıcı bir disk gerektirir.
- `render.yaml` ile Render üzerinde `/data` kalıcı diski otomatik tanımlıdır (`ONERSENE_DB=/data/onersene.db`, `ONERSENE_UPLOAD_DIR=/data/uploads`).
- Docker ile herhangi bir VPS üzerinde çalıştırmak için:

```sh
docker build -t onersene .
docker run -d --name onersene -p 5050:5050 \
  -v onersene_data:/data \
  -e ONERSENE_SECURE_COOKIE=1 \
  -e GOOGLE_CLIENT_ID="YOUR_CLIENT_ID.apps.googleusercontent.com" \
  -e ANTHROPIC_API_KEY="sk-ant-..." \
  onersene
```

- Windows üretim sunucusunda `waitress` ile:

```powershell
pip install waitress
waitress-serve --host=0.0.0.0 --port=5050 wsgi:app
```

## 2. HTTPS ve Alan Adı
- Uygulama ters vekil (Render, Caddy veya Nginx) arkasında HTTPS ile yayınlanmalıdır.
- `ONERSENE_SECURE_COOKIE=1` ayarı oturum çerezlerine `Secure` bayrağı ekler.
- `ONERSENE_TRUSTED_PROXIES=1` ayarı `ProxyFix` üzerinden istemci IP ve HTTPS bilgisini güvenli şekilde okur.
- Sağlık kontrolü uç noktası: `GET /api/health` → `200 {"status": "ok"}`.

## 3. Google OAuth Üretim Ayarı
1. Google Auth Platform → Clients → Web application → **Authorized JavaScript origins** alanına yayındaki `https://alanadiniz.com` adresini ekleyin.
2. Audience bölümünde uygulamayı **Test** modundan **In production** (Yayında) durumuna alın; aksi hâlde yalnızca test kullanıcıları giriş yapabilir.

## 4. Gizli Ortam Değişkenleri
- `GOOGLE_CLIENT_ID`
- `ANTHROPIC_API_KEY`
- `ONERSENE_SECURE_COOKIE=1`
- (İsteğe bağlı) `ONERSENE_SMTP_*` ve `ONERSENE_BASE_URL`

## 5. Yedekleme
Yayına almadan önce (#25) günlük otomatik SQLite yedeği ve sunucu dışı kopyalama planlanmalıdır.
