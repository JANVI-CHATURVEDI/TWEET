from allauth.account.decorators import secure_admin_login
from allauth.account.views import LoginView, LogoutView
from django.contrib import admin
from django.urls import include, path
from django.views.generic import TemplateView

admin.site.login = secure_admin_login(admin.site.login)
from tweet import accounts, health, insights

urlpatterns = [
    path("health/", health.health),
    path("api/v1/feed/", insights.api_feed),
    path("", TemplateView.as_view(template_name="landing.html"), name="landing"),
    path("admin/", admin.site.urls),
    path("tweet/", include("tweet.urls")),
    path("accounts/login/", LoginView.as_view(), name="login"),
    path("accounts/logout/", LogoutView.as_view(), name="logout"),
    path("accounts/resend-verification/", accounts.resend_verification, name="resend_verification"),
    path("accounts/", include("allauth.urls")),
]
