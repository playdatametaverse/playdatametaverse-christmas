from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch

from django.http import HttpResponse
from django.test import RequestFactory, SimpleTestCase

from .access import EventAdmissionMiddleware


class EventAdmissionTests(SimpleTestCase):
    def test_roles_and_deadline(self):
        deadline = datetime(2026, 12, 24, 0, 50, tzinfo=timezone.utc)
        guard = EventAdmissionMiddleware(lambda request: HttpResponse())
        with self.settings(CHRISTMAS_RESTRICT_UNTIL=deadline, CHRISTMAS_TEST_ACCOUNTS={"tester"}):
            for seconds in (-1, 0):
                for name, staff, expected in (("student", False, 403), ("tester", False, 200), ("staff", True, 200)):
                    with self.subTest(seconds=seconds, name=name):
                        user = SimpleNamespace(is_authenticated=True, is_active=True, is_staff=staff,
                                               is_superuser=False, get_username=lambda: name)
                        with patch("christmas.access.timezone.now", return_value=deadline + timedelta(seconds=seconds)):
                            for path, status in (("/", 200), ("/api/messages/", 200),
                                                 ("/api/christmas/arcade/start/", expected if seconds < 0 else 200)):
                                request = RequestFactory().get(path)
                                request.user = user
                                self.assertEqual(guard(request).status_code, status)
