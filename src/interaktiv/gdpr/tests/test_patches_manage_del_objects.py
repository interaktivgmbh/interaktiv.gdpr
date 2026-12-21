import plone.api as api
from plone.app.testing import TEST_USER_ID, setRoles
from zExceptions import BadRequest, Unauthorized

from interaktiv.gdpr import trash
from interaktiv.gdpr.config import (
    MARKED_FOR_DELETION_CONTAINER_ID,
    MARKED_FOR_DELETION_REQUEST_PARAM_NAME,
)
from interaktiv.gdpr.deletion_log import DeletionLog
from interaktiv.gdpr.patches.manage_del_objects import (
    is_feature_enabled,
    patched_manage_delObjects,
    should_move_to_container,
)
from interaktiv.gdpr.registry.deletion_log import IGDPRSettingsSchema
from interaktiv.gdpr.testing import (
    INTERAKTIV_GDPR_INTEGRATION_TESTING,
    InteraktivGDPRTestCase,
)


class TestIsFeatureEnabled(InteraktivGDPRTestCase):
    layer = INTERAKTIV_GDPR_INTEGRATION_TESTING

    def test_is_feature_enabled__default_true(self):
        # do it
        result = is_feature_enabled()

        # postcondition
        self.assertFalse(result)

    def test_is_feature_enabled__set_false(self):
        # setup
        api.portal.set_registry_record(
            name="marked_deletion_enabled", value=False, interface=IGDPRSettingsSchema
        )

        # do it
        result = is_feature_enabled()

        # postcondition
        self.assertFalse(result)


class TestShouldMoveToContainer(InteraktivGDPRTestCase):
    layer = INTERAKTIV_GDPR_INTEGRATION_TESTING

    def test_should_move_to_container__false_by_default(self):
        # do it
        result = should_move_to_container()

        # postcondition
        self.assertFalse(result)

    def test_should_move_to_container__true_when_param_set(self):
        # setup
        self.request.set(MARKED_FOR_DELETION_REQUEST_PARAM_NAME, True)

        # do it
        result = should_move_to_container()

        # postcondition
        self.assertTrue(result)


class TestPatchedManageDelObjects(InteraktivGDPRTestCase):
    layer = INTERAKTIV_GDPR_INTEGRATION_TESTING

    def setUp(self):
        super().setUp()
        DeletionLog.set_deletion_log([])
        self.container = self.portal[MARKED_FOR_DELETION_CONTAINER_ID]

    def test_patched_manage_delObjects__without_mark_for_deletion__deletes_directly(
        self,
    ):
        # setup
        document = api.content.create(
            container=self.portal, type="Document", id="test-doc", title="Test Document"
        )
        doc_uid = document.UID()

        # precondition
        self.assertIn("test-doc", self.portal.objectIds())

        # do it
        patched_manage_delObjects(self.portal, ids=["test-doc"])

        # postcondition
        self.assertNotIn("test-doc", self.portal.objectIds())
        # Entry should be logged as deleted
        entry = DeletionLog.get_entry_by_uid(doc_uid)
        self.assertIsNotNone(entry)
        self.assertEqual(entry["status"], "deleted")

    def test_patched_manage_delObjects__with_mark_for_deletion__moves_to_container(
        self,
    ):
        # setup
        api.portal.set_registry_record(
            name="marked_deletion_enabled", value=True, interface=IGDPRSettingsSchema
        )
        document = api.content.create(
            container=self.portal, type="Document", id="test-doc", title="Test Document"
        )
        doc_uid = document.UID()
        self.request.set(MARKED_FOR_DELETION_REQUEST_PARAM_NAME, True)

        # precondition
        self.assertIn("test-doc", self.portal.objectIds())
        self.assertNotIn("test-doc", self.container.objectIds())

        # do it
        patched_manage_delObjects(self.portal, ids=["test-doc"])

        # postcondition
        self.assertNotIn("test-doc", self.portal.objectIds())
        self.assertIn("test-doc", self.container.objectIds())
        # Entry should be logged as pending
        entry = DeletionLog.get_entry_by_uid(doc_uid)
        self.assertIsNotNone(entry)
        self.assertEqual(entry["status"], "pending")

    def test_patched_manage_delObjects__feature_disabled__deletes_directly(self):
        # setup
        api.portal.set_registry_record(
            name="marked_deletion_enabled", value=False, interface=IGDPRSettingsSchema
        )
        api.content.create(
            container=self.portal, type="Document", id="test-doc", title="Test Document"
        )
        self.request.set(MARKED_FOR_DELETION_REQUEST_PARAM_NAME, True)

        # precondition
        self.assertIn("test-doc", self.portal.objectIds())

        # do it
        patched_manage_delObjects(self.portal, ids=["test-doc"])

        # postcondition
        self.assertNotIn("test-doc", self.portal.objectIds())
        self.assertNotIn("test-doc", self.container.objectIds())

    def test_patched_manage_delObjects__single_string_id(self):
        # setup
        api.portal.set_registry_record(
            name="marked_deletion_enabled", value=True, interface=IGDPRSettingsSchema
        )
        api.content.create(
            container=self.portal, type="Document", id="test-doc", title="Test Document"
        )
        self.request.set(MARKED_FOR_DELETION_REQUEST_PARAM_NAME, True)

        # precondition
        self.assertIn("test-doc", self.portal.objectIds())

        # do it
        patched_manage_delObjects(self.portal, ids="test-doc")

        # postcondition
        self.assertNotIn("test-doc", self.portal.objectIds())
        self.assertIn("test-doc", self.container.objectIds())

    def test_patched_manage_delObjects__multiple_objects(self):
        # setup
        api.portal.set_registry_record(
            name="marked_deletion_enabled", value=True, interface=IGDPRSettingsSchema
        )
        api.content.create(
            container=self.portal,
            type="Document",
            id="test-doc-1",
            title="Test Document 1",
        )
        api.content.create(
            container=self.portal,
            type="Document",
            id="test-doc-2",
            title="Test Document 2",
        )
        self.request.set(MARKED_FOR_DELETION_REQUEST_PARAM_NAME, True)

        # precondition
        self.assertIn("test-doc-1", self.portal.objectIds())
        self.assertIn("test-doc-2", self.portal.objectIds())

        # do it
        patched_manage_delObjects(self.portal, ids=["test-doc-1", "test-doc-2"])

        # postcondition
        self.assertNotIn("test-doc-1", self.portal.objectIds())
        self.assertNotIn("test-doc-2", self.portal.objectIds())
        self.assertIn("test-doc-1", self.container.objectIds())
        self.assertIn("test-doc-2", self.container.objectIds())

    def test_patched_manage_delObjects__moves_with_record_and_unique_log_entry(self):
        # setup
        api.portal.set_registry_record(
            name="marked_deletion_enabled", value=True, interface=IGDPRSettingsSchema
        )
        document = api.content.create(
            container=self.portal, type="Document", id="test-doc", title="Test Document"
        )
        doc_uid = document.UID()
        self.request.set(MARKED_FOR_DELETION_REQUEST_PARAM_NAME, True)

        # do it
        patched_manage_delObjects(self.portal, ids=["test-doc"])

        # postcondition
        record = trash.get_record(self.container["test-doc"])
        self.assertEqual(record["uid"], doc_uid)
        self.assertEqual(record["original_path"], "/plone/test-doc")
        entries = [e for e in DeletionLog.get_deletion_log() if e["uid"] == doc_uid]
        self.assertEqual(len(entries), 1)

    def test_patched_manage_delObjects__log_disabled__still_moves_to_trash(self):
        # setup
        api.portal.set_registry_record(
            name="marked_deletion_enabled", value=True, interface=IGDPRSettingsSchema
        )
        api.portal.set_registry_record(
            name="deletion_log_enabled", value=False, interface=IGDPRSettingsSchema
        )
        api.content.create(
            container=self.portal, type="Document", id="test-doc", title="Test Document"
        )
        self.request.set(MARKED_FOR_DELETION_REQUEST_PARAM_NAME, True)

        # do it
        patched_manage_delObjects(self.portal, ids=["test-doc"])

        # postcondition
        self.assertIn("test-doc", self.container.objectIds())
        self.assertEqual(len(trash.get_items()), 1)
        self.assertEqual(DeletionLog.get_deletion_log(), [])

    def test_patched_manage_delObjects__creator_may_delete_into_trash(self):
        # setup
        api.portal.set_registry_record(
            name="marked_deletion_enabled", value=True, interface=IGDPRSettingsSchema
        )
        document = api.content.create(
            container=self.portal, type="Document", id="test-doc", title="Test Document"
        )
        document.manage_permission("Delete objects", roles=["Owner"], acquire=0)
        document.manage_setLocalRoles(TEST_USER_ID, ["Owner"])
        setRoles(self.portal, TEST_USER_ID, ["Member"])
        self.request.set(MARKED_FOR_DELETION_REQUEST_PARAM_NAME, True)

        # do it
        patched_manage_delObjects(self.portal, ids=["test-doc"])

        # postcondition
        self.assertNotIn("test-doc", self.portal.objectIds())
        self.assertIn("test-doc", self.container.objectIds())
        self.assertEqual(trash.get_items()[0].UID(), document.UID())

    def test_patched_manage_delObjects__without_delete_right__changes_nothing(self):
        # setup
        api.portal.set_registry_record(
            name="marked_deletion_enabled", value=True, interface=IGDPRSettingsSchema
        )
        document = api.content.create(
            container=self.portal, type="Document", id="test-doc", title="Test Document"
        )
        document.manage_permission("Delete objects", roles=["Manager"], acquire=0)
        setRoles(self.portal, TEST_USER_ID, ["Member"])
        self.request.set(MARKED_FOR_DELETION_REQUEST_PARAM_NAME, True)

        # do it
        with self.assertRaises(Unauthorized):
            patched_manage_delObjects(self.portal, ids=["test-doc"])

        # postcondition
        self.assertIn("test-doc", self.portal.objectIds())
        self.assertEqual(trash.get_items(), [])
        self.assertEqual(DeletionLog.get_deletion_log(), [])

    def test_patched_manage_delObjects__unknown_id__changes_nothing(self):
        # setup
        api.portal.set_registry_record(
            name="marked_deletion_enabled", value=True, interface=IGDPRSettingsSchema
        )
        self.request.set(MARKED_FOR_DELETION_REQUEST_PARAM_NAME, True)

        # do it
        with self.assertRaises(BadRequest):
            patched_manage_delObjects(self.portal, ids=["does-not-exist"])

        # postcondition
        self.assertEqual(DeletionLog.get_deletion_log(), [])

    def test_patched_manage_delObjects__inside_trash__deletes_for_good_once(self):
        # setup
        api.portal.set_registry_record(
            name="marked_deletion_enabled", value=True, interface=IGDPRSettingsSchema
        )
        document = api.content.create(
            container=self.portal, type="Document", id="test-doc", title="Test Document"
        )
        doc_uid = document.UID()
        self.move_to_trash(document)
        self.request.set(MARKED_FOR_DELETION_REQUEST_PARAM_NAME, True)

        # do it
        patched_manage_delObjects(self.container, ids=["test-doc"])

        # postcondition
        self.assertNotIn("test-doc", self.container.objectIds())
        entries = [e for e in DeletionLog.get_deletion_log() if e["uid"] == doc_uid]
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["status"], "deleted")

    def test_patched_manage_delObjects__type_not_globally_addable__moves_to_trash(self):
        # setup
        api.portal.set_registry_record(
            name="marked_deletion_enabled", value=True, interface=IGDPRSettingsSchema
        )
        api.content.create(
            container=self.portal, type="Folder", id="test-folder", title="Folder"
        )
        # like Folder in BSBW, which is not globally addable
        self.portal.portal_types["Folder"].global_allow = False
        self.request.set(MARKED_FOR_DELETION_REQUEST_PARAM_NAME, True)

        # do it
        patched_manage_delObjects(self.portal, ids=["test-folder"])

        # postcondition
        self.assertNotIn("test-folder", self.portal.objectIds())
        self.assertIn("test-folder", self.container.objectIds())
        self.assertEqual(len(DeletionLog.get_deletion_log()), 1)

    def test_patched_manage_delObjects__same_id_twice__both_in_trash(self):
        # setup
        api.portal.set_registry_record(
            name="marked_deletion_enabled", value=True, interface=IGDPRSettingsSchema
        )
        self.request.set(MARKED_FOR_DELETION_REQUEST_PARAM_NAME, True)
        for _ in range(2):
            api.content.create(
                container=self.portal, type="Document", id="same-id", title="Same"
            )
            patched_manage_delObjects(self.portal, ids=["same-id"])

        # postcondition
        self.assertEqual(len(self.container.objectIds()), 2)
        self.assertEqual(len(trash.get_items()), 2)
        self.assertEqual(len(DeletionLog.get_deletion_log()), 2)
