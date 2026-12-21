# Changelog

## [Unreleased]

### Changed
- The trash no longer depends on the deletion log: trashed items carry their own deletion data, so trash and log can be switched independently. The marked deletion container only exists while the trash is active
- Deleting an item that is already in the trash deletes it permanently and logs it once

### Fixed
- Users who may delete an item can delete it with the trash enabled, also without the right to add content to the trash
- A failed deletion no longer leaves a phantom entry in the pending deletions, and a deletion is only logged once it happened
- An item is never pending twice
- Every content type can be deleted into the trash and restored, also types that are not globally addable or not allowed in the trash container, which were left in place and listed as pending
- The panel actions only touch items that are in the trash

## [2.0.0] - 2026-02-13

### Breaking Changes
- switch from explicit to implicit namespaces

## [1.0.2] - 2026-01-09

### Fixed
- Fixed `unknown directive` error for services

## [1.0.1] - 2025-12-12

### Changed
- Made freezegun dependency version constraint more flexible to improve compatibility with other packages

## [1.0.0] - 2025-12-12

### Added

- Marked Deletion feature: soft-delete mechanism that moves objects to a container instead of immediate deletion
- Configurable retention period before permanent deletion (default: 30 days)
- Automatic scheduled deletion via `DeletionLog.run_scheduled_deletion()` for cronjob integration
- Deletion Log with complete audit trail (user, timestamp, object details, workflow state)
- Status tracking for deleted objects: `pending`, `deleted`, `withdrawn`
- Control panel at `@@interaktiv-gdpr-controlpanel` with settings and deletion overview
- REST API endpoints:
  - `@gdpr-withdraw-deletion/{uid}` - restore objects to original location
  - `@gdpr-permanent-deletion/{uid}` - immediate permanent deletion
  - `@gdpr-settings` - GET/PATCH settings
  - `@gdpr-deletion-log` - GET deletion log
- MarkedDeletionContainer content type with dedicated workflow
- Access control via traversers for browser and REST API requests
- Permissions: `ViewControlpanel`, `ViewDeletionInfoSettings`, `AddMarkedDeletionContainer`
- German and English language support
