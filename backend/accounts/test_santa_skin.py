from types import SimpleNamespace
from unittest import TestCase

from .avatars import AVATAR_IDS, DEFAULT_AVATAR
from .models import get_avatar, get_identity


class SantaSkinTests(TestCase):
    def test_role_skin_does_not_replace_saved_outfit(self):
        profile = SimpleNamespace(nickname='helper', avatar='female-2')
        user = SimpleNamespace(campus_profile=profile)
        for staff, admin, expected in [(True, False, 'santa'), (False, True, 'santa'),
                                       (False, False, 'female-2')]:
            user.is_staff, user.is_superuser = staff, admin
            self.assertEqual(get_identity(user)['avatar'], expected)
            self.assertEqual(profile.avatar, 'female-2')

    def test_santa_is_not_selectable(self):
        self.assertNotIn('santa', AVATAR_IDS)
        user = SimpleNamespace(campus_profile=SimpleNamespace(avatar='santa'))
        self.assertEqual(get_avatar(user), DEFAULT_AVATAR)
