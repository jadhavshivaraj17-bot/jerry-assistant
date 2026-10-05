from app.config_loader import load_json


def test_name_config_is_present_and_has_no_universal_default():
    pool = load_json("config/names/pool.json")
    blocklist = load_json("config/names/blocklist.json")
    affinity = load_json("config/names/personality_map.json")
    validation = load_json("config/names/validation.json")
    flags = load_json("config/features.json")

    assert "Jerry" in pool["names"]
    assert len(set(pool["names"])) == len(pool["names"]) >= 16
    assert "default" not in pool
    assert "Alexa" in blocklist["trademark_confusing"]
    assert "Siri" in blocklist["trademark_confusing"]
    assert blocklist["applied_in_phase"] == 2
    assert affinity["affinity"]["Professional"]["Atlas"] > 0
    assert affinity["affinity"]["Futuristic"]["Nova"] > 0
    assert "Friendly Executive" not in affinity["personalities"]
    assert affinity["combinations_allowed"] is True
    assert validation["min_length"] == 2
    assert validation["max_length"] == 20
    assert flags["household_multi_user"] is False
    assert flags["tenant_naming_policy"] is False
