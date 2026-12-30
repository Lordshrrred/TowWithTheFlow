import unittest

from image_placement import BLOCK, insert_at_break, repair

BLOCK_MD = "\n![tow truck](/images/a/mid.jpg)\n*Photo: Pexels*\n"


class Placement(unittest.TestCase):
    def test_a_position_inside_a_word_moves_to_the_next_paragraph_break(self):
        text = "First paragraph with a word.\n\nSecond.\n"
        out = insert_at_break(text, 10, BLOCK_MD)
        self.assertIn("First paragraph with a word.\n" + BLOCK_MD, out)
        self.assertEqual(out.replace(BLOCK_MD, ""), text)

    def test_repair_rejoins_a_split_link_without_changing_text(self):
        text = "See [jump start](/jump-start-guide/) now.\n\nNext.\n"
        broken = text[:25] + BLOCK_MD + text[25:]
        fixed = repair(broken)
        self.assertIn("(/jump-start-guide/)", fixed)
        self.assertEqual(BLOCK.sub("", fixed), text)
        self.assertEqual(repair(fixed), fixed)

    def test_sealed_articles_stay_out_of_hugos_data_folder(self):
        import reserve_consume

        self.assertNotIn("data", reserve_consume.RESERVE.relative_to(reserve_consume.ROOT).parts)


if __name__ == "__main__":
    unittest.main()
