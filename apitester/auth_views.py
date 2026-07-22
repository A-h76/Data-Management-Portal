from datetime import timedelta

from django.conf import settings
from django.contrib.auth.forms import PasswordResetForm, SetPasswordForm
from django.contrib.auth.tokens import default_token_generator
from django.utils import timezone
from django.utils.http import urlsafe_base64_decode
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.generics import RetrieveUpdateAPIView
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from apitester.models import LoginAttempt, User
from apitester.serializers import (
    EmailOnlySerializer,
    PasswordResetConfirmSerializer,
    RegisterSerializer,
    UserSerializer,
)

LOCKOUT_THRESHOLD = 6
LOCKOUT_SECONDS = 60


class RegisterView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        refresh = RefreshToken.for_user(user)
        return Response(
            {
                "access": str(refresh.access_token),
                "refresh": str(refresh),
                "user": UserSerializer(user).data,
            },
            status=201,
        )

 
class LockoutAwareTokenObtainPairSerializer(TokenObtainPairSerializer):
    def validate(self, attrs):
        email = (attrs.get(self.username_field) or "").strip().lower()
        attempt, _ = LoginAttempt.objects.get_or_create(email=email)

        if attempt.locked_until and attempt.locked_until > timezone.now():
            raise AuthenticationFailed(
                "Too many failed attempts. Try again in a minute.",
                code="locked_out",
            )

        if attempt.locked_until:
            attempt.failed_count = 0
            attempt.locked_until = None
            attempt.save(update_fields=["failed_count", "locked_until"])

        try:
            data = super().validate(attrs)
        except AuthenticationFailed:
            attempt.failed_count += 1
            if attempt.failed_count >= LOCKOUT_THRESHOLD:
                attempt.locked_until = timezone.now() + timedelta(
                    seconds=LOCKOUT_SECONDS
                )
                attempt.failed_count = 0
                attempt.save(update_fields=["failed_count", "locked_until"])
                raise AuthenticationFailed(
                    "Too many failed attempts. Try again in a minute.",
                    code="locked_out",
                )
            attempt.save(update_fields=["failed_count"])
            raise

        attempt.delete()
        return data


class LockoutAwareTokenObtainPairView(TokenObtainPairView):
    serializer_class = LockoutAwareTokenObtainPairSerializer


class MeView(RetrieveUpdateAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = UserSerializer

    def get_object(self):
        return self.request.user


class PasswordResetRequestView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = EmailOnlySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        form = PasswordResetForm(data={"email": serializer.validated_data["email"]})
        if form.is_valid():
            form.save(
                subject_template_name="apitester/password_reset_subject.txt",
                email_template_name="apitester/password_reset_email.html",
                request=request,
                extra_email_context={"frontend_url": settings.FRONTEND_URL},
            )
        return Response(
            {"detail": "If an account exists for that email, a reset link has been sent."}
        )


class PasswordResetConfirmView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = PasswordResetConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        try:
            user = User.objects.get(
                pk=urlsafe_base64_decode(data["uid"]).decode()
            )
        except (User.DoesNotExist, ValueError, TypeError, OverflowError):
            user = None

        if user is None or not default_token_generator.check_token(
            user, data["token"]
        ):
            return Response({"detail": "Invalid or expired reset link."}, status=400)

        form = SetPasswordForm(
            user,
            data={
                "new_password1": data["new_password1"],
                "new_password2": data["new_password2"],
            },
        )
        if not form.is_valid():
            return Response(form.errors, status=400)
        form.save()
        return Response({"detail": "Password has been reset."})
