from django.contrib import admin
from django.urls import include, path
from core import api, views as v
urlpatterns = [
    path("admin/", admin.site.urls),
    path("accounts/login/", v.ThrottledLogin.as_view(), name="login"),
    path("review/<int:pk>/", v.review, name="review"),
    path("accounts/", include("django.contrib.auth.urls")),
    path("register/", v.register, name="register"),
    path("api/businesses/", api.businesses),
    path("api/businesses/<int:pk>/", api.business_detail),
    path("api/services/<int:pk>/slots/", api.slots),
    path("resend/", v.resend, name="resend"),
    path("verify/<uid>/<token>/", v.verify, name="verify"),
    path("", v.home, name="home"),
    path("b/<int:pk>/", v.business, name="business"),
    path("book/<int:pk>/", v.book, name="book"),
    path("my/", v.my_bookings, name="my"),
    path("workspace/", v.workspace, name="workspace"),
    path("workspace/<int:pk>/", v.manage, name="manage"),
    path("service/<int:pk>/", v.edit_service, name="edit_service"),
    path("ics/<int:pk>/", v.ics, name="ics"),
    path("cancel/<int:pk>/", v.cancel, name="cancel"),
]
