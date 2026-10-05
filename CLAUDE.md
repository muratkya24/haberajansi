# haberajansi

Bu proje `PLAN.md` belgesine göre adım adım yapılıyor.

Her oturumun başında:

1. `PLAN.md` içindeki 1. bölümü (çalışma kuralları) oku.
2. `ILERLEME.md` içindeki "Şu anki durum" bölümüne bak ve ilk işaretsiz adımdan devam et.
3. `git status` ve `git log -5` ile yarım kalmış iş var mı kontrol et.

Her adımın sonunda doğrulamayı çalıştır, `ILERLEME.md` dosyasını güncelle ve commit at.

Kısa kurallar:

- Kullanıcıyla Türkçe ve "sen" diye konuş.
- Kod tanımlayıcıları İngilizce, kullanıcıya görünen metinler Türkçe.
- Gizli anahtarları sohbete isteme ve yazdırma. Kullanıcı `.env` dosyasına kendisi koyar.
- Hiçbir özellik içerik gizlemez, yalnızca sıralar.
- Ücretli bir bileşen önermeden önce aylık TL maliyetini söyle. Bütçe ayda 300 TL.
- Komutlar `uv run` ile çalışır: `uv run pytest`, `uv run haberajansi ...`
