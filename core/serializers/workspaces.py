"""Workspace serializers: OWNER P2."""
from rest_framework import serializers

from core.models import User, Workspace, WorkspaceMember
from core.serializers.users import UserMiniSerializer


class WorkspaceSerializer(serializers.ModelSerializer):
    # Write: pass the owner's UUID.  Read: nested owner details.
    owner = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.all(),
        write_only=True,
        error_messages={"does_not_exist": "Owner user '{pk_value}' does not exist."},
    )
    owner_detail = UserMiniSerializer(source="owner", read_only=True)
    # SerializerMethodField #2: reads the value annotated by the queryset
    # (Count("members")), falling back to a query if not annotated.
    member_count = serializers.SerializerMethodField()

    class Meta:
        model = Workspace
        fields = ["id", "name", "owner", "owner_detail", "is_active", "member_count", "created_at"]
        read_only_fields = ["id", "created_at"]

    def get_member_count(self, obj):
        annotated = getattr(obj, "member_count", None)
        return annotated if annotated is not None else obj.members.count()

    # ---- Custom validation ----
    def validate_name(self, value):
        value = value.strip()
        if len(value) < 3:
            raise serializers.ValidationError("Workspace name must be at least 3 characters long.")
        return value

    def validate(self, attrs):
        if self.instance and "owner" in attrs and attrs["owner"].pk != self.instance.owner_id:
            raise serializers.ValidationError({"owner": "The owner of a workspace cannot be changed."})
        owner = attrs.get("owner") or getattr(self.instance, "owner", None)
        name = attrs.get("name") or getattr(self.instance, "name", None)
        if owner and name:
            clash = Workspace.objects.filter(owner=owner, name__iexact=name)
            if self.instance:
                clash = clash.exclude(pk=self.instance.pk)
            if clash.exists():
                raise serializers.ValidationError(
                    {"name": "This owner already has a workspace with this name."}
                )
        return attrs


class WorkspaceMemberSerializer(serializers.ModelSerializer):
    """Read serializer for GET /workspaces/{id}/members/ (nested user)."""

    user = UserMiniSerializer(read_only=True)
    workspace_name = serializers.CharField(source="workspace.name", read_only=True)

    class Meta:
        model = WorkspaceMember
        fields = ["id", "user", "role", "workspace_name", "joined_at"]


class AddMemberSerializer(serializers.Serializer):
    """
    Input for POST /workspaces/{id}/members/.

    Deliberately a plain Serializer (not ModelSerializer): a ModelSerializer would
    auto-add a UniqueTogetherValidator for the (workspace, user) constraint and
    return 400. We want the database's UniqueConstraint to raise IntegrityError
    so the view can return 409 Conflict, as the brief asks.
    """

    user = serializers.UUIDField(error_messages={"invalid": "user must be a valid UUID."})
    role = serializers.ChoiceField(
        choices=WorkspaceMember.Role.choices,
        default=WorkspaceMember.Role.VIEWER,
        error_messages={"invalid_choice": "role must be one of: admin, editor, viewer."},
    )

    def validate(self, attrs):
        workspace = self.context["workspace"]
        if not workspace.is_active:
            raise serializers.ValidationError("Cannot add members to an inactive workspace.")
        return attrs
