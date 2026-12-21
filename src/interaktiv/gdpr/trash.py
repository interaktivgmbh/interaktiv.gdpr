from datetime import datetime, timedelta

from Acquisition import aq_base, aq_inner, aq_parent
from OFS.CopySupport import CopyError
from OFS.event import ObjectWillBeMovedEvent
from plone import api
from plone.dexterity.content import DexterityContent
from plone.uuid.interfaces import IUUID
from zope.annotation.interfaces import IAnnotations
from zope.container.contained import notifyContainerModified
from zope.event import notify
from zope.lifecycleevent import ObjectMovedEvent

from interaktiv.gdpr.config import MARKED_FOR_DELETION_CONTAINER_ID
from interaktiv.gdpr.registry.deletion_log import TDeletionLogEntry

ANNOTATION_KEY = "interaktiv.gdpr.trash"


def get_container() -> DexterityContent | None:
    try:
        return api.portal.get().get(MARKED_FOR_DELETION_CONTAINER_ID)
    except api.exc.CannotGetPortalError:
        return None


def is_trash_item(obj: DexterityContent) -> bool:
    """True for the items directly in the trash, not for their subobjects."""
    container = get_container()
    parent = aq_parent(aq_inner(obj))
    return container is not None and aq_base(parent) is aq_base(container)


def is_in_trash(obj: DexterityContent) -> bool:
    container = get_container()
    if container is None:
        return False
    obj_path = "/".join(obj.getPhysicalPath())
    container_path = "/".join(container.getPhysicalPath())
    return obj_path == container_path or obj_path.startswith(container_path + "/")


def get_record(obj: DexterityContent) -> TDeletionLogEntry | None:
    return IAnnotations(obj).get(ANNOTATION_KEY)


def remove_record(obj: DexterityContent) -> None:
    IAnnotations(obj).pop(ANNOTATION_KEY, None)


def get_items() -> list[DexterityContent]:
    container = get_container()
    if container is None:
        return []
    return [obj for obj in container.objectValues() if get_record(obj)]


def get_records() -> list[TDeletionLogEntry]:
    return [get_record(obj) for obj in get_items()]


def get_expired_items(retention_days: int) -> list[DexterityContent]:
    cutoff = datetime.now() - timedelta(days=retention_days)
    return [
        obj
        for obj in get_items()
        if datetime.fromisoformat(get_record(obj)["datetime"]) < cutoff
    ]


def build_record(obj: DexterityContent, status: str = "pending") -> TDeletionLogEntry:
    now = datetime.now().isoformat()
    current_user = api.user.get_current()
    user_id = current_user.getId() if current_user else "system"

    try:
        review_state = api.content.get_state(obj)
    except Exception:
        review_state = ""

    return {
        "uid": IUUID(obj),
        "datetime": now,
        "title": obj.title_or_id(),
        "portal_type": obj.portal_type,
        "original_path": "/".join(obj.getPhysicalPath()),
        "user_id": user_id,
        "subobject_count": len(obj.objectIds()) if hasattr(obj, "objectIds") else 0,
        "review_state": review_state,
        "status": status,
        "status_changed": now,
        "status_changed_by": user_id,
    }


def move(
    obj: DexterityContent, target: DexterityContent, new_id: str
) -> DexterityContent:
    """Move like OFS manage_pasteObjects, but without the allowed types and add permission checks.

    The trash holds every type, and a restored object was in its parent before.
    The caller has to check that the user may delete or restore the object.
    """
    if not obj.cb_isMoveable():
        raise CopyError("Not Supported")

    source = aq_parent(aq_inner(obj))
    old_id = obj.getId()
    notify(ObjectWillBeMovedEvent(obj, source, old_id, target, new_id))

    obj.manage_changeOwnershipType(explicit=1)
    source._delObject(old_id, suppress_events=True)
    obj = aq_base(obj)
    obj._setId(new_id)
    target._setObject(new_id, obj, set_owner=0, suppress_events=True)
    obj = target._getOb(new_id)

    notify(ObjectMovedEvent(obj, source, old_id, target, new_id))
    notifyContainerModified(source)
    notifyContainerModified(target)
    obj._postCopy(target, op=1)
    obj.manage_changeOwnershipType(explicit=0)
    return obj


def move_to_trash(obj: DexterityContent, record: TDeletionLogEntry) -> None:
    container = get_container()
    trashed = move(obj, container, container._get_id(obj.getId()))
    IAnnotations(trashed)[ANNOTATION_KEY] = record
