from rest_framework import permissions, viewsets
from rest_framework.response import Response
from rest_framework.views import APIView

from apitester.models import Album, Comment, Photo, Post, Todo, User
from apitester.permissions import IsOwnerOrReadOnly
from apitester.serializers import (
    AlbumSerializer,
    CommentSerializer,
    PhotoSerializer,
    PostSerializer,
    TodoSerializer,
    UserPublicSerializer,
)
from apitester.services.agents import AgentError, run_agents


class OwnedResourceViewSet(viewsets.ModelViewSet):
    permission_classes = [permissions.IsAuthenticated, IsOwnerOrReadOnly]
    owner_field = "user"

    def perform_create(self, serializer):
        serializer.save(**{self.owner_field: self.request.user})


class PostViewSet(OwnedResourceViewSet):
    queryset = Post.objects.select_related("user").all()
    serializer_class = PostSerializer


class CommentViewSet(OwnedResourceViewSet):
    queryset = Comment.objects.select_related("post", "author").all()
    serializer_class = CommentSerializer
    owner_field = "author"


class AlbumViewSet(OwnedResourceViewSet):
    queryset = Album.objects.select_related("user").all()
    serializer_class = AlbumSerializer


class TodoViewSet(OwnedResourceViewSet):
    queryset = Todo.objects.select_related("user").all()
    serializer_class = TodoSerializer


class PhotoViewSet(viewsets.ModelViewSet):
    permission_classes = [permissions.IsAuthenticated, IsOwnerOrReadOnly]
    owner_field = "album__user"
    queryset = Photo.objects.select_related("album", "album__user").all()
    serializer_class = PhotoSerializer


class UserViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = User.objects.all()
    serializer_class = UserPublicSerializer


class AgentsView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        prompt = (request.data.get("prompt") or "").strip()
        if not prompt:
            return Response({"detail": "prompt is required."}, status=400)
        try:
            result = run_agents(prompt, request.user)
        except AgentError as exc:
            return Response({"detail": str(exc)}, status=400)
        return Response(result)
