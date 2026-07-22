import json
from unittest.mock import MagicMock, patch

from django.test import TestCase

from apitester.models import Album, Comment, Photo, Post, Todo, User
from apitester.services.agents import (
    _aggregate_items_action,
    _create_item_action,
    _delete_item_action,
    _list_items_action,
    _update_item_action,
    run_agents,
)


class FakeFunction:
    def __init__(self, name, arguments="{}"):
        self.name = name
        self.arguments = arguments


class FakeToolCall:
    def __init__(self, id, name, arguments="{}"):
        self.id = id
        self.function = FakeFunction(name, arguments)


class FakeMessage:
    def __init__(self, content=None, tool_calls=None):
        self.content = content
        self.tool_calls = tool_calls or []


class FakeChoice:
    def __init__(self, message):
        self.message = message


class FakeResponse:
    def __init__(self, message):
        self.choices = [FakeChoice(message)]


def _fake_client(responses):
    client = MagicMock()
    client.chat.completions.create.side_effect = responses
    return client


class RunAgentsAnalysisTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="a@example.com", password="x")

    @patch("apitester.services.agents._client")
    def test_no_tool_call_is_labeled_soro(self, mock_client_factory):
        mock_client_factory.return_value = _fake_client(
            [FakeResponse(FakeMessage(content="There are 3 todos."))]
        )

        result = run_agents("how many todos are there?", self.user)

        self.assertEqual(result["agent"], "Soro")
        self.assertEqual(result["prompt"], "how many todos are there?")
        self.assertEqual(result["response"], "There are 3 todos.")
        sent_kwargs = (
            mock_client_factory.return_value.chat.completions.create.call_args.kwargs
        )
        sent_content = sent_kwargs["messages"][1]["content"]
        self.assertIn("how many todos are there?", sent_content)
        self.assertIn(str(self.user.id), sent_content)
        self.assertIn(self.user.email, sent_content)
        tool_names = [t["function"]["name"] for t in sent_kwargs["tools"]]
        self.assertNotIn("update_item", tool_names)
        self.assertNotIn("delete_item", tool_names)
        self.assertIn("request_item_destructive_action", tool_names)


class ListItemsActionTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="a@example.com", password="x")

    def test_lists_with_default_limit(self):
        for i in range(3):
            Todo.objects.create(user=self.user, title=f"T{i}")

        result = _list_items_action({"resource_type": "todo"}, self.user, "")

        self.assertIn("3 todo(s)", result)

    def test_limit_is_capped(self):
        for i in range(3):
            Todo.objects.create(user=self.user, title=f"T{i}")

        result = _list_items_action(
            {"resource_type": "todo", "limit": 9999}, self.user, ""
        )

        self.assertIn("3 todo(s)", result)

    def test_filters_narrow_results(self):
        Todo.objects.create(user=self.user, title="Done", completed=True)
        Todo.objects.create(user=self.user, title="Not done", completed=False)

        result = _list_items_action(
            {"resource_type": "todo", "filters": {"completed": True}}, self.user, ""
        )

        self.assertIn("1 todo(s)", result)
        self.assertIn("Done", result)
        self.assertNotIn("Not done", result)

    def test_single_json_id_fetches_one(self):
        todo = Todo.objects.create(user=self.user, title="Specific")

        result = _list_items_action(
            {"resource_type": "todo", "json_id": todo.id}, self.user, ""
        )

        self.assertIn("Specific", result)

    def test_single_json_id_not_found(self):
        result = _list_items_action(
            {"resource_type": "todo", "json_id": 999}, self.user, ""
        )

        self.assertIn("No todo found", result)

    def test_unknown_resource_type_rejected(self):
        result = _list_items_action({"resource_type": "bogus"}, self.user, "")
        self.assertIn("Unknown resource_type", result)

    def test_bad_filter_field_returns_friendly_error(self):
        result = _list_items_action(
            {"resource_type": "todo", "filters": {"not_a_field": 1}}, self.user, ""
        )
        self.assertIn("Lookup failed", result)


class AggregateItemsActionTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="a@example.com", password="x")

    def test_most_commented_post(self):
        post_a = Post.objects.create(user=self.user, title="A", body="a")
        post_b = Post.objects.create(user=self.user, title="B", body="b")
        Comment.objects.create(post=post_a, author=self.user, body="1")
        Comment.objects.create(post=post_a, author=self.user, body="2")
        Comment.objects.create(post=post_b, author=self.user, body="3")

        result = _aggregate_items_action(
            {"resource_type": "comment", "group_by": "post", "top": 1}, self.user, ""
        )

        self.assertIn(f"{post_a.id}: 2", result)
        self.assertNotIn(f"{post_b.id}: 1", result)

    def test_group_by_boolean_field(self):
        Todo.objects.create(user=self.user, title="A", completed=True)
        Todo.objects.create(user=self.user, title="B", completed=True)
        Todo.objects.create(user=self.user, title="C", completed=False)

        result = _aggregate_items_action(
            {"resource_type": "todo", "group_by": "completed"}, self.user, ""
        )

        self.assertIn("True: 2", result)
        self.assertIn("False: 1", result)

    def test_disallowed_group_by_field_rejected(self):
        result = _aggregate_items_action(
            {"resource_type": "post", "group_by": "nonexistent_field"}, self.user, ""
        )
        self.assertIn("Cannot group post by", result)


class CreateItemActionTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="a@example.com", password="x")
        self.other = User.objects.create_user(email="b@example.com", password="x")

    def test_create_persists_immediately_owned_by_requester(self):
        result = _create_item_action(
            {"resource_type": "todo", "data": {"title": "New"}}, self.user, ""
        )

        self.assertIn("Created todo", result)
        todo = Todo.objects.get(title="New")
        self.assertEqual(todo.user, self.user)

    def test_create_ignores_client_supplied_owner(self):
        _create_item_action(
            {
                "resource_type": "todo",
                "data": {"title": "New", "user": self.other.id},
            },
            self.user,
            "",
        )

        todo = Todo.objects.get(title="New")
        self.assertEqual(todo.user, self.user)

    def test_create_comment_requires_existing_post(self):
        result = _create_item_action(
            {"resource_type": "comment", "data": {"post": 999, "body": "hi"}},
            self.user,
            "",
        )

        self.assertIn("doesn't exist", result)
        self.assertEqual(Comment.objects.count(), 0)

    def test_create_comment_sets_author_to_requester(self):
        post = Post.objects.create(user=self.other, title="T", body="B")

        _create_item_action(
            {"resource_type": "comment", "data": {"post": post.id, "body": "hi"}},
            self.user,
            "",
        )

        comment = Comment.objects.get(post=post)
        self.assertEqual(comment.author, self.user)

    def test_create_photo_requires_own_album(self):
        others_album = Album.objects.create(user=self.other, title="Theirs")

        result = _create_item_action(
            {
                "resource_type": "photo",
                "data": {
                    "album": others_album.id,
                    "title": "P",
                    "url": "u",
                    "thumbnail_url": "t",
                },
            },
            self.user,
            "",
        )

        self.assertIn("isn't yours", result)
        self.assertEqual(Photo.objects.count(), 0)

    def test_create_photo_in_own_album_succeeds(self):
        own_album = Album.objects.create(user=self.user, title="Mine")

        result = _create_item_action(
            {
                "resource_type": "photo",
                "data": {
                    "album": own_album.id,
                    "title": "P",
                    "url": "u",
                    "thumbnail_url": "t",
                },
            },
            self.user,
            "",
        )

        self.assertIn("Created photo", result)

    def test_missing_data_rejected(self):
        result = _create_item_action(
            {"resource_type": "todo", "data": {}}, self.user, ""
        )
        self.assertIn("data must be a non-empty object", result)

    def test_create_user_succeeds_when_email_and_password_stated_by_requester(self):
        prompt = "create user email:ali@example.com password:Sup3r$ecret! name:Ali"
        result = _create_item_action(
            {
                "resource_type": "user",
                "data": {
                    "email": "ali@example.com",
                    "password": "Sup3r$ecret!",
                    "name": "Ali",
                },
            },
            self.user,
            prompt,
        )

        self.assertIn("Created user", result)
        new_user = User.objects.get(email="ali@example.com")
        self.assertEqual(new_user.name, "Ali")
        self.assertTrue(new_user.check_password("Sup3r$ecret!"))

    def test_create_user_rejected_when_password_not_in_prompt(self):
        prompt = "create user email:ali@example.com"
        result = _create_item_action(
            {
                "resource_type": "user",
                "data": {"email": "ali@example.com", "password": "Sup3r$ecret!"},
            },
            self.user,
            prompt,
        )

        self.assertIn("needs to appear in your own message", result)
        self.assertFalse(User.objects.filter(email="ali@example.com").exists())

    def test_create_user_rejected_when_email_not_in_prompt(self):
        prompt = "create a new user with password Sup3r$ecret!"
        result = _create_item_action(
            {
                "resource_type": "user",
                "data": {"email": "ali@example.com", "password": "Sup3r$ecret!"},
            },
            self.user,
            prompt,
        )

        self.assertIn("needs to appear in your own message", result)
        self.assertFalse(User.objects.filter(email="ali@example.com").exists())

    def test_create_user_rejected_when_password_missing(self):
        prompt = "create user email:ali@example.com"
        result = _create_item_action(
            {"resource_type": "user", "data": {"email": "ali@example.com"}},
            self.user,
            prompt,
        )

        self.assertIn("both email and password are required", result)

    def test_create_user_rejected_duplicate_email(self):
        prompt = "create user email:b@example.com password:Sup3r$ecret!"
        result = _create_item_action(
            {
                "resource_type": "user",
                "data": {"email": "b@example.com", "password": "Sup3r$ecret!"},
            },
            self.user,
            prompt,
        )

        self.assertIn("already exists", result)

    def test_create_user_rejected_weak_password(self):
        prompt = "create user email:ali@example.com password:12345"
        result = _create_item_action(
            {
                "resource_type": "user",
                "data": {"email": "ali@example.com", "password": "12345"},
            },
            self.user,
            prompt,
        )

        self.assertIn("Cannot create", result)
        self.assertFalse(User.objects.filter(email="ali@example.com").exists())


class UpdateItemActionTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="a@example.com", password="x")
        self.other = User.objects.create_user(email="b@example.com", password="x")
        self.staff = User.objects.create_user(
            email="staff@example.com", password="x", is_staff=True
        )

    def test_owner_can_update_own(self):
        todo = Todo.objects.create(user=self.user, title="Old")

        result = _update_item_action(
            {"resource_type": "todo", "json_id": todo.id, "data": {"title": "New"}},
            self.user,
            "",
        )

        self.assertEqual(result, f"Updated todo {todo.id}.")
        todo.refresh_from_db()
        self.assertEqual(todo.title, "New")

    def test_non_owner_cannot_update(self):
        todo = Todo.objects.create(user=self.other, title="Old")

        result = _update_item_action(
            {"resource_type": "todo", "json_id": todo.id, "data": {"title": "New"}},
            self.user,
            "",
        )

        self.assertIn("only update your own", result)
        todo.refresh_from_db()
        self.assertEqual(todo.title, "Old")

    def test_staff_can_update_anyones(self):
        todo = Todo.objects.create(user=self.other, title="Old")

        result = _update_item_action(
            {"resource_type": "todo", "json_id": todo.id, "data": {"title": "New"}},
            self.staff,
            "",
        )

        self.assertEqual(result, f"Updated todo {todo.id}.")

    def test_not_found(self):
        result = _update_item_action(
            {"resource_type": "todo", "json_id": 999, "data": {"title": "X"}},
            self.user,
            "",
        )
        self.assertIn("No todo found", result)

    def test_user_can_update_own_profile(self):
        result = _update_item_action(
            {
                "resource_type": "user",
                "json_id": self.user.id,
                "data": {"name": "New Name"},
            },
            self.user,
            "",
        )

        self.assertEqual(result, f"Updated user {self.user.id}.")
        self.user.refresh_from_db()
        self.assertEqual(self.user.name, "New Name")

    def test_user_cannot_update_someone_elses_profile(self):
        result = _update_item_action(
            {
                "resource_type": "user",
                "json_id": self.other.id,
                "data": {"name": "Hacked"},
            },
            self.user,
            "",
        )

        self.assertIn("only update your own", result)
        self.other.refresh_from_db()
        self.assertNotEqual(self.other.name, "Hacked")

    def test_staff_cannot_update_someone_elses_user_either(self):
        # The user resource type is explicitly self-or-nobody, staff bypass
        # does not apply here (unlike other resource types).
        result = _update_item_action(
            {
                "resource_type": "user",
                "json_id": self.other.id,
                "data": {"name": "Hacked"},
            },
            self.staff,
            "",
        )

        self.other.refresh_from_db()
        self.assertNotEqual(self.other.name, "Hacked")

    def test_email_password_and_staff_flag_never_agent_writable(self):
        _update_item_action(
            {
                "resource_type": "user",
                "json_id": self.user.id,
                "data": {
                    "email": "changed@example.com",
                    "is_staff": True,
                    "password": "newpass123",
                },
            },
            self.user,
            "",
        )

        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "a@example.com")
        self.assertFalse(self.user.is_staff)
        self.assertTrue(self.user.check_password("x"))


class DeleteItemActionTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="a@example.com", password="x")
        self.other = User.objects.create_user(email="b@example.com", password="x")
        self.staff = User.objects.create_user(
            email="staff@example.com", password="x", is_staff=True
        )

    def test_owner_can_delete_own(self):
        todo = Todo.objects.create(user=self.user, title="Gone soon")

        result = _delete_item_action(
            {"resource_type": "todo", "json_id": todo.id}, self.user, ""
        )

        self.assertEqual(result, f"Deleted todo {todo.id}.")
        self.assertFalse(Todo.objects.filter(pk=todo.id).exists())

    def test_non_owner_cannot_delete(self):
        todo = Todo.objects.create(user=self.other, title="Not yours")

        result = _delete_item_action(
            {"resource_type": "todo", "json_id": todo.id}, self.user, ""
        )

        self.assertIn("only delete your own", result)
        self.assertTrue(Todo.objects.filter(pk=todo.id).exists())

    def test_staff_can_delete_anyones(self):
        todo = Todo.objects.create(user=self.other, title="Not staff's")

        result = _delete_item_action(
            {"resource_type": "todo", "json_id": todo.id}, self.staff, ""
        )

        self.assertEqual(result, f"Deleted todo {todo.id}.")

    def test_not_found(self):
        result = _delete_item_action(
            {"resource_type": "todo", "json_id": 999}, self.user, ""
        )
        self.assertIn("No todo found", result)

    def test_user_can_delete_own_account(self):
        result = _delete_item_action(
            {"resource_type": "user", "json_id": self.user.id}, self.user, ""
        )
        self.assertEqual(result, f"Deleted user {self.user.id}.")
        self.assertFalse(User.objects.filter(pk=self.user.id).exists())

    def test_staff_cannot_delete_someone_elses_account(self):
        result = _delete_item_action(
            {"resource_type": "user", "json_id": self.other.id}, self.staff, ""
        )
        self.assertIn("only delete your own", result)
        self.assertTrue(User.objects.filter(pk=self.other.id).exists())


class RunAgentsDestructiveGateTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="a@example.com", password="x")
        self.other = User.objects.create_user(email="b@example.com", password="x")

    @patch("apitester.services.agents._client")
    def test_delete_requires_gate_before_real_tool(self, mock_client_factory):
        todo = Todo.objects.create(user=self.user, title="Gone Soon")
        mock_client_factory.return_value = _fake_client(
            [
                FakeResponse(
                    FakeMessage(
                        content=None,
                        tool_calls=[
                            FakeToolCall(
                                "call_1",
                                "request_item_destructive_action",
                                f'{{"resource_type": "todo", "action": "delete", "json_id": {todo.id}}}',
                            )
                        ],
                    )
                ),
                FakeResponse(
                    FakeMessage(
                        content=None,
                        tool_calls=[
                            FakeToolCall(
                                "call_2",
                                "delete_item",
                                f'{{"resource_type": "todo", "json_id": {todo.id}}}',
                            )
                        ],
                    )
                ),
                FakeResponse(FakeMessage(content=f"Deleted todo {todo.id}.")),
            ]
        )

        result = run_agents(f"delete todo {todo.id}", self.user)

        self.assertEqual(result["agent"], "Flux")
        self.assertFalse(Todo.objects.filter(pk=todo.id).exists())

        first_call_kwargs = (
            mock_client_factory.return_value.chat.completions.create.call_args_list[
                0
            ].kwargs
        )
        first_tool_names = [
            t["function"]["name"] for t in first_call_kwargs["tools"]
        ]
        self.assertNotIn("delete_item", first_tool_names)
        self.assertIn("request_item_destructive_action", first_tool_names)

    @patch("apitester.services.agents._client")
    def test_delete_blocked_without_id_in_prompt(self, mock_client_factory):
        todo = Todo.objects.create(user=self.user, title="Some todo")
        mock_client_factory.return_value = _fake_client(
            [
                FakeResponse(
                    FakeMessage(
                        content=None,
                        tool_calls=[
                            FakeToolCall(
                                "call_1",
                                "request_item_destructive_action",
                                f'{{"resource_type": "todo", "action": "delete", "json_id": {todo.id}}}',
                            )
                        ],
                    )
                ),
            ]
        )

        result = run_agents("delete that todo I mentioned earlier", self.user)

        self.assertEqual(result["agent"], "Soro")
        self.assertIn("numeric id", result["response"])
        self.assertTrue(Todo.objects.filter(pk=todo.id).exists())

    @patch("apitester.services.agents._client")
    def test_comment_delete_allowed_via_email(self, mock_client_factory):
        post = Post.objects.create(user=self.user, title="T", body="B")
        comment = Comment.objects.create(post=post, author=self.other, body="hi")
        mock_client_factory.return_value = _fake_client(
            [
                FakeResponse(
                    FakeMessage(
                        content=None,
                        tool_calls=[
                            FakeToolCall(
                                "call_1",
                                "request_item_destructive_action",
                                f'{{"resource_type": "comment", "action": "delete", "json_id": {comment.id}}}',
                            )
                        ],
                    )
                ),
                FakeResponse(
                    FakeMessage(
                        content=None,
                        tool_calls=[
                            FakeToolCall(
                                "call_2",
                                "delete_item",
                                f'{{"resource_type": "comment", "json_id": {comment.id}}}',
                            )
                        ],
                    )
                ),
                FakeResponse(FakeMessage(content="Deleted the comment.")),
            ]
        )

        # self.other is staff-less but owns the comment; self.user (staff-less,
        # not the owner) drives the request via prompt with the author's email --
        # the guard only cares that the email is textually present, ownership
        # enforcement for the actual delete happens separately in _delete_item_action.
        result = run_agents(
            f"delete the comment from {self.other.email}", self.other
        )

        self.assertEqual(result["agent"], "Flux")
        self.assertFalse(Comment.objects.filter(pk=comment.id).exists())

    @patch("apitester.services.agents._client")
    def test_non_owner_write_refused_end_to_end(self, mock_client_factory):
        todo = Todo.objects.create(user=self.other, title="Not yours")
        mock_client_factory.return_value = _fake_client(
            [
                FakeResponse(
                    FakeMessage(
                        content=None,
                        tool_calls=[
                            FakeToolCall(
                                "call_1",
                                "request_item_destructive_action",
                                f'{{"resource_type": "todo", "action": "delete", "json_id": {todo.id}}}',
                            )
                        ],
                    )
                ),
                FakeResponse(
                    FakeMessage(
                        content=None,
                        tool_calls=[
                            FakeToolCall(
                                "call_2",
                                "delete_item",
                                f'{{"resource_type": "todo", "json_id": {todo.id}}}',
                            )
                        ],
                    )
                ),
                FakeResponse(FakeMessage(content="I couldn't delete that.")),
            ]
        )

        result = run_agents(f"delete todo {todo.id}", self.user)

        # A tool call did happen (gate + delete_item), so this is labeled Flux,
        # but the underlying handler refused -- the row must survive.
        self.assertEqual(result["agent"], "Flux")
        self.assertTrue(Todo.objects.filter(pk=todo.id).exists())

    @patch("apitester.services.agents._client")
    def test_gate_without_followup_tool_call_returns_text(self, mock_client_factory):
        mock_client_factory.return_value = _fake_client(
            [
                FakeResponse(
                    FakeMessage(
                        content=None,
                        tool_calls=[
                            FakeToolCall(
                                "call_1",
                                "request_item_destructive_action",
                                '{"resource_type": "todo", "action": "update", "json_id": 999}',
                            )
                        ],
                    )
                ),
                FakeResponse(FakeMessage(content="No todo found with id 999.")),
            ]
        )

        result = run_agents("update todo 999's title", self.user)

        self.assertEqual(result["agent"], "Soro")
        self.assertEqual(result["response"], "No todo found with id 999.")


class RunAgentsItemToolLabelTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="a@example.com", password="x")

    @patch("apitester.services.agents._client")
    def test_list_items_labeled_soro(self, mock_client_factory):
        Todo.objects.create(user=self.user, title="A")
        mock_client_factory.return_value = _fake_client(
            [
                FakeResponse(
                    FakeMessage(
                        content=None,
                        tool_calls=[
                            FakeToolCall(
                                "call_1", "list_items", '{"resource_type": "todo"}'
                            )
                        ],
                    )
                ),
                FakeResponse(FakeMessage(content="Here are the todos.")),
            ]
        )

        result = run_agents("show me some todos", self.user)

        self.assertEqual(result["agent"], "Soro")

    @patch("apitester.services.agents._client")
    def test_aggregate_items_labeled_soro(self, mock_client_factory):
        mock_client_factory.return_value = _fake_client(
            [
                FakeResponse(
                    FakeMessage(
                        content=None,
                        tool_calls=[
                            FakeToolCall(
                                "call_1",
                                "aggregate_items",
                                '{"resource_type": "todo", "group_by": "completed"}',
                            )
                        ],
                    )
                ),
                FakeResponse(FakeMessage(content="Most are done.")),
            ]
        )

        result = run_agents("how many todos are completed?", self.user)

        self.assertEqual(result["agent"], "Soro")

    @patch("apitester.services.agents._client")
    def test_create_item_labeled_flux(self, mock_client_factory):
        mock_client_factory.return_value = _fake_client(
            [
                FakeResponse(
                    FakeMessage(
                        content=None,
                        tool_calls=[
                            FakeToolCall(
                                "call_1",
                                "create_item",
                                '{"resource_type": "todo", "data": {"title": "X"}}',
                            )
                        ],
                    )
                ),
                FakeResponse(FakeMessage(content="Created it.")),
            ]
        )

        result = run_agents("create a todo called X", self.user)

        self.assertEqual(result["agent"], "Flux")
        self.assertTrue(Todo.objects.filter(title="X", user=self.user).exists())

    @patch("apitester.services.agents._client")
    def test_lookup_then_write_in_same_turn_labeled_flux(self, mock_client_factory):
        # Regression test: a request needing a lookup before a write (e.g.
        # resolving an album by name before creating a photo in it) used to
        # be mislabeled Soro, because only the *first* tool call's name was
        # checked. The label must reflect whether a write actually happened
        # anywhere in the turn.
        album = Album.objects.create(user=self.user, title="Vacation Photos")
        mock_client_factory.return_value = _fake_client(
            [
                FakeResponse(
                    FakeMessage(
                        content=None,
                        tool_calls=[
                            FakeToolCall(
                                "call_1",
                                "list_items",
                                '{"resource_type": "album", "filters": {"title": "Vacation Photos"}}',
                            )
                        ],
                    )
                ),
                FakeResponse(
                    FakeMessage(
                        content=None,
                        tool_calls=[
                            FakeToolCall(
                                "call_2",
                                "create_item",
                                json.dumps(
                                    {
                                        "resource_type": "photo",
                                        "data": {
                                            "album": album.id,
                                            "title": "Beach",
                                            "url": "u",
                                            "thumbnail_url": "t",
                                        },
                                    }
                                ),
                            )
                        ],
                    )
                ),
                FakeResponse(FakeMessage(content="Created the photo.")),
            ]
        )

        result = run_agents(
            "create a photo in my Vacation Photos album titled Beach", self.user
        )

        self.assertEqual(result["agent"], "Flux")
        self.assertTrue(Photo.objects.filter(album=album, title="Beach").exists())
