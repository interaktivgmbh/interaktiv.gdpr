import plone.api as api
from plone.app.testing import TEST_USER_ID, setRoles

from interaktiv.gdpr import trash
from interaktiv.gdpr.deletion_log import DeletionLog
from interaktiv.gdpr.registry.deletion_log import IGDPRSettingsSchema
from interaktiv.gdpr.services.actions.withdraw import WithdrawDeletion
from interaktiv.gdpr.testing import (
    INTERAKTIV_GDPR_INTEGRATION_TESTING,
    InteraktivGDPRTestCase,
)


class TestWithdrawDeletion(InteraktivGDPRTestCase):
    layer = INTERAKTIV_GDPR_INTEGRATION_TESTING

    def test_publishTraverse__sets_uid(self):
        # setup
        service = WithdrawDeletion(self.portal, self.request)
        test_uid = "test-uid-123"

        # precondition
        self.assertIsNone(service.uid)

        # do it
        result = service.publishTraverse(self.request, test_uid)

        # postcondition
        self.assertEqual(service.uid, test_uid)
        self.assertEqual(result, service)

    def test_reply__no_uid__returns_error(self):
        # setup
        service = WithdrawDeletion(self.portal, self.request)

        # do it
        result = service.reply()

        # postcondition
        self.assertEqual(self.request.response.getStatus(), 400)
        self.assertEqual(result["error"]["type"], "BadRequest")
        self.assertIn("UID is required", result["error"]["message"])

    def test_reply__no_pending_entry__returns_not_found(self):
        # setup
        service = WithdrawDeletion(self.portal, self.request)
        service.uid = "non-existent-uid"

        # do it
        result = service.reply()

        # postcondition
        self.assertEqual(self.request.response.getStatus(), 404)
        self.assertEqual(result["error"]["type"], "NotFound")

    def test_reply__object_restored_successfully(self):
        # setup
        document = api.content.create(
            container=self.portal, type="Document", id="test-doc", title="Test Document"
        )
        doc_uid = document.UID()

        self.move_to_trash(document)

        service = WithdrawDeletion(self.portal, self.request)
        service.uid = doc_uid

        # precondition
        self.assertIn("test-doc", self.container.objectIds())
        self.assertNotIn("test-doc", self.portal.objectIds())

        # do it
        result = service.reply()

        # postcondition
        self.assertEqual(self.request.response.getStatus(), 200)
        self.assertEqual(result["status"], "success")
        self.assertIn("test-doc", self.portal.objectIds())

        # Check log entry status updated
        entry = DeletionLog.get_entry_by_uid(doc_uid)
        self.assertEqual(entry["status"], "withdrawn")

    def test_reply__log_disabled__restores_and_removes_record(self):
        # setup
        document = api.content.create(
            container=self.portal, type="Document", id="test-doc", title="Test Document"
        )
        self.move_to_trash(document)
        api.portal.set_registry_record(
            name="deletion_log_enabled", interface=IGDPRSettingsSchema, value=False
        )
        service = WithdrawDeletion(self.portal, self.request)
        service.uid = document.UID()

        # do it
        result = service.reply()

        # postcondition
        self.assertEqual(result["status"], "success")
        self.assertIn("test-doc", self.portal.objectIds())
        self.assertIsNone(trash.get_record(self.portal["test-doc"]))
        self.assertEqual(trash.get_items(), [])

    def test_reply__object_outside_trash__returns_not_found(self):
        # setup
        document = api.content.create(
            container=self.portal, type="Document", id="test-doc", title="Test Document"
        )
        DeletionLog.add_entry(document, status="pending")
        service = WithdrawDeletion(self.portal, self.request)
        service.uid = document.UID()

        # do it
        result = service.reply()

        # postcondition
        self.assertEqual(self.request.response.getStatus(), 404)
        self.assertEqual(result["error"]["type"], "NotFound")
        self.assertIn("test-doc", self.portal.objectIds())

    def test_reply__type_not_globally_addable__restored(self):
        # setup
        folder = api.content.create(
            container=self.portal, type="Folder", id="test-folder", title="Folder"
        )
        folder_uid = folder.UID()
        # like Folder in BSBW, which is not globally addable
        self.portal.portal_types["Folder"].global_allow = False
        self.move_to_trash(folder)
        service = WithdrawDeletion(self.portal, self.request)
        service.uid = folder_uid

        # do it
        service.reply()

        # postcondition
        self.assertEqual(self.request.response.getStatus(), 200)
        self.assertIn("test-folder", self.portal.objectIds())
        self.assertNotIn("test-folder", self.container.objectIds())

    def test_reply__user_may_not_add_to_original_parent__returns_unauthorized(self):
        # setup
        document = api.content.create(
            container=self.portal, type="Document", id="test-doc", title="Test Document"
        )
        doc_uid = document.UID()
        self.move_to_trash(document)
        service = WithdrawDeletion(self.portal, self.request)
        service.uid = doc_uid
        # may use the trash, but not add content to the portal
        setRoles(self.portal, TEST_USER_ID, ["Site Administrator"])
        self.portal.manage_permission("Add portal content", ["Manager"], acquire=False)

        # do it
        result = service.reply()

        # postcondition
        self.assertEqual(self.request.response.getStatus(), 401)
        self.assertEqual(result["error"]["type"], "Unauthorized")
        self.assertIn("test-doc", self.container.objectIds())
        self.assertNotIn("test-doc", self.portal.objectIds())
