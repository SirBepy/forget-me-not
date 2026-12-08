"""The plugin's questions on the AskUserQuestion card: what a click counts for, and what never counts.

Run: python3 kit/tests/test_cards.py (Linux or macOS).
"""
import json
import os
import pathlib
import unittest

import test_fixes
import test_improve
import test_rules
from nsit import notes, rules, store

YES, NO = "Yes, this once", "No"


class Cards(unittest.TestCase):
    for _name in test_improve.BORROWED:
        locals()[_name] = test_rules.Rules.__dict__[_name]
    start, mine, checks, elsewhere = (test_fixes.Fixes.__dict__[n] for n in ("start", "mine", "checks", "elsewhere"))
    attended = "1"
    number = 0

    def card_in(self, text):
        marker = "then act on their answer: "
        self.assertIn(marker, text)
        return json.JSONDecoder().raw_decode(text.split(marker, 1)[1])[0]["questions"][0]

    def reason(self, out):
        return out.get("hookSpecificOutput", {}).get("permissionDecisionReason", "")

    def blocked(self):
        """A rule already broken once, so the next action against it is stopped."""
        self.rule_id = self.rule()
        rules.mark(self.project, self.rule_id, add=("broken",))
        self.file("src/legacy/a.js")
        return self.reason(self.delete())

    def delete(self):
        return self.tool(command="rm -f src/legacy/a.js")

    def show(self, card, tool_input=None):
        self.number += 1
        use = f"toolu_{self.number}"
        out = self.run_hook("pre-tool", tool_name="AskUserQuestion", tool_use_id=use,
                            tool_input=tool_input or {"questions": [card]})
        return use, out

    def answer(self, use, card, said, notes_=None, **extra):
        response = {"questions": [card], "answers": {card["question"]: said} if said is not None else {},
                    "annotations": {card["question"]: {"notes": notes_}} if notes_ else {}, **extra}
        return self.context(self.run_hook("card", tool_name="AskUserQuestion", tool_use_id=use,
                                          tool_input={"questions": [card]}, tool_response=response))

    def click(self, card, said, **extra):
        use, out = self.show(card)
        self.assertEqual(out, {})
        return self.answer(use, card, said, **extra)

    def history(self):
        return "".join(p.read_text() for p in pathlib.Path(self.root, "knowledge").glob("*.md"))

    def test_an_unattended_run_is_told_exactly_what_it_was_told_before(self):
        self.attended = "0"
        reason = self.blocked()
        self.assertTrue(reason.endswith("again and it goes through once. The rule ends only when they say so."))
        self.assertNotIn("AskUserQuestion", reason)
        self.assertEqual(self.project.read_session("s1")["cards"], [])

    def test_yes_on_the_card_lets_the_action_through_in_the_same_turn(self):
        reason = self.blocked()
        self.assertIn('end with the question "Still want to?"', reason)
        card = self.card_in(reason)
        self.assertIn("Ana said", card["question"])
        self.assertIn("src/legacy", card["question"])
        self.assertEqual([o["label"] for o in card["options"]], [YES, NO])
        told = self.click(card, YES)
        self.assertIn("Plan changed", told)
        self.assertIsNone(self.decision(self.delete()))
        self.assertIn("Exception on", self.history())
        self.assertIn("Marko", self.history())
        # The next request starts from the rule again.
        self.say("thanks", number=2)
        self.assertEqual(self.decision(self.delete()), "deny")

    def test_no_on_the_card_keeps_it_blocked_and_is_not_asked_again(self):
        card = self.card_in(self.blocked())
        self.assertIn("they said no", self.click(card, NO))
        again = self.delete()
        self.assertEqual(self.decision(again), "deny")
        self.assertIn("did not allow it", self.reason(again))
        self.assertNotIn("AskUserQuestion", self.reason(again))
        self.say("yes", number=2)
        self.assertEqual(self.decision(self.delete()), "deny")

    def test_a_card_with_answers_filled_in_by_claude_is_refused_and_counts_for_nothing(self):
        card = self.card_in(self.blocked())
        use, out = self.show(card, {"questions": [card], "answers": {card["question"]: YES}})
        self.assertEqual(self.decision(out), "deny")
        self.assertEqual(self.answer(use, card, YES).count("Plan changed"), 0)
        self.assertEqual(self.decision(self.delete()), "deny")

    def test_a_card_worded_otherwise_counts_for_nothing(self):
        card = self.card_in(self.blocked())
        swapped = [dict(card["options"][0], description=card["options"][1]["description"]), card["options"][1]]
        previewed = [dict(card["options"][0], preview="Cancel"), card["options"][1]]
        both_yes = [{"label": YES, "description": "a"}, {"label": "Yes", "description": "b"}]
        for wrong in ({"questions": [dict(card, question="Shall I tidy up?")]},
                      {"questions": [dict(card, options=swapped)]},
                      {"questions": [dict(card, options=previewed)]},
                      {"questions": [dict(card, options=both_yes)]},
                      {"questions": [card, dict(card, question="And this?")]},
                      {"questions": [dict(card, header="Tidy", question="Tidy?")]}):
            # Refused twice, then let through: either way its answer counts for nothing.
            use, _ = self.show(card, wrong)
            self.assertNotIn("Plan changed", self.answer(use, wrong["questions"][0], YES))
            self.assertEqual(self.decision(self.delete()), "deny", wrong)

    def test_a_wrong_card_is_not_refused_for_ever(self):
        card = self.card_in(self.blocked())
        wrong = {"questions": [dict(card, question="Shall I?")]}
        self.assertEqual([self.decision(self.show(card, wrong)[1]) for _ in range(3)], ["deny", "deny", None])

    def test_another_question_of_claudes_own_is_left_alone(self):
        self.blocked()
        own = {"question": "Which colour?", "header": "Colour", "multiSelect": False,
               "options": [{"label": "Red", "description": "r"}, {"label": NO, "description": "n"}]}
        self.assertEqual(self.show(own)[1], {})

    def test_an_unanswered_card_is_a_no(self):
        self.blocked()
        unanswered = ((None, {}), ("", {}), (YES, {"afkTimeoutMs": 60000}), (YES, {"response": "later"}))
        for number, (said, extra) in enumerate(unanswered, 2):
            card = self.card_in(self.reason(self.delete()))
            self.assertIn("is a no", self.click(card, said, **extra))
            self.assertEqual(self.decision(self.delete()), "deny")
            # Within the request it is not asked again; the next request starts over.
            self.say("again", number=number)

    def test_a_closed_card_followed_by_yes_about_something_else_is_no_answer(self):
        card = self.card_in(self.blocked())
        self.show(card)
        self.say("yes", number=2)
        self.assertEqual(self.decision(self.delete()), "deny")

    def test_a_typed_yes_without_a_card_still_works(self):
        self.blocked()
        self.say("yes", number=2)
        self.assertIsNone(self.decision(self.delete()))

    def test_an_answer_counts_only_once_and_only_for_the_call_that_was_checked(self):
        card = self.card_in(self.blocked())
        self.assertNotIn("Plan changed", self.answer("toolu_never_shown", card, YES))
        self.assertEqual(self.decision(self.delete()), "deny")
        card = self.card_in(self.reason(self.delete()))
        use, _ = self.show(card)
        self.assertIn("Plan changed", self.answer(use, card, YES))
        self.say("next", number=2)
        self.answer(use, card, YES)
        self.assertEqual(self.decision(self.delete()), "deny")

    def test_words_typed_on_the_card_are_read_as_a_message_is(self):
        card = self.card_in(self.blocked())
        self.says("clash", {"items": [{"id": self.rule_id, "verdict": "applies"}]})
        self.click(card, "no, leave it")
        self.assertEqual(self.decision(self.delete()), "deny")
        card = self.card_in(self.reason(self.delete()))
        self.assertIn("Plan changed", self.click(card, "yes"))
        self.assertIsNone(self.decision(self.delete()))

    def test_a_note_added_to_a_choice_is_judged_with_it(self):
        card = self.card_in(self.blocked())
        self.says("clash", {"items": [{"id": self.rule_id, "verdict": "applies"}]})
        use, _ = self.show(card)
        self.answer(use, card, YES, notes_="actually no, not that file")
        self.assertEqual(self.decision(self.delete()), "deny")

    def test_a_request_against_a_rule_is_asked_on_a_card(self):
        rule_id = self.rule()
        self.says("clash", {"items": [{"id": rule_id, "verdict": "clash"}]})
        card = self.card_in(self.say("delete src/legacy"))
        self.assertIn("Plan changed", self.click(card, YES))
        self.assertIsNone(self.decision(self.delete()))
        self.assertIsNone(self.decision(self.delete()))

    def test_the_first_break_reminder_has_the_card_too(self):
        self.rule()
        out = self.tool("Edit", file_path=self.file("src/legacy/a.js"), old_string="x", new_string="y")
        self.assertIsNone(self.decision(out))
        card = self.card_in(self.context(out))
        self.assertIn("Plan changed", self.click(card, YES))
        self.assertIsNone(self.decision(self.delete()))

    def test_opening_a_rule_note_brings_its_card(self):
        rule_id = self.rule()
        path = os.path.join(self.root, "knowledge", rule_id + ".md")
        card = self.card_in(self.context(self.tool("Read", file_path=path)))
        self.assertIn("Plan changed", self.click(card, YES))
        self.file("src/legacy/a.js")
        self.assertIsNone(self.decision(self.delete()))

    def test_an_unattended_run_gets_no_card_with_a_note(self):
        self.attended = "0"
        rule_id = self.rule()
        self.assertEqual(self.tool("Read", file_path=os.path.join(self.root, "knowledge", rule_id + ".md")), {})
        self.assertNotIn("AskUserQuestion", self.say("tidy up src/legacy"))

    def never_broken(self, said):
        rule_id = self.rule()
        self.file("src/legacy/a.js")
        path = os.path.join(self.root, "knowledge", rule_id + ".md")
        self.click(self.card_in(self.context(self.tool("Read", file_path=path))), said)
        self.assertEqual(self.decision(self.delete()), "deny")

    def test_a_no_blocks_also_a_rule_never_broken_before(self):
        self.never_broken(NO)

    def test_a_closed_choice_blocks_also_a_rule_never_broken_before(self):
        self.never_broken(None)

    def test_a_closed_preference_card_leaves_no_question_open(self):
        card = self.torn()
        self.show(card)
        self.assertEqual(self.project.read_session("s1")["ending"], [])

    def test_a_rule_said_to_be_over_on_the_card_ends_by_the_persons_word(self):
        rule_id = self.rule(until_other="the audit is over")
        card = self.card_in(self.start("s1"))
        self.say("hello")
        self.click(card, "It is over")
        entry = rules.record(self.project, rule_id)
        self.assertEqual(entry.get("by"), "person")
        self.assertIn("Marko", entry.get("reason", ""))

    def test_a_rule_said_to_hold_on_the_card_stays(self):
        rule_id = self.rule(until_other="the audit is over")
        card = self.card_in(self.start("s1"))
        self.assertIn("still holds", self.click(card, "It still holds"))
        self.assertFalse(rules.record(self.project, rule_id).get("ended"))

    def torn(self):
        self.rule("JavaScript files here end in .js, never .mjs", keep_out=[], no_commands=["npm publish"],
                  match=["javascript", "mjs"])
        self.checks(no_commands=["node build"])
        self.says("pairs", {"pairs": [{"n": 1, "contradicts": True}]})
        return self.card_in(self.say(test_fixes.MJS))

    def test_the_preference_dropped_on_the_card_is_dropped_here(self):
        card = self.torn()
        self.click(card, "This project's")
        note_id = self.mine()[0].stem
        self.assertIn(note_id, store.Personal(self.project).read_state("dropped")[self.project.root])

    def test_the_preference_chosen_once_sets_the_projects_rule_aside_for_this_request(self):
        card = self.torn()
        self.assertIn("Plan changed", self.click(card, "Mine, this once"))
        self.assertIsNone(self.decision(self.tool(command="npm publish")))

    def two_notes(self):
        ids = [notes.save(self.project, {"type": "fact", "status": "noted", "title": title, "who": "Ana",
                                         "when": test_rules.DAY, "said_by": "Ana", "said_on": test_rules.DAY})
               for title in ("The staging box is slow", "The staging login is shared")]
        self.says("forget", {"ids": ids, "several": True})
        return ids, self.card_in(self.say("forget the staging note"))

    def test_the_note_picked_on_the_card_is_forgotten(self):
        ids, card = self.two_notes()
        self.assertEqual([o["label"] for o in card["options"]],
                         ["The staging box is slow", "The staging login is shared", "Keep them all"])
        # A model asked again could pick otherwise: the click alone decides.
        self.says("forget", {"ids": ids, "several": False})
        self.assertIn("has deleted 1", self.click(card, "The staging box is slow"))
        self.assertEqual(list(notes.load(self.project)), ids[1:])

    def test_keeping_them_all_deletes_nothing(self):
        ids, card = self.two_notes()
        self.assertIn("nothing was deleted", self.click(card, "Keep them all"))
        self.assertEqual(sorted(notes.load(self.project)), sorted(ids))


if __name__ == "__main__":
    unittest.main()
