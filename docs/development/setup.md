# Setup

README.md contains executed local commands. requirements.lock, package-lock.json and per-package pubspec.lock pin dependencies. make migrate preserves existing records. Tests use temporary SQLite or an explicit disposable PostgreSQL database and recreate the test schema. Keep production URLs outside test environments. OS-specific package setup is documented in the main developer guide.
