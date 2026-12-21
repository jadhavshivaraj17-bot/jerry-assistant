"""Phase 17: the relay plans. The device places the call. Keys are not in the plan."""

import json

import pytest

from app.errors import IdentityError
from app.models import Device
from app.services.studio import (
    StudioService,
    background_removal_request,
    catalog,
    choose_video_plugin,
    choose_provider,
    gemini_attempt_order,
    gemini_should_retry,
    image_request,
    model_default,
    remember_free_models,
    openrouter_attempt_order,
    openrouter_should_retry,
    parse_gemini_model_list,
    parse_openrouter_model_list,
    provider_request,
    search_request,
    video_job_request,
)
from app.services.studio import ScriptedWeb
from tests.conftest import NOW


def test_the_device_places_search_image_and_video(db, world):
    listed = catalog()
    assert listed["selected"] is None
    assert listed["pricing"]["video"]["runway"] == "2.00"
    assert listed["pricing"]["deep_research"]["usd"] == "0.50"
    assert all(row["selected"] is False for row in listed["search_providers"])
    assert listed["search_providers"][-1]["id"] == "duckduckgo"
    web = ScriptedWeb(hits=[{"title": "Northwind", "url": "https://example.com/a", "snippet": "A"}, {"title": "Contoso", "url": "https://example.com/b", "snippet": "B"}])
    studio = StudioService(web=web, models=None)
    phone = db.get(Device, world.seed.phone_device_id)
    profile = world.svc.get_profile(db, user_id=world.seed.user_id)
    providers = [
        {"id": "openai", "has_key": True, "model": "gpt", "base_url": "https://api.openai.com/v1", "tasks": ["chat", "image"]},
        {"id": "runway", "has_key": True, "model": "gen4.5", "base_url": "https://api.dev.runwayml.com"},
        {"id": "veo", "has_key": True, "model": "veo", "base_url": "https://generativelanguage.googleapis.com"},
    ]
    speech, tools = studio.consume(
        db, profile=profile, text="Search the web for Northwind.", online=True, now=NOW, device=phone, target_device_id=None, providers=providers, channel="user_text"
    )
    assert tools[0]["status"] == "needs_device"
    assert web.searches == []
    assert "sk-" not in json.dumps(tools)
    brave = search_request("brave", "Northwind")
    assert brave["auth"] == "x-subscription-token"
    assert "api_key" not in json.dumps(brave)
    assert search_request("tavily", "Northwind")["body"] == {"query": "Northwind", "max_results": 5}
    assert search_request("duckduckgo", "Northwind")["auth"] == "none"

    image_speech, image_tools = studio.consume(
        db, profile=profile, text="Generate an image of the site.", online=True, now=NOW, device=phone, target_device_id=None, providers=providers, channel="user_text"
    )
    assert image_tools[0]["status"] == "needs_device"
    assert image_tools[0]["provider_id"] == "openai"
    assert "api_key" not in json.dumps(image_tools)
    assert "The device will call the image API." in image_speech
    shaped = image_request("openai", "https://api.openai.com/v1", "gpt-image-1", "the site")
    assert shaped["url"].endswith("/images/generations")
    removal = background_removal_request("openai", "https://api.openai.com/v1", "gpt-image-1")
    assert removal["url"].endswith("/images/edits")
    assert "api_key" not in json.dumps(removal)

    quote, pending = studio.consume(
        db,
        profile=profile,
        text="Make a short video of the site walk.",
        online=True,
        now=NOW,
        device=phone,
        target_device_id=None,
        providers=providers,
        channel="user_text",
        video_order=["veo", "runway", "sora"],
    )
    assert pending[0]["estimate_usd"] == "2.00"
    assert "Nothing runs until you confirm." in quote
    made, done = studio.consume(
        db,
        profile=profile,
        text="Yes, make the video.",
        online=True,
        now=NOW,
        device=phone,
        target_device_id=None,
        providers=providers,
        channel="user_text",
        video_order=["veo", "runway", "sora"],
    )
    assert done[0]["status"] == "needs_device"
    assert done[0]["plugin"] == "veo"
    assert done[0]["request"]["auth"] == "query-key"
    assert "api_key" not in json.dumps(done)
    assert "The device will call the video API." in made
    sora_only = choose_video_plugin(
        [{"id": "sora", "has_key": True, "model": "sora-2", "base_url": "https://api.openai.com/v1"}, {"id": "runway", "has_key": True}],
        order=["sora", "runway"],
    )
    assert sora_only["id"] == "sora"
    job = video_job_request("runway", "the site", "https://api.dev.runwayml.com", "gen4.5")
    assert job["poll"].endswith("/tasks/{id}")
    assert "api_key" not in json.dumps(job)


def test_deep_research_reads_more_than_one_page_in_the_fake(db, world):
    hits = [
        {"title": "Northwind", "url": "https://example.com/a", "snippet": "Alpha"},
        {"title": "Northwind news", "url": "https://example.com/b", "snippet": "Beta"},
    ]
    pages = {
        "https://example.com/a": {"url": "https://example.com/a", "title": "Northwind", "text": "Alpha page"},
        "https://example.com/b": {"url": "https://example.com/b", "title": "News", "text": "Beta page"},
    }
    web = ScriptedWeb(hits=hits, pages=pages)
    from app.services.studio import ScriptedModels

    studio = StudioService(web=web, models=ScriptedModels(replies={"openai": ["A note."]}))
    phone = db.get(Device, world.seed.phone_device_id)
    profile = world.svc.get_profile(db, user_id=world.seed.user_id)
    studio.consume(
        db, profile=profile, text="Deep research on Northwind.", online=True, now=NOW, device=phone, target_device_id=None, channel="user_text"
    )
    ran, tools = studio.consume(
        db, profile=profile, text="Yes, run the research.", online=True, now=NOW, device=phone, target_device_id=None, channel="user_text"
    )
    assert web.fetches == ["https://example.com/a", "https://example.com/b"]
    assert "Alpha page" in ran
    assert "Beta page" in ran
    assert tools[0]["report"]["sources"][1]["url"] == "https://example.com/b"
    with pytest.raises(IdentityError):
        from app.services.studio import edit_image, encode_png

        edit_image(encode_png(1, 1, bytes((255, 255, 255))), "remove_background")


def test_gemini_defaults_and_retries_before_the_next_provider():
    assert model_default("gemini") == "gemini-3.8-flash"
    assert model_default("openai") == "gpt-4o-mini"
    assert model_default("anthropic") == "claude-haiku-4-5"
    assert model_default("kimi") == "kimi-k3"
    assert gemini_attempt_order("") == ["gemini-3.8-flash", "gemini-3.1-flash-lite", "gemini-3.5-flash", "gemini-flash-latest"]
    assert gemini_should_retry(503, "unavailable")
    assert gemini_should_retry(504, "timeout")
    assert gemini_attempt_order("gemini-2.0-flash")[0] == "gemini-2.0-flash"
    assert gemini_attempt_order("gemini-2.0-flash")[1] == "gemini-3.8-flash"
    assert gemini_should_retry(404, "gemini-2.5-flash is no longer available to new users")
    assert gemini_should_retry(503, "The model is under high demand. Please try again.")
    assert gemini_should_retry(429, "quota") is False
    assert gemini_should_retry(404, "not found") is False
    shaped = provider_request("gemini", "https://generativelanguage.googleapis.com", "", [{"role": "user", "content": "Hello"}])
    assert shaped["url"].endswith("/models/gemini-3.8-flash:generateContent")
    listed = parse_gemini_model_list(
        {
            "models": [
                {"name": "models/gemini-3.8-flash", "supportedGenerationMethods": ["generateContent", "countTokens"]},
                {"name": "models/text-embedding-004", "supportedGenerationMethods": ["embedContent"]},
            ]
        }
    )
    assert listed == ["gemini-3.8-flash"]
    remember_free_models(["alpha/one:free", "beta/two:free"])
    assert model_default("openrouter") == "alpha/one:free"
    assert openrouter_attempt_order("google/gemma-4-31b-it:free")[1] == "alpha/one:free"
    assert openrouter_should_retry(404, "no such model")
    assert openrouter_should_retry(429, "upstream rate limit")
    assert openrouter_should_retry(403, "agentic harness only")
    assert openrouter_should_retry(200, '{"choices":[{"message":{"content":""}}]}')
    assert openrouter_should_retry(200, '{"choices":[{"message":{"content":"pong"}}]}') is False
    assert openrouter_should_retry(401, "bad key") is False
    listed_free = parse_openrouter_model_list(
        {"data": [{"id": "nvidia/nemotron-3-super-120b-a12b:free"}, {"id": "openai/gpt-4o"}]}
    )
    assert listed_free == ["nvidia/nemotron-3-super-120b-a12b:free"]
    skipped = parse_openrouter_model_list(
        {
            "data": [
                {"id": "~hidden:free", "architecture": {"modality": "text->text"}, "pricing": {"prompt": "0", "completion": "0"}},
                {"id": "google/lyria-3:free", "architecture": {"modality": "text->audio"}, "pricing": {"prompt": "0", "completion": "0"}},
                {"id": "acme/tools:free", "description": "tool-required agent", "architecture": {"modality": "text->text"}, "pricing": {"prompt": "0", "completion": "0"}},
                {"id": "acme/chat:free", "architecture": {"modality": "text->text", "output_modalities": ["text"]}, "pricing": {"prompt": "0", "completion": "0"}},
            ]
        }
    )
    assert skipped == ["acme/chat:free"]
    from app.services.studio import probe_openrouter_models

    probed = probe_openrouter_models(
        ["acme/tools:free", "acme/chat:free"],
        lambda name: (400, "tool calling is required") if "tools" in name else (200, '{"choices":[{"message":{"content":"ok"}}]}'),
    )
    assert probed == ["acme/chat:free"]
    chosen = choose_provider(
        "chat",
        [
            {"id": "openai", "has_key": True, "model": "gpt-4o-mini", "base_url": "https://api.openai.com/v1"},
            {"id": "openrouter", "has_key": True, "model": "", "base_url": ""},
            {"id": "gemini", "has_key": True, "model": "gemini-3.8-flash", "base_url": "https://generativelanguage.googleapis.com"},
        ],
    )
    assert chosen["id"] == "gemini"
    nxt = choose_provider(
        "chat",
        [
            {"id": "openai", "has_key": True, "model": "gpt-4o-mini", "base_url": "https://api.openai.com/v1"},
            {"id": "openrouter", "has_key": True, "model": "", "base_url": ""},
            {"id": "gemini", "has_key": True, "model": "gemini-3.8-flash", "base_url": "https://generativelanguage.googleapis.com"},
        ],
        failed={"gemini"},
    )
    assert nxt["id"] == "openrouter"
    assert nxt["model"] == "alpha/one:free"
    assert nxt["base_url"] == "https://openrouter.ai/api/v1"
    remember_free_models([])
