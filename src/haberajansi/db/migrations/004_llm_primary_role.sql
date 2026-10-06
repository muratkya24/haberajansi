-- Yedek rolle yapılan çağrıda görevin asıl rolü. status değerlerine quota_day ve transient eklendi.
ALTER TABLE llm_calls ADD COLUMN primary_role TEXT;
