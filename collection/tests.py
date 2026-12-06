from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse


class MyCollectionAccessTests(TestCase):
    def test_signed_out_visitor_is_redirected_to_sign_in(self):
        response = self.client.get(reverse("collection:index"))
        self.assertRedirects(response, "/accounts/login/?next=/collection/")


class MyCollectionPageTests(TestCase):
    def test_signed_in_user_sees_empty_collection_and_sign_out_form(self):
        user = get_user_model().objects.create_user(username="robin", password="x")
        self.client.force_login(user)

        response = self.client.get(reverse("collection:index"))

        self.assertContains(response, "<h1>My Collection</h1>", html=True)
        self.assertContains(response, "Your collection is empty")
        self.assertContains(response, "Signed in as")
        self.assertContains(response, "robin")
        # Sign-out is a CSRF-protected POST form, not a link.
        self.assertContains(response, f'action="{reverse("accounts:logout")}"')
        self.assertContains(response, "csrfmiddlewaretoken")

    def test_site_root_goes_to_my_collection(self):
        self.assertRedirects(
            self.client.get("/"),
            reverse("collection:index"),
            target_status_code=302,
        )
