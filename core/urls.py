from rest_framework.routers import DefaultRouter

from core.views.audit import AuditLogViewSet
from core.views.comments import CommentViewSet
from core.views.tags import TagViewSet
from core.views.documents import DocumentViewSet
from core.views.users import UserViewSet
from core.views.workspaces import WorkspaceViewSet


class OptionalSlashRouter(DefaultRouter):
    """Accepts both /api/users and /api/users/ (avoids Django's APPEND_SLASH error on POST)."""

    def __init__(self):
        super().__init__()
        self.trailing_slash = "/?"


router = OptionalSlashRouter()
router.register("users", UserViewSet, basename="user")              # P1
router.register("workspaces", WorkspaceViewSet, basename="workspace")  # P2
router.register("documents", DocumentViewSet, basename="document")  # P3
router.register("comments", CommentViewSet, basename="comment")        # P4
router.register("tags", TagViewSet, basename="tag")                    # P4
router.register("audit-logs", AuditLogViewSet, basename="auditlog")    # P4

urlpatterns = router.urls
