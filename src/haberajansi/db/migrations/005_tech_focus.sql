-- Odak yapay zekâdan teknoloji ve yazılım dünyasına genişledi (27 Ekim 2026): bayrak artık "teknoloji haberi mi".
ALTER TABLE stories RENAME COLUMN is_ai TO is_tech;
-- Bülten mesajının üstünde büyük görselli bağlantı önizlemesi gösterilecek adres (yalnızca "mutlaka oku").
ALTER TABLE bulletin_messages ADD COLUMN preview_url TEXT;
