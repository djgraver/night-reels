"""Stage 1 (literal reader) and stage 2 (weird planner) tests. No Blender needed."""
import json, os
import numpy as np
from dreamrender.literal import from_rules, read_dream, _validated
from dreamrender.weird import weirdness_from, plan_scene, plan_image, protect_mask, run as weird_run

AUDIT = json.load(open(os.path.join(os.path.dirname(__file__), "..", "audit", "dreams.json")))


def ents(d, shot=0):
    return {e["what"]: e for e in d.shots[shot]["entities"]}


def test_kitchen_mum_pancakes_water_fish():
    d = from_rules("I was in the kitchen with my mum making pancakes. Then the kitchen started filling with water and fish were swimming around the table.")
    assert [s["place"] for s in d.shots] == ["kitchen", "kitchen"]
    e0, e1 = ents(d, 0), ents(d, 1)
    assert e0["mother"]["kind"] == "person" and e0["mother"]["action"] == "cook" and "plate" in e0
    assert {"fish", "table", "mother", "plate"} <= set(e1)          # mum and the pancakes are still there
    assert e1["fish"]["count"] > 1 and e1["fish"]["relation"] == "around"
    assert any(ev["kind"] == "fill" for ev in d.shots[1]["events"])
    assert d.shots[1]["camera"]["cut"] == 1


def test_teacher_was_a_giant_cat_in_a_suit():
    d = from_rules("I was back at my old school sitting a maths exam. My teacher was a giant cat in a suit.")
    e = ents(d, 1)
    assert [s["place"] for s in d.shots] == ["classroom", "classroom"]
    assert e["teacher"]["head"] == "cat" and e["teacher"]["garment"] == "suit" and e["teacher"]["scale"] >= 2
    assert "cat" not in e                                  # the cat is the teacher, not a second animal
    assert d.shots[0]["dreamer"]["action"] == "sit" and d.shots[1]["dreamer"]["action"] == "sit"


def test_sister_and_i_drive_then_bridge_turns_into_river():
    d = from_rules("My sister and I were driving a red car across a huge bridge. The bridge turned into a river and suddenly we were in a little boat.")
    assert [s["place"] for s in d.shots] == ["bridge", "river", "river"]
    e0, e1 = ents(d, 0), ents(d, 2)
    assert e0["car"]["colour"] == "red" and d.shots[0]["dreamer"]["vehicle"] == e0["car"]["id"]
    assert "sister" in e0 and e0["sister"]["id"] in d.shots[0]["dreamer"]["with_"]
    assert "boat" in e1 and "sister" in e1 and "bridge" not in e1 and "car" not in e1
    assert "sister" in ents(d, 1) and e1["sister"]["id"] in d.shots[2]["dreamer"]["with_"]
    assert d.shots[0]["camera"]["view"] == "follow"


def test_wedding_ex_blue_dress_cake_on_fire():
    d = from_rules("I was at a wedding in a big hall and everyone was dancing. My ex was there in a blue dress and the cake was on fire but nobody noticed.")
    e = ents(d, 1)
    assert d.shots[0]["place"] == "great_hall"
    assert e["crowd"]["count"] >= 6 and e["crowd"]["action"] == "dance"
    assert e["ex"]["garment"] == "dress" and e["ex"]["colour"] == "blue"
    assert e["cake"]["state"] == ["on_fire"] and e["cake"]["colour"] is None


def test_followed_by_a_dog_looks_back():
    d = from_rules("I was in a supermarket and all the shelves were full of clocks. A black dog was following me down the aisle.")
    e = ents(d, 1)
    assert e["dog"]["colour"] == "black" and e["dog"]["target"] == "dreamer"
    assert e["clock"]["relation"] == "on" and e["clock"]["count"] >= 8
    assert d.shots[1]["camera"]["view"] == "look_back"


def test_pilot_was_my_boss_and_green_sky():
    d = from_rules("I was on a plane and the pilot was my boss. We landed in a desert with pyramids and the sky was green.")
    assert [s["place"] for s in d.shots] == ["plane_cabin", "desert"]
    people = [e for e in d.shots[0]["entities"] if e["kind"] == "person"]
    assert len(people) == 1 and people[0]["what"] == "boss" and people[0]["garment"] == "uniform"
    assert d.shots[1]["sky_colour"] == "green" and ents(d, 1)["pyramid"]["count"] >= 3


def test_lift_opens_into_space():
    d = from_rules("I was in a lift that kept going up past the top floor and the doors opened into space. I could see the earth below me.")
    assert [s["place"] for s in d.shots] == ["lift", "space", "space"]
    assert "earth" in ents(d, 2) and "door" not in ents(d, 1) and "door" not in ents(d, 2)
    assert any(ev["kind"] == "open_into" for ev in d.shots[1]["events"])


def test_preamble_joins_first_shot_and_falling_is_its_own_shot():
    d = from_rules(AUDIT[1]["text"])
    assert [s["place"] for s in d.shots] == ["street", "street", "street"]
    assert [s["dreamer"]["action"] for s in d.shots] == ["walk", "run", "fall"]
    assert "rain" in d.shots[0]["weather"]


def test_children_are_flagged_minor():
    d = from_rules("I was in the park with my daughter and a little boy was playing with a ball.")
    kids = [e for e in d.shots[0]["entities"] if e["kind"] == "person"]
    assert kids and all(e["minor"] for e in kids if e["what"] == "child")


def test_coverage_is_honest_about_missing_things():
    d = from_rules("I was in the kitchen and there was a giraffe eating my homework.")
    missing = [c["phrase"] for c in d.coverage if c["status"] == "missing"]
    assert "giraffe" in missing


def test_every_audit_dream_reads_without_error_and_draws_most_of_it():
    for a in AUDIT:
        d = from_rules(a["text"])
        assert d.shots, a["id"]
        drawn = [c for c in d.coverage if c["status"] == "drawn"]
        assert len(drawn) >= 2, a["id"]


def test_claude_answer_is_validated_to_the_vocabulary():
    raw = {"shots": [{"text": "x", "place": "volcano", "entities": [
        {"id": "a", "kind": "person", "what": "wizard", "scale": 99},
        {"id": "b", "kind": "prop", "what": "lightsaber"},
        {"id": "c", "kind": "animal", "what": "dog", "colour": "plaid"}]}]}
    d = _validated("x", raw, 0)
    s = d.shots[0]
    assert s["place"] == "street"                                     # unknown place -> fallback
    assert [e["what"] for e in s["entities"]] == ["stranger", "dog"]  # unknown prop dropped, unknown person -> stranger
    assert s["entities"][0]["scale"] == 4 and s["entities"][1]["colour"] is None


def test_claude_cannot_lose_a_child_flag():
    class Fake:
        class messages:
            @staticmethod
            def create(**k):
                class M: content = [type("B", (), {"text": json.dumps({"shots": [{"text": "x", "place": "park", "entities": [
                    {"id": "k", "kind": "person", "what": "child", "minor": False}]}]})})()]
                return M()
    d = read_dream("I was in the park with a child.", client=Fake())
    assert d.source == "claude" and d.shots[0]["entities"][0]["minor"] is True


# ------------------------------------------------------------------ stage 2
def test_weirdness_follows_the_dreamers_words():
    base, _ = weirdness_from("I was in a kitchen.")
    up, ev = weirdness_from("It was so weird, it didn't make sense, the walls were melting.")
    down, _ = weirdness_from("It was exactly like real life, crystal clear.", clarity=0.95)
    assert down < base < up and "+weird" in ev


def test_scene_ops_are_deterministic_and_never_touch_children():
    d = from_rules("I was in the park with my daughter. There was a red ball and a tree and a bench.")
    a, _ = plan_scene(d.shots, 0.9, seed=3)
    b, _ = plan_scene(d.shots, 0.9, seed=3)
    assert a == b
    for s0, s1 in zip(d.shots, a):
        for e0 in s0["entities"]:
            if e0["minor"]:
                e1 = next(e for e in s1["entities"] if e["id"] == e0["id"])
                assert e1 == e0


def test_named_colour_is_kept():
    d = from_rules("I was driving a red car.")
    for seed in range(20):
        shots, ops = plan_scene(d.shots, 0.95, seed=seed)
        car = next(e for e in shots[0]["entities"] if e["what"] == "car")
        assert car["colour"] == "red"


def test_zero_weird_changes_nothing():
    d = from_rules(AUDIT[3]["text"])
    shots, ops = plan_scene(d.shots, 0.0)
    assert shots == d.shots and ops == [] and plan_image(0.0) == []


def test_protect_mask_covers_the_primary():
    m = protect_mask(90, 160, {"a": [0.4, 0.3, 0.6, 0.9], "b": [0.0, 0.0, 0.1, 0.1]},
                     {"a": {"primary": True, "kind": "prop"}, "b": {"kind": "prop"}})
    assert m[54, 80] > 0.9 and m[3, 5] < 0.05


def test_run_reports_what_it_did():
    d = from_rules(AUDIT[6]["text"])
    shots, img, rep = weird_run(d.shots, AUDIT[6]["text"], weird=0.8, seed=2)
    assert rep["weird"] == 0.8 and len(img) >= 2 and rep["scene_ops"]


def test_the_dreamers_vehicle_is_never_made_strange():
    d = from_rules("My sister and I were driving a red car across a huge bridge. The bridge turned into a river and suddenly we were in a little boat.")
    for seed in range(30):
        shots, _ = plan_scene(d.shots, 0.95, seed=seed)
        for s0, s1 in zip(d.shots, shots):
            ride = s0["dreamer"].get("vehicle")
            if ride:
                assert next(e for e in s1["entities"] if e["id"] == ride) == next(e for e in s0["entities"] if e["id"] == ride)


LONG = ("I was at my old school, walking down a long hallway with my best friend. We went into the gym and it was full of water. "
        "A huge whale was swimming in the middle and everyone was watching from the stands. Then my friend jumped in and turned into a fish. "
        "I tried to follow her but the water was freezing. Suddenly I was standing on a beach at night and the moon was red. "
        "My dad was there building a sandcastle. He looked up and waved at me. Then the tide came in and the whole beach turned into a city. "
        "I was running through the streets and a black dog was chasing me. I climbed onto a rooftop and started flying over the city. "
        "Finally I landed in my grandmother's kitchen and she was making tea.")


def test_every_part_of_a_long_dream_becomes_a_shot_in_order():
    d = from_rules(LONG)
    assert len(d.shots) == 12
    joined = " ".join(s["text"] for s in d.shots)
    for bit in ("best friend", "full of water", "whale", "turned into a fish", "freezing", "moon was red", "sandcastle",
                "waved at me", "turned into a city", "chasing me", "flying over the city", "making tea"):
        assert bit in joined, bit
    places = [s["place"] for s in d.shots]
    assert places[0] == "classroom" and places[5] == "beach" and places[-1] == "kitchen"
    assert places.index("beach") < places.index("street") < places.index("kitchen")
    dad = ents(d, 7)["father"]
    assert dad["action"] == "wave" and dad["target"] == "dreamer"     # "he" is the dad
    assert ents(d, 9)["dog"]["action"] == "chase" and d.shots[9]["dreamer"]["action"] == "run"
    assert d.shots[10]["dreamer"]["action"] == "fly"


def test_past_the_shot_limit_beats_are_merged_never_dropped():
    from dreamrender.literal import MAX_SHOTS
    text = " ".join(f"Then I was in a {p} and there was a red ball." for p in
                    ["kitchen", "park", "forest", "church", "shop", "office", "garden", "bedroom", "station", "school",
                     "hospital", "library", "beach", "desert", "lift", "street"])
    d = from_rules(text)
    assert len(d.shots) == MAX_SHOTS
    for p in ("kitchen", "street", "desert", "hospital"):
        assert any(p in s["text"] for s in d.shots), p


def test_app_scenes_are_split_into_beats_and_remember_their_scene():
    app = {"scenes": [{"text": "I was in the kitchen with my mum. Then fish were swimming around the table.", "duration_s": 6},
                      {"text": "Suddenly I was on a beach at night. The moon was huge.", "duration_s": 6}]}
    d = from_rules(" ".join(s["text"] for s in app["scenes"]), app)
    assert [s["src_scene"] for s in d.shots] == [0, 0, 1, 1]
    assert [s["place"] for s in d.shots] == ["kitchen", "kitchen", "beach", "beach"]


def test_a_new_place_does_not_drag_the_old_room_along():
    d = from_rules("I was in the kitchen with a cake on the table. Then I was in a forest.")
    assert "cake" not in ents(d, 1) and "table" not in ents(d, 1)


def test_continuity_flood_red_moon_and_a_person_who_turns_into_something():
    d = from_rules(LONG)
    assert [any(ev["kind"] == "flooded" for ev in s["events"]) for s in d.shots[1:5]] == [True] * 4   # stays flooded
    assert not any(ev["kind"] == "flooded" for ev in d.shots[5]["events"])                           # new place, dry
    assert ents(d, 5)["moon"]["colour"] == "red"
    assert "friend" in ents(d, 2) and "friend" not in ents(d, 3) and "friend" not in ents(d, 4)    # she is the fish now
    assert "(was friend)" in ents(d, 3)["fish"]["said"] and ents(d, 3)["fish"]["primary"]
