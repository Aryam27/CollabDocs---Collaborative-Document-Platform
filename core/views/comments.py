"""
Comments endpoints: OWNER P4 (Mukul Gharpure).

POST /api/comments/                  top-level comment or reply (parent must be on the same document)
GET  /api/comments/?document={id}    threaded comments for one document
"""
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.db.models import Q
from rest_framework import status, viewsets
from rest_framework.response import Response

from core.models import AuditLog, Comment, Document, User
from core.serializers.comments import CommentSerializer, CommentWriteSerializer


class CommentViewSet(viewsets.ModelViewSet):
    serializer_class = CommentSerializer
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        return Comment.objects.select_related(
            "author", "document", "document__workspace", "parent"
        ).prefetch_related(
            "replies",
            "replies__author",
            "replies__replies",
            "replies__replies__author",
        )

    def list(self, request, *args, **kwargs):
        document_id = request.query_params.get("document")
        if not document_id:
            return Response(
                {"error": "Query parameter 'document' is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            document = Document.objects.select_related("workspace").get(pk=document_id)
        except DjangoValidationError:
            return Response(
                {"error": "Query parameter 'document' must be a valid UUID."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except Document.DoesNotExist:
            return Response(
                {"error": f"Document with id '{document_id}' not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        comments = self.get_queryset().filter(document=document, parent__isnull=True)
        params = request.query_params

        if author := params.get("author"):
            comments = comments.filter(author_id=author)
        if search := params.get("search"):
            comments = comments.filter(
                Q(content__icontains=search) | Q(replies__content__icontains=search)
            ).distinct()
        if created_after := params.get("created_after"):
            comments = comments.filter(created_at__date__gte=created_after)
        if created_before := params.get("created_before"):
            comments = comments.filter(created_at__date__lte=created_before)

        try:
            comment_list = list(comments)
        except DjangoValidationError:
            return Response(
                {"error": "A filter value is not a valid UUID or date."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        data = CommentSerializer(comment_list, many=True).data
        return Response(
            {
                "document": str(document.pk),
                "document_title": document.title,
                "count": len(data),
                "comments": data,
            }
        )

    def create(self, request, *args, **kwargs):
        serializer = CommentWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        document_id = serializer.validated_data["document"]
        author_id = serializer.validated_data["author"]
        parent_id = serializer.validated_data.get("parent")

        try:
            document = Document.objects.get(pk=document_id)
        except Document.DoesNotExist:
            return Response(
                {"error": f"Document with id '{document_id}' not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        try:
            author = User.objects.get(pk=author_id)
        except User.DoesNotExist:
            return Response(
                {"error": f"User with id '{author_id}' not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        parent = None
        if parent_id:
            try:
                parent = Comment.objects.get(pk=parent_id)
            except Comment.DoesNotExist:
                return Response(
                    {"error": f"Parent comment with id '{parent_id}' not found."},
                    status=status.HTTP_404_NOT_FOUND,
                )
            if parent.document_id != document.pk:
                return Response(
                    {"error": "Parent comment must belong to the same document."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        try:
            with transaction.atomic():
                comment = Comment.objects.create(
                    document=document,
                    author=author,
                    content=serializer.validated_data["content"],
                    parent=parent,
                )
                AuditLog.objects.create(
                    actor=author,
                    action=AuditLog.Action.CREATED,
                    model_name="Comment",
                    object_id=str(comment.pk),
                )
                print(
                    f"[Atomic] Comment {comment.pk} and its AuditLog will commit together",
                    flush=True,
                )
        except IntegrityError:
            return Response(
                {"error": "Could not create the comment because of a data conflict."},
                status=status.HTTP_409_CONFLICT,
            )

        comment = self.get_queryset().get(pk=comment.pk)
        return Response(CommentSerializer(comment).data, status=status.HTTP_201_CREATED)
