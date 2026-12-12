"""
Document signals: OWNER P3.

Already wired up: CoreConfig.ready() in apps.py imports this module.

Requirement: post_save on Document writes an AuditLog with
actor=created_by, action='created'|'updated', model_name='Document', object_id.

IMPORTANT: inside post_save, instance._state.adding is ALWAYS False, because Django
flips it before sending the signal. So record it in pre_save and read it in post_save:

    from django.db.models.signals import pre_save, post_save
    from django.dispatch import receiver
    from .models import AuditLog, Document

    @receiver(pre_save, sender=Document)
    def remember_adding(sender, instance, **kwargs):
        instance._was_adding = instance._state.adding

    @receiver(post_save, sender=Document)
    def log_document_save(sender, instance, created, **kwargs):
        was_adding = getattr(instance, "_was_adding", created)
        AuditLog.objects.create(
            actor=instance.created_by,
            action=AuditLog.Action.CREATED if was_adding else AuditLog.Action.UPDATED,
            model_name="Document",
            object_id=str(instance.pk),
        )

Because the view calls document.save() inside transaction.atomic(), this signal runs
inside the same atomic block, so the AuditLog rolls back together with the document.
"""
