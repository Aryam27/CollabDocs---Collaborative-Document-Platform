"""Audit log serializers: OWNER P4 (Mukul Gharpure)."""
from rest_framework import serializers

from core.models import AuditLog
from core.serializers.users import UserMiniSerializer


class AuditLogSerializer(serializers.ModelSerializer):
    actor = UserMiniSerializer(read_only=True)

    class Meta:
        model = AuditLog
        fields = ["id", "actor", "action", "model_name", "object_id", "timestamp"]
        read_only_fields = fields
