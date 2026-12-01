import unittest

import main


class ChatbotBusinessInfoTests(unittest.TestCase):
    def test_marked_description_faqs_and_policies_are_preserved_separately(self):
        raw = (
            "--- DGS DESCRIPTION ---\\nA tailoring business.\\n\\n"
            "--- DGS FAQS ---\\nDo you deliver? Yes, within town.\\n\\n"
            "--- DGS POLICIES ---\\nReturns accepted within seven days."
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
            "Mangoes - KSh 50\\nTomatoes - KSh 80",
            "KE",
            "Farm Shop",
        )
        self.assertIn("Mangoes", reply)
        self.assertIn("Tomatoes", reply)
        self.assertNotIn("Python", reply)
        self.assertNotIn("Digital Growth Studio", reply)


if __name__ == "__main__":
    unittest.main()
