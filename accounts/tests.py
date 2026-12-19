from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

User = get_user_model()


class AuthenticationTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='alice',
            email='alice@example.com',
            password='StrongPassword123!',
            role=User.Role.USER,
        )

    def test_login_success_and_logout_post(self):
        response = self.client.post(
            reverse('login'),
            {'username': 'alice', 'password': 'StrongPassword123!'},
        )
        self.assertRedirects(response, reverse('home'))
        self.assertTrue(response.wsgi_request.user.is_authenticated)

        # GET logout is not allowed in Django 5+
        get_logout = self.client.get(reverse('logout'))
        self.assertEqual(get_logout.status_code, 405)

        post_logout = self.client.post(reverse('logout'))
        self.assertRedirects(post_logout, reverse('login'))

    def test_login_invalid_credentials_shows_error(self):
        response = self.client.post(
            reverse('login'),
            {'username': 'alice', 'password': 'WrongPassword!'},
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Invalid username or password.')

    def test_authenticated_user_redirected_from_register(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse('register'))
        self.assertRedirects(response, reverse('home'))

    def test_register_creates_user_with_default_user_role(self):
        response = self.client.post(
            reverse('register'),
            {
                'username': 'bob',
                'email': 'bob@example.com',
                'password1': 'StrongPassword123!',
                'password2': 'StrongPassword123!',
                'role': User.Role.ADMIN,
            },
        )
        self.assertRedirects(response, reverse('home'))
        bob = User.objects.get(username='bob')
        self.assertEqual(bob.role, User.Role.USER)
