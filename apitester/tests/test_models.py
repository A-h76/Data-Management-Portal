from django.test import TestCase

from apitester.models import Album, Comment, Photo, Post, Todo, User


class CascadeDeleteTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="owner@example.com", password="x")
        self.post = Post.objects.create(user=self.user, title="T", body="B")
        self.comment = Comment.objects.create(
            post=self.post, author=self.user, body="C"
        )
        self.album = Album.objects.create(user=self.user, title="A")
        self.photo = Photo.objects.create(
            album=self.album, title="P", url="u", thumbnail_url="t"
        )
        self.todo = Todo.objects.create(user=self.user, title="Do it")

    def test_deleting_user_cascades_to_owned_rows(self):
        self.user.delete()

        self.assertFalse(Post.objects.filter(pk=self.post.pk).exists())
        self.assertFalse(Comment.objects.filter(pk=self.comment.pk).exists())
        self.assertFalse(Album.objects.filter(pk=self.album.pk).exists())
        self.assertFalse(Todo.objects.filter(pk=self.todo.pk).exists())
        # Photo is owned transitively through Album -- cascades one level further.
        self.assertFalse(Photo.objects.filter(pk=self.photo.pk).exists())

    def test_deleting_post_cascades_to_comments(self):
        self.post.delete()
        self.assertFalse(Comment.objects.filter(pk=self.comment.pk).exists())

    def test_deleting_album_cascades_to_photos(self):
        self.album.delete()
        self.assertFalse(Photo.objects.filter(pk=self.photo.pk).exists())
