from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

User = get_user_model()

STRONG_PASSWORD = "plank-Sunny-1849"


class SignUpTests(TestCase):
    url = reverse("accounts:signup")

    def test_sign_up_creates_user_signs_them_in_and_rejects_invalid_input(self):
        # Valid sign-up: the user exists, is signed in, and lands on My Collection.
        response = self.client.post(
            self.url,
            {"username": "nami", "password1": STRONG_PASSWORD, "password2": STRONG_PASSWORD},
        )
        self.assertRedirects(response, reverse("collection:index"))
        self.assertTrue(User.objects.filter(username="nami").exists())
        self.assertEqual(
            self.client.get(reverse("collection:index")).wsgi_request.user.username, "nami"
        )
        self.client.logout()

        # Duplicate username: refused, with an error, and no second user.
        response = self.client.post(
            self.url,
            {"username": "nami", "password1": STRONG_PASSWORD, "password2": STRONG_PASSWORD},
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["form"].has_error("username"))
        self.assertEqual(User.objects.filter(username="nami").count(), 1)

        # Mismatched passwords: refused, with an error, and no user created.
        response = self.client.post(
            self.url,
            {"username": "zoro", "password1": STRONG_PASSWORD, "password2": "different-Pass-77"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["form"].has_error("password2"))
        self.assertFalse(User.objects.filter(username="zoro").exists())
        self.assertFalse(response.wsgi_request.user.is_authenticated)


class SignInOutTests(TestCase):
    def test_sign_in_reaches_my_collection_and_sign_out_ends_the_session(self):
        User.objects.create_user(username="usopp", password=STRONG_PASSWORD)
        collection_url = reverse("collection:index")

        # Signing in lands on My Collection, which the user can now open.
        response = self.client.post(
            reverse("accounts:login"), {"username": "usopp", "password": STRONG_PASSWORD}
        )
        self.assertRedirects(response, collection_url)
        self.assertEqual(self.client.get(collection_url).status_code, 200)

        # Signing out (POST only) returns to sign-in and ends the session.
        response = self.client.post(reverse("accounts:logout"))
        self.assertRedirects(response, reverse("accounts:login"))
        self.assertRedirects(
            self.client.get(collection_url), f"{reverse('accounts:login')}?next={collection_url}"
        )

    def test_sign_out_by_get_is_refused(self):
        user = User.objects.create_user(username="franky", password=STRONG_PASSWORD)
        self.client.force_login(user)
        self.assertEqual(self.client.get(reverse("accounts:logout")).status_code, 405)
        self.assertEqual(self.client.get(reverse("collection:index")).status_code, 200)

    def test_wrong_password_is_refused_with_a_message(self):
        User.objects.create_user(username="brook", password=STRONG_PASSWORD)
        response = self.client.post(
            reverse("accounts:login"), {"username": "brook", "password": "wrong-Pass-00"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Error:")
        self.assertFalse(response.wsgi_request.user.is_authenticated)


class SignUpPageTests(TestCase):
    def test_sign_up_and_sign_in_pages_are_open_to_visitors(self):
        self.assertEqual(self.client.get(reverse("accounts:signup")).status_code, 200)
        self.assertEqual(self.client.get(reverse("accounts:login")).status_code, 200)


class DatabaseSettingsTests(TestCase):
    def test_sqlite_uses_immediate_transactions_with_20_second_timeout(self):
        from django.db import connection

        options = connection.settings_dict["OPTIONS"]
        self.assertEqual(options["transaction_mode"], "IMMEDIATE")
        self.assertEqual(options["timeout"], 20)
