-- Allow all document & image formats up to 10 MB in private dispute-evidence bucket
UPDATE storage.buckets
SET allowed_mime_types = NULL,
    file_size_limit = 10485760
WHERE id = 'dispute-evidence';
