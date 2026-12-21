import plone.api as api

from interaktiv.gdpr import trash
from interaktiv.gdpr.deletion_log import DeletionLog
from interaktiv.gdpr.testing import (
    INTERAKTIV_GDPR_INTEGRATION_TESTING,
    InteraktivGDPRTestCase,
)
from interaktiv.gdpr.upgrades.v1000_to_v1010 import upgrade


class TestUpgradeV1000ToV1010(InteraktivGDPRTestCase):
    layer = INTERAKTIV_GDPR_INTEGRATION_TESTING

    def setUp(self):
        super().setUp()
        DeletionLog.set_deletion_log([])

    def test_upgrade__trash_item_with_entry__gets_record_from_entry(self):
        # setup
        document = api.content.create(
            container=self.portal, type="Document", id="test-doc", title="Test Document"
        )
        DeletionLog.add_entry(document, status="pending")
        cookie = self.portal.manage_cutObjects(["test-doc"])
        self.container.manage_pasteObjects(cookie)

        # do it
        upgrade(api.portal.get_tool("portal_setup"))

        # postcondition
        record = trash.get_record(self.container["test-doc"])
        self.assertEqual(record["original_path"], "/plone/test-doc")
        self.assertEqual(len(DeletionLog.get_deletion_log()), 1)

    def test_upgrade__trash_item_without_entry__gets_record_without_path(self):
        # setup
        document = api.content.create(
            container=self.container, type="Document", id="test-doc"
        )

        # do it
        upgrade(api.portal.get_tool("portal_setup"))

        # postcondition
        record = trash.get_record(document)
        self.assertEqual(record["original_path"], "")
        self.assertEqual(record["uid"], document.UID())

    def test_upgrade__phantom_and_duplicate_entries__are_removed(self):
        # setup
        phantom = api.content.create(
            container=self.portal, type="Document", id="phantom", title="Phantom"
        )
        DeletionLog.add_entry(phantom, status="pending")
        trashed = api.content.create(
            container=self.container, type="Document", id="trashed"
        )
        log = DeletionLog.get_deletion_log()
        DeletionLog.add_entry(trashed, status="pending")
        DeletionLog.set_deletion_log(log + DeletionLog.get_deletion_log()[1:] * 2)

        # precondition
        self.assertEqual(len(DeletionLog.get_deletion_log()), 3)

        # do it
        upgrade(api.portal.get_tool("portal_setup"))

        # postcondition
        entries = DeletionLog.get_deletion_log()
        self.assertEqual([e["uid"] for e in entries], [trashed.UID()])
