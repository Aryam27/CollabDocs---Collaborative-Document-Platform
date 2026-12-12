"""
Workspaces endpoints: OWNER P2.

POST /api/workspaces/                create workspace + owner as admin (one atomic block)
GET  /api/workspaces/{id}/           workspace with member count (annotate + Count)
POST /api/workspaces/{id}/members/   add a member (IntegrityError -> 409)
GET  /api/workspaces/{id}/members/   list members with roles (select_related)
GET  /api/workspaces/{id}/summary/   doc / member / comment counts (aggregate + annotate)
"""
from django.conf import settings
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from core.models import AuditLog, Comment, Document, User, Workspace, WorkspaceMember
from core.serializers.workspaces import (
    AddMemberSerializer,
    WorkspaceMemberSerializer,
    WorkspaceSerializer,
)


class SimulatedFailure(Exception):
    """Raised on purpose to demonstrate an atomic rollback."""


class WorkspaceViewSet(viewsets.ModelViewSet):
    serializer_class = WorkspaceSerializer

    # ------------------------------------------------------------------ #
    # Queryset + list filters
    # ------------------------------------------------------------------ #
    def get_queryset(self):
        qs = Workspace.objects.select_related("owner").annotate(
            member_count=Count("members", distinct=True)
        )
        params = self.request.query_params

        if name := params.get("name"):
            qs = qs.filter(name__icontains=name)
        if (is_active := params.get("is_active")) is not None:
            qs = qs.filter(is_active=is_active.lower() in ("true", "1", "yes"))
        if owner := params.get("owner"):
            qs = qs.filter(owner_id=owner)
        if member := params.get("member"):
            # Only IDs are needed here, so values_list(flat=True) + __in.
            workspace_ids = WorkspaceMember.objects.filter(user_id=member).values_list(
                "workspace_id", flat=True
            )
            qs = qs.filter(id__in=workspace_ids)
        if (min_members := params.get("min_members", "")).isdigit():
            qs = qs.filter(member_count__gte=int(min_members))
        if created_after := params.get("created_after"):
            qs = qs.filter(created_at__date__gte=created_after)
        if created_before := params.get("created_before"):
            qs = qs.filter(created_at__date__lte=created_before)
        return qs

    def _get_workspace_or_404(self, pk):
        """Explicit DoesNotExist handling for the custom @action endpoints."""
        try:
            return Workspace.objects.select_related("owner").get(pk=pk), None
        except (Workspace.DoesNotExist, DjangoValidationError):
            return None, Response(
                {"error": f"Workspace with id '{pk}' not found."}, status=status.HTTP_404_NOT_FOUND
            )

    # ------------------------------------------------------------------ #
    # POST /api/workspaces/  (override create)
    # ------------------------------------------------------------------ #
    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        simulate_failure = settings.ALLOW_FAILURE_SIMULATION and request.query_params.get(
            "simulate_failure", ""
        ).lower() in ("1", "true", "yes")

        workspace_id = None
        try:
            with transaction.atomic():
                workspace = serializer.save()
                workspace_id = workspace.pk
                print(f"[Atomic] Workspace row inserted (id={workspace_id}), not committed yet", flush=True)

                if simulate_failure:
                    raise SimulatedFailure("Simulated failure before the owner member row was created.")

                WorkspaceMember.objects.create(
                    workspace=workspace, user=workspace.owner, role=WorkspaceMember.Role.ADMIN
                )
                AuditLog.objects.create(
                    actor=workspace.owner,
                    action=AuditLog.Action.CREATED,
                    model_name="Workspace",
                    object_id=str(workspace.pk),
                )
        except SimulatedFailure as exc:
            still_exists = Workspace.objects.filter(pk=workspace_id).exists()
            print(f"[Atomic] ROLLBACK: workspace {workspace_id} exists after rollback? {still_exists}", flush=True)
            return Response(
                {
                    "error": "Transaction rolled back.",
                    "reason": str(exc),
                    "workspace_id_attempted": str(workspace_id),
                    "workspace_exists_after_rollback": still_exists,
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        workspace = self.get_queryset().get(pk=workspace.pk)  # reload with member_count
        return Response(self.get_serializer(workspace).data, status=status.HTTP_201_CREATED)

    # ------------------------------------------------------------------ #
    # GET + POST /api/workspaces/{id}/members/
    # ------------------------------------------------------------------ #
    @action(detail=True, methods=["get", "post"], url_path="members")
    def members(self, request, pk=None):
        workspace, error = self._get_workspace_or_404(pk)
        if error:
            return error

        if request.method == "POST":
            return self._add_member(request, workspace)

        members = WorkspaceMember.objects.filter(workspace=workspace).select_related("user", "workspace")
        if roles := request.query_params.get("role"):
            members = members.filter(role__in=[r.strip() for r in roles.split(",")])
        if joined_after := request.query_params.get("joined_after"):
            members = members.filter(joined_at__date__gte=joined_after)
        if search := request.query_params.get("search"):
            members = members.filter(
                Q(user__first_name__icontains=search)
                | Q(user__last_name__icontains=search)
                | Q(user__email__icontains=search)
            )

        data = WorkspaceMemberSerializer(members, many=True).data
        return Response(
            {"workspace": str(workspace.pk), "workspace_name": workspace.name, "count": len(data), "members": data}
        )

    def _add_member(self, request, workspace):
        serializer = AddMemberSerializer(data=request.data, context={"workspace": workspace})
        serializer.is_valid(raise_exception=True)
        user_id = serializer.validated_data["user"]
        role = serializer.validated_data["role"]

        try:
            user = User.objects.get(pk=user_id)
        except User.DoesNotExist:
            return Response({"error": f"User with id '{user_id}' not found."}, status=status.HTTP_404_NOT_FOUND)

        try:
            with transaction.atomic():
                member = WorkspaceMember.objects.create(workspace=workspace, user=user, role=role)
                AuditLog.objects.create(
                    actor=workspace.owner,
                    action=AuditLog.Action.MEMBER_ADDED,
                    model_name="WorkspaceMember",
                    object_id=str(member.pk),
                )
        except IntegrityError:
            # Raised by the UniqueConstraint(workspace, user) in WorkspaceMember.Meta
            return Response(
                {"error": f"{user.email} is already a member of workspace '{workspace.name}'."},
                status=status.HTTP_409_CONFLICT,
            )

        member = WorkspaceMember.objects.select_related("user", "workspace").get(pk=member.pk)
        return Response(WorkspaceMemberSerializer(member).data, status=status.HTTP_201_CREATED)

    # ------------------------------------------------------------------ #
    # GET /api/workspaces/{id}/summary/
    # ------------------------------------------------------------------ #
    @action(detail=True, methods=["get"], url_path="summary")
    def summary(self, request, pk=None):
        workspace, error = self._get_workspace_or_404(pk)
        if error:
            return error

        # annotate(): document + member counts in one query (distinct avoids join inflation)
        counts = (
            Workspace.objects.filter(pk=workspace.pk)
            .annotate(
                document_count=Count("documents", distinct=True),
                member_count=Count("members", distinct=True),
            )
            .values("document_count", "member_count")
            .get()
        )

        # aggregate(): comments across every document in the workspace
        comment_stats = Comment.objects.filter(document__workspace=workspace).aggregate(
            total_comments=Count("id"),
            top_level_comments=Count("id", filter=Q(parent__isnull=True)),
            replies=Count("id", filter=Q(parent__isnull=False)),
        )

        # values() + annotate(): breakdowns by status and by role
        documents_by_status = {s: 0 for s in Document.Status.values}
        documents_by_status.update(
            Document.objects.filter(workspace=workspace)
            .values("status")
            .annotate(c=Count("id"))
            .values_list("status", "c")
        )
        members_by_role = {r: 0 for r in WorkspaceMember.Role.values}
        members_by_role.update(
            WorkspaceMember.objects.filter(workspace=workspace)
            .values("role")
            .annotate(c=Count("id"))
            .values_list("role", "c")
        )

        return Response(
            {
                "workspace": str(workspace.pk),
                "name": workspace.name,
                "owner": str(workspace.owner_id),
                "is_active": workspace.is_active,
                "document_count": counts["document_count"],
                "member_count": counts["member_count"],
                **comment_stats,
                "documents_by_status": documents_by_status,
                "members_by_role": members_by_role,
            }
        )
