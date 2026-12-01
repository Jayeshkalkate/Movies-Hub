from django.test import RequestFactory, SimpleTestCase, override_settings

from coremovieshub.context_processors import site_navigation


class SiteNavigationContextTests(SimpleTestCase):
    @override_settings(SCENESEEK_BASE_URL="https://sceneseek-web.onrender.com")
    def test_search_and_category_are_safe_and_available_to_shared_templates(self):
        request = RequestFactory().get("/?q=Inception&category=Drama")
        context = site_navigation(request)
        self.assertEqual(context["search_query"], "Inception")
        self.assertEqual(context["selected_category"], "Drama")
        self.assertEqual(context["sceneseek_url"], "https://sceneseek-web.onrender.com")

    def test_missing_query_parameters_use_empty_strings(self):
        context = site_navigation(RequestFactory().get("/"))
        self.assertEqual(context["search_query"], "")
        self.assertEqual(context["selected_category"], "")
