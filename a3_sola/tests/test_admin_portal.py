from unittest import TestCase

from a3_sola.api.desk_access import closed_to_administrator


class TestAdministratorPortal(TestCase):
	def test_portal_pages_and_endpoints_are_closed(self):
		for path in ("/a3solaportal", "/a3solaportal/dashboard", "/a3solaportal/proposals/X",
				"/api/method/a3_sola.api.portal_proposal.pdf"):
			self.assertTrue(closed_to_administrator(path), path)

	def test_users_customer_links_and_desk_stay_open(self):
		for path in ("/a3solaportal/users", "/a3solaportal/login", "/app",
				"/api/method/a3_sola.api.portal_users.save", "/api/method/a3_sola.api.impersonation.start",
				"/api/method/a3_sola.api.portal_share.shared_pdf"):
			self.assertFalse(closed_to_administrator(path), path)
