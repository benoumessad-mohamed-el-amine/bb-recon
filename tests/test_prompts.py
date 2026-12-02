from bbrecon.core.prompts import for_provider


def test_claude_prompts_are_terse():
    c = for_provider("claude")
    assert "OUTPUT FORMAT" not in c.triage          # Claude gets the short form
    assert "Summary" in c.report


def test_local_prompts_are_prescriptive():
    l = for_provider("local")
    assert "OUTPUT FORMAT" in l.triage              # strict format for weak models
    assert "Do not invent" in l.triage or "Do NOT invent" in l.triage
    assert "NO ACTIONABLE FINDINGS" in l.triage     # explicit empty-case
    assert l.report.count("##") == 4                # exactly four headings


def test_every_set_has_the_safety_spine():
    for name in ("claude", "local", "mock"):
        p = for_provider(name)
        assert "IN-SCOPE" in p.triage
        assert "never produce destructive" in p.triage.lower() or "destructive" in p.triage


def test_unknown_defaults_to_claude():
    assert for_provider("whatever").triage == for_provider("claude").triage
