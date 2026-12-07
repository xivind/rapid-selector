"""First start: fill an empty database from config/gateway.example.yaml. Writes no file and calls nothing."""

from decimal import Decimal
from pathlib import Path

import yaml

from app.money import usd
from app.services.snapshot import ClientSpec, ModelName, Snapshot, save_snapshot
from app.settings import Settings
from app.storage.models import Setting

DEFAULT_VMODELS = ("vmodel-simple-agent", "vmodel-advanced-agent", "vmodel-simple-chat", "vmodel-advanced-chat",
                   "vmodel-coding")


class _DecimalLoader(yaml.SafeLoader):
    """Reads YAML floats as Decimal from their text, so no price ever becomes a float."""


_DecimalLoader.add_constructor("tag:yaml.org,2002:float",
                               lambda loader, node: Decimal(loader.construct_scalar(node)))


def load_example(path: Path) -> dict:
    return yaml.load(path.read_text(), Loader=_DecimalLoader)  # noqa: S506 (a SafeLoader subclass)


def _price(value) -> Decimal | None:
    return None if value is None else usd(value if isinstance(value, Decimal) else str(value))


def seed_if_empty(example: Path, settings: Settings) -> bool:
    if Setting.select().exists():
        return False
    doc = load_example(example)
    models = []
    for entry in doc["model_list"]:
        params, info = entry["litellm_params"], entry["model_info"]
        models.append(ModelName(
            name=entry["model_name"], kind=info["rapidselector_kind"], default=entry["model_name"] in DEFAULT_VMODELS,
            openrouter_id=params["model"].removeprefix("openrouter/"),
            endpoint=params["extra_body"]["provider"]["order"][0],
            input_price=_price(params["input_cost_per_token"]), output_price=_price(params["output_cost_per_token"]),
            cache_read_price=_price(params.get("cache_read_input_token_cost")), max_tokens=params["max_tokens"],
            reasoning=bool(info.get("reasoning")), reasoning_effort=params.get("reasoning_effort")))
    retention = doc["general_settings"]["maximum_spend_logs_retention_period"]
    save_snapshot(Snapshot(
        models=tuple(models),
        clients=(
            ClientSpec(name="open-webui", team="production", budget=usd(2), rpm=None, tpm=None,
                       models=frozenset({"vmodel-simple-chat", "vmodel-advanced-chat"}), builtin=True),
            ClientSpec(name="system-tests", team="experiments", budget=usd(1), rpm=None, tpm=None,
                       models=frozenset(), builtin=True),
        ),
        global_budget=_price(doc["litellm_settings"]["max_budget"]),
        team_budgets={"production": usd(6), "experiments": usd(2)},
        allowed_hosts=("coreweave", "deepinfra"), default_max_tokens=8192,
        retention_days=int(str(retention).removesuffix("d")), inference_key_name="rapidselector-gateway",
        management_key_expires=None, metrics_enabled=False))
    return True
