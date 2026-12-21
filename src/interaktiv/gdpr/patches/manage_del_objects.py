from typing import Any

from AccessControl import getSecurityManager
from AccessControl.Permissions import delete_objects
from OFS.interfaces import IObjectManager
from OFS.ObjectManager import ObjectManager
from plone.uuid.interfaces import IUUID
from zExceptions import BadRequest, Unauthorized
from zope.globalrequest import getRequest
from zope.interface.interfaces import ComponentLookupError
from zope.publisher.interfaces.browser import IBrowserRequest

from interaktiv.gdpr import logger, trash
from interaktiv.gdpr.config import MARKED_FOR_DELETION_REQUEST_PARAM_NAME
from interaktiv.gdpr.deletion_log import DeletionLog
from interaktiv.gdpr.registry.deletion_log import IGDPRSettingsSchema, TDeletionLogEntry
from interaktiv.gdpr.utils import get_registry_setting

_original_manage_delObjects = ObjectManager.manage_delObjects


def is_feature_enabled() -> bool:
    try:
        result = get_registry_setting(
            "marked_deletion_enabled", IGDPRSettingsSchema, True
        )
        return result if result is not None else True
    except ComponentLookupError:
        return True


def should_move_to_container() -> bool:
    request: IBrowserRequest | None = getRequest()
    if request is None:
        return False
    return request.get(MARKED_FOR_DELETION_REQUEST_PARAM_NAME, False)


def _collect_direct_deletions(
    container: IObjectManager, ids: list[str]
) -> list[tuple[TDeletionLogEntry, bool]]:
    """Describe what gets deleted, as (record, was_in_trash), before it is gone."""
    deletions: list[tuple[TDeletionLogEntry, bool]] = []
    if not DeletionLog.is_deletion_log_enabled():
        return deletions

    for obj_id in ids:
        obj = container._getOb(obj_id, None)
        if obj is None or IUUID(obj, None) is None:
            continue
        if trash.is_trash_item(obj):
            if record := trash.get_record(obj):
                deletions.append((record, True))
        elif not trash.is_in_trash(obj):
            deletions.append((trash.build_record(obj, "deleted"), False))
    return deletions


def _delete_directly(
    self: IObjectManager, ids: list[str] | str | None, REQUEST: Any
) -> list[str] | None:
    if isinstance(ids, str):
        ids = [ids]

    deletions = _collect_direct_deletions(self, ids or [])
    result = _original_manage_delObjects(self, ids, REQUEST)

    for record, was_in_trash in deletions:
        if was_in_trash:
            DeletionLog.finish_entry(record, "deleted")
        else:
            DeletionLog.append_entry(record)

    return result


def _move_to_trash(self: IObjectManager, ids: list[str], REQUEST: Any) -> list[str]:
    from plone import api

    moved_titles: list[str] = []

    for obj_id in ids:
        try:
            obj = self._getOb(obj_id)
        except AttributeError:
            raise BadRequest(f"The item {obj_id} does not exist.")

        if not getSecurityManager().checkPermission(delete_objects, obj):
            raise Unauthorized(f"You are not allowed to delete {obj_id}.")

        record = trash.build_record(obj)
        trash.move_to_trash(obj, record)
        DeletionLog.append_entry(record)

        moved_titles.append(record["title"])
        logger.info(f"Moved object '{record['title']}' to marked deletion container")

    if REQUEST is not None:
        api.portal.show_message(
            message=f"Items moved to deletion container: {', '.join(moved_titles)}",
            request=REQUEST,
            type="info",
        )

        if hasattr(self, "absolute_url"):
            REQUEST.RESPONSE.redirect(self.absolute_url())

    return moved_titles


def patched_manage_delObjects(
    self: IObjectManager, ids: str | list[str] | None = None, REQUEST: Any = None
) -> list[str] | None:
    if not ids or not is_feature_enabled() or not should_move_to_container():
        return _delete_directly(self, ids, REQUEST)

    if trash.get_container() is None:
        logger.warning("MarkedDeletionContainer not found, using direct deletion")
        return _delete_directly(self, ids, REQUEST)

    # Deleting from inside the trash deletes for good
    if trash.is_in_trash(self):
        return _delete_directly(self, ids, REQUEST)

    if isinstance(ids, str):
        ids = [ids]

    return _move_to_trash(self, ids, REQUEST)


def apply_patch() -> None:
    ObjectManager.manage_delObjects = patched_manage_delObjects
    logger.info(
        f'Patching "{ObjectManager.__module__}.manage_delObjects" with "{patched_manage_delObjects.__module__}"'
    )
