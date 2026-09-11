"""Shared haystack/filler generation used by both niah_generator.py (synthetic
needle) and real_niah_generator.py (real SQuAD needle embedded in filler).

Original, non-copyrighted filler sentences built from templates so the
haystack reads as plausible prose without reproducing any existing text.
"""

import random

SUBJECTS = [
    "The local gardener", "A retired teacher", "The night-shift baker", "An amateur astronomer",
    "The town librarian", "A traveling musician", "The bicycle repairman", "A weather observer",
    "The museum curator", "A freelance illustrator", "The harbor pilot", "A community volunteer",
    "The orchard keeper", "A ceramics instructor", "The bridge inspector", "A wildlife tracker",
]
VERBS = [
    "spent the morning studying", "carefully documented", "quietly rearranged", "began cataloguing",
    "took an interest in", "spoke at length about", "sketched a diagram of", "measured the depth of",
    "compared notes on", "wrote a short report about", "photographed", "repaired",
]
OBJECTS = [
    "the irrigation channels behind the greenhouse", "a collection of pressed autumn leaves",
    "the old clock tower's gear assembly", "the migration patterns of local sparrows",
    "a stack of hand-bound notebooks", "the seasonal shift in river currents",
    "the layout of the underground archive", "a set of hand-painted ceramic tiles",
    "the wind patterns near the coastal cliffs", "the wiring in the community hall",
    "a row of newly planted saplings", "the acoustics of the old chapel",
    "the tide tables for the harbor", "a batch of sourdough starters",
    "the constellations visible after midnight", "the load limits of the footbridge",
]
CONNECTORS = [
    "Afterward, ", "Later that day, ", "Meanwhile, ", "By early evening, ",
    "The following week, ", "Once finished, ", "Before leaving, ", "",
]

# (tier_name, target_words) x depth_fractions defines how many examples get built
# and how long/hard each one is. Keep this small enough to stay affordable on a
# rate-limited free tier; scale it up once the pipeline is verified end to end.
TIERS = [
    ("short", 800),
    ("medium", 3000),
    ("long", 8000),
]
DEPTHS = [0.1, 0.5, 0.9]
EXTRA_LONG_DEPTHS = [0.25, 0.75]

GENERATION_SEED = 42


def make_sentence(rng: random.Random) -> str:
    return (
        f"{rng.choice(CONNECTORS)}{rng.choice(SUBJECTS)} {rng.choice(VERBS)} "
        f"{rng.choice(OBJECTS)}."
    )


def make_haystack(rng: random.Random, target_words: int) -> list[str]:
    sentences = []
    word_count = 0
    while word_count < target_words:
        sentence = make_sentence(rng)
        sentences.append(sentence)
        word_count += len(sentence.split())
    return sentences


def insert_needle(sentences: list[str], needle: str, depth_fraction: float) -> str:
    index = int(len(sentences) * depth_fraction)
    index = max(0, min(index, len(sentences)))
    combined = sentences[:index] + [needle] + sentences[index:]
    return " ".join(combined)
