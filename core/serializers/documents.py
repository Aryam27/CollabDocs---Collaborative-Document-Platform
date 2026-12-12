"""Document serializers: OWNER P3."""

from rest_framework import serializers

from core.models import Document, DocumentVersion, Tag, User, Workspace
from core.serializers.users import UserMiniSerializer


class WorkspaceMiniSerializer(serializers.ModelSerializer):
    class Meta:
        model = Workspace
        fields = ["id", "name", "is_active"]


class TagMiniSerializer(serializers.ModelSerializer):
    class Meta:
        model = Tag
        fields = ["id", "name"]


class DocumentSerializer(serializers.ModelSerializer):
    workspace = serializers.PrimaryKeyRelatedField(
        queryset=Workspace.objects.all(),
        required=False,
        write_only=True,
        error_messages={"does_not_exist": "Workspace '{pk_value}' does not exist."},
    )
    created_by = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.all(),
        required=False,
        write_only=True,
        allow_null=False,
        error_messages={"does_not_exist": "User '{pk_value}' does not exist."},
    )
    workspace_detail = WorkspaceMiniSerializer(source="workspace", read_only=True)
    created_by_detail = UserMiniSerializer(source="created_by", read_only=True)
    tags = TagMiniSerializer(many=True, read_only=True)
    version_count = serializers.SerializerMethodField()

    class Meta:
        model = Document
        fields = [
            "id",
            "title",
            "content",
            "status",
            "workspace",
            "workspace_detail",
            "created_by",
            "created_by_detail",
            "tags",
            "version_count",
            "updated_at",
        ]
        read_only_fields = ["id", "updated_at"]

    def get_version_count(self, obj):
        annotated = getattr(obj, "version_count", None)
        return annotated if annotated is not None else obj.versions.count()

    def validate_title(self, value):
        value = value.strip()
        if len(value) < 3:
            raise serializers.ValidationError("Title must be at least 3 characters long.")
        return value

    def validate(self, attrs):
        if not self.instance:
            if "workspace" not in attrs:
                raise serializers.ValidationError({"workspace": "This field is required."})
            if "created_by" not in attrs:
                raise serializers.ValidationError({"created_by": "This field is required."})

        if self.instance and "created_by" in attrs and attrs["created_by"].pk != self.instance.created_by_id:
            raise serializers.ValidationError({"created_by": "created_by cannot be changed after creation."})

        workspace = attrs.get("workspace") or getattr(self.instance, "workspace", None)
        if workspace and not workspace.is_active:
            raise serializers.ValidationError({"workspace": "Cannot create or move document into an inactive workspace."})
        return attrs


class DocumentVersionSerializer(serializers.ModelSerializer):
    saved_by_detail = UserMiniSerializer(source="saved_by", read_only=True)

    class Meta:
        model = DocumentVersion
        fields = ["id", "version_number", "content", "saved_by", "saved_by_detail", "saved_at"]


class AddDocumentTagsSerializer(serializers.Serializer):
    tag_ids = serializers.ListField(
        child=serializers.UUIDField(error_messages={"invalid": "Each tag id must be a valid UUID."}),
        allow_empty=False,
        error_messages={"empty": "tag_ids cannot be empty."},
    )
