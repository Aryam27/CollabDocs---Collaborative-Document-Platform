"""Comment serializers: OWNER P4 (Mukul Gharpure)."""
from rest_framework import serializers

from core.models import Comment
from core.serializers.users import UserMiniSerializer


class CommentSerializer(serializers.ModelSerializer):
    """Read shape: nested author and threaded replies."""

    author = UserMiniSerializer(read_only=True)
    # Threaded replies. A comment with no parent is top-level; its replies nest here.
    replies = serializers.SerializerMethodField()

    class Meta:
        model = Comment
        fields = ["id", "document", "author", "content", "parent", "replies", "created_at"]
        read_only_fields = ["id", "created_at"]

    def get_replies(self, obj):
        # Guard against a parent/child cycle so a bad row cannot recurse forever.
        seen = self.context.setdefault("_comment_seen", set())
        seen.add(obj.pk)
        children = [child for child in obj.replies.all() if child.pk not in seen]
        return CommentSerializer(children, many=True, context=self.context).data


class CommentWriteSerializer(serializers.Serializer):
    """
    Input for POST /api/comments/.

    document, author, and parent are UUIDs. The view turns a missing row into 404.
    A parent that exists on a different document is rejected here with 400.
    """

    document = serializers.UUIDField(error_messages={"invalid": "document must be a valid UUID."})
    author = serializers.UUIDField(error_messages={"invalid": "author must be a valid UUID."})
    content = serializers.CharField()
    parent = serializers.UUIDField(
        required=False,
        allow_null=True,
        error_messages={"invalid": "parent must be a valid UUID."},
    )

    def validate_content(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Comment content cannot be blank.")
        return value

    def validate(self, attrs):
        parent_id = attrs.get("parent")
        if not parent_id:
            return attrs
        # Only the document id is needed to check the thread.
        parent_document_id = (
            Comment.objects.filter(pk=parent_id).values_list("document_id", flat=True).first()
        )
        if parent_document_id is None:
            # Missing parent is a 404 from the view, not a validation error.
            return attrs
        if parent_document_id != attrs["document"]:
            raise serializers.ValidationError(
                {"parent": "Parent comment must belong to the same document."}
            )
        return attrs
