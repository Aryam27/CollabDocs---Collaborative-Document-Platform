"""Tag serializers: OWNER P4 (Mukul Gharpure)."""
from rest_framework import serializers

from core.models import Tag


class TagSerializer(serializers.ModelSerializer):
    """
    Create a tag by name.

    The unique validator is removed on purpose, same pattern as AddMemberSerializer:
    a duplicate name must hit the database and raise IntegrityError so the view
    can return 409, not DRF's default 400.
    """

    # Optional. Not stored on Tag. The view writes it onto the AuditLog row.
    actor = serializers.UUIDField(
        required=False,
        allow_null=True,
        write_only=True,
        error_messages={"invalid": "actor must be a valid UUID."},
    )
    document_count = serializers.SerializerMethodField()

    class Meta:
        model = Tag
        fields = ["id", "name", "document_count", "actor"]
        read_only_fields = ["id"]
        extra_kwargs = {"name": {"validators": []}}

    def get_document_count(self, obj):
        annotated = getattr(obj, "document_count", None)
        return annotated if annotated is not None else obj.documents.count()

    def validate_name(self, value):
        value = value.strip().lower()
        if len(value) < 2:
            raise serializers.ValidationError("Tag name must be at least 2 characters.")
        if len(value) > 100:
            raise serializers.ValidationError("Tag name must be at most 100 characters.")
        return value

    def create(self, validated_data):
        validated_data.pop("actor", None)
        return Tag.objects.create(**validated_data)
