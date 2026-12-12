"""User serializers: OWNER P1."""
import re

from rest_framework import serializers

from core.models import User

EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
PHONE_RE = re.compile(r"^\+?\d{10,14}$")


class UserSerializer(serializers.ModelSerializer):
    # SerializerMethodField #1
    full_name = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ["id", "first_name", "last_name", "full_name", "email", "phone", "created_at"]
        read_only_fields = ["id", "created_at"]
        # Drop DRF's auto unique validators so our clearer, case-insensitive checks run.
        extra_kwargs = {"email": {"validators": []}, "phone": {"validators": []}}

    def get_full_name(self, obj):
        return f"{obj.first_name} {obj.last_name}".strip()

    # ---- Custom validation ----
    def validate_email(self, value):
        value = value.strip().lower()
        if not EMAIL_RE.match(value):
            raise serializers.ValidationError("Enter a valid email address, e.g. name@example.com.")
        qs = User.objects.filter(email__iexact=value)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("A user with this email already exists.")
        return value

    def validate_phone(self, value):
        value = value.strip().replace(" ", "").replace("-", "")
        if not PHONE_RE.match(value):
            raise serializers.ValidationError(
                "Phone must be 10-14 digits, optionally starting with '+' (e.g. +919876543210)."
            )
        qs = User.objects.filter(phone=value)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("A user with this phone number already exists.")
        return value

    def validate(self, attrs):
        for field in ("first_name", "last_name"):
            if field in attrs:
                attrs[field] = attrs[field].strip()
                if not attrs[field]:
                    raise serializers.ValidationError({field: "This field cannot be blank."})
        return attrs


class UserMiniSerializer(serializers.ModelSerializer):
    """Compact nested representation used inside workspace/member responses."""

    full_name = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ["id", "full_name", "email"]

    def get_full_name(self, obj):
        return f"{obj.first_name} {obj.last_name}".strip()
