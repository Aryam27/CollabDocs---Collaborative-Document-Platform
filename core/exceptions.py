"""
Project-wide DRF exception handler.

Turns exceptions that DRF does not handle on its own into clean JSON errors
instead of HTML 500 pages:
  * Model.DoesNotExist      -> 404
  * IntegrityError          -> 409
  * django ValidationError  -> 400
Every error body carries an "error" key with a readable message.
"""
from django.core.exceptions import ObjectDoesNotExist
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import exception_handler


def custom_exception_handler(exc, context):
    if isinstance(exc, ObjectDoesNotExist):
        model = getattr(exc, "model_name", None) or str(exc).split(" matching")[0]
        return Response({"error": f"{model} not found."}, status=status.HTTP_404_NOT_FOUND)

    if isinstance(exc, IntegrityError):
        return Response(
            {"error": "Conflict: this record violates a uniqueness or integrity rule.", "detail": str(exc)},
            status=status.HTTP_409_CONFLICT,
        )

    if isinstance(exc, DjangoValidationError):
        detail = exc.message_dict if hasattr(exc, "error_dict") else exc.messages
        return Response({"error": "Validation failed.", "detail": detail}, status=status.HTTP_400_BAD_REQUEST)

    response = exception_handler(exc, context)
    if response is None:
        return None

    # Add a top-level "error" message to DRF's default bodies.
    data = response.data
    if isinstance(data, dict) and "error" not in data:
        if "detail" in data and len(data) == 1:
            response.data = {"error": str(data["detail"])}
        else:
            response.data = {"error": "Validation failed.", "detail": data}
    elif isinstance(data, list):
        response.data = {"error": "Validation failed.", "detail": data}
    return response
