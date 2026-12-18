"""Markdown for docs/v2/checks/synthetic.md."""

from __future__ import annotations

import math

from v2 import config

_FEATURES = ("atm30", "skew30", "term")
_LABELS = {"atm30": "ATM30", "skew30": "SKEW30", "term": "TERM"}


def render(clean: list[dict], rows: list[dict]) -> str:
    """The whole recovery report."""
    lines = _intro()
    lines.extend(_clean_section(clean))
    for noise in config.SYNTHETIC_NOISE:
        lines.extend(_noise_section(noise, rows))
    return "\n".join(lines).rstrip() + "\n"


def _intro() -> list[str]:
    return [
        "# Synthetic recovery",
        "",
        f"Mild: {_coeff(config.MILD_SMILE)}. Steep: {_coeff(config.STEEP_SMILE)}.",
        "k = ln(K/F). The 60-day level is the quoted level plus "
        f"{config.SYNTHETIC_TERM:g}, so TERM is +{config.SYNTHETIC_TERM:g}.",
        f"Spot {config.SYNTHETIC_SPOT:g}, r = {config.SYNTHETIC_RATE:g}, "
        f"q = {config.SYNTHETIC_Q:g}. Each contract has volume {config.SYNTHETIC_VOLUME:g}.",
        f"Strikes {config.SYNTHETIC_STRIKE_MIN:g} to {config.SYNTHETIC_STRIKE_MAX:g} "
        f"step {config.SYNTHETIC_STRIKE_STEP:g}. Expiries are "
        f"{config.DAYS_30} and {config.DAYS_60} calendar days.",
        "A noisy price is the model price times a factor drawn uniformly "
        f"from 1−ε to 1+ε. Each smile and noise level uses seed {config.SYNTHETIC_SEED}.",
        "Error = recovered − true. std is the sample standard deviation.",
        "",
    ]


def _clean_section(clean: list[dict]) -> list[str]:
    lines = ["## No noise", ""]
    for row in clean:
        lines.extend(_smile_table(row))
    lines.append(_verdict(clean))
    lines.append("")
    return lines


def _smile_table(row: dict) -> list[str]:
    lines = [
        f"### {row['smile']}",
        "",
        "| Feature | True | Recovered | Error |",
        "| --- | --- | --- | --- |",
    ]
    for name in _FEATURES:
        error = None if row["got"][name] is None else row["got"][name] - row["truth"][name]
        lines.append(
            f"| {_LABELS[name]} | {_num(row['truth'][name])} | "
            f"{_num(row['got'][name])} | {_num(error)} |"
        )
    lines.append("")
    return lines


def _noise_section(noise: float, rows: list[dict]) -> list[str]:
    chosen = [row for row in rows if row["noise"] == noise]
    draws = chosen[0]["draws"] if chosen else 0
    lines = [
        f"## Price noise {_percent(noise)}",
        "",
        f"{draws} draws. A failed draw left that feature NULL.",
        "",
        _header(),
        _rule(),
    ]
    for row in chosen:
        lines.append(_noise_line(row))
    lines.append("")
    return lines


def _header() -> str:
    names = ["Smile", "Feature", "n", "failed", "mean", "std"]
    for pct in config.SYNTHETIC_PERCENTILES:
        names.append(f"p{pct:02d}")
    return "| " + " | ".join(names) + " |"


def _rule() -> str:
    width = 6 + len(config.SYNTHETIC_PERCENTILES)
    return "| " + " | ".join(["---"] * width) + " |"


def _noise_line(row: dict) -> str:
    summary = row["summary"]
    cells = [
        row["smile"],
        _LABELS[row["feature"]],
        str(summary["n"]),
        str(row["failed"]),
        _num(summary["mean"]),
        _num(summary["std"]),
    ]
    cells.extend(_num(item) for item in summary["pct"])
    return "| " + " | ".join(cells) + " |"


def _verdict(clean: list[dict]) -> str:
    worst = max(row["max_error"] for row in clean)
    limit = config.SYNTHETIC_TOLERANCE
    if worst <= limit:
        return (
            f"Pass: both smiles are within {limit}. "
            f"Largest absolute error is {worst:.3g}."
        )
    return f"Fail: largest absolute error is {worst:.3g}, above {limit}."


def _coeff(coeff: tuple[float, float, float]) -> str:
    level, slope, curve = coeff
    return f"a + b·k + c·k² with a={level:.2f}, b={slope:.2f}, c={curve:.2f}"


def _percent(noise: float) -> str:
    text = f"{noise * 100:.1f}".rstrip("0").rstrip(".")
    return text + "%"


def _num(value: float | None) -> str:
    if value is None or not math.isfinite(value):
        return ""
    text = f"{value:.6f}"
    if text == "-0.000000":
        return "0.000000"
    return text
