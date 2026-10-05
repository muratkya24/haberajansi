-- Değerlendirme ve özet sahte sağlayıcıyla üretildiyse işaretlenir; gerçek modelle yeniden yapılır.
ALTER TABLE stories ADD COLUMN fake INTEGER NOT NULL DEFAULT 0;
