"""Documents endpoints: OWNER P3."""

import uuid

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from core.models import Document, DocumentVersion, Tag, User
from core.serializers.documents import (
    AddDocumentTagsSerializer,
    DocumentSerializer,
    DocumentVersionSerializer,
)


class DocumentViewSet(viewsets.ModelViewSet):
    serializer_class = DocumentSerializer

    def get_queryset(self):
        qs = (
            Document.objects.select_related("workspace", "created_by")
            .prefetch_related("tags")
            .annotate(
                version_count=Count("versions", distinct=True),
                comment_count=Count("comments", distinct=True),
            )
        )
        params = self.request.query_params

        if workspace := params.get("workspace"):
            qs = qs.filter(workspace_id=workspace)
        if status_value := params.get("status"):
            qs = qs.filter(status=status_value)
        if status_in := params.get("status_in"):
            statuses = [s.strip() for s in status_in.split(",") if s.strip()]
            if statuses:
                qs = qs.filter(status__in=statuses)
        if tag := params.get("tag"):
            try:
                uuid.UUID(tag)
            except ValueError:
                qs = qs.filter(tags__name__iexact=tag)
            else:
                qs = qs.filter(tags__id=tag)
        if created_by := params.get("created_by"):
            qs = qs.filter(created_by_id=created_by)
        if updated_after := params.get("updated_after"):
            qs = qs.filter(updated_at__date__gte=updated_after)
        if updated_before := params.get("updated_before"):
            qs = qs.filter(updated_at__date__lte=updated_before)
        if search := params.get("search"):
            qs = qs.filter(Q(title__icontains=search) | Q(content__icontains=search))

        return qs.distinct()

    def _get_document_or_404(self, pk):
        try:
            return self.get_queryset().get(pk=pk), None
        except (Document.DoesNotExist, DjangoValidationError):
            return None, Response(
                {"error": f"Document with id '{pk}' not found."}, status=status.HTTP_404_NOT_FOUND
            )

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            with transaction.atomic():
                document = serializer.save()
                next_version = document.versions.count() + 1
                DocumentVersion.objects.create(
                    document=document,
                    content=document.content,
                    version_number=next_version,
                    saved_by=document.created_by,
                )
        except IntegrityError:
            return Response(
                {"error": "Could not create document due to an integrity conflict."},
                status=status.HTTP_409_CONFLICT,
            )

        document = self.get_queryset().get(pk=document.pk)
        return Response(self.get_serializer(document).data, status=status.HTTP_201_CREATED)

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop("partial", False)
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)

        saved_by = instance.created_by
        if saved_by_id := request.data.get("saved_by"):
            try:
                saved_by = User.objects.get(pk=saved_by_id)
            except User.DoesNotExist:
                return Response(
                    {"error": f"User with id '{saved_by_id}' not found."},
                    status=status.HTTP_404_NOT_FOUND,
                )

        try:
            with transaction.atomic():
                document = serializer.save()
                next_version = document.versions.count() + 1
                DocumentVersion.objects.create(
                    document=document,
                    content=document.content,
                    version_number=next_version,
                    saved_by=saved_by,
                )
        except IntegrityError:
            return Response(
                {"error": "Could not update document due to an integrity conflict."},
                status=status.HTTP_409_CONFLICT,
            )

        document = self.get_queryset().get(pk=document.pk)
        return Response(self.get_serializer(document).data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["get"], url_path="versions")
    def versions(self, request, pk=None):
        document, error = self._get_document_or_404(pk)
        if error:
            return error

        versions = DocumentVersion.objects.filter(document=document).select_related("saved_by").order_by("version_number")
        data = DocumentVersionSerializer(versions, many=True).data
        return Response({"document": str(document.pk), "count": len(data), "versions": data})

    @action(detail=True, methods=["get"], url_path="stats")
    def stats(self, request, pk=None):
        document, error = self._get_document_or_404(pk)
        if error:
            return error

        version_qs = DocumentVersion.objects.filter(document=document)
        version_count = version_qs.count()
        comment_stats = document.comments.aggregate(
            comment_count=Count("id"),
            top_level_comments=Count("id", filter=Q(parent__isnull=True)),
            replies=Count("id", filter=Q(parent__isnull=False)),
        )

        contributor_ids = list(version_qs.exclude(saved_by__isnull=True).values_list("saved_by_id", flat=True).distinct())
        if document.created_by_id:
            contributor_ids.append(document.created_by_id)
        contributor_count = len(set(contributor_ids))

        return Response(
            {
                "document": str(document.pk),
                "title": document.title,
                "status": document.status,
                "version_count": version_count,
                **comment_stats,
                "contributor_count": contributor_count,
                "tag_count": document.tags.count(),
            }
        )

    @action(detail=True, methods=["post"], url_path="tags")
    def add_tags(self, request, pk=None):
        document, error = self._get_document_or_404(pk)
        if error:
            return error

        serializer = AddDocumentTagsSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        tag_ids = serializer.validated_data["tag_ids"]

        unique_tag_ids = list(dict.fromkeys(tag_ids))
        tags = list(Tag.objects.filter(id__in=unique_tag_ids))
        found_ids = {tag.id for tag in tags}
        missing_ids = [str(tag_id) for tag_id in unique_tag_ids if tag_id not in found_ids]
        if missing_ids:
            return Response(
                {"error": "Some tags were not found.", "missing_tag_ids": missing_ids},
                status=status.HTTP_404_NOT_FOUND,
            )

        try:
            with transaction.atomic():
                document.tags.add(*tags)
        except IntegrityError:
            return Response(
                {"error": "Could not add tags due to an integrity conflict."},
                status=status.HTTP_409_CONFLICT,
            )

        document = self.get_queryset().get(pk=document.pk)
        return Response(self.get_serializer(document).data, status=status.HTTP_200_OK)
