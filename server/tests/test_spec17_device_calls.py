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
    image_request,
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
