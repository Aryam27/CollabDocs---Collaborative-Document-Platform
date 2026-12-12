"""
Tags endpoints: OWNER P4 (Mukul Gharpure).

POST /api/tags/     create a tag; duplicate name -> 409
GET  /api/tags/     list tags, optional ?name= contains filter
"""
from django.db import IntegrityError, transaction
from django.db.models import Count
from rest_framework import status, viewsets
from rest_framework.response import Response

from core.models import AuditLog, Tag, User
from core.serializers.tags import TagSerializer


class TagViewSet(viewsets.ModelViewSet):
    serializer_class = TagSerializer
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        qs = Tag.objects.annotate(document_count=Count("documents", distinct=True))
        if name := self.request.query_params.get("name"):
            qs = qs.filter(name__icontains=name)
        return qs

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        actor = None
        actor_id = serializer.validated_data.get("actor")
        if actor_id:
            try:
                actor = User.objects.get(pk=actor_id)
            except User.DoesNotExist:
                return Response(
                    {"error": f"User with id '{actor_id}' not found."},
                    status=status.HTTP_404_NOT_FOUND,
                )

        try:
            with transaction.atomic():
                tag = serializer.save()
                AuditLog.objects.create(
                    actor=actor,
                    action=AuditLog.Action.CREATED,
                    model_name="Tag",
                    object_id=str(tag.pk),
                )
                print(
                    f"[Atomic] Tag {tag.pk} and its AuditLog will commit together",
                    flush=True,
                )
        except IntegrityError:
            return Response(
                {"error": f"A tag named '{serializer.validated_data['name']}' already exists."},
                status=status.HTTP_409_CONFLICT,
            )

        tag = self.get_queryset().get(pk=tag.pk)
        return Response(self.get_serializer(tag).data, status=status.HTTP_201_CREATED)
