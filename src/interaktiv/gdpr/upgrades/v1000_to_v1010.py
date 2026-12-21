from plone.uuid.interfaces import IUUID
from zope.annotation.interfaces import IAnnotations

from interaktiv.gdpr import logger, trash
from interaktiv.gdpr.deletion_log import DeletionLog


def upgrade(site_setup):
    log = DeletionLog.get_deletion_log()
    container = trash.get_container()
    items = container.objectValues() if container is not None else []
    trashed_uids = {IUUID(obj) for obj in items}

    for obj in items:
        if trash.get_record(obj):
            continue
        pending = DeletionLog.get_pending_entry_by_uid(IUUID(obj))
        # Without a log entry the original path is unknown, so it cannot be restored
        record = pending or {**trash.build_record(obj), "original_path": ""}
        IAnnotations(obj)[trash.ANNOTATION_KEY] = dict(record)

    # A pending entry without an item in the trash is a phantom, nothing was deleted
    cleaned = [
        entry
        for entry in log
        if entry["status"] != "pending" or entry["uid"] in trashed_uids
    ]
    # An item is pending only once, so keep the latest entry
    latest = {e["uid"]: i for i, e in enumerate(cleaned) if e["status"] == "pending"}
    cleaned = [
        e
        for i, e in enumerate(cleaned)
        if e["status"] != "pending" or latest[e["uid"]] == i
    ]

    logger.info(f"Removed {len(log) - len(cleaned)} phantom or duplicate log entries")
    DeletionLog.set_deletion_log(cleaned)
