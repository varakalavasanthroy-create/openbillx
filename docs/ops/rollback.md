# Rollback

Back up database and documents before upgrading. Retain the previous image and configuration. Financial migrations preserve history. Restore an isolated pre-upgrade copy if an upgrade fails, validate financial/document checksums and test the previous image before cutover. Automatic destructive schema downgrade is disabled because it can lose financial history.
