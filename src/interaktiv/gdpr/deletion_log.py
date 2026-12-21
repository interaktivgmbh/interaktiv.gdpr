from datetime import datetime, timedelta

from plone import api
from plone.dexterity.content import DexterityContent

from interaktiv.gdpr import logger, trash
from interaktiv.gdpr.registry.deletion_log import (
    IDeletionLogSchema,
    IGDPRSettingsSchema,
    TDeletionLogEntry,
)
from interaktiv.gdpr.utils import get_registry_setting


class DeletionLog:

    @staticmethod
    def get_deletion_log() -> list[TDeletionLogEntry]:
        return (
            api.portal.get_registry_record(
                name="deletion_log", interface=IDeletionLogSchema
            )
            or []
        )

    @staticmethod
    def set_deletion_log(log: list[TDeletionLogEntry]) -> None:
        api.portal.set_registry_record(
            name="deletion_log", interface=IDeletionLogSchema, value=log
        )

    @staticmethod
    def is_deletion_log_enabled() -> bool:
        return get_registry_setting("deletion_log_enabled", IGDPRSettingsSchema, False)

    @staticmethod
    def get_display_days() -> int:
        return get_registry_setting("display_days", IGDPRSettingsSchema, 90)

    @staticmethod
    def get_retention_days() -> int:
        return get_registry_setting("retention_days", IGDPRSettingsSchema, 30)

    @classmethod
    def get_deletion_log_for_display(
        cls, days: int | None = None
    ) -> list[TDeletionLogEntry]:
        if days is None:
            days = cls.get_display_days()

        log = cls.get_deletion_log()
        cutoff_date = datetime.now() - timedelta(days=days)

        filtered_entries = []
        for entry in log:
            try:
                entry_date = datetime.fromisoformat(entry.get("datetime", ""))
                if entry_date >= cutoff_date:
                    filtered_entries.append(entry)
            except (ValueError, TypeError):
                filtered_entries.append(entry)

        return filtered_entries

    @classmethod
    def add_entry(
        cls, obj: DexterityContent, status: str = "pending"
    ) -> TDeletionLogEntry | None:
        return cls.append_entry(trash.build_record(obj, status))

    @classmethod
    def append_entry(cls, entry: TDeletionLogEntry) -> TDeletionLogEntry | None:
        if not cls.is_deletion_log_enabled():
            logger.debug("Deletion log feature is disabled, skipping log entry")
            return None

        log = cls.get_deletion_log()

        if entry["status"] == "pending":
            # An item is pending only once, so replace a stale entry of the same item
            log = [
                e
                for e in log
                if not (e["uid"] == entry["uid"] and e["status"] == "pending")
            ]

        log.append(entry)
        cls.set_deletion_log(log)

        logger.info(
            f"Deletion log entry added:\n"
            f"  UID: {entry['uid']}\n"
            f"  Title: {entry['title']}\n"
            f"  Portal Type: {entry['portal_type']}\n"
            f"  Original Path: {entry['original_path']}\n"
            f"  User: {entry['user_id']}\n"
            f"  Subobject Count: {entry['subobject_count']}\n"
            f"  Review State: {entry['review_state']}\n"
            f"  Status: {entry['status']}"
        )

        return entry

    @classmethod
    def finish_entry(
        cls, record: TDeletionLogEntry, status: str
    ) -> TDeletionLogEntry | None:
        """Close the pending entry of a trash item, or log it if it has none."""
        if entry := cls.update_entry_status(record["uid"], status):
            return entry

        now = datetime.now().isoformat()
        current_user = api.user.get_current()
        user_id = current_user.getId() if current_user else "system"
        return cls.append_entry(
            {
                **record,
                "status": status,
                "status_changed": now,
                "status_changed_by": user_id,
            }
        )

    @classmethod
    def update_entry_status(cls, uid: str, new_status: str) -> TDeletionLogEntry | None:
        if not cls.is_deletion_log_enabled():
            logger.debug("Deletion log feature is disabled, skipping status update")
            return None

        log = cls.get_deletion_log()
        now = datetime.now().isoformat()
        current_user = api.user.get_current()
        user_id = current_user.getId() if current_user else "system"

        for entry in reversed(log):
            if entry["uid"] == uid and entry["status"] == "pending":
                old_status = entry["status"]
                entry["status"] = new_status
                entry["status_changed"] = now
                entry["status_changed_by"] = user_id
                cls.set_deletion_log(log)

                logger.info(
                    f"Deletion log entry status updated:\n"
                    f"  UID: {uid}\n"
                    f"  Title: {entry['title']}\n"
                    f"  Old Status: {old_status}\n"
                    f"  New Status: {new_status}\n"
                    f"  Changed by: {user_id}"
                )
                return entry

        return None

    @classmethod
    def get_entry_by_uid(cls, uid: str) -> TDeletionLogEntry | None:
        log = cls.get_deletion_log()
        for entry in log:
            if entry["uid"] == uid:
                return entry
        return None

    @classmethod
    def get_pending_entry_by_uid(cls, uid: str) -> TDeletionLogEntry | None:
        log = cls.get_deletion_log()
        for entry in reversed(log):
            if entry["uid"] == uid and entry["status"] == "pending":
                return entry
        return None

    @classmethod
    def get_entries_by_status(cls, status: str) -> list[TDeletionLogEntry]:
        log = cls.get_deletion_log()
        return [entry for entry in log if entry["status"] == status]

    @classmethod
    def run_scheduled_deletion(cls) -> int:
        """Run scheduled deletion for expired trash items. Called by cronjob."""
        container = trash.get_container()

        if not container:
            logger.warning(
                "MarkedDeletionContainer not found, cannot run scheduled deletion"
            )
            return 0

        retention_days = cls.get_retention_days()
        expired_items = trash.get_expired_items(retention_days)

        if not expired_items:
            logger.debug(
                f"No expired pending deletions found (retention period: {retention_days} days)"
            )
            return 0

        logger.info(
            f"Found {len(expired_items)} expired pending deletions (retention period: {retention_days} days)"
        )

        deleted_count = 0
        for obj in expired_items:
            record = trash.get_record(obj)
            try:
                container.manage_delObjects([obj.getId()])
            except Exception as e:
                logger.error(f"Error deleting object {record['uid']}: {e}")
                continue

            logger.info(
                f"Object permanently deleted:\n"
                f"  UID: {record['uid']}\n"
                f"  Title: {record['title']}\n"
                f"  Original Path: {record['original_path']}"
            )
            deleted_count += 1

        logger.info(f"Scheduled deletion completed: {deleted_count} items deleted")

        return deleted_count
