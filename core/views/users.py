"""
Users endpoints: OWNER P1.

POST /api/users/        create a user
GET  /api/users/{id}/   get a user by UUID
(list / update / delete come free with ModelViewSet)
"""
from django.db.models import Q
from rest_framework import viewsets

from core.models import User
from core.serializers.users import UserSerializer


class UserViewSet(viewsets.ModelViewSet):
    serializer_class = UserSerializer

    def get_queryset(self):
        qs = User.objects.all()
        params = self.request.query_params

        # Optional list filters: ?search=, ?created_after=, ?created_before=
        if search := params.get("search"):
            qs = qs.filter(
                Q(first_name__icontains=search) | Q(last_name__icontains=search) | Q(email__icontains=search)
            )
        if created_after := params.get("created_after"):
            qs = qs.filter(created_at__date__gte=created_after)
        if created_before := params.get("created_before"):
            qs = qs.filter(created_at__date__lte=created_before)
        return qs
