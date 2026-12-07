from decimal import Decimal

import pytest

from app.errors import Refused, Unreachable
from app.money import usd
from app.services import modelnames
from app.services.snapshot import ClientSpec, load_snapshot, save_snapshot

pytestmark = pytest.mark.anyio
LLAMA, DEEPSEEK, KIMI = "meta-llama/llama-3.1-8b-instruct", "deepseek/deepseek-v4.1-flash", "moonshotai/kimi-k3"


def messages(e):
    return [p.message for p in e.value.problems]


def add_client(s, name, models, team="production"):
    c = ClientSpec(name=name, team=team, budget=usd(2), rpm=30, tpm=1000, models=frozenset(models), builtin=False)
    save_snapshot(s.replace(clients=s.clients + (c,)))
    return load_snapshot()


async def test_add_experiment_saves_live_prices(ctx, seeded, fake_openrouter):
    fake_openrouter.drift_price(LLAMA, "deepinfra/fp8", prompt="0.000000025")
    result = await modelnames.add_model(ctx, model_id=LLAMA, tag="deepinfra/fp8", use_as="experiment",
                                        name="llama-3.1-8b@deepinfra", max_tokens=4096, effort=None)
    assert result is None  # nothing applied before the first Apply
    m = load_snapshot().model("llama-3.1-8b@deepinfra")
    assert (m.kind, m.default, m.openrouter_id, m.endpoint) == ("experiment", False, LLAMA, "deepinfra/fp8")
    assert m.input_price == Decimal("0.000000025") and m.max_tokens == 4096 and not m.reasoning


async def test_add_stores_output_limit_and_levels(ctx, seeded):
    await modelnames.add_model(ctx, model_id=KIMI, tag="deepinfra/mxfp4", use_as="new-vmodel", name="thinking",
                               max_tokens=8192, effort="high")
    m = load_snapshot().model("vmodel-thinking")
    assert (m.kind, m.default, m.reasoning, m.reasoning_effort) == ("vmodel", False, True, "high")
    assert m.max_output == 943718 and m.effort_levels == ("max", "high", "low", "none")
    assert m.cache_read_price == Decimal("0.000000285")


async def test_add_new_virtual_model(ctx, seeded):
    await modelnames.add_model(ctx, model_id=DEEPSEEK, tag="deepinfra/fp8", use_as="new-vmodel", name="coding-2",
                               max_tokens=8192, effort=None)
    assert load_snapshot().model("vmodel-coding-2").kind == "vmodel"
    with pytest.raises(Refused) as e:
        await modelnames.add_model(ctx, model_id=DEEPSEEK, tag="deepinfra/fp8", use_as="new-vmodel", name="Coding",
                                   max_tokens=8192, effort=None)
    assert messages(e) == ["Lowercase letters, digits and - only."]


async def test_add_duplicate_model_and_host_refused(ctx, seeded):
    with pytest.raises(Refused) as e:
        await modelnames.add_model(ctx, model_id=KIMI, tag="deepinfra/mxfp4", use_as="experiment",
                                   name="kimi-again@deepinfra", max_tokens=8192, effort=None)
    assert messages(e) == ["moonshotai/kimi-k3 on deepinfra/mxfp4 already has a name: kimi-k3@deepinfra."]


async def test_add_on_a_disallowed_host_refused(ctx, seeded):
    with pytest.raises(Refused) as e:
        await modelnames.add_model(ctx, model_id=KIMI, tag="together", use_as="experiment",
                                   name="kimi-k3@together", max_tokens=8192, effort=None)
    assert messages(e) == ["Host not allowed"]


async def test_add_endpoint_gone_refused(ctx, seeded):
    with pytest.raises(Refused) as e:
        await modelnames.add_model(ctx, model_id=KIMI, tag="deepinfra/gone", use_as="experiment",
                                   name="kimi-k3@deepinfra2", max_tokens=8192, effort=None)
    assert messages(e) == ["No longer on OpenRouter's live list."]


async def test_add_checks_tokens_and_effort(ctx, seeded):
    with pytest.raises(Refused) as e:
        await modelnames.add_model(ctx, model_id=KIMI, tag="deepinfra/mxfp4", use_as="new-vmodel", name="k",
                                   max_tokens=10**7, effort="medium")
    assert messages(e) == ["At most 943718, this endpoint's output limit.", "Not a level this model accepts."]


async def test_live_list_down_saves_nothing(ctx, seeded, fake_openrouter):
    fake_openrouter.down = True
    with pytest.raises(Unreachable):
        await modelnames.add_model(ctx, model_id=LLAMA, tag="deepinfra/fp8", use_as="experiment",
                                   name="llama@deepinfra", max_tokens=4096, effort=None)
    assert load_snapshot() == seeded


async def test_add_as_an_existing_vmodel_changes_it(ctx, seeded):
    await modelnames.add_model(ctx, model_id=KIMI, tag="deepinfra/mxfp4", use_as="vmodel-coding", name="",
                               max_tokens=8192, effort="high")
    assert load_snapshot().model("vmodel-coding").openrouter_id == KIMI


async def test_change_keeps_callers_and_keeps_the_old_target(ctx, seeded):
    s = add_client(seeded, "opencode", ["vmodel-coding"])
    await modelnames.change_model(ctx, "vmodel-coding", KIMI, "deepinfra/mxfp4", 8192, "high")
    after = load_snapshot()
    coding = after.model("vmodel-coding")
    assert (coding.openrouter_id, coding.endpoint, coding.input_price) == (KIMI, "deepinfra/mxfp4", usd("0.00000285"))
    assert coding.reasoning_effort == "high" and coding.default
    assert after.client("opencode").models == s.client("opencode").models
    old = after.model("deepseek-v4.1-flash@deepinfra")
    assert (old.kind, old.default, old.openrouter_id, old.endpoint) == ("experiment", False, DEEPSEEK, "deepinfra/fp8")
    assert old.input_price == usd("0.00000014") and old.reasoning_effort is None


async def test_change_does_not_duplicate_an_existing_name(ctx, seeded):
    ds = seeded.model("vmodel-coding").replace(name="ds@deepinfra", kind="experiment", default=False)
    save_snapshot(seeded.replace(models=seeded.models + (ds,)))
    await modelnames.change_model(ctx, "vmodel-coding", KIMI, "deepinfra/mxfp4", 8192, None)
    names = [m.name for m in load_snapshot().models]
    assert "ds@deepinfra" in names and "deepseek-v4.1-flash@deepinfra" not in names


async def test_change_refuses_a_non_vmodel(ctx, seeded):
    with pytest.raises(Refused):
        await modelnames.change_model(ctx, "kimi-k3@deepinfra", DEEPSEEK, "deepinfra/fp8", 8192, None)


async def test_preview_as_the_mockup(ctx, seeded):
    add_client(seeded, "opencode", ["vmodel-coding"])
    p = await modelnames.preview_change(ctx, "vmodel-coding", KIMI, "deepinfra/mxfp4", max_tokens=8192, effort="high")
    assert p.rows == [
        ("Model", DEEPSEEK, KIMI, ""),
        ("Endpoint", "deepinfra/fp8", "deepinfra/mxfp4", ""),
        ("Input", "$0.14", "$2.85", "×20.4"),
        ("Output", "$0.42", "$14.25", "×33.9"),
        ("Cached input", "$0.0042", "$0.285", "×67.9"),
        ("Max tokens", "8192", "8192", "same"),
        ("Reasoning effort", "default", "high", ""),
    ]
    assert p.dearer and p.factor_range == "About 20 to 68 times dearer per token"
    assert p.budget_note == ("Budgets stay as they are, so they now buy fewer tokens: opencode's $2 a month covers "
                             "about a twentieth of the input it does today.")
    assert p.callers == [("opencode", "production", "$2"), ("system-tests", "experiments", "$1")]
    assert p.rules_passed == ["Host allowed", "Zero data retention", "Prices match the live list",
                              "Cache price recorded", "Fallbacks off"]
    assert p.title_warning is None
    assert load_snapshot().model("vmodel-coding").openrouter_id == DEEPSEEK  # a preview changes nothing


async def test_preview_cheaper_and_same(ctx, seeded):
    p = await modelnames.preview_change(ctx, "vmodel-advanced-chat", DEEPSEEK, "deepinfra/fp8")
    assert not p.dearer and p.budget_note is None and p.factor_range == "Not dearer per token"
    assert p.rows[2][3] == "same"


async def test_title_warning_when_simple_chat_becomes_dearer(ctx, seeded):
    p = await modelnames.preview_change(ctx, "vmodel-simple-chat", KIMI, "deepinfra/mxfp4")
    assert p.title_warning == ("vmodel-simple-chat would be dearer than vmodel-advanced-chat: Open WebUI's titles "
                               "would no longer use the cheaper model.")
    p = await modelnames.preview_change(ctx, "vmodel-advanced-chat", KIMI, "deepinfra/mxfp4")
    assert p.title_warning is None


async def test_remove(ctx, seeded):
    with pytest.raises(Refused) as e:
        await modelnames.remove_model(ctx, "vmodel-coding")
    assert messages(e) == ["A default virtual model cannot be removed."]
    await modelnames.remove_model(ctx, "kimi-k3@deepinfra")
    assert "kimi-k3@deepinfra" not in [m.name for m in load_snapshot().models]


async def test_remove_called_added_vmodel_refused(ctx, seeded):
    await modelnames.add_model(ctx, model_id=DEEPSEEK, tag="deepinfra/fp8", use_as="new-vmodel", name="coding-2",
                               max_tokens=8192, effort=None)
    add_client(load_snapshot(), "opencode", ["vmodel-coding-2"])
    with pytest.raises(Refused) as e:
        await modelnames.remove_model(ctx, "vmodel-coding-2")
    assert messages(e) == ["Still called by opencode."]


async def test_update_price(ctx, seeded, fake_openrouter):
    fake_openrouter.drift_price(KIMI, "deepinfra/mxfp4", prompt="0.000003", input_cache_read="0.0000003")
    await modelnames.update_price(ctx, "kimi-k3@deepinfra")
    m = load_snapshot().model("kimi-k3@deepinfra")
    assert (m.input_price, m.output_price, m.cache_read_price) == (
        usd("0.000003"), usd("0.00001425"), usd("0.0000003"))


async def test_update_price_refused_when_unpickable(ctx, seeded, fake_openrouter):
    fake_openrouter.drop_zdr(KIMI, "deepinfra/mxfp4")
    with pytest.raises(Refused) as e:
        await modelnames.update_price(ctx, "kimi-k3@deepinfra")
    assert messages(e) == ["No zero retention"]


async def test_apply_now(ctx, seeded, fake_openrouter, fake_litellm):
    result = await modelnames.apply_now(ctx)
    assert result.missing == [] and "team-production" in fake_litellm.teams


async def test_apply_now_refuses_on_drift(ctx, seeded, fake_openrouter, fake_litellm):
    fake_openrouter.drift_price(KIMI, "deepinfra/mxfp4", prompt="0.000003")
    with pytest.raises(Refused) as e:
        await modelnames.apply_now(ctx)
    assert messages(e) == ["kimi-k3@deepinfra: price is now 0.000003 / 0.00001425 per token, "
                           "configured 0.00000285 / 0.00001425"]
    assert fake_litellm.requests == []


async def test_edit_model(ctx, seeded, fake_openrouter):
    m = seeded.model("kimi-k3@deepinfra").replace(max_output=16384, effort_levels=("max", "high", "low", "none"))
    save_snapshot(seeded.replace(models=seeded.models[:-1] + (m,)))
    await modelnames.edit_model(ctx, "kimi-k3@deepinfra", max_tokens_text="16000", effort="")
    edited = load_snapshot().model("kimi-k3@deepinfra")
    assert (edited.max_tokens, edited.reasoning_effort) == (16000, None)
    with pytest.raises(Refused) as e:
        await modelnames.edit_model(ctx, "kimi-k3@deepinfra", max_tokens_text="16385", effort="medium")
    assert messages(e) == ["At most 16384, this endpoint's output limit.", "Not a level this model accepts."]
    assert fake_openrouter.requests == []


@pytest.mark.parametrize("n, text", [(2, "a half"), (12, "a twelfth"), (20, "a twentieth"), (42, "a forty-second"),
                                     (90, "a ninetieth"), (150, "1/150")])
def test_fraction_words(n, text):
    assert modelnames._fraction(n) == text


@pytest.mark.parametrize("factor, text", [(None, ""), ("1", "same"), ("0.5", "×0.5"), ("0.042", "×0.04"),
                                          ("20.357", "×20.4")])
def test_factor_text(factor, text):
    assert modelnames._factor_text(None if factor is None else Decimal(factor)) == text


async def test_preview_without_cache_price_and_one_factor(ctx, seeded):
    p = await modelnames.preview_change(ctx, "vmodel-simple-agent", KIMI, "deepinfra/mxfp4")
    assert p.rows[4] == ("Cached input", "none", "$0.285", "")
    assert p.factor_range.startswith("About ") and p.dearer


async def test_preview_single_factor_range(ctx, seeded, fake_openrouter):
    fake_openrouter.drift_price(DEEPSEEK, "deepinfra/fp8", prompt="0.00000028", completion="0.00000084",
                                input_cache_read="0.0000000084")
    p = await modelnames.preview_change(ctx, "vmodel-coding", DEEPSEEK, "deepinfra/fp8")
    assert p.factor_range == "About 2 times dearer per token"
    assert p.callers == [("system-tests", "experiments", "$1")]
    assert p.budget_note.startswith("Budgets stay as they are, so they now buy fewer tokens: system-tests's $1")


async def test_old_target_name_that_does_not_fit_is_not_kept(ctx, seeded):
    odd = seeded.model("vmodel-coding").replace(openrouter_id="deepseek/DeepSeek_V4")
    save_snapshot(seeded.replace(models=tuple(odd if m.name == "vmodel-coding" else m for m in seeded.models)))
    await modelnames.change_model(ctx, "vmodel-coding", KIMI, "deepinfra/mxfp4", 8192, None)
    assert [m.kind for m in load_snapshot().models].count("experiment") == 2


async def test_change_checks_tokens(ctx, seeded):
    with pytest.raises(Refused) as e:
        await modelnames.change_model(ctx, "vmodel-coding", KIMI, "deepinfra/mxfp4", 0, None)
    assert messages(e) == ["A whole number above zero."]


async def test_add_experiment_with_a_bad_name(ctx, seeded):
    with pytest.raises(Refused) as e:
        await modelnames.add_model(ctx, model_id=LLAMA, tag="deepinfra/fp8", use_as="experiment", name="Llama",
                                   max_tokens=4096, effort=None)
    assert messages(e) == ["Lowercase letters, digits, . and -, and one @, as model@host."]


async def test_save_refused_by_the_whole_configuration(ctx, seeded):
    save_snapshot(seeded.replace(allowed_hosts=("deepinfra",)))  # gpt-oss-120b@coreweave now breaks rule 4
    with pytest.raises(Refused) as e:
        await modelnames.remove_model(ctx, "kimi-k3@deepinfra")
    assert messages(e) == ["Host coreweave is not an allowed host."]


async def test_edit_a_seeded_name_reads_its_levels_once(ctx, seeded, fake_openrouter):
    """Names from the seed have no stored levels or output limit: the first edit reads them from the live list."""
    assert seeded.model("kimi-k3@deepinfra").effort_levels == ()
    await modelnames.edit_model(ctx, "kimi-k3@deepinfra", max_tokens_text="4096", effort="low")
    edited = load_snapshot().model("kimi-k3@deepinfra")
    assert (edited.reasoning_effort, edited.effort_levels) == ("low", ("max", "high", "low", "none"))
    assert edited.max_output is not None
    calls = len(fake_openrouter.requests)
    await modelnames.edit_model(ctx, "kimi-k3@deepinfra", max_tokens_text="4096", effort="high")
    assert len(fake_openrouter.requests) == calls  # stored now: no live call


async def test_filled_without_the_live_list(ctx, seeded, fake_openrouter):
    fake_openrouter.down = True
    with pytest.raises(Unreachable):
        await modelnames.filled(ctx, seeded.model("kimi-k3@deepinfra"))
    llama = seeded.model("vmodel-simple-agent")
    assert await modelnames.filled(ctx, llama.replace(max_output=1)) == llama.replace(max_output=1)


async def test_filled_endpoint_gone(ctx, seeded, fake_openrouter):
    fake_openrouter.remove_endpoint("moonshotai/kimi-k3", "deepinfra/mxfp4")
    kimi = seeded.model("kimi-k3@deepinfra")
    assert await modelnames.filled(ctx, kimi) == kimi


async def test_preview_slightly_dearer_says_a_share_not_a_fraction(ctx, seeded):
    # Review: a factor that rounds to 1 raised KeyError in _fraction, a 500 on the confirm step.
    from app.storage.models import ModelRow
    row = ModelRow.get(ModelRow.name == "vmodel-advanced-agent")
    ModelRow.update(input_price=row.input_price / Decimal("1.2")).where(ModelRow.id == row.id).execute()
    p = await modelnames.preview_change(ctx, "vmodel-advanced-agent", row.openrouter_id, row.endpoint)
    assert p.dearer
    assert "covers about 83% of the input it does today" in p.budget_note


@pytest.mark.parametrize("factor, text", [("1.2", "83%"), ("1.49", "67%"), ("1.5", "a half"), ("20.4", "a twentieth")])
def test_share_words(factor, text):
    assert modelnames._share(Decimal(factor)) == text
