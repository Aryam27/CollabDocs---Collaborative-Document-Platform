"""Document model signals (OWNER P3)."""

from django.db.models.signals import post_save, pre_save
from django.dispatch import receiver

from core.models import AuditLog, Document


@receiver(pre_save, sender=Document)
def remember_document_adding_state(sender, instance, **kwargs):
    # post_save receives instance._state.adding=False, so cache it pre-save.
    instance._was_adding = instance._state.adding


@receiver(post_save, sender=Document)
def write_document_audit_log(sender, instance, created, **kwargs):
    was_adding = getattr(instance, "_was_adding", created)

    AuditLog.objects.create(
        actor=instance.created_by,
        action=AuditLog.Action.CREATED if was_adding else AuditLog.Action.UPDATED,
        model_name="Document",
        object_id=str(instance.pk),
    )

    if hasattr(instance, "_was_adding"):
        delattr(instance, "_was_adding")
