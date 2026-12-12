"""
Audit log endpoint: OWNER P4 (Mukul Gharpure).

GET /api/audit-logs/?actor=<uuid>&start=YYYY-MM-DD&end=YYYY-MM-DD
"""
from datetime import datetime, time

from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime
from rest_framework import viewsets
from rest_framework.exceptions import ValidationError

from core.models import AuditLog
from core.serializers.audit import AuditLogSerializer


def _range_bound(value, is_end):
    """Parse a date or datetime query value. Date-only end bounds include the whole day."""
    try:
        parsed = parse_datetime(value)
        if parsed is None:
            day = parse_date(value)
            if day is None:
                return None
            parsed = datetime.combine(day, time.max if is_end else time.min)
    except ValueError:
        return None
    if timezone.is_naive(parsed):
        parsed = timezone.make_aware(parsed)
    return parsed


class AuditLogViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = AuditLogSerializer

    def get_queryset(self):
        qs = AuditLog.objects.select_related("actor")
        params = self.request.query_params

        if actor := params.get("actor"):
            qs = qs.filter(actor_id=actor)
        if model_name := params.get("model_name"):
            qs = qs.filter(model_name__iexact=model_name)
        if action := params.get("action"):
            qs = qs.filter(action=action)

        start = params.get("start") or params.get("timestamp_after")
        end = params.get("end") or params.get("timestamp_before")
        if start:
            bound = _range_bound(start, is_end=False)
            if bound is None:
                raise ValidationError("Query parameter 'start' must be a date (YYYY-MM-DD) or a datetime.")
            qs = qs.filter(timestamp__gte=bound)
        if end:
            bound = _range_bound(end, is_end=True)
            if bound is None:
                raise ValidationError("Query parameter 'end' must be a date (YYYY-MM-DD) or a datetime.")
            qs = qs.filter(timestamp__lte=bound)
        return qs
