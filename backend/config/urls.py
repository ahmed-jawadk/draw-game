from django.http import HttpRequest, JsonResponse
from django.urls import path

from game.rooms import manager


def health(_request: HttpRequest) -> JsonResponse:
    return JsonResponse({"status": "ok", "rooms": len(manager.rooms)})


urlpatterns = [
    path("api/health", health),
]
