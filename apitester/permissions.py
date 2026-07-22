from rest_framework import permissions


class IsOwnerOrReadOnly(permissions.BasePermission):
    """Any authenticated user may read; only the owner (or staff) may write.

    `view.owner_field` names the attribute path to the owning user, e.g.
    "user" or, for a transitively-owned resource, "album__user".
    """

    def has_object_permission(self, request, view, obj):
        if request.method in permissions.SAFE_METHODS:
            return True
        if request.user.is_staff:
            return True
        owner = obj
        for part in view.owner_field.split("__"):
            owner = getattr(owner, part, None)
        return owner == request.user
