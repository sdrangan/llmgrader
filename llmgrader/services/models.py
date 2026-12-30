"""Server-side registry of the LLM models the grader supports.

This module is the single source of truth for the model slate.  The front end
(``static/js/app.js``), the admin allow-list UI (``static/js/admin.js``) and the
grader all read from it, via ``GET /api/models`` or a direct import, so a model
is added or retired by editing this file alone.

Capability flags exist so the grader can build a request from data rather than
from string prefix checks.  ``supports_temperature`` is the one that currently
matters: the GPT-5.6 family rejects the parameter outright with
``400 Unsupported parameter: 'temperature' is not supported with this model``.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass

logger = logging.getLogger(__name__)


# Tiers name the *difficulty of the problem being graded*, not the price of the
# model.  A course author choosing a tier is answering "how hard is this
# question?", which they know, rather than "how capable a model does this
# need?", which they should not have to.  The price ramp follows from the
# difficulty ramp, so one vocabulary serves both.
TIERS: tuple[str, ...] = ("simple", "standard", "complex")

#: The pre-2026-08-22 vocabulary, kept resolvable the way retired model ids
#: are.  It shipped to `main`, so course XML in instructors' own repositories
#: may already name a tier this way -- and unlike everything else the app
#: stores, those files are not ours to migrate.
LEGACY_TIER_ALIASES: dict[str, str] = {
    "cheap": "simple",
    "mid": "standard",
    "strong": "complex",
}


@dataclass(frozen=True)
class ProviderKey:
    """Where one provider's API key is kept, and what to call it.

    ``pref`` is the entry in ``admin-config.json`` that holds the shared key,
    ``env`` the variable the command-line tools read, and ``label`` the name
    shown to a student who has to supply a key.  Keep "key" in ``pref``:
    ``redact_secrets`` masks a preference by its name.
    """

    pref: str
    env: str
    label: str
    #: The request header that a student's key can come in, for a client that never sees the key: a cloud session of
    #: Claude Code adds it on the way out. It can end only in a word such as "Key".
    header: str


#: Keyed by ``ModelSpec.provider``.  A provider can be listed before it has a
#: model, but not the other way round: see :func:`_validate_provider_keys`.
PROVIDER_KEYS: dict[str, ProviderKey] = {
    "openai": ProviderKey(
        pref="openaiApiKey", env="OPENAI_API_KEY", label="OpenAI",
        header="X-LLMGrader-OpenAI-Key",
    ),
    "anthropic": ProviderKey(
        pref="anthropicApiKey", env="ANTHROPIC_API_KEY", label="Claude (Anthropic)",
        header="X-LLMGrader-Anthropic-Key",
    ),
}

#: The provider of a model id the registry does not know.
DEFAULT_PROVIDER = "openai"


@dataclass(frozen=True)
class ModelSpec:
    """Everything the app needs to know about one model.

    Attributes
    ----------
    id: str
        Provider-native model id, sent on the wire verbatim.
    provider: str
        Dispatch key for the per-provider caller factory in the grader.
    label: str
        UI display name.
    tier: str
        One of :data:`TIERS` -- "simple", "standard" or "complex".
        Names the difficulty of the work the model is meant for, not its
        price.
    context_tokens: int
        Size of the context window.
    long_context_threshold: int | None
        Input-token count above which the provider bills the long-context
        rates below, or None when the model has a single rate pair.
    usd_per_mtok_in, usd_per_mtok_out: float
        Short-context price per one million input / output tokens.
    usd_per_mtok_in_long, usd_per_mtok_out_long: float | None
        Long-context price per one million tokens, or None when there is no
        long-context rate.  Stored separately so a project-grading cost report
        is not silently ~2x optimistic.
    supports_temperature: bool
        False when the model rejects the ``temperature`` parameter, in which
        case the grader omits the key entirely.
    supports_web_search: bool
        Whether a question with the ``web_search`` tool can be graded.  This
        is about our caller as much as the model: False makes ``grade()``
        refuse the question before any call.
    supports_images: bool
        Whether image content parts may be attached.
    notes: str
        USER-FACING one-line guidance rendered next to the model in the UI.
        Required, non-empty -- a blank one ships a bare model id to a student.
    tier_default: bool
        This model is the one its tier resolves to for its provider.  Exactly
        one live model per provider and tier must set it; the registry refuses
        to import otherwise.  A retired model never sets it.
    offer_free: bool
        This model is offered on the shared community key by default.  It
        seeds `allowedModels` only when an admin has never configured one --
        a stored list always wins.  A retired model never sets it.
    effort: str | None
        How much a Claude model thinks, sent as ``output_config.effort``.
        None sends nothing, leaving the provider's default.
    """

    id: str
    provider: str
    label: str
    tier: str
    context_tokens: int
    long_context_threshold: int | None
    usd_per_mtok_in: float
    usd_per_mtok_out: float
    usd_per_mtok_in_long: float | None
    usd_per_mtok_out_long: float | None
    supports_temperature: bool
    supports_web_search: bool
    supports_images: bool
    notes: str
    tier_default: bool = False
    offer_free: bool = False
    effort: str | None = None


# The GPT-5.6 family (launched 2026-07-09) shares a context window, a knowledge
# cutoff and -- relevant here -- a refusal of the `temperature` parameter.
_GPT56_CONTEXT_TOKENS = 1_050_000

# OpenAI bills the higher rate pair once a request's input exceeds this many
# tokens.  Taken from the published rate table, not measured against the
# account.
_LONG_CONTEXT_THRESHOLD = 128_000


# The GPT-6 family (launched 2026-09-23) has the same window as GPT-5.6 but
# bills long-context rates only above 272K input tokens, at 2x input and 1.5x
# output.  Its names moved down a slot: GPT-6 Astra is the flagship, and
# GPT-6 Sol is priced like GPT-5.6 Terra rather than GPT-5.6 Sol -- which is
# why the labels must always carry the generation.  `temperature` is accepted
# only at reasoning effort `none`; the grader leaves effort at its default, so
# the flag is False, as for GPT-5.6.
_GPT6_CONTEXT_TOKENS = 1_050_000
_GPT6_LONG_CONTEXT_THRESHOLD = 272_000


# The Claude models share a 1M window and think before answering, which counts
# as output for both the bill and the timeout.  Effort is sent explicitly: in
# the probe (plans/claude_provider.md, section 12) `low` saved 2 to 9% and
# changed little else.  `supports_web_search` is False although the models can
# search: a question with that tool usually grades a GitHub repository, which
# Claude cannot open from today's prompt.
_CLAUDE_CONTEXT_TOKENS = 1_000_000
_CLAUDE_EFFORT = "medium"


MODEL_REGISTRY: dict[str, ModelSpec] = {
    "gpt-5.6-luna": ModelSpec(
        id="gpt-5.6-luna",
        provider="openai",
        label="GPT-5.6 Luna",
        tier="simple",
        context_tokens=_GPT56_CONTEXT_TOKENS,
        long_context_threshold=_LONG_CONTEXT_THRESHOLD,
        usd_per_mtok_in=0.20,
        usd_per_mtok_out=1.20,
        usd_per_mtok_in_long=0.40,
        usd_per_mtok_out_long=1.80,
        supports_temperature=False,
        supports_web_search=True,
        supports_images=True,
        notes=(
            "Best for routine short-answer questions and single derivations "
            "— the cheapest at about $0.30 per 1,000 graded questions."
        ),
        tier_default=True,
        # The only model on the shared community key by default: terra and sol
        # cost 7x and 13x per graded question, which is not something to opt an
        # admin into by editing a registry.
        offer_free=True,
    ),
    # Opt-in until a replay eval says otherwise: neither GPT-6 model is a tier
    # default or on the shared community key, so adding them changes no grade.
    "gpt-6-luna": ModelSpec(
        id="gpt-6-luna",
        provider="openai",
        label="GPT-6 Luna",
        tier="simple",
        context_tokens=_GPT6_CONTEXT_TOKENS,
        long_context_threshold=_GPT6_LONG_CONTEXT_THRESHOLD,
        usd_per_mtok_in=0.10,
        usd_per_mtok_out=0.50,
        usd_per_mtok_in_long=0.20,
        usd_per_mtok_out_long=0.75,
        supports_temperature=False,
        supports_web_search=True,
        supports_images=True,
        notes=(
            "Newer, for routine short-answer questions — about half the list "
            "price of GPT-5.6 Luna; not yet measured on real grading."
        ),
    ),
    "gpt-5.6-terra": ModelSpec(
        id="gpt-5.6-terra",
        provider="openai",
        label="GPT-5.6 Terra",
        tier="standard",
        context_tokens=_GPT56_CONTEXT_TOKENS,
        long_context_threshold=_LONG_CONTEXT_THRESHOLD,
        usd_per_mtok_in=2.00,
        usd_per_mtok_out=12.00,
        usd_per_mtok_in_long=4.00,
        usd_per_mtok_out_long=18.00,
        supports_temperature=False,
        supports_web_search=True,
        supports_images=True,
        notes=(
            "Best for multi-part derivations, proofs and short code — the "
            "fastest at ~2.2 s, about $2.21 per 1,000 graded questions."
        ),
        tier_default=True,
    ),
    # Standard, not complex: it is priced in GPT-5.6 Terra's slot.  Whether it
    # grades complex problems as well as GPT-5.6 Sol is what the eval decides.
    "gpt-6-sol": ModelSpec(
        id="gpt-6-sol",
        provider="openai",
        label="GPT-6 Sol",
        tier="standard",
        context_tokens=_GPT6_CONTEXT_TOKENS,
        long_context_threshold=_GPT6_LONG_CONTEXT_THRESHOLD,
        usd_per_mtok_in=2.00,
        usd_per_mtok_out=10.00,
        usd_per_mtok_in_long=4.00,
        usd_per_mtok_out_long=15.00,
        supports_temperature=False,
        supports_web_search=True,
        supports_images=True,
        notes=(
            "Newer, for multi-part derivations, proofs and short code — list "
            "price just under GPT-5.6 Terra; not yet measured on real grading."
        ),
    ),
    "gpt-5.6-sol": ModelSpec(
        id="gpt-5.6-sol",
        provider="openai",
        label="GPT-5.6 Sol",
        tier="complex",
        context_tokens=_GPT56_CONTEXT_TOKENS,
        long_context_threshold=_LONG_CONTEXT_THRESHOLD,
        usd_per_mtok_in=4.00,
        usd_per_mtok_out=20.00,
        usd_per_mtok_in_long=8.00,
        usd_per_mtok_out_long=30.00,
        supports_temperature=False,
        supports_web_search=True,
        supports_images=True,
        notes=(
            "Best for projects and reports needing long context or web search "
            "— the most capable, about $3.89 per 1,000 graded questions."
        ),
        tier_default=True,
    ),
    # The GPT-6 flagship, in the complex tier beside GPT-5.6 Sol at 2.5x its
    # list price.  Opt-in like the other GPT-6 models: not a tier default and
    # not on the shared key until a replay eval says it grades better.
    "gpt-6-astra": ModelSpec(
        id="gpt-6-astra",
        provider="openai",
        label="GPT-6 Astra",
        tier="complex",
        context_tokens=_GPT6_CONTEXT_TOKENS,
        long_context_threshold=_GPT6_LONG_CONTEXT_THRESHOLD,
        usd_per_mtok_in=10.00,
        usd_per_mtok_out=50.00,
        usd_per_mtok_in_long=20.00,
        usd_per_mtok_out_long=75.00,
        supports_temperature=False,
        supports_web_search=True,
        supports_images=True,
        notes=(
            "Newer, the GPT-6 flagship, for projects and reports — about 2.5x "
            "the list price of GPT-5.6 Sol; not yet measured on real grading."
        ),
    ),
    # Claude: the defaults for a student who grades with an Anthropic key, and
    # never on the shared key unless an admin adds them.
    "claude-haiku-5-5": ModelSpec(
        id="claude-haiku-5-5",
        provider="anthropic",
        label="Claude Haiku 5.5",
        tier="simple",
        context_tokens=_CLAUDE_CONTEXT_TOKENS,
        long_context_threshold=100_000,
        usd_per_mtok_in=0.10,
        usd_per_mtok_out=0.50,
        usd_per_mtok_in_long=0.50,
        usd_per_mtok_out_long=2.50,
        supports_temperature=False,
        supports_web_search=False,
        supports_images=True,
        notes=(
            "For routine short-answer questions — the cheapest Claude model; "
            "not yet measured on real grading."
        ),
        tier_default=True,
        effort=_CLAUDE_EFFORT,
    ),
    "claude-sonnet-5-6": ModelSpec(
        id="claude-sonnet-5-6",
        provider="anthropic",
        label="Claude Sonnet 5.6",
        tier="standard",
        context_tokens=_CLAUDE_CONTEXT_TOKENS,
        long_context_threshold=None,
        usd_per_mtok_in=2.00,
        usd_per_mtok_out=10.00,
        usd_per_mtok_in_long=None,
        usd_per_mtok_out_long=None,
        supports_temperature=False,
        supports_web_search=False,
        supports_images=True,
        notes=(
            "For multi-part derivations, proofs and short code — about 20x the "
            "list price of Claude Haiku 5.5; not yet measured on real grading."
        ),
        tier_default=True,
        effort=_CLAUDE_EFFORT,
    ),
    "claude-opus-5-6": ModelSpec(
        id="claude-opus-5-6",
        provider="anthropic",
        label="Claude Opus 5.6",
        tier="complex",
        context_tokens=_CLAUDE_CONTEXT_TOKENS,
        long_context_threshold=None,
        usd_per_mtok_in=4.00,
        usd_per_mtok_out=20.00,
        usd_per_mtok_in_long=None,
        usd_per_mtok_out_long=None,
        supports_temperature=False,
        supports_web_search=False,
        supports_images=True,
        notes=(
            "For the hardest questions — about 2x the list price of Claude "
            "Sonnet 5.6; can't grade projects that need web search yet."
        ),
        tier_default=True,
        effort=_CLAUDE_EFFORT,
    ),
}

def _tier_default(tier: str, provider: str = DEFAULT_PROVIDER) -> ModelSpec:
    """Return the model declared as ``provider``'s default for ``tier``.

    Raises
    ------
    ValueError
        If the provider has no live model in the tier, or does not have exactly
        one marked ``tier_default``.  A registry that cannot say which model a tier means
        should fail at startup rather than serve whichever entry happens to be
        listed first.
    """
    candidates = [
        spec for spec in MODEL_REGISTRY.values()
        if spec.tier == tier and spec.provider == provider
    ]
    if not candidates:
        raise ValueError(f"No {provider} model registered for tier {tier!r}")

    defaults = [spec for spec in candidates if spec.tier_default]
    if len(defaults) != 1:
        raise ValueError(
            f"Tier {tier!r} must have exactly one {provider} model with tier_default=True; "
            f"found {len(defaults)}: {[spec.id for spec in defaults]}"
        )
    return defaults[0]


def _validate_tier_defaults() -> None:
    """Every provider has exactly one default in every tier. Import-time."""
    for provider in {DEFAULT_PROVIDER, *(s.provider for s in MODEL_REGISTRY.values())}:
        for tier in TIERS:
            _tier_default(tier, provider)


_validate_tier_defaults()

# These three are DEFAULT_PROVIDER's; `default_for_tier` takes any provider.

#: The simple-tier default, and the app-wide fallback when no model is
#: requested and no question pins one.
DEFAULT_MODEL_SIMPLE = _tier_default("simple").id

#: The standard-tier default: multi-part derivations, proofs, short code.
DEFAULT_MODEL_STANDARD = _tier_default("standard").id

#: The complex-tier default.  Named for the difficulty of the work, not for
#: projects specifically -- a hard single question needs this model as much as
#: a report does.
DEFAULT_MODEL_COMPLEX = _tier_default("complex").id


# ---------------------------------------------------------------------------
#  Retired models
# ---------------------------------------------------------------------------
#
# These ids stay resolvable for one release: stored `preferred_model` values in
# existing course XML and saved admin `allowedModels` lists reference them, and
# several server-side defaults still hard-code `gpt-4.1-mini`.  They are NOT
# offered in the UI -- `/api/models` serves MODEL_REGISTRY only.
#
# Each keeps its own spec rather than borrowing its replacement's, because the
# spec describes the model actually put on the wire.  Getting this wrong is the
# bug this registry exists to prevent: resolving `gpt-4.1-mini` to the luna
# spec would drop `temperature: 0` from every request still using the old
# default and silently make grading non-deterministic.
#
# The replacement tiers deliberately map nothing up to `gpt-5.6-sol`: at
# $4/$20 it is several times the cost of the models being retired, and an
# automatic upgrade onto the shared community key is the wrong default.

DEPRECATED_MODEL_ALIASES: dict[str, str] = {
    "gpt-4.1-mini": "gpt-5.6-luna",
    "gpt-5-mini": "gpt-5.6-luna",
    "gpt-5.1": "gpt-5.6-terra",
    "gpt-5.2": "gpt-5.6-terra",
    "gpt-5.4": "gpt-5.6-terra",
    "gpt-5.4-mini": "gpt-5.6-luna",
    "gpt-5.4-nano": "gpt-5.6-luna",
}


def _retired(
    model_id: str,
    label: str,
    context_tokens: int,
    usd_per_mtok_in: float,
    usd_per_mtok_out: float,
    *,
    supports_temperature: bool = True,
    usd_per_mtok_in_long: float | None = None,
    usd_per_mtok_out_long: float | None = None,
    long_context_threshold: int | None = None,
) -> ModelSpec:
    """Build the spec for a retired model kept resolvable for one release."""
    replacement = MODEL_REGISTRY[DEPRECATED_MODEL_ALIASES[model_id]]
    return ModelSpec(
        id=model_id,
        provider="openai",
        label=f"{label} (retired)",
        tier=replacement.tier,
        context_tokens=context_tokens,
        long_context_threshold=long_context_threshold,
        usd_per_mtok_in=usd_per_mtok_in,
        usd_per_mtok_out=usd_per_mtok_out,
        usd_per_mtok_in_long=usd_per_mtok_in_long,
        usd_per_mtok_out_long=usd_per_mtok_out_long,
        supports_temperature=supports_temperature,
        supports_web_search=True,
        supports_images=True,
        # A retired model is never a tier default and is never offered on the
        # shared key: it stays resolvable, nothing more.
        tier_default=False,
        offer_free=False,
        notes=(
            f"Retired — {label} is no longer offered. "
            f"Use {replacement.label} instead."
        ),
    )


DEPRECATED_MODEL_REGISTRY: dict[str, ModelSpec] = {
    "gpt-4.1-mini": _retired("gpt-4.1-mini", "GPT-4.1 Mini", 1_047_576, 0.40, 1.60),
    # gpt-5-mini accepts `temperature` only at its default value of 1, which is
    # what the `startswith("gpt-5-mini")` hack this registry replaces was
    # working around.  Omitting the key yields exactly that default, so False
    # is both the accurate flag and byte-for-byte the old behaviour.
    "gpt-5-mini": _retired(
        "gpt-5-mini", "GPT-5 Mini", 400_000, 0.25, 2.00, supports_temperature=False
    ),
    "gpt-5.1": _retired("gpt-5.1", "GPT-5.1", 272_000, 1.25, 10.00),
    "gpt-5.2": _retired("gpt-5.2", "GPT-5.2", 272_000, 1.75, 12.00),
    "gpt-5.4": _retired(
        "gpt-5.4",
        "GPT-5.4",
        272_000,
        2.50,
        15.00,
        usd_per_mtok_in_long=5.00,
        usd_per_mtok_out_long=22.50,
        long_context_threshold=_LONG_CONTEXT_THRESHOLD,
    ),
    "gpt-5.4-mini": _retired("gpt-5.4-mini", "GPT-5.4 Mini", 272_000, 0.75, 4.50),
    "gpt-5.4-nano": _retired("gpt-5.4-nano", "GPT-5.4 Nano", 272_000, 0.20, 1.20),
}


def _validate_retired_flags() -> None:
    """No retired model may be a tier default or an offer-free model."""
    for spec in DEPRECATED_MODEL_REGISTRY.values():
        if spec.tier_default or spec.offer_free:
            raise ValueError(
                f"Retired model {spec.id!r} must have tier_default and "
                f"offer_free both False"
            )


_validate_retired_flags()


def _validate_provider_keys() -> None:
    """Every provider in either registry says where its key lives. Import-time."""
    for spec in (*MODEL_REGISTRY.values(), *DEPRECATED_MODEL_REGISTRY.values()):
        if spec.provider not in PROVIDER_KEYS:
            raise ValueError(
                f"Model {spec.id!r} uses provider {spec.provider!r}, "
                "which has no entry in PROVIDER_KEYS"
            )


_validate_provider_keys()


# ---------------------------------------------------------------------------
#  Helpers
# ---------------------------------------------------------------------------

def get_spec(model_id: str | None) -> ModelSpec | None:
    """Return the :class:`ModelSpec` for ``model_id``, or None if unknown.

    Retired ids still resolve, to the spec describing the retired model itself
    -- not to its replacement's spec -- and log a deprecation warning naming
    the model that should be used instead.
    """
    if not model_id:
        return None

    spec = MODEL_REGISTRY.get(model_id)
    if spec is not None:
        return spec

    spec = DEPRECATED_MODEL_REGISTRY.get(model_id)
    if spec is not None:
        logger.warning(
            "Model '%s' is deprecated and will be removed in a future release; "
            "use '%s' instead.",
            model_id,
            DEPRECATED_MODEL_ALIASES[model_id],
        )
        return spec

    return None


def provider_for(model_id: str | None) -> str:
    """The provider that serves ``model_id``.

    The model decides, never the caller: a request that named its own provider
    could be checked against one provider's key and sent to another.
    """
    spec = get_spec(model_id)
    return spec.provider if spec is not None else DEFAULT_PROVIDER


def default_provider_only(model_ids, tool: str) -> str | None:
    """Why ``tool`` cannot use one of ``model_ids``, or None when it can.

    For the tools that call only DEFAULT_PROVIDER.  Without this check, naming
    another provider's model would send it that provider's key, or send stored
    student answers to a company they were not submitted to.
    """
    for model_id in model_ids:
        provider = provider_for(model_id)
        if provider != DEFAULT_PROVIDER:
            return (
                f"{tool} works only with {PROVIDER_KEYS[DEFAULT_PROVIDER].label} models, "
                f"and {model_id} is a {PROVIDER_KEYS[provider].label} model. "
                "No call was made."
            )
    return None


class ApiKeyError(ValueError):
    """A run cannot start with the API keys it was given."""


def api_keys_for(model_ids, api_key: str | None = None) -> dict[str, str]:
    """The key for each provider that serves one of ``model_ids``.

    For the command-line tools, before their first call.  Each key comes from
    its provider's own environment variable (:data:`PROVIDER_KEYS`), so one
    provider is never sent another's.  ``api_key`` is one the user gave
    explicitly, which can serve a single provider only.

    Raises :class:`ApiKeyError`, naming every variable that is missing.
    """
    models: dict[str, str] = {}
    for model_id in model_ids:
        models.setdefault(provider_for(model_id), model_id)

    if api_key and api_key.strip():
        if len(models) > 1:
            raise ApiKeyError(
                "--api-key holds one key, but this run uses models from "
                f"{' and '.join(PROVIDER_KEYS[p].label for p in models)}. Leave it out and "
                f"set {' and '.join(PROVIDER_KEYS[p].env for p in models)}."
            )
        return {provider: api_key.strip() for provider in models}

    keys = {provider: os.environ.get(PROVIDER_KEYS[provider].env, "").strip() for provider in models}
    missing = [provider for provider, key in keys.items() if not key]
    if missing:
        needed = "; ".join(f"set {PROVIDER_KEYS[p].env} for {models[p]}" for p in missing)
        raise ApiKeyError(
            f"no API key: {needed}, or pass --api-key. No call was made. "
            "Use --dry-run to see what a run would cost first."
        )
    return keys


def default_for_tier(tier: str, provider: str = DEFAULT_PROVIDER) -> ModelSpec:
    """Return the live model declared as ``provider``'s default for ``tier``.

    Selection is by the ``tier_default`` flag, not by position in the
    registry.

    Raises
    ------
    ValueError
        If the tier has no live model or no single declared default.
    """
    return _tier_default(tier, provider)


def is_supported(model_id: str | None) -> bool:
    """Whether ``model_id`` can be graded with, retired ids included."""
    return get_spec(model_id) is not None


def sorted_specs() -> list[ModelSpec]:
    """Live registry entries ordered simple -> standard -> complex, for the UI."""
    return sorted(MODEL_REGISTRY.values(), key=lambda spec: TIERS.index(spec.tier))


def resolve_preferred_model(
    value, *, qtag: str | None = None, provider: str = DEFAULT_PROVIDER
) -> ModelSpec | None:
    """Resolve a course-authored ``preferred_model`` to a live model.

    ``provider`` decides only what a tier name means.  A model id is always
    that model, whichever provider serves it.

    Accepted, in order:

    * a tier name from :data:`TIERS` -- ``"simple"``, ``"standard"``,
      ``"complex"`` -- resolving to that tier's declared default.  This is the
      symbolic form course authors should use: it survives a model refresh, so
      a slate change does not mean rewriting every course package, including
      ones in instructors' own repositories.
    * a legacy tier name from :data:`LEGACY_TIER_ALIASES` -- ``"cheap"``,
      ``"mid"``, ``"strong"`` -- resolving to the tier that replaced it and
      logging a deprecation, exactly as a retired model id does.  That
      vocabulary shipped, so course XML we do not control may name it.
    * a concrete live model id.
    * a retired id, resolving to its replacement and logging the deprecation.
      A preference names the model to *select*, so it resolves forward to
      something currently offered rather than to the retired spec itself.

    Anything else returns None, with a warning naming the value and the
    question so a typo in course XML shows up in the logs instead of silently
    grading with the wrong model.  An absent attribute -- None, or the empty
    string the unit parser uses for one -- is not a typo, and is not logged:
    it is the common case, and warning on it would fire for every question
    without a preference on every grading request.
    """
    if value is None or (isinstance(value, str) and not value.strip()):
        return None

    where = f" for question {qtag!r}" if qtag else ""

    if isinstance(value, str):
        candidate = value.strip()

        if candidate in TIERS:
            return _tier_default(candidate, provider)

        legacy_tier = LEGACY_TIER_ALIASES.get(candidate)
        if legacy_tier is not None:
            logger.warning(
                "preferred_model %r%s names a retired tier; using %r instead.",
                candidate,
                where,
                legacy_tier,
            )
            return _tier_default(legacy_tier, provider)

        spec = MODEL_REGISTRY.get(candidate)
        if spec is not None:
            return spec

        replacement = DEPRECATED_MODEL_ALIASES.get(candidate)
        if replacement is not None:
            logger.warning(
                "preferred_model %r%s names a retired model; using %r instead.",
                candidate,
                where,
                replacement,
            )
            return MODEL_REGISTRY[replacement]

    logger.warning(
        "Ignoring unresolvable preferred_model %r%s; expected a tier name "
        "(%s) or a known model id.",
        value,
        where,
        ", ".join(TIERS),
    )
    return None


def preferred_tier(value) -> str | None:
    """The tier a course-authored ``preferred_model`` names, or None.

    None means it names a model id, nothing, or something unknown.  The browser
    needs the difference: a tier follows the student's provider, an id does not.
    """
    if not isinstance(value, str):
        return None
    tier = LEGACY_TIER_ALIASES.get(value.strip(), value.strip())
    return tier if tier in TIERS else None


def tier_defaults() -> dict[str, dict[str, str]]:
    """``{provider: {tier: model id}}`` for every provider with live models."""
    return {
        provider: {tier: _tier_default(tier, provider).id for tier in TIERS}
        for provider in PROVIDER_KEYS
        if any(spec.provider == provider for spec in MODEL_REGISTRY.values())
    }


def default_free_models() -> list[str]:
    """Live model ids offered on the shared community key by default."""
    return [spec.id for spec in sorted_specs() if spec.offer_free]


def migrate_allowed_models(allowed_models) -> list[str]:
    """Resolve a stored admin allow-list to live model ids.

    A saved ``allowedModels`` list names the models the shared community key
    may be used with.  Three inputs, three meanings:

    * ``None`` (never configured) -- seed from the registry, every live model
      with ``offer_free=True``.  This is what stops a slate refresh from
      leaving a fresh install with no usable community model.
    * ``[]`` (explicitly emptied) -- stays empty.  That is a deliberate
      "community key disabled" state and must not be helpfully repopulated.
    * a non-empty list -- migrated, and never widened.  An admin who narrowed
      the list keeps it narrow no matter what a later registry edit says.

    Migration maps retired ids through :data:`DEPRECATED_MODEL_ALIASES`, drops
    unresolvable ones, and de-duplicates with order preserved.  Without it the
    gate -- an exact-match test -- would reject every model the UI can still
    offer, with an error telling the student to pick another one, which is
    impossible.
    """
    if allowed_models is None:
        seeded = default_free_models()
        logger.info("No admin allowedModels configured; seeding %s", seeded)
        return seeded

    if not allowed_models:
        return []

    migrated: list[str] = []
    for model_id in allowed_models:
        if not isinstance(model_id, str):
            continue
        resolved = model_id if model_id in MODEL_REGISTRY else DEPRECATED_MODEL_ALIASES.get(model_id)
        if resolved and resolved not in migrated:
            migrated.append(resolved)

    if migrated != list(allowed_models):
        logger.info(
            "Migrated admin allowedModels %s -> %s", list(allowed_models), migrated
        )
    return migrated
