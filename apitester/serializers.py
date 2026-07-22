from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers

from apitester.models import Album, Comment, Photo, Post, Todo, User


class RegisterSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, style={"input_type": "password"})
    name = serializers.CharField(required=False, allow_blank=True, default="")

    def validate_email(self, email):
        email = email.strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise serializers.ValidationError(
                "An account with this email already exists."
            )
        return email

    def validate_password(self, password):
        validate_password(password)
        return password

    def create(self, validated_data):
        return User.objects.create_user(**validated_data)


class EmailOnlySerializer(serializers.Serializer):
    email = serializers.EmailField()


class PasswordResetConfirmSerializer(serializers.Serializer):
    uid = serializers.CharField()
    token = serializers.CharField()
    new_password1 = serializers.CharField(write_only=True)
    new_password2 = serializers.CharField(write_only=True)


class UserPublicSerializer(serializers.ModelSerializer):
    """What any authenticated peer can see about another user -- no PII."""

    class Meta:
        model = User
        fields = ["id", "name", "username"]


class UserSerializer(serializers.ModelSerializer):
    """Full self-profile, used only by /api/auth/me/."""

    class Meta:
        model = User
        fields = [
            "id",
            "email",
            "name",
            "username",
            "phone",
            "website",
            "address",
            "company",
            "date_joined",
            "is_staff",
        ]
        read_only_fields = ["id", "email", "date_joined", "is_staff"]


class PostSerializer(serializers.ModelSerializer):
    user = UserPublicSerializer(read_only=True)

    class Meta:
        model = Post
        fields = ["id", "user", "title", "body"]


class CommentSerializer(serializers.ModelSerializer):
    author = UserPublicSerializer(read_only=True)
    author_name = serializers.CharField(source="author.name", read_only=True)

    class Meta:
        model = Comment
        fields = ["id", "post", "author", "author_name", "body"]


class AlbumSerializer(serializers.ModelSerializer):
    user = UserPublicSerializer(read_only=True)

    class Meta:
        model = Album
        fields = ["id", "user", "title"]


class PhotoSerializer(serializers.ModelSerializer):
    class Meta:
        model = Photo
        fields = ["id", "album", "title", "url", "thumbnail_url"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        request = self.context.get("request")
        if request and not request.user.is_staff:
            self.fields["album"].queryset = Album.objects.filter(
                user=request.user
            )


class TodoSerializer(serializers.ModelSerializer):
    user = UserPublicSerializer(read_only=True)

    class Meta:
        model = Todo
        fields = ["id", "user", "title", "completed"]
