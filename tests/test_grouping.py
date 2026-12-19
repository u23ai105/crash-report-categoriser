from unittest import TestCase

from app.grouping import Matcher, fallback, signature


def trace(*methods, error="app.Error: Invalid request body"):
    return error + "".join(f"\n at sample.{m}(File.kt:42)" for m in methods)


class GroupingTests(TestCase):
    def test_root_cause_survives_wrapper_and_line_changes(self):
        original = trace("Store.write", "Editor.save")
        wrapped = trace("Worker.run", error="java.lang.RuntimeException")
        wrapped += "\nCaused by: " + original.replace(":42", ":134")
        self.assertEqual(signature(original), signature(wrapped))

    def test_volatile_fields_keep_status_and_route(self):
        def request(status, endpoint, rid):
            return signature(trace("Api.check", "Sync.fetch",
                                   error=f"ApiError: HTTP {status} GET https://e.test/{endpoint}?id={rid}"))
        a = request(401, "users", 1)
        self.assertEqual(a, request(401, "users", 3))
        for b in (request(500, "users", 1), request(401, "orders", 1)):
            self.assertNotEqual(a, b)
            self.assertIsNone(fallback(a, b))

    def test_different_screens_using_same_helper(self):
        a = signature(trace("Base.binding", "Profile.stop"))
        b = signature(trace("Base.binding", "Search.start"))
        self.assertNotEqual(a, b)
        self.assertIsNone(fallback(a, b))

    def test_new_leading_method_and_renamed_class(self):
        a = signature(trace("Store.write", "Editor$1.save"))
        b = signature(trace("Cache.put", "Editor$2.save"))
        c = signature(trace("Store.check", "Store.write", "Editor$1.save"))
        self.assertTrue(fallback(a, b))
        self.assertTrue(fallback(a, c))

    def test_missing_message_is_weak_evidence(self):
        a = signature(trace("Store.write", "Editor.save", error="Error"))
        b = signature(trace("Cache.put", "Editor.save", error="Error"))
        self.assertIsNone(fallback(a, b))


class MatchingTests(TestCase):
    def test_drift_and_exact_alias(self):
        # A and C have different immediate callers. B adds a method before A.
        # C changes the new leading method and the outer caller.
        a = signature(trace("Store.run", "Editor.save"))
        b = signature(trace("Cache.prepare", "Store.run", "Editor.save"))
        c = signature(trace("Cache.put", "Store.run", "Other.open"))
        for variants in (False, True):
            matcher = Matcher(all_variants=variants)
            first = matcher.assign(a)
            self.assertEqual(first.issue_id, matcher.assign(b).issue_id)
            self.assertEqual(matcher.assign(b).reason, "Exact normalized signature")
            self.assertEqual(matcher.assign(c).issue_id == first.issue_id, variants)

    def test_ambiguous_fallback_starts_separate_issue(self):
        matcher = Matcher(all_variants=False)
        a = signature(trace("Old.a", "Screen.open", "App.left"))
        b = signature(trace("Old.b", "Screen.open", "App.right"))
        c = signature(trace("Old.c", "Screen.open", "App.next"))
        matcher.remember(a, 1)
        matcher.remember(b, 2)
        self.assertEqual(matcher.assign(c).issue_id, 3)
