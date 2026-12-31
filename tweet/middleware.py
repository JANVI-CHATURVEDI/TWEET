from django.core.cache import cache
from django.shortcuts import render


class WriteThrottle:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.method == "POST":
            actor = request.user.pk or request.META.get("REMOTE_ADDR")
            key = f"write:{actor}"
            if not cache.add(key, 1, timeout=60):
                try:
                    count = cache.incr(key)
                except ValueError:
                    count = 1
                if count > (90 if request.user.is_authenticated else 20):
                    response = render(request, "429.html", status=429)
                    response["Retry-After"] = "60"
                    return response
        return self.get_response(request)
