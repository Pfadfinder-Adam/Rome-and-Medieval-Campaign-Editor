# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Noncommercial 1.0.0 with the additional terms in LICENSE - see LICENSE and AGENTS.md in the repository.
"""Unit attributes the engine knows (export_descr_unit.txt), with their effect in plain
words, so Units can offer them even when no unit of the mod uses one yet.

REX (the 64-bit engine for Rome: Total War) and M2EX (Medieval II's) added these; the list is
the engines' own (their builds of 2026-10-03 added the last group). A word goes on one line of the unit:
'attributes' or 'stat_pri_attr' / 'stat_sec_attr'. REX's EDU header puts the morale words on stat_mental and the
desert / forest words on stat_ground - wrong: a game test (Rome with REX, tester, the script API's
hasAttribute) showed 'steadfast' on stat_mental taken without an error but doing NOTHING, on attributes working, as
the game's own unit reader says for all seven (NOT_ON). An unknown word on attributes stops REX at loading
('Unrecognised attribute')."""

REX = "REX"

# (word, line, effect)
ATTRIBUTES = [
    # morale
    ("expendable", "attributes", "does not give other units the 'friendlies routing' morale penalty"),
    ("elitist", "attributes", "ignores the 'friendlies routing' penalty from units that are not elitist"),
    ("steadfast", "attributes", "smaller 'friendlies routing' morale penalty"),
    ("intimidate", "attributes", "a lesser fear effect on enemies nearby"),
    ("immune_to_psychology", "attributes", "no morale penalty from fear effects of enemies nearby"),
    # fatigue (hardy = -2 fatigue rate, very_hardy = -4)
    ("relentless", "attributes", "tires more slowly (fatigue rate -2, like hardy)"),
    ("disciplined_missile", "attributes", "tires more slowly while shooting (-1)"),
    ("inexhaustible", "attributes", "never gets tired"),
    # combat
    ("brace_for_charge", "attributes", "braces harder: halves the charge bonus of a charge it is ready for"),
    ("aggressive_push", "attributes", "charge bonus +1"),
    ("disciplined_charge", "attributes", "its charge bonus fades more slowly (-2 a hit instead of -3)"),
    ("ai_cannot_skirmish", "attributes", "the AI never puts it in skirmish mode"),
    ("ai_cannot_toggle_formation", "attributes", "the AI never switches it to loose formation"),
    # terrain
    ("desert_raider", "attributes", "+2 when fighting in desert"),
    ("forest_ambusher", "attributes", "+2 when fighting in forest"),
    # in a town, unit size
    ("troublemaker", "attributes", "in a garrison: public order -5 % per 80 soldiers, income - 2 per soldier"),
    ("police", "attributes", "in a garrison: public order +5 % per 80 soldiers"),
    ("client_kingdom_only_units", "attributes", "recruited only by a protectorate"),
    ("infinite_ammo", "attributes", "never runs out of ammunition"),
    ("no_scale", "attributes", "the unit-size setting does not change it: the soldier count as written"),
    ("single_entity", "attributes", "one figure that does not scale with unit size (like a general)"),
    # weapons
    ("sp", "stat_pri_attr", "shield piercing: halves the shield of the unit it hits"),
    ("sp", "stat_sec_attr", "shield piercing: halves the shield of the unit it hits"),
    # REX and M2EX builds of 2026-10-03 (the engines' own descriptions)
    ("immune_arrows", "attributes", "arrows and bolts cause no damage or impact reaction (REX / M2EX)"),
    ("immune_fire", "attributes", "fire attacks and fiery effects cause no damage or impact reaction (REX / M2EX)"),
    ("resistance_projectiles", "attributes", "+10 armour against arrows and bolts (REX / M2EX)"),
    ("enduring_fortitude", "attributes", "each soldier loses at most 1 hit point a battle-second (REX / M2EX)"),
    ("life_steal", "attributes", "a soldier gets back 1 lost hit point per enemy killed, up to his starting health "
                                 "(REX / M2EX)"),
    ("hardy_1", "attributes", "tires more slowly: hardy_0 to hardy_123 = fatigue points taken off per update "
                              "(REX / M2EX; type another number in the line)"),
    ("strong_against_armour", "stat_pri_attr", "strong against armoured units (REX / M2EX)"),
    ("strong_against_armour", "stat_sec_attr", "strong against armoured units (REX / M2EX)"),
    ("ignores_armour", "stat_pri_attr", "the attack ignores the target's armour (REX / M2EX)"),
    ("ignores_armour", "stat_sec_attr", "the attack ignores the target's armour (REX / M2EX)"),
    # read from REX.exe / M2EX.exe (the words their unit reader takes) and a modder's EDU header notes
    ("stun_immune", "attributes", "is never knocked back (REX / M2EX)"),
    ("unstoppable", "attributes", "is never knocked back nor thrown by a cavalry charge (REX / M2EX)"),
    ("is_knockdown_immune", "attributes", "its men are never knocked down in melee (REX / M2EX)"),
    ("fearless", "attributes", "ignores fear: its morale stays high (REX)"),
    ("unique_unit", "attributes", "only one of it may exist at a time (M2EX)"),
    ("hp_damage_2", "stat_pri_attr", "each hit takes this many hit points: hp_damage_2 = 2 (REX / M2EX; type "
                                     "another number in the line)"),
    ("hp_damage_2", "stat_sec_attr", "each hit takes this many hit points: hp_damage_2 = 2 (REX / M2EX; type "
                                     "another number in the line)"),
]

# keys a unit may get although no unit of the mod has one yet: {key: (example value, effect)}
ENGINE_KEYS = {
    "recruit_priority_offset": ("0", "the AI recruits the unit more (a higher number) or less (lower); "
                                     "Medieval II has it, REX adds it to Rome"),
}

LINES = ("attributes", "stat_pri_attr", "stat_sec_attr")

# words REX's header (wrongly) puts on these lines: there they do nothing, the engine reads them on 'attributes'
NOT_ON = {"stat_mental": ("expendable", "elitist", "steadfast", "intimidate", "immune_to_psychology"),
          "stat_ground": ("desert_raider", "forest_ambusher")}


def misplaced(key, value):
    """The words of a stat_mental / stat_ground value that do nothing there (they belong on 'attributes')."""
    return [w for w in words(value) if w in NOT_ON.get(key, ())]


def for_line(key):
    """[(word, effect)] of the words the engine knows for that line of a unit."""
    return [(w, e) for w, l, e in ATTRIBUTES if l == key]


def words(value):
    """The comma-separated items of a line's value, stripped ('no' of an empty weapon list kept)."""
    return [x.strip() for x in value.split(",") if x.strip()]


def toggled(key, value, word, on):
    """The line's value with word added at the end (on) or taken out; the other items and
    their order are kept. A weapon line left empty reads 'no'."""
    items = words(value)
    if on:
        if word in items:
            return value
        if key in ("stat_pri_attr", "stat_sec_attr") and items == ["no"]:
            items = []
        items.append(word)
    else:
        if word not in items:
            return value
        items = [x for x in items if x != word]
        if not items and key in ("stat_pri_attr", "stat_sec_attr"):
            items = ["no"]
    return ", ".join(items)
