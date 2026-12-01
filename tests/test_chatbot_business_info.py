import unittest

import main


class ChatbotBusinessInfoTests(unittest.TestCase):
    def test_marked_description_faqs_and_policies_are_preserved_separately(self):
        raw = (
            "--- DGS DESCRIPTION ---\nA tailoring business.\n\n"
            "--- DGS FAQS ---\nDo you deliver? Yes, within town.\n\n"
            "--- DGS POLICIES ---\nReturns accepted within seven days."
        )
        self.assertEqual(main._chatbot_business_sections(raw), {
            "description": "A tailoring business.",
            "faqs": "Do you deliver? Yes, within town.",
            "policies": "Returns accepted within seven days.",
        })

    def test_legacy_plain_description_remains_supported(self):
        self.assertEqual(
            main._chatbot_business_sections("A family grocery shop."),
            {"description": "A family grocery shop.", "faqs": "", "policies": ""},
        )

    def test_catalogue_reply_uses_only_the_catalogue_passed_for_that_bot(self):
        reply = main._chatbot_sales_reply(
            "What do you offer?",
            [],
            "Mangoes - KSh 50\nTomatoes - KSh 80",
            "KE",
            "Farm Shop",
        )
        self.assertIn("Mangoes", reply)
        self.assertIn("Tomatoes", reply)
        self.assertNotIn("Python", reply)
        self.assertNotIn("Digital Growth Studio", reply)

    def test_only_the_dedicated_platform_bot_gets_the_platform_catalogue(self):
        platform_bot = {
            "slug": "digital-growth-studio",
            "email": "josephpadmore227@gmail.com",
            "business_name": "Digital Growth Studio",
        }
        other_bot_same_owner = {
            **platform_bot,
            "slug": "my-separate-shop",
            "business_name": "Digital Growth Studio",
        }
        self.assertTrue(main._is_platform_chatbot(platform_bot))
        self.assertFalse(main._is_platform_chatbot(other_bot_same_owner))


if __name__ == "__main__":
    unittest.main()
