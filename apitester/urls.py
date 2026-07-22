from django.urls import include, path
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenRefreshView

from apitester import auth_views, views

app_name = "apitester"

router = DefaultRouter()
router.register("users", views.UserViewSet, basename="user")
router.register("posts", views.PostViewSet, basename="post")
router.register("comments", views.CommentViewSet, basename="comment")
router.register("albums", views.AlbumViewSet, basename="album")
router.register("photos", views.PhotoViewSet, basename="photo")
router.register("todos", views.TodoViewSet, basename="todo")

urlpatterns = [
    path("auth/register/", auth_views.RegisterView.as_view(), name="register"),
    path(
        "auth/login/",
        auth_views.LockoutAwareTokenObtainPairView.as_view(),
        name="login",
    ),
    path("auth/refresh/", TokenRefreshView.as_view(), name="token_refresh"),
    path("auth/me/", auth_views.MeView.as_view(), name="me"),
    path(
        "auth/password-reset/",
        auth_views.PasswordResetRequestView.as_view(),
        name="password_reset",
    ),
    path(
        "auth/password-reset/confirm/",
        auth_views.PasswordResetConfirmView.as_view(),
        name="password_reset_confirm",
    ),
    path("agents/", views.AgentsView.as_view(), name="agents"),
    path("", include(router.urls)),
]
