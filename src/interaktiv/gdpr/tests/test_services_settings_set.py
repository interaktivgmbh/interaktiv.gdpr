import json

import plone.api as api

from interaktiv.gdpr.registry.deletion_log import IGDPRSettingsSchema
from interaktiv.gdpr.services.settings.set import GDPRSettingsSet
from interaktiv.gdpr.testing import (
    INTERAKTIV_GDPR_INTEGRATION_TESTING,
    InteraktivGDPRTestCase,
)


class TestGDPRSettingsSet(InteraktivGDPRTestCase):
    layer = INTERAKTIV_GDPR_INTEGRATION_TESTING

    def test_reply__missing_param__returns_error(self):
        # setup
        service = GDPRSettingsSet(self.portal, self.request)
        self.request["BODY"] = b"{}"

        # do it
        result = service.reply()

        # postcondition
        self.assertEqual(self.request.response.getStatus(), 400)
        self.assertEqual(result["error"]["type"], "BadRequest")

    def test_reply__sets_enabled_true(self):
        # setup
        service = GDPRSettingsSet(self.portal, self.request)
        self.request["BODY"] = json.dumps({"marked_deletion_enabled": True}).encode()

        # do it
        result = service.reply()

        # postcondition
        self.assertEqual(result["status"], "success")
        self.assertTrue(result["marked_deletion_enabled"])

    def test_reply__disable_with_pending__returns_conflict(self):
        # setup
        document = api.content.create(
            container=self.portal, type="Document", id="test-doc", title="Test Document"
        )
        self.move_to_trash(document)

        service = GDPRSettingsSet(self.portal, self.request)
        self.request["BODY"] = json.dumps({"marked_deletion_enabled": False}).encode()

        # do it
        result = service.reply()

        # postcondition
        self.assertEqual(self.request.response.getStatus(), 409)
        self.assertEqual(result["error"]["type"], "Conflict")

    def test_reply__disable_with_empty_trash__removes_container(self):
        # setup
        service = GDPRSettingsSet(self.portal, self.request)
        self.request["BODY"] = json.dumps({"marked_deletion_enabled": False}).encode()

        # do it
        result = service.reply()

        # postcondition
        self.assertFalse(result["marked_deletion_enabled"])
        self.assertNotIn("marked-for-deletion", self.portal.objectIds())

    def test_reply__enable_deletion_log__does_not_create_container(self):
        # setup
        self.portal.manage_delObjects(["marked-for-deletion"])
        service = GDPRSettingsSet(self.portal, self.request)
        self.request["BODY"] = json.dumps({"deletion_log_enabled": True}).encode()

        # do it
        service.reply()

        # postcondition
        self.assertNotIn("marked-for-deletion", self.portal.objectIds())

    def test_reply__sets_retention_days(self):
        # setup
        service = GDPRSettingsSet(self.portal, self.request)
        self.request["BODY"] = json.dumps({"retention_days": 60}).encode()

        # do it
        result = service.reply()

        # postcondition
        self.assertEqual(result["status"], "success")
        self.assertEqual(result["retention_days"], 60)
        # Verify registry was updated
        registry_value = api.portal.get_registry_record(
            name="retention_days", interface=IGDPRSettingsSchema
        )
        self.assertEqual(registry_value, 60)

    def test_reply__sets_display_days(self):
        # setup
        service = GDPRSettingsSet(self.portal, self.request)
        self.request["BODY"] = json.dumps({"display_days": 120}).encode()

        # do it
        result = service.reply()

        # postcondition
        self.assertEqual(result["status"], "success")
        self.assertEqual(result["display_days"], 120)
        # Verify registry was updated
        registry_value = api.portal.get_registry_record(
            name="display_days", interface=IGDPRSettingsSchema
        )
        self.assertEqual(registry_value, 120)

    def test_reply__retention_days_invalid__returns_error(self):
        # setup
        service = GDPRSettingsSet(self.portal, self.request)
        self.request["BODY"] = json.dumps({"retention_days": 0}).encode()

        # do it
        result = service.reply()

        # postcondition
        self.assertEqual(self.request.response.getStatus(), 400)
        self.assertEqual(result["error"]["type"], "BadRequest")

    def test_reply__display_days_invalid__returns_error(self):
        # setup
        service = GDPRSettingsSet(self.portal, self.request)
        self.request["BODY"] = json.dumps({"display_days": -5}).encode()

        # do it
        result = service.reply()

        # postcondition
        self.assertEqual(self.request.response.getStatus(), 400)
        self.assertEqual(result["error"]["type"], "BadRequest")
