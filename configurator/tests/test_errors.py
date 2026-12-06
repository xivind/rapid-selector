from app.errors import Problem, Refused, Unreachable


def test_refused_carries_its_problems():
    problems = [Problem("budget", "Team production has $1 left of $6."), Problem("", "Pick at least one virtual model.")]
    e = Refused(problems)
    assert e.problems == problems
    assert str(e) == "Team production has $1 left of $6.; Pick at least one virtual model."


def test_unreachable_names_its_source():
    e = Unreachable("gateway", "connection refused")
    assert (e.source, e.detail, str(e)) == ("gateway", "connection refused", "gateway unreachable: connection refused")
    assert str(Unreachable("openrouter")) == "openrouter unreachable"
