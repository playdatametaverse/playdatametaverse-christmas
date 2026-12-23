from django.test import TestCase
from django.urls import reverse

from eventing.catalog import CATALOG_IDS, CLASS_GROUPS
from eventing.models import ClassGroup
from .cohorts import COHORT_CHOICES, COHORT_FORM_CHOICES, allowed_avatars
from .models import Profile


class CohortTests(TestCase):
    def test_signup_groups_list_every_cohort_under_its_course(self):
        groups = {label: [code for code, _ in items] for label, items in COHORT_FORM_CHOICES[1:]}
        self.assertEqual(groups, {"MLO": ["mlo-1", "mlo-2", "mlo-3"], "SKN": ["skn-36"], "AIO": ["aio-4", "aio-5"]})

    def test_database_code_list_and_signup_choices_agree(self):
        rows = {(row.code, row.name, row.pk) for row in ClassGroup.objects.all()}
        self.assertEqual(rows, {(code, name, CATALOG_IDS["class-group", code]) for code, name in CLASS_GROUPS})
        self.assertEqual(COHORT_CHOICES, tuple(group for group in CLASS_GROUPS if group[0] not in ("test-account", "unassigned")))

    def test_account_of_removed_cohort_can_still_choose_avatar(self):
        self.assertEqual(allowed_avatars("skn-34"), allowed_avatars("skn-36"))
        self.assertEqual(allowed_avatars("unassigned"), ())

    def test_test_account_can_finish_profile_setup(self):
        self.signup("aio-5")
        Profile.objects.update(cohort=ClassGroup.objects.get(code="test-account"))
        self.client.post(reverse("accounts:setup"), {"nickname": "시험", "avatar": "male-1"})
        self.assertTrue(Profile.objects.get().setup_complete)

    def signup(self, cohort):
        return self.client.post(reverse("accounts:signup"), {
            "username": "new-student", "password1": "Winter-tree-2412", "password2": "Winter-tree-2412", "cohort": cohort})

    def test_signup_saves_new_cohort_and_rejects_hidden_ones(self):
        self.assertIn("aio-5", self.client.get(reverse("accounts:signup")).content.decode())
        for hidden in ("skn-34", "test-account", "unassigned"):
            self.signup(hidden)
        self.assertFalse(Profile.objects.exists())
        self.signup("aio-5")
        self.assertEqual(Profile.objects.get().cohort.code, "aio-5")
