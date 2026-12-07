from plone.volto.content import FolderishDocument
from plone.volto.interfaces import IFolderishDocument
from zope.interface import implementer


class IMarkedDeletionContainer(IFolderishDocument):
    """ . """


@implementer(IMarkedDeletionContainer)
class MarkedDeletionContainer(FolderishDocument):
    """ . """

    def _verifyObjectPaste(self, object, validate_src=1):
        # The container must accept every type that can be deleted, also types
        # with global_allow = False that are only addable in special folders.
        # Permission checks run before the type check in CMFCore and stay in
        # place; only the allowed content type check is skipped.
        try:
            super()._verifyObjectPaste(object, validate_src)
        except ValueError as e:
            if not str(e).startswith("Disallowed subobject type"):
                raise
