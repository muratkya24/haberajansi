-- Sağlayıcı token sayısı bildirmediğinde sayılar metin uzunluğundan tahmin edilir.
ALTER TABLE llm_calls ADD COLUMN estimated INTEGER NOT NULL DEFAULT 0;
