from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from apitester.models import Album, Photo, Post, Todo, User


def _auth_client(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


class OwnershipTestsMixin:
    """Shared ownership behavior across Post/Comment/Album/Todo.

    Subclasses set: basename, model, create_payload(owner), list_display_field.
    """

    def setUp(self):
        self.owner = User.objects.create_user(email="owner@example.com", password="x")
        self.other = User.objects.create_user(email="other@example.com", password="x")
        self.staff = User.objects.create_user(
            email="staff@example.com", password="x", is_staff=True
        )
        self.obj = self.model.objects.create(**self.create_payload(self.owner))

    def test_unauthenticated_rejected(self):
        client = APIClient()
        response = client.get(reverse(f"apitester:{self.basename}-list"))
        self.assertEqual(response.status_code, 401)

    def test_any_authenticated_user_can_list_all(self):
        response = _auth_client(self.other).get(
            reverse(f"apitester:{self.basename}-list")
        )
        self.assertEqual(response.status_code, 200)
        ids = [row["id"] for row in response.data["results"]]
        self.assertIn(self.obj.id, ids)

    def test_owner_can_update_own(self):
        client = _auth_client(self.owner)
        response = client.patch(
            reverse(f"apitester:{self.basename}-detail", args=[self.obj.id]),
            self.update_payload(),
        )
        self.assertEqual(response.status_code, 200)

    def test_non_owner_cannot_update(self):
        client = _auth_client(self.other)
        response = client.patch(
            reverse(f"apitester:{self.basename}-detail", args=[self.obj.id]),
            self.update_payload(),
        )
        self.assertEqual(response.status_code, 403)

    def test_non_owner_cannot_delete(self):
        client = _auth_client(self.other)
        response = client.delete(
            reverse(f"apitester:{self.basename}-detail", args=[self.obj.id])
        )
        self.assertEqual(response.status_code, 403)
        self.assertTrue(self.model.objects.filter(pk=self.obj.id).exists())

    def test_staff_can_delete_anyones(self):
        client = _auth_client(self.staff)
        response = client.delete(
            reverse(f"apitester:{self.basename}-detail", args=[self.obj.id])
        )
        self.assertEqual(response.status_code, 204)
        self.assertFalse(self.model.objects.filter(pk=self.obj.id).exists())


class PostOwnershipTests(OwnershipTestsMixin, TestCase):
    basename = "post"
    model = Post

    def create_payload(self, owner):
        return {"user": owner, "title": "Hello", "body": "World"}

    def update_payload(self):
        return {"title": "Edited"}

    def test_create_ignores_client_supplied_owner(self):
        client = _auth_client(self.other)
        response = client.post(
            reverse("apitester:post-list"),
            {"title": "Mine", "body": "...", "user": self.owner.id},
        )
        self.assertEqual(response.status_code, 201)
        created = Post.objects.get(pk=response.data["id"])
        self.assertEqual(created.user, self.other)


class AlbumOwnershipTests(OwnershipTestsMixin, TestCase):
    basename = "album"
    model = Album

    def create_payload(self, owner):
        return {"user": owner, "title": "My Album"}

    def update_payload(self):
        return {"title": "Renamed"}


class TodoOwnershipTests(OwnershipTestsMixin, TestCase):
    basename = "todo"
    model = Todo

    def create_payload(self, owner):
        return {"user": owner, "title": "Do a thing", "completed": False}

    def update_payload(self):
        return {"completed": True}


class CommentOwnershipTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(email="owner@example.com", password="x")
        self.other = User.objects.create_user(email="other@example.com", password="x")
        self.post = Post.objects.create(user=self.owner, title="T", body="B")

    def test_anyone_can_comment_on_anyones_post(self):
        client = _auth_client(self.other)
        response = client.post(
            reverse("apitester:comment-list"),
            {"post": self.post.id, "body": "nice post"},
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["author"]["id"], self.other.id)
        self.assertEqual(response.data["author_name"], self.other.name)

    def test_only_comment_author_can_delete(self):
        from apitester.models import Comment

        comment = Comment.objects.create(post=self.post, author=self.owner, body="x")
        client = _auth_client(self.other)
        response = client.delete(
            reverse("apitester:comment-detail", args=[comment.id])
        )
        self.assertEqual(response.status_code, 403)


class PhotoOwnershipTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(email="owner@example.com", password="x")
        self.other = User.objects.create_user(email="other@example.com", password="x")
        self.own_album = Album.objects.create(user=self.owner, title="Mine")
        self.other_album = Album.objects.create(user=self.other, title="Theirs")

    def test_create_photo_in_own_album_succeeds(self):
        client = _auth_client(self.owner)
        response = client.post(
            reverse("apitester:photo-list"),
            {
                "album": self.own_album.id,
                "title": "Pic",
                "url": "http://example.com/a.jpg",
                "thumbnail_url": "http://example.com/a-thumb.jpg",
            },
        )
        self.assertEqual(response.status_code, 201)

    def test_create_photo_in_someone_elses_album_rejected_as_bad_request(self):
        client = _auth_client(self.owner)
        response = client.post(
            reverse("apitester:photo-list"),
            {
                "album": self.other_album.id,
                "title": "Pic",
                "url": "http://example.com/a.jpg",
                "thumbnail_url": "http://example.com/a-thumb.jpg",
            },
        )
        # Not a valid choice at all -- a 400, never reaches a 403 permission check.
        self.assertEqual(response.status_code, 400)

    def test_non_owner_cannot_delete_photo_in_owners_album(self):
        photo = Photo.objects.create(
            album=self.own_album, title="Pic", url="u", thumbnail_url="t"
        )
        client = _auth_client(self.other)
        response = client.delete(
            reverse("apitester:photo-detail", args=[photo.id])
        )
        self.assertEqual(response.status_code, 403)


class UserViewSetTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email="peek@example.com",
            password="x",
            name="Peek",
            phone="555-0000",
        )

    def test_user_list_excludes_pii(self):
        client = _auth_client(self.user)
        response = client.get(reverse("apitester:user-list"))
        self.assertEqual(response.status_code, 200)
        row = response.data["results"][0]
        self.assertIn("name", row)
        self.assertNotIn("phone", row)
        self.assertNotIn("email", row)

    def test_user_list_read_only(self):
        client = _auth_client(self.user)
        response = client.post(
            reverse("apitester:user-list"), {"name": "Hacker"}
        )
        self.assertEqual(response.status_code, 405)
