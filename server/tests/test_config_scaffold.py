from app.config_loader import load_json


def test_name_config_is_present_and_has_no_universal_default():
    pool = load_json("config/names/pool.json")
    blocklist = load_json("config/names/blocklist.json")
    affinity = load_json("config/names/personality_map.json")
    validation = load_json("config/names/validation.json")
    locales = load_json("config/names/locales.json")
    flags = load_json("config/features.json")

    assert "Jerry" in pool["names"]
    assert len(set(pool["names"])) == len(pool["names"]) >= 16
    assert "default" not in pool
    assert "Alexa" in blocklist["trademark_confusing"]
    assert "Siri" in blocklist["trademark_confusing"]
    assert blocklist["applied_in_phase"] == 2
    assert blocklist["enforced"] is True
    assert blocklist["version"] == 2
    assert locales["version"] == 1
    assert locales["bonus"] == 3
    assert "نور" in locales["overlays"]["ar"]
    assert "नवा" in locales["overlays"]["hi"]
    assert "அருள்" in locales["overlays"]["ta"]
    assert "ಕಿರಣ" in locales["overlays"]["kn"]
    assert affinity["affinity"]["Professional"]["Atlas"] > 0
    assert affinity["affinity"]["Futuristic"]["Nova"] > 0
    assert "Friendly Executive" not in affinity["personalities"]
    assert affinity["combinations_allowed"] is True
    assert validation["min_length"] == 2
    assert validation["max_length"] == 20
    assert validation["person_max_length"] == 60
    assert flags["household_multi_user"] is True
    assert flags["tenant_naming_policy"] is True
    assert flags["speaker_recognition"] is False
    assert flags["shared_household_space"] is True
    assert flags["child_profiles"] is True
    assert flags["device_specific_personalities"] is False
    assert flags["ai_self_identity_advanced"] is False
